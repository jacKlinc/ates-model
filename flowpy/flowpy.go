// Package flowpy will be a Go port of Flow-Py's avalanche runout routing as
// AutoATES v2.0 runs it (flow_core.calculation_effect and flow_class.Cell,
// FlowPy_detrainment version). Flow-Py is GPL-3.0 (C) 2020 Michael
// Neuhauser, BFW, so this port is GPL-3.0 too.
//
// Not ported yet: the test suite comes first (see flowpy_test.go).
package flowpy

import "errors"

// Params are Flow-Py's model parameters.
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

// Result holds Flow-Py's outputs, one value per cell.
type Result struct {
	ZDelta      []float64 // max energy line height (m)
	Flux        []float64 // max routing flux
	Count       []float64 // cell visits over all release cells ("cell_counts")
	ZDeltaSum   []float64
	FPTravelAng []float64 // max flow-path travel angle (deg)
	FPDistance  []float64 // min flow-path distance from a release cell (m); 10002 where never reached
}

// ErrNotPorted is returned until the port exists.
var ErrNotPorted = errors.New("flowpy: not ported yet")

// Run routes every release cell over the grid.
func Run(g *Grid, release []bool, p Params, workers int) (Result, error) {
	return Result{}, ErrNotPorted
}
