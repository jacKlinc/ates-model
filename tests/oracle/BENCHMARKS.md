# Original vs port: runtimes

Made with `tests/oracle/bench.py` (see its docstring) on 2026-12-14, on an
8-core laptop. Every timed run's output was checked against the original's
and matched.

- **Original:** the unmodified AutoATES v2.0 code, one run each.
- **Ports:** best of 3. The Go times include starting the `flowpy` command
  and reading and writing its files.

## Flow-Py: Python vs Go

| Case | Grid | Release cells | Original (Python) | Go, 1 core | Speed-up | Go, 8 cores | Speed-up |
|---|---|---|---|---|---|---|---|
| bow_summit | 70x70 | 2075 | 99.2 s | 524 ms | 189x | 155 ms | 640x |
| bow_summit_forest | 70x70 | 2075 | 97.7 s | 542 ms | 180x | 155 ms | 631x |
| bowl | 51x51 | 256 | 22.5 s | 136 ms | 166x | 34 ms | 672x |
| cone | 51x51 | 192 | 21.2 s | 102 ms | 209x | 29 ms | 745x |
| dam | 60x30 | 30 | 4.2 s | 21 ms | 203x | 8 ms | 543x |
| edge_release | 60x30 | 32 | 156 ms | 3 ms | 61x | 2 ms | 64x |
| flat | 30x30 | 4 | 1 ms | 1 ms | 1x | 2 ms | 0.5x |
| nodata_hole | 60x30 | 30 | 3.4 s | 17 ms | 200x | 8 ms | 456x |
| parabola_channel | 70x40 | 48 | 5.5 s | 30 ms | 185x | 11 ms | 487x |
| rough | 50x50 | 381 | 4.4 s | 32 ms | 135x | 11 ms | 398x |
| rough_exp1_alpha20 | 50x50 | 381 | 25.7 s | 126 ms | 204x | 35 ms | 738x |
| rough_forest | 50x50 | 381 | 2.9 s | 19 ms | 152x | 7 ms | 419x |
| single_release | 60x30 | 1 | 147 ms | 3 ms | 58x | 3 ms | 51x |
| slope_runout | 60x30 | 30 | 4.1 s | 22 ms | 185x | 8 ms | 487x |
| slope_runout_alpha20 | 60x30 | 30 | 7.0 s | 32 ms | 219x | 12 ms | 596x |
| slope_runout_alpha32 | 60x30 | 30 | 9 ms | 1 ms | 6x | 2 ms | 5x |
| slope_runout_exp1 | 60x30 | 30 | 8.0 s | 35 ms | 227x | 13 ms | 639x |
| slope_runout_exp75 | 60x30 | 30 | 1.5 s | 10 ms | 155x | 6 ms | 270x |
| slope_runout_flux3e-3 | 60x30 | 30 | 3.2 s | 16 ms | 203x | 8 ms | 412x |
| slope_runout_forest | 60x30 | 30 | 3.8 s | 19 ms | 202x | 8 ms | 467x |
| slope_runout_maxz30 | 60x30 | 30 | 4.2 s | 21 ms | 198x | 8 ms | 520x |
| v_valley_ties | 50x31 | 42 | 1.6 s | 10 ms | 164x | 5 ms | 335x |
| **All 22** | | | **5.3 min** | **1.7 s** | **186x** | **527 ms** | **608x** |

In cases where almost nothing flows (`flat`, `slope_runout_alpha32`), both
take milliseconds and starting the Go command is most of its time.

**At map scale:** one 20 km chunk (214,000 release cells) takes the Go port
4 min 13 s on 1 core and 60 s on 8. The original wasn't run on it: by the
rate above it would take about 6 hours.

## PRA: Python vs numpy

| Input | Original | numpy port | Speed-up |
|---|---|---|---|
| rough 250x250 | 6.5 s | 4.5 s | 1.4x |
| rough 500x500 | 27.8 s | 19.1 s | 1.5x |
| rough 1000x1000 | 112.7 s | 46.7 s | 2.4x |
| Bow Summit DEM 242x218, pcc | 3.8 s | 2.5 s | 1.5x |

Most of the port's time is in numpy's `nanquantile`, which works out the
wind shelter index. A faster median that gives the same results is the
next step.
