// Package flowpy is a Go port of Flow-Py's avalanche runout routing, as AutoATES
// v2.0 runs it: flow_core.calculation_effect and flow_class.Cell from the
// FlowPy_detrainment version (forest friction and detrainment).
//
// Flow-Py: Copyright (C) 2020 Michael Neuhauser, BFW; detrainment by the
// AutoATES authors. Licensed GPL-3.0, so this port is GPL-3.0 too (see
// LICENSE).
//
// The routing is unchanged, step for step, including its quirks: a cell
// only merges flow into cells not yet processed, so a path can revisit a
// location as a new cell, and every visit counts. Release cells are
// independent (no release cell is removed when another path hits it), so
// they run in parallel and the results combine with max, sum and min.
package flowpy

import (
	"fmt"
	"math"
	"runtime"
	"sort"
	"sync"
)

// Params are Flow-Py's model parameters. AutoATES v2.0: Alpha 25, Exp 8,
// FluxThreshold 3e-4, MaxZDelta 270.
type Params struct {
	Alpha         float64 // degrees: runout angle
	Exp           int     // routing exponent: higher concentrates the flow
	FluxThreshold float64
	MaxZDelta     float64 // metres: cap on the energy line height
}

// AutoATES are the parameters AutoATES v2.0 uses.
var AutoATES = Params{Alpha: 25, Exp: 8, FluxThreshold: 3e-4, MaxZDelta: 270}

// Grid is a raster, row-major, row 0 north.
type Grid struct {
	Rows, Cols int
	CellSize   float64
	DEM        []float64 // NaN for no data
	Forest     []float64 // 0..1 forest effect; nil for none
}

// Result holds Flow-Py's outputs, one value per grid cell.
type Result struct {
	ZDelta      []float64 // max energy line height (m)
	Flux        []float64 // max routing flux
	Count       []float64 // cell visits over all release cells ("cell_counts")
	ZDeltaSum   []float64
	FPTravelAng []float64 // max flow-path travel angle (deg)
	FPDistance  []float64 // min flow-path distance from a release cell (m); 10002 where never reached
}

const (
	maxAddedFrictionForest = 10
	minAddedFrictionForest = 2
	noFrictionEffectV      = 30
	maxAddedDetrainForest  = 0.0003
	minAddedDetrainForest  = 0.00001
	noDetrainEffectV       = 30
	minFlux                = 0.0003
	unreachedDistance      = 10002
)

var (
	sqrt2 = math.Sqrt2
	// ds for z_delta (centre 0) and for tan beta (centre 1), as in flow_class.
	dsZ              = [9]float64{sqrt2, 1, sqrt2, 1, 0, 1, sqrt2, 1, sqrt2}
	dsBeta           = [9]float64{sqrt2, 1, sqrt2, 1, 1, 1, sqrt2, 1, sqrt2}
	noFrictionZDelta = noFrictionEffectV * noFrictionEffectV / (math.Sqrt2 * 9.8)
	noDetrainZDelta  = noDetrainEffectV * noDetrainEffectV / (math.Sqrt2 * 9.8)
)

type cell struct {
	r, c     int
	alt      float64
	ng       [9]float64
	forest   float64
	flux     float64
	zDelta   float64
	parents  []int32
	isStart  bool
	minDist  float64
	maxGamma float64
	zdn      [9]float64 // z_delta_neighbour
}

type child struct {
	r, c         int
	flux, zDelta float64
}

// neighbourhood returns the 3x3 DEM around (r, c), or false where Flow-Py
// skips the cell: at the edge or next to no data.
func (g *Grid) neighbourhood(r, c int) (ng [9]float64, ok bool) {
	if r < 1 || c < 1 || r >= g.Rows-1 || c >= g.Cols-1 {
		return ng, false
	}
	for i := 0; i < 3; i++ {
		for j := 0; j < 3; j++ {
			v := g.DEM[(r-1+i)*g.Cols+c-1+j]
			if math.IsNaN(v) {
				return ng, false
			}
			ng[i*3+j] = v
		}
	}
	return ng, true
}

// persistence weights, keyed by the parent's (dy, dx) from the cell:, the cell
// straight across gets the parent's z_delta and its two neighbours 0.707 of
// it (flow_class.calc_persistence, "Old Calculation").
var persist = map[[2]int][3][2]int{
	{-1, -1}: {{2, 2}, {2, 1}, {1, 2}},
	{0, -1}:  {{1, 2}, {2, 2}, {0, 2}},
	{1, -1}:  {{0, 2}, {0, 1}, {1, 2}},
	{-1, 0}:  {{2, 1}, {2, 0}, {2, 2}},
	{1, 0}:   {{0, 1}, {0, 0}, {0, 2}},
	{-1, 1}:  {{2, 0}, {1, 0}, {2, 1}},
	{0, 1}:   {{1, 0}, {0, 0}, {2, 0}},
	{1, 1}:   {{0, 0}, {0, 1}, {1, 0}},
}

// distribute is Cell.calc_distribution: it updates the cell (flux, travel
// angle) and returns the flow passed to its neighbours.
func distribute(list []cell, idx int, start *cell, p Params, cellSize float64, out []child) []child {
	cl := &list[idx]

	// calc_z_delta
	alphaCalc := p.Alpha
	if cl.forest > 0 {
		if cl.zDelta < noFrictionZDelta {
			rest := maxAddedFrictionForest * cl.forest
			slope := (rest - minAddedFrictionForest) / (0 - noFrictionZDelta)
			friction := math.Max(minAddedFrictionForest, slope*cl.zDelta+rest)
			alphaCalc = p.Alpha + math.Max(0, friction)
		} else {
			alphaCalc = p.Alpha + minAddedFrictionForest
		}
	}
	tanAlpha := math.Tan(alphaCalc * (math.Pi / 180)) // numpy's deg2rad: x * (pi/180)
	for k := 0; k < 9; k++ {
		v := cl.zDelta + (cl.alt - cl.ng[k]) - dsZ[k]*cellSize*tanAlpha
		if v < 0 {
			v = 0
		}
		if v > p.MaxZDelta {
			v = p.MaxZDelta
		}
		cl.zdn[k] = v
	}

	// calc_persistence, then persistence *= no_flow
	var pers [9]float64
	if cl.isStart || list[cl.parents[0]].isStart {
		for k := range pers {
			pers[k] = 1
		}
	} else {
		noFlow := [9]float64{1, 1, 1, 1, 1, 1, 1, 1, 1}
		for _, pi := range cl.parents {
			par := &list[pi]
			dx, dy := par.c-cl.c, par.r-cl.r
			noFlow[(dy+1)*3+dx+1] = 0
			w := persist[[2]int{dy, dx}]
			pers[w[0][0]*3+w[0][1]] += par.zDelta
			pers[w[1][0]*3+w[1][1]] += 0.707 * par.zDelta
			pers[w[2][0]*3+w[2][1]] += 0.707 * par.zDelta
		}
		for k := range pers {
			pers[k] *= noFlow[k]
		}
	}

	// calc_tanbeta
	var tanB, rt [9]float64
	sumTan := 0.0
	for k := 0; k < 9; k++ {
		beta := math.Atan((cl.alt-cl.ng[k])/(dsBeta[k]*cellSize)) + math.Pi/2
		t := math.Tan(beta / 2)
		if cl.zdn[k] <= 0 || pers[k] <= 0 || k == 4 {
			t = 0
		}
		tanB[k] = t
		sumTan += t
	}
	sumRT := 0.0
	if math.Abs(sumTan) > 0 {
		sumPow := 0.0
		var pw [9]float64
		for k := 0; k < 9; k++ {
			pw[k] = math.Pow(tanB[k], float64(p.Exp))
			sumPow += pw[k]
		}
		for k := 0; k < 9; k++ {
			rt[k] = pw[k] / sumPow
			sumRT += rt[k]
		}
	}

	// forest_detrainment
	rest := maxAddedDetrainForest * cl.forest
	slope := (rest - minAddedDetrainForest) / (0 - noDetrainZDelta)
	detrain := math.Max(minAddedDetrainForest, slope*cl.zDelta+rest)

	if !cl.isStart {
		// calc_fp_travelangle
		dh := start.alt - cl.alt
		minD := math.Inf(1)
		for _, pi := range cl.parents {
			par := &list[pi]
			dx, dy := float64(par.c-cl.c), float64(par.r-cl.r)
			d := math.Sqrt(dx*dx+dy*dy)*cellSize + par.minDist
			if d < minD {
				minD = d
			}
		}
		cl.minDist = minD
		cl.maxGamma = math.Atan(dh/minD) * (180 / math.Pi) // numpy's rad2deg: x * (180/pi)
	}

	cl.flux = math.Max(minFlux, cl.flux-detrain)

	var dist [9]float64
	if sumRT > 0 {
		den := 0.0
		for k := 0; k < 9; k++ {
			den += pers[k] * rt[k]
		}
		if den == 0 {
			return out // numpy gives NaN everywhere: nothing passes on
		}
		for k := 0; k < 9; k++ {
			dist[k] = pers[k] * rt[k] / den * cl.flux
		}
	}
	thr := p.FluxThreshold
	count, mass := 0, 0.0
	for k := 0; k < 9; k++ {
		if dist[k] > 0 && dist[k] < thr {
			count++
		}
		if dist[k] < thr {
			mass += dist[k]
		}
	}
	if mass > 0 && count > 0 {
		for k := 0; k < 9; k++ {
			if dist[k] > thr {
				dist[k] += mass / float64(count)
			}
		}
		for k := 0; k < 9; k++ {
			if dist[k] < thr {
				dist[k] = 0
			}
		}
	}
	sum := 0.0
	for k := 0; k < 9; k++ {
		sum += dist[k]
	}
	if sum < cl.flux && count > 0 {
		for k := 0; k < 9; k++ {
			if dist[k] > thr {
				dist[k] += (cl.flux - sum) / float64(count)
			}
		}
	}
	for i := 0; i < 3; i++ {
		for j := 0; j < 3; j++ {
			k := i*3 + j
			if dist[k] > thr {
				out = append(out, child{cl.r - 1 + i, cl.c - 1 + j, dist[k], cl.zdn[k]})
			}
		}
	}
	return out
}

// worker holds one goroutine's scratch space and partial results.
type worker struct {
	res     Result
	pending []int32 // grid index -> index in list of the cell there, or -1
	touched []int
	list    []cell
	kids    []child
}

func newWorker(n int) *worker {
	w := &worker{pending: make([]int32, n)}
	for i := range w.pending {
		w.pending[i] = -1
	}
	w.res = Result{make([]float64, n), make([]float64, n), make([]float64, n), make([]float64, n), make([]float64, n), make([]float64, n)}
	for i := range w.res.FPDistance {
		w.res.FPDistance[i] = unreachedDistance
	}
	return w
}

func forestAt(g *Grid, i int) float64 {
	if g.Forest == nil {
		return 0
	}
	return g.Forest[i]
}

// route runs one release cell (calculation_effect's inner loop).
func (w *worker) route(g *Grid, p Params, r0, c0 int) {
	ng, ok := g.neighbourhood(r0, c0)
	if !ok {
		return
	}
	i0 := r0*g.Cols + c0
	w.list = append(w.list[:0], cell{r: r0, c: c0, alt: ng[4], ng: ng, forest: forestAt(g, i0), flux: 1, isStart: true})
	w.pending[i0] = 0
	w.touched = append(w.touched[:0], i0)
	for idx := 0; idx < len(w.list); idx++ {
		w.kids = distribute(w.list, idx, &w.list[0], p, g.CellSize, w.kids[:0])
		kids := w.kids
		// Python sorts (z_delta, flux, row, col) ascending.
		sort.Slice(kids, func(a, b int) bool {
			ka, kb := kids[a], kids[b]
			if ka.zDelta != kb.zDelta {
				return ka.zDelta < kb.zDelta
			}
			if ka.flux != kb.flux {
				return ka.flux < kb.flux
			}
			if ka.r != kb.r {
				return ka.r < kb.r
			}
			return ka.c < kb.c
		})
		for _, k := range kids {
			gi := k.r*g.Cols + k.c
			if j := w.pending[gi]; j >= int32(idx) {
				// Merge into the cell there that is not yet processed.
				t := &w.list[j]
				t.flux += k.flux
				t.parents = append(t.parents, int32(idx))
				if k.zDelta > t.zDelta {
					t.zDelta = k.zDelta
				}
				continue
			}
			kng, ok := g.neighbourhood(k.r, k.c)
			if !ok {
				continue
			}
			w.list = append(w.list, cell{r: k.r, c: k.c, alt: kng[4], ng: kng, forest: forestAt(g, gi),
				flux: k.flux, zDelta: k.zDelta, parents: []int32{int32(idx)}})
			if w.pending[gi] < 0 {
				w.touched = append(w.touched, gi)
			}
			w.pending[gi] = int32(len(w.list) - 1)
		}
	}
	for li := range w.list {
		cl := &w.list[li]
		gi := cl.r*g.Cols + cl.c
		res := &w.res
		res.ZDelta[gi] = math.Max(res.ZDelta[gi], cl.zDelta)
		res.Flux[gi] = math.Max(res.Flux[gi], cl.flux)
		res.Count[gi]++
		res.ZDeltaSum[gi] += cl.zDelta
		res.FPTravelAng[gi] = math.Max(res.FPTravelAng[gi], cl.maxGamma)
		res.FPDistance[gi] = math.Min(res.FPDistance[gi], cl.minDist)
	}
	for _, gi := range w.touched {
		w.pending[gi] = -1
	}
}

// Run routes every release cell (release[i] true) over the grid.
func Run(g *Grid, release []bool, p Params, workers int) (Result, error) {
	n := g.Rows * g.Cols
	if g.Rows < 1 || g.Cols < 1 || len(g.DEM) != n || len(release) != n || (g.Forest != nil && len(g.Forest) != n) {
		return Result{}, fmt.Errorf("flowpy: grid is %dx%d but DEM has %d cells, release %d", g.Rows, g.Cols, len(g.DEM), len(release))
	}
	if p.Exp < 0 || g.CellSize <= 0 {
		return Result{}, fmt.Errorf("flowpy: bad parameters %+v, cell size %v", p, g.CellSize)
	}
	if workers <= 0 {
		workers = runtime.NumCPU()
	}
	var starts []int
	for i, v := range release {
		if v {
			starts = append(starts, i)
		}
	}
	ws := make([]*worker, workers)
	var wg sync.WaitGroup
	next := make(chan int, 256)
	for k := range ws {
		ws[k] = newWorker(n)
		wg.Add(1)
		go func(w *worker) {
			defer wg.Done()
			for i := range next {
				w.route(g, p, i/g.Cols, i%g.Cols)
			}
		}(ws[k])
	}
	for _, i := range starts {
		next <- i
	}
	close(next)
	wg.Wait()
	out := ws[0].res
	for _, w := range ws[1:] {
		for i := 0; i < n; i++ {
			out.ZDelta[i] = math.Max(out.ZDelta[i], w.res.ZDelta[i])
			out.Flux[i] = math.Max(out.Flux[i], w.res.Flux[i])
			out.Count[i] += w.res.Count[i]
			out.ZDeltaSum[i] += w.res.ZDeltaSum[i]
			out.FPTravelAng[i] = math.Max(out.FPTravelAng[i], w.res.FPTravelAng[i])
			out.FPDistance[i] = math.Min(out.FPDistance[i], w.res.FPDistance[i])
		}
	}
	return out, nil
}
