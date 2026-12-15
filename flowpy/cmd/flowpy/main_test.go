package main

import (
	"encoding/binary"
	"errors"
	"io"
	"math"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"

	"github.com/jacKlinc/ates-model/flowpy"
)

// slope is a 40x20 plane falling 0.6 m per metre down the rows, with one
// no-data cell and a release row near the top.
func slope() (rows, cols int, dem []float64, rel []byte) {
	rows, cols = 40, 20
	dem = make([]float64, rows*cols)
	rel = make([]byte, rows*cols)
	for r := 0; r < rows; r++ {
		for c := 0; c < cols; c++ {
			dem[r*cols+c] = float64(float32(2000 - 18*float64(r) + 0.5*float64(c%3)))
		}
	}
	dem[20*cols+10] = math.NaN()
	for c := 5; c < 15; c++ {
		rel[3*cols+c] = 1
	}
	return
}

func readOut(t *testing.T, path string, n int) []float64 {
	t.Helper()
	v, err := readF32(path, n)
	if err != nil {
		t.Fatal(err)
	}
	return v
}

func TestRunMatchesLibrary(t *testing.T) {
	dir := t.TempDir()
	rows, cols, dem, rel := slope()
	n := rows * cols
	forest := make([]float64, n)
	for i := range forest {
		forest[i] = float64(float32(0.3 * float64(i%7) / 6))
	}
	if err := writeF32(filepath.Join(dir, "dem.f32"), dem); err != nil {
		t.Fatal(err)
	}
	if err := writeF32(filepath.Join(dir, "forest.f32"), forest); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dir, "rel.u8"), rel, 0o644); err != nil {
		t.Fatal(err)
	}
	out := filepath.Join(dir, "out", "nested")
	var stderr strings.Builder
	args := []string{"-rows", strconv.Itoa(rows), "-cols", strconv.Itoa(cols), "-cell", "10",
		"-dem", filepath.Join(dir, "dem.f32"), "-release", filepath.Join(dir, "rel.u8"),
		"-forest", filepath.Join(dir, "forest.f32"), "-out", out,
		"-alpha", "22", "-exp", "4", "-flux", "0.001", "-maxz", "200", "-workers", "2"}
	if err := run(args, &stderr); err != nil {
		t.Fatal(err)
	}
	if !strings.HasPrefix(stderr.String(), "flowpy: 10 release cells on 40x20 in ") {
		t.Fatalf("stderr %q", stderr.String())
	}
	g := &flowpy.Grid{Rows: rows, Cols: cols, CellSize: 10, DEM: dem, Forest: forest}
	release := make([]bool, n)
	for i, v := range rel {
		release[i] = v != 0
	}
	want, err := flowpy.Run(g, release, flowpy.Params{Alpha: 22, Exp: 4, FluxThreshold: 0.001, MaxZDelta: 200}, 1)
	if err != nil {
		t.Fatal(err)
	}
	reached := 0
	for name, w := range map[string][]float64{"zdelta": want.ZDelta, "flux": want.Flux, "count": want.Count,
		"zdelta_sum": want.ZDeltaSum, "fp_angle": want.FPTravelAng, "fp_distance": want.FPDistance} {
		got := readOut(t, filepath.Join(out, name+".f32"), n)
		for i := range w {
			if float32(w[i]) != float32(got[i]) {
				t.Fatalf("%s[%d] = %v, want %v", name, i, got[i], float32(w[i]))
			}
		}
		if name == "count" {
			for _, v := range got {
				if v > 0 {
					reached++
				}
			}
		}
	}
	if reached < 50 {
		t.Fatalf("only %d cells reached: the flags were not applied?", reached)
	}
}

func TestRunDefaultsAreAutoATES(t *testing.T) {
	dir := t.TempDir()
	rows, cols, dem, rel := slope()
	writeF32(filepath.Join(dir, "dem.f32"), dem)
	os.WriteFile(filepath.Join(dir, "rel.u8"), rel, 0o644)
	args := []string{"-rows", strconv.Itoa(rows), "-cols", strconv.Itoa(cols),
		"-dem", filepath.Join(dir, "dem.f32"), "-release", filepath.Join(dir, "rel.u8"), "-out", dir}
	if err := run(args, io.Discard); err != nil {
		t.Fatal(err)
	}
	g := &flowpy.Grid{Rows: rows, Cols: cols, CellSize: 30, DEM: dem}
	release := make([]bool, rows*cols)
	for i, v := range rel {
		release[i] = v != 0
	}
	want, _ := flowpy.Run(g, release, flowpy.AutoATES, 1)
	got := readOut(t, filepath.Join(dir, "zdelta.f32"), rows*cols)
	for i := range got {
		if float32(want.ZDelta[i]) != float32(got[i]) {
			t.Fatalf("zdelta[%d] = %v, want %v (AutoATES parameters, 30 m)", i, got[i], want.ZDelta[i])
		}
	}
}

func TestRunErrors(t *testing.T) {
	dir := t.TempDir()
	rows, cols, dem, rel := slope()
	demP, relP := filepath.Join(dir, "dem.f32"), filepath.Join(dir, "rel.u8")
	writeF32(demP, dem)
	os.WriteFile(relP, rel, 0o644)
	short := filepath.Join(dir, "short")
	os.WriteFile(short, []byte{1, 2, 3}, 0o644)
	blocker := filepath.Join(dir, "file")
	os.WriteFile(blocker, nil, 0o644)
	r, c := strconv.Itoa(rows), strconv.Itoa(cols)
	base := func(extra ...string) []string {
		return append([]string{"-rows", r, "-cols", c, "-dem", demP, "-release", relP, "-out", dir}, extra...)
	}
	for _, tc := range []struct {
		name string
		args []string
		want string // substring of the error; "" means errUsage
	}{
		{"no args", nil, ""},
		{"zero rows", []string{"-rows", "0", "-cols", c, "-dem", demP, "-release", relP, "-out", dir}, ""},
		{"zero cols", []string{"-rows", r, "-cols", "0", "-dem", demP, "-release", relP, "-out", dir}, ""},
		{"negative size", []string{"-rows", "-4", "-cols", "-5", "-dem", demP, "-release", relP, "-out", dir}, ""},
		{"no out", []string{"-rows", r, "-cols", c, "-dem", demP, "-release", relP}, ""},
		{"bad flag", []string{"-nope"}, "flag provided but not defined"},
		{"missing dem", base("-dem", filepath.Join(dir, "absent")), "absent"},
		{"short dem", base("-dem", short), "3 bytes, want 3200"},
		{"short forest", base("-forest", short), "3 bytes, want 3200"},
		{"missing release", base("-release", filepath.Join(dir, "absent")), "absent"},
		{"short release", base("-release", short), "release: 3 bytes, want 800"},
		{"negative exponent", base("-exp", "-1"), "bad parameters"},
		{"zero cell size", base("-cell", "0"), "bad parameters"},
		{"out is a file", base("-out", filepath.Join(blocker, "sub")), "not a directory"},
	} {
		err := run(tc.args, io.Discard)
		switch {
		case tc.want == "" && !errors.Is(err, errUsage):
			t.Errorf("%s: err %v, want usage", tc.name, err)
		case tc.want != "" && (err == nil || !strings.Contains(err.Error(), tc.want)):
			t.Errorf("%s: err %v, want %q", tc.name, err, tc.want)
		}
	}
}

func TestRunF64IsExact(t *testing.T) {
	dir := t.TempDir()
	rows, cols, dem, rel := slope()
	writeF32(filepath.Join(dir, "dem.f32"), dem)
	os.WriteFile(filepath.Join(dir, "rel.u8"), rel, 0o644)
	args := []string{"-rows", strconv.Itoa(rows), "-cols", strconv.Itoa(cols), "-f64",
		"-dem", filepath.Join(dir, "dem.f32"), "-release", filepath.Join(dir, "rel.u8"), "-out", dir}
	if err := run(args, io.Discard); err != nil {
		t.Fatal(err)
	}
	g := &flowpy.Grid{Rows: rows, Cols: cols, CellSize: 30, DEM: dem}
	release := make([]bool, rows*cols)
	for i, v := range rel {
		release[i] = v != 0
	}
	want, _ := flowpy.Run(g, release, flowpy.AutoATES, 1)
	b, err := os.ReadFile(filepath.Join(dir, "fp_angle.f64"))
	if err != nil || len(b) != 8*rows*cols {
		t.Fatalf("%v, %d bytes", err, len(b))
	}
	for i := range want.FPTravelAng {
		got := math.Float64frombits(binary.LittleEndian.Uint64(b[8*i:]))
		if got != want.FPTravelAng[i] {
			t.Fatalf("fp_angle[%d] = %v, want %v exactly", i, got, want.FPTravelAng[i])
		}
	}
	if _, err := os.Stat(filepath.Join(dir, "fp_angle.f32")); err == nil {
		t.Fatal("-f64 also wrote float32")
	}
}
