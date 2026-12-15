package flowpy

import (
	"encoding/binary"
	"math"
	"testing"
)

// FuzzRun builds a small grid, release mask and parameters from the fuzz
// input and checks what must hold for any input: no error or panic, the
// output bounds, the same result with 1 or 3 workers, and that running two
// release sets together equals combining their separate runs.
//
//	go test -fuzz=FuzzRun -fuzztime=5m
func FuzzRun(f *testing.F) {
	f.Add([]byte{12, 9, 3, 25, 8, 1, 0, 200, 100, 50, 7, 7, 7, 0, 255, 3})
	f.Add([]byte{3, 3, 0, 0, 0, 0, 0})
	f.Add([]byte{30, 30, 4, 40, 75, 3, 1, 9, 9, 9, 9, 128, 128, 128, 64})
	f.Fuzz(func(t *testing.T, in []byte) {
		b := func(i int) byte { // the input repeats to fill the grid
			if len(in) == 0 {
				return 0
			}
			return in[i%len(in)]
		}
		rows, cols := 3+int(b(0))%22, 3+int(b(1))%22
		n := rows * cols
		p := Params{
			Alpha:         10 + float64(b(3)%35),
			Exp:           []int{1, 2, 4, 8, 20, 75}[int(b(4))%6],
			FluxThreshold: []float64{3e-4, 1e-3, 3e-2, 0.3}[int(b(5))%4],
			MaxZDelta:     []float64{30, 270, 8848}[int(b(6))%3],
		}
		g := &Grid{Rows: rows, Cols: cols, CellSize: []float64{5, 10, 25.7, 30}[int(b(2))%4], DEM: make([]float64, n)}
		hasForest := b(7)%3 == 0
		if hasForest {
			g.Forest = make([]float64, n)
		}
		rel := make([]bool, n)
		for i := 0; i < n; i++ {
			v := b(8 + i)
			// A tilted plane plus bumps; some cells no data; heights in
			// float32 like real DEMs, with ties when steps repeat.
			z := 1000 + float64(rows-i/cols)*float64(b(9))/8 + float64(v%32)*float64(b(10)%8)
			if v == 255 {
				z = math.NaN()
			}
			g.DEM[i] = float64(float32(z))
			rel[i] = v%11 == 0 && !math.IsNaN(z)
			if hasForest {
				g.Forest[i] = float64(v%5) / 4
			}
		}
		one, err := Run(g, rel, p, 1)
		if err != nil {
			t.Fatalf("valid input: %v", err)
		}
		checkInvariants(t, g, rel, p, one)
		many, err := Run(g, rel, p, 3)
		if err != nil {
			t.Fatal(err)
		}
		compare(t, "workers", rows, cols, outputs(many), outputs(one))
		// Split the release cells by a bit of the input: A ∪ B = all.
		a, c := make([]bool, n), make([]bool, n)
		for i, v := range rel {
			if v {
				if binary.LittleEndian.Uint16([]byte{b(11 + i), b(12 + i)})%2 == 0 {
					a[i] = true
				} else {
					c[i] = true
				}
			}
		}
		ra, _ := Run(g, a, p, 1)
		rc, _ := Run(g, c, p, 1)
		compare(t, "union", rows, cols, outputs(one), combine(ra, rc))
	})
}
