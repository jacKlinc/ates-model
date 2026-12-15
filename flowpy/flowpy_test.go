package flowpy

// Tests for the Flow-Py port.
//
// Golden tests compare against what the ORIGINAL Python Flow-Py returned on
// the same input (testdata/golden, made by tests/oracle/make_goldens.py at the repo root).
// Property tests check things that must hold whatever the reference says.

import (
	"bytes"
	"compress/gzip"
	"encoding/binary"
	"encoding/json"
	"io"
	"math"
	"os"
	"path/filepath"
	"testing"
)

const goldenDir = "testdata/golden"

type golden struct {
	name    string
	grid    *Grid
	release []bool
	params  Params
	want    map[string][]float64
}

type meta struct {
	Rows, Cols int
	Cell       float64
	Forest     bool
	Params     struct {
		Alpha float64 `json:"alpha"`
		Exp   int     `json:"exp"`
		Flux  float64 `json:"flux"`
		MaxZ  float64 `json:"maxz"`
	}
}

func readF32(t *testing.T, path string, n int) []float64 {
	t.Helper()
	b, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if len(b) != 4*n {
		t.Fatalf("%s: %d bytes, want %d", path, len(b), 4*n)
	}
	out := make([]float64, n)
	for i := range out {
		out[i] = float64(math.Float32frombits(binary.LittleEndian.Uint32(b[4*i:])))
	}
	return out
}

func readF64gz(t *testing.T, path string, n int) []float64 {
	t.Helper()
	f, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	zr, err := gzip.NewReader(f)
	if err != nil {
		t.Fatal(err)
	}
	b, err := io.ReadAll(zr)
	if err != nil {
		t.Fatal(err)
	}
	if len(b) != 8*n {
		t.Fatalf("%s: %d bytes, want %d", path, len(b), 8*n)
	}
	out := make([]float64, n)
	if err := binary.Read(bytes.NewReader(b), binary.LittleEndian, out); err != nil {
		t.Fatal(err)
	}
	return out
}

func loadGoldens(t *testing.T) []golden {
	t.Helper()
	dirs, err := filepath.Glob(filepath.Join(goldenDir, "*", "meta.json"))
	if err != nil || len(dirs) == 0 {
		t.Fatalf("no golden cases in %s (run tests/oracle/make_goldens.py from the repo root)", goldenDir)
	}
	var out []golden
	for _, m := range dirs {
		d := filepath.Dir(m)
		var mt meta
		b, err := os.ReadFile(m)
		if err != nil {
			t.Fatal(err)
		}
		if err := json.Unmarshal(b, &mt); err != nil {
			t.Fatal(err)
		}
		n := mt.Rows * mt.Cols
		g := &Grid{Rows: mt.Rows, Cols: mt.Cols, CellSize: mt.Cell, DEM: readF32(t, filepath.Join(d, "dem.f32"), n)}
		if mt.Forest {
			g.Forest = readF32(t, filepath.Join(d, "forest.f32"), n)
		}
		rb, err := os.ReadFile(filepath.Join(d, "release.u8"))
		if err != nil {
			t.Fatal(err)
		}
		rel := make([]bool, n)
		for i, v := range rb {
			rel[i] = v != 0
		}
		want := map[string][]float64{}
		for _, k := range []string{"zdelta", "flux", "count", "zdelta_sum", "fp_angle", "fp_distance"} {
			want[k] = readF64gz(t, filepath.Join(d, k+".f64.gz"), n)
		}
		out = append(out, golden{filepath.Base(d), g, rel,
			Params{Alpha: mt.Params.Alpha, Exp: mt.Params.Exp, FluxThreshold: mt.Params.Flux, MaxZDelta: mt.Params.MaxZ}, want})
	}
	return out
}

func outputs(r Result) map[string][]float64 {
	return map[string][]float64{"zdelta": r.ZDelta, "flux": r.Flux, "count": r.Count,
		"zdelta_sum": r.ZDeltaSum, "fp_angle": r.FPTravelAng, "fp_distance": r.FPDistance}
}

func run(t *testing.T, g *Grid, rel []bool, p Params, workers int) Result {
	t.Helper()
	r, err := Run(g, rel, p, workers)
	if err != nil {
		t.Fatal(err)
	}
	n := g.Rows * g.Cols
	for k, v := range outputs(r) {
		if len(v) != n {
			t.Fatalf("%s has %d values, want %d", k, len(v), n)
		}
	}
	return r
}

// near says whether a and b agree to float64 rounding: the port does the
// same arithmetic in a possibly different order.
func near(a, b float64) bool {
	return a == b || math.Abs(a-b) <= 1e-9+1e-9*math.Max(math.Abs(a), math.Abs(b))
}

// compare reports the first few cells where got differs from want.
func compare(t *testing.T, label string, rows, cols int, got, want map[string][]float64) {
	t.Helper()
	for k, w := range want {
		g := got[k]
		bad := 0
		for i := range w {
			ok := near(g[i], w[i])
			if k == "count" {
				ok = g[i] == w[i] // visits are counted, so exact
			}
			if !ok {
				if bad < 5 {
					t.Errorf("%s %s at row %d col %d: got %v, want %v", label, k, i/cols, i%cols, g[i], w[i])
				}
				bad++
			}
		}
		if bad > 5 {
			t.Errorf("%s %s: %d of %d cells differ", label, k, bad, len(w))
		}
	}
}

// TestGolden: the port returns what the original Flow-Py returned.
func TestGolden(t *testing.T) {
	for _, c := range loadGoldens(t) {
		t.Run(c.name, func(t *testing.T) {
			r := run(t, c.grid, c.release, c.params, 0)
			compare(t, c.name, c.grid.Rows, c.grid.Cols, outputs(r), c.want)
		})
	}
}

// TestWorkers: the result does not depend on how many goroutines run it.
func TestWorkers(t *testing.T) {
	for _, c := range loadGoldens(t) {
		t.Run(c.name, func(t *testing.T) {
			one := run(t, c.grid, c.release, c.params, 1)
			many := run(t, c.grid, c.release, c.params, 7)
			compare(t, c.name, c.grid.Rows, c.grid.Cols, outputs(many), outputs(one))
		})
	}
}

// TestReleaseUnion: release cells are independent, so running A and B
// together is running each alone and combining (max, sum, min).
func TestReleaseUnion(t *testing.T) {
	for _, c := range loadGoldens(t) {
		t.Run(c.name, func(t *testing.T) {
			n := len(c.release)
			a, b := make([]bool, n), make([]bool, n)
			k := 0
			for i, v := range c.release {
				if v {
					if k%2 == 0 {
						a[i] = true
					} else {
						b[i] = true
					}
					k++
				}
			}
			all := run(t, c.grid, c.release, c.params, 0)
			ra, rb := run(t, c.grid, a, c.params, 0), run(t, c.grid, b, c.params, 0)
			comb := combine(ra, rb)
			compare(t, c.name, c.grid.Rows, c.grid.Cols, outputs(all), comb)
		})
	}
}

// combine merges two runs as Run merges release cells: max, sum, min.
func combine(ra, rb Result) map[string][]float64 {
	comb := map[string][]float64{}
	ob := outputs(rb)
	for key, va := range outputs(ra) {
		vb := ob[key]
		out := make([]float64, len(va))
		for i := range out {
			switch key {
			case "count", "zdelta_sum":
				out[i] = va[i] + vb[i]
			case "fp_distance":
				out[i] = math.Min(va[i], vb[i])
			default:
				out[i] = math.Max(va[i], vb[i])
			}
		}
		comb[key] = out
	}
	return comb
}

// TestNoRelease: nothing released, nothing reached.
func TestNoRelease(t *testing.T) {
	c := loadGoldens(t)[0]
	r := run(t, c.grid, make([]bool, len(c.release)), c.params, 0)
	for k, v := range outputs(r) {
		want := 0.0
		if k == "fp_distance" {
			want = 10002
		}
		for i, x := range v {
			if x != want {
				t.Fatalf("%s at %d = %v, want %v", k, i, x, want)
			}
		}
	}
}

// TestInvariants: bounds that hold on every case.
func TestInvariants(t *testing.T) {
	for _, c := range loadGoldens(t) {
		t.Run(c.name, func(t *testing.T) {
			checkInvariants(t, c.grid, c.release, c.params, run(t, c.grid, c.release, c.params, 0))
		})
	}
}

func checkInvariants(t *testing.T, g *Grid, release []bool, p Params, r Result) {
	t.Helper()
	for i := 0; i < g.Rows*g.Cols; i++ {
		row, col := i/g.Cols, i%g.Cols
		reached := r.Count[i] > 0
		if r.ZDelta[i] < 0 || r.ZDelta[i] > p.MaxZDelta {
			t.Fatalf("zdelta %v outside [0, %v] at %d,%d", r.ZDelta[i], p.MaxZDelta, row, col)
		}
		if r.FPTravelAng[i] < 0 || r.FPTravelAng[i] > 90 || math.IsNaN(r.FPTravelAng[i]) {
			t.Fatalf("travel angle %v outside [0, 90] at %d,%d", r.FPTravelAng[i], row, col)
		}
		// Flux can pass 1 a little: Flow-Py floors each share at the minimum
		// flux, which adds mass (the original does too; found by fuzzing).
		if r.Flux[i] < 0 || math.IsNaN(r.Flux[i]) || math.IsInf(r.Flux[i], 0) {
			t.Fatalf("flux %v at %d,%d", r.Flux[i], row, col)
		}
		if r.Count[i] != math.Trunc(r.Count[i]) || r.Count[i] < 0 {
			t.Fatalf("count %v at %d,%d", r.Count[i], row, col)
		}
		if r.ZDeltaSum[i] < r.ZDelta[i]-1e-9 || math.IsNaN(r.ZDeltaSum[i]) {
			t.Fatalf("zdelta_sum %v < zdelta %v at %d,%d", r.ZDeltaSum[i], r.ZDelta[i], row, col)
		}
		if r.FPDistance[i] < 0 || math.IsNaN(r.FPDistance[i]) || (!reached && r.FPDistance[i] != 10002) {
			t.Fatalf("distance %v at %d,%d", r.FPDistance[i], row, col)
		}
		if !reached && (r.ZDelta[i] != 0 || r.Flux[i] != 0 || r.ZDeltaSum[i] != 0) {
			t.Fatalf("unreached cell %d,%d has output", row, col)
		}
		// Flow-Py never enters a cell at the edge or next to no data.
		if reached && !valid(g, row, col) {
			t.Fatalf("reached cell %d,%d at the edge or next to no data", row, col)
		}
		// A release cell with a valid neighbourhood is its own path's start.
		if release[i] && valid(g, row, col) && (r.FPDistance[i] != 0 || r.Count[i] < 1) {
			t.Fatalf("release cell %d,%d: distance %v, count %v", row, col, r.FPDistance[i], r.Count[i])
		}
	}
}

func valid(g *Grid, r, c int) bool {
	if r < 1 || c < 1 || r >= g.Rows-1 || c >= g.Cols-1 {
		return false
	}
	for i := -1; i <= 1; i++ {
		for j := -1; j <= 1; j++ {
			if math.IsNaN(g.DEM[(r+i)*g.Cols+c+j]) {
				return false
			}
		}
	}
	return true
}

// TestShift: raising the whole DEM changes nothing (only height differences
// matter). A power of two keeps the arithmetic exact.
func TestShift(t *testing.T) {
	for _, c := range loadGoldens(t) {
		t.Run(c.name, func(t *testing.T) {
			g2 := *c.grid
			g2.DEM = make([]float64, len(c.grid.DEM))
			for i, v := range c.grid.DEM {
				g2.DEM[i] = v + 1024
			}
			base := run(t, c.grid, c.release, c.params, 0)
			up := run(t, &g2, c.release, c.params, 0)
			compare(t, c.name, g2.Rows, g2.Cols, outputs(up), outputs(base))
		})
	}
}

// TestInputsUnchanged: Run does not write to its inputs.
func TestInputsUnchanged(t *testing.T) {
	c := loadGoldens(t)[0]
	dem := append([]float64(nil), c.grid.DEM...)
	rel := append([]bool(nil), c.release...)
	run(t, c.grid, c.release, c.params, 0)
	for i := range dem {
		if !(dem[i] == c.grid.DEM[i] || math.IsNaN(dem[i]) && math.IsNaN(c.grid.DEM[i])) || rel[i] != c.release[i] {
			t.Fatalf("input changed at %d", i)
		}
	}
}

func TestRunRejectsBadInput(t *testing.T) {
	dem := make([]float64, 12)
	rel := make([]bool, 12)
	ok := &Grid{Rows: 3, Cols: 4, CellSize: 10, DEM: dem}
	for _, tc := range []struct {
		name string
		g    *Grid
		rel  []bool
		p    Params
	}{
		{"zero rows", &Grid{Rows: 0, Cols: 4, CellSize: 10, DEM: dem}, rel, AutoATES},
		{"DEM too short", &Grid{Rows: 4, Cols: 4, CellSize: 10, DEM: dem}, make([]bool, 16), AutoATES},
		{"release too short", ok, rel[:11], AutoATES},
		{"forest too short", &Grid{Rows: 3, Cols: 4, CellSize: 10, DEM: dem, Forest: make([]float64, 5)}, rel, AutoATES},
		{"zero cell size", &Grid{Rows: 3, Cols: 4, DEM: dem}, rel, AutoATES},
		{"negative exponent", ok, rel, Params{Alpha: 25, Exp: -1, FluxThreshold: 3e-4, MaxZDelta: 270}},
		{"zero rows, empty grid", &Grid{Rows: 0, Cols: 4, CellSize: 10}, nil, AutoATES},
		{"zero cols, empty grid", &Grid{Rows: 4, Cols: 0, CellSize: 10}, nil, AutoATES},
		{"negative cell size", &Grid{Rows: 3, Cols: 4, CellSize: -10, DEM: dem}, rel, AutoATES},
	} {
		if _, err := Run(tc.g, tc.rel, tc.p, 1); err == nil {
			t.Errorf("%s: no error", tc.name)
		}
	}
	// The smallest grids and exponent 0 (uniform routing) are valid.
	for _, g := range []*Grid{ok, {Rows: 1, Cols: 1, CellSize: 10, DEM: []float64{1000}},
		{Rows: 1, Cols: 5, CellSize: 10, DEM: make([]float64, 5)}, {Rows: 5, Cols: 1, CellSize: 10, DEM: make([]float64, 5)}} {
		all := make([]bool, g.Rows*g.Cols)
		for i := range all {
			all[i] = true
		}
		r, err := Run(g, all, Params{Alpha: 25, Exp: 0, FluxThreshold: 3e-4, MaxZDelta: 270}, 1)
		if err != nil {
			t.Fatalf("%dx%d: %v", g.Rows, g.Cols, err)
		}
		for i, c := range r.Count {
			if c != 0 && (g.Rows < 3 || g.Cols < 3) { // no cell has a full neighbourhood
				t.Fatalf("%dx%d: count %v at %d", g.Rows, g.Cols, c, i)
			}
		}
	}
}
