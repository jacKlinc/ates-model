// Command flowpy runs the Flow-Py port on raw rasters.
//
//	flowpy -rows R -cols C -cell 30 -dem dem.f32 -release rel.u8 [-forest f.f32] -out DIR
//
// Inputs are row-major little-endian float32 (NaN for no data) and uint8
// release (non-zero = release). Writes DIR/{zdelta,flux,count,zdelta_sum,fp_angle,fp_distance}.f32,
// or .f64 with -f64.
package main

import (
	"encoding/binary"
	"errors"
	"flag"
	"fmt"
	"io"
	"math"
	"os"
	"path/filepath"
	"time"

	"github.com/jacKlinc/ates-model/flowpy"
)

func readF32(path string, n int) ([]float64, error) {
	b, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	if len(b) != 4*n {
		return nil, fmt.Errorf("%s: %d bytes, want %d", path, len(b), 4*n)
	}
	out := make([]float64, n)
	for i := range out {
		out[i] = float64(math.Float32frombits(binary.LittleEndian.Uint32(b[4*i:])))
	}
	return out, nil
}

func writeF64(path string, v []float64) error {
	b := make([]byte, 8*len(v))
	for i, x := range v {
		binary.LittleEndian.PutUint64(b[8*i:], math.Float64bits(x))
	}
	return os.WriteFile(path, b, 0o644)
}

func writeF32(path string, v []float64) error {
	b := make([]byte, 4*len(v))
	for i, x := range v {
		binary.LittleEndian.PutUint32(b[4*i:], math.Float32bits(float32(x)))
	}
	return os.WriteFile(path, b, 0o644)
}

// errUsage means the arguments were wrong; the usage has been printed.
var errUsage = errors.New("usage")

func main() {
	err := run(os.Args[1:], os.Stderr)
	switch {
	case errors.Is(err, errUsage), errors.Is(err, flag.ErrHelp):
		os.Exit(2)
	case err != nil:
		fmt.Fprintln(os.Stderr, "flowpy:", err)
		os.Exit(1)
	}
}

func run(args []string, stderr io.Writer) error {
	fs := flag.NewFlagSet("flowpy", flag.ContinueOnError)
	fs.SetOutput(stderr)
	rows := fs.Int("rows", 0, "rows")
	cols := fs.Int("cols", 0, "columns")
	cell := fs.Float64("cell", 30, "cell size (m)")
	dem := fs.String("dem", "", "DEM, float32")
	rel := fs.String("release", "", "release, uint8")
	forest := fs.String("forest", "", "forest effect 0..1, float32 (optional)")
	out := fs.String("out", "", "output directory")
	workers := fs.Int("workers", 0, "goroutines (0 = all CPUs)")
	f64 := fs.Bool("f64", false, "write float64 outputs (*.f64) instead of float32, to compare exactly")
	p := flowpy.AutoATES
	fs.Float64Var(&p.Alpha, "alpha", p.Alpha, "runout angle (deg)")
	fs.IntVar(&p.Exp, "exp", p.Exp, "routing exponent")
	fs.Float64Var(&p.FluxThreshold, "flux", p.FluxThreshold, "flux threshold")
	fs.Float64Var(&p.MaxZDelta, "maxz", p.MaxZDelta, "max energy line height (m)")
	if err := fs.Parse(args); err != nil {
		return err
	}
	n := *rows * *cols
	if *rows <= 0 || *cols <= 0 || *dem == "" || *rel == "" || *out == "" {
		fs.Usage()
		return errUsage
	}
	d, err := readF32(*dem, n)
	if err != nil {
		return err
	}
	g := &flowpy.Grid{Rows: *rows, Cols: *cols, CellSize: *cell, DEM: d}
	if *forest != "" {
		if g.Forest, err = readF32(*forest, n); err != nil {
			return err
		}
	}
	rb, err := os.ReadFile(*rel)
	if err != nil {
		return err
	}
	if len(rb) != n {
		return fmt.Errorf("release: %d bytes, want %d", len(rb), n)
	}
	release := make([]bool, n)
	nrel := 0
	for i, v := range rb {
		release[i] = v != 0
		if v != 0 {
			nrel++
		}
	}
	t := time.Now()
	r, err := flowpy.Run(g, release, p, *workers)
	if err != nil {
		return err
	}
	if err := os.MkdirAll(*out, 0o755); err != nil {
		return err
	}
	for name, v := range map[string][]float64{"zdelta": r.ZDelta, "flux": r.Flux, "count": r.Count,
		"zdelta_sum": r.ZDeltaSum, "fp_angle": r.FPTravelAng, "fp_distance": r.FPDistance} {
		write, ext := writeF32, ".f32"
		if *f64 {
			write, ext = writeF64, ".f64"
		}
		if err := write(filepath.Join(*out, name+ext), v); err != nil {
			return err
		}
	}
	fmt.Fprintf(stderr, "flowpy: %d release cells on %dx%d in %s\n", nrel, *rows, *cols, time.Since(t).Round(time.Millisecond))
	return nil
}
