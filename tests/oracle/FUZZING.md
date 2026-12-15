# Fuzzing and mutation testing the ports

Done after the ports were merged, to find what the goldens miss.

## Differential fuzzing

`fuzz_diff.py` builds random cases and runs each through the original
AutoATES code and through the port:
- terrain: smooth, rough, terraced, cliffs, flat, planes and spikes, with
  random holes of no data;
- random release areas, forest and every parameter.

```
baselines/.venv/bin/python -I tests/oracle/fuzz_diff.py ~/repos/ice-autoATES --cases=1000 --seed=1 --jobs=4
```

Results are held to the goldens' tolerances: release areas and counts exact,
Flow-Py values within 1e-9, wind shelter within 1e-5. Failures are saved to
`tests/oracle/fuzz-failures/` (ignored by git).

What it found:
- **PRA bug, fixed.** The port treated ground below -100 m as no data for
  wind shelter too. The original re-reads the DEM for wind shelter without
  that rule. 25 of the first 300 cases failed; golden `below_minus100`.
- **Flow-Py, last-bit maths.** Go's `math.Tan`, `Atan` and `Pow` round the
  last bit differently from glibc's for many inputs, so about half of all
  cases differed at about 1e-15. That is within tolerance. Doing degree
  conversions in numpy's order (`x * (pi/180)`) removed one way this could
  break an exact tie in the routing.
- **Flow-Py, known difference.** Two of 13,000 cases, both on stepped
  terrain, still break an exact tie the other way: a visit count off by one
  in two or three cells. Matching it would need glibc's maths through cgo.
- **PRA, small DEMs.** 778 of 10,000 cases had a DEM smaller than the wind
  window. The original crashes ("negative dimensions"); the port returns no
  data. Not a difference that matters.

After the fixes: Flow-Py 12,998 of 13,000 cases match; PRA every case where
the original runs.

## Go native fuzzing

`flowpy/fuzz_test.go` (`go test -fuzz=FuzzRun ./flowpy`) checks that outputs
stay in bounds, that the worker count doesn't change the result, and that
runs combine over release sets. 560,000 inputs. It showed flux can pass 1:
the original floors each share at the minimum flux, which adds mass. The
test's bound was wrong, not the port.

## Mutation testing

Go (gremlins, `gremlins unleash ./flowpy`): 288 of 313 mutants killed (92%).
Python (mutmut, config in `pyproject.toml`): PRA 353 of 375 (94%).

New goldens and tests for the gaps:
- Flow-Py `threshold_tie(_half)`: a share exactly at the flux threshold;
- PRA `at_minus100`: ground exactly at -100 m and half a metre either side;
- PRA `rough_wind_tol0`, `_tol90`, `_edge_r4`: sector edges, including cells
  under a degree inside and outside an edge;
- PRA `thd_equal`: a cell exactly at the threshold. The original leaves it
  at its value, neither 0 nor 1, and so does the port;
- PRA `narrow_5x12`: a DEM one wind window high;
- tests for the defaults, float32 and int16 reading, numpy warnings, the CLI
  and tiny grids.

The mutants left can't change any output, or need an exact float tie no
input reaches:
- comparisons after an equality check, and clamps that never bind;
- `np.errstate` and warning filters (they only silence warnings);
- the -100 m boundary for the no_forest layer: the slope rule removes those
  cells first;
- `0 <= P` vs `0 < P` and `P <= 100` vs `P < 100`: zero stays zero, and P
  never reaches 100;
- Go's flux normalisation, which cancels out.

Map building and the expert test (`mapping.py`, `external.py`) were run in
part: the only gap was the dtype of `external.to_class`, now tested. The
rest were `main()` defaults and header case.
