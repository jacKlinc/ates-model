== baseline
| Area | Map | Macro F1 vs consensus | Macro F1 vs each expert | Complex rated lower | Complex rated simple | Challenging rated simple | Simple rated higher |
|---|---|---|---|---|---|---|---|
| Bow Summit | experts vs each other | | 0.739 | | | | |
| Bow Summit | AutoATES v2 (tuned on these areas by the paper) | 0.818 | 0.751 | 14% | 0.2% | 28% | 3% |
| Bow Summit | ours: most likely class | 0.770 | 0.741 | 20% | 0.0% | 16% | 14% |
| Bow Summit | ours: tuned for F1 (0.8, 0.6) | 0.773 | 0.740 | 24% | 0.0% | 17% | 12% |
| Bow Summit | ours: weighted up (1.6, 1.8) | 0.756 | 0.734 | 19% | 0.0% | 14% | 20% |
| Bow Summit | ours: weighted up + 60 m complex buffer (map) | 0.757 | 0.741 | 9% | 0.0% | 14% | 20% |
| Connaught Creek | experts vs each other | | 0.637 | | | | |
| Connaught Creek | AutoATES v2 (tuned on these areas by the paper) | 0.743 | 0.644 | 7% | 1.2% | 20% | 20% |
| Connaught Creek | ours: most likely class | 0.559 | 0.580 | 10% | 0.0% | 0% | 82% |
| Connaught Creek | ours: tuned for F1 (0.8, 0.6) | 0.584 | 0.619 | 13% | 0.0% | 0% | 79% |
| Connaught Creek | ours: weighted up (1.6, 1.8) | 0.523 | 0.535 | 8% | 0.0% | 0% | 87% |
| Connaught Creek | ours: weighted up + 60 m complex buffer (map) | 0.444 | 0.447 | 3% | 0.0% | 0% | 87% |
== weighted
| Area | Map | Macro F1 vs consensus | Macro F1 vs each expert | Complex rated lower | Complex rated simple | Challenging rated simple | Simple rated higher |
|---|---|---|---|---|---|---|---|
| Bow Summit | experts vs each other | | 0.739 | | | | |
| Bow Summit | AutoATES v2 (tuned on these areas by the paper) | 0.818 | 0.751 | 14% | 0.2% | 28% | 3% |
| Bow Summit | ours: most likely class | 0.779 | 0.747 | 20% | 0.0% | 19% | 11% |
| Bow Summit | ours: tuned for F1 (0.8, 0.6) | 0.781 | 0.745 | 22% | 0.0% | 20% | 10% |
| Bow Summit | ours: weighted up (1.6, 1.8) | 0.762 | 0.737 | 19% | 0.0% | 17% | 17% |
| Bow Summit | ours: weighted up + 60 m complex buffer (map) | 0.759 | 0.743 | 10% | 0.0% | 17% | 17% |
| Connaught Creek | experts vs each other | | 0.637 | | | | |
| Connaught Creek | AutoATES v2 (tuned on these areas by the paper) | 0.743 | 0.644 | 7% | 1.2% | 20% | 20% |
| Connaught Creek | ours: most likely class | 0.580 | 0.602 | 9% | 0.0% | 0% | 78% |
| Connaught Creek | ours: tuned for F1 (0.8, 0.6) | 0.605 | 0.635 | 12% | 0.0% | 0% | 76% |
| Connaught Creek | ours: weighted up (1.6, 1.8) | 0.533 | 0.548 | 8% | 0.0% | 0% | 85% |
| Connaught Creek | ours: weighted up + 60 m complex buffer (map) | 0.456 | 0.467 | 4% | 0.0% | 0% | 85% |
