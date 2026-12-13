# ates-model

A learned Avalanche Terrain Exposure Scale (ATES) classifier for Sea to Sky
and the Banff/Yoho/Kootenay Rockies, to be shown as a map layer in
[ski-conditions](https://github.com/jacKlinc/ski-conditions).

Scope:
- **Output:** ATES classes 1 to 3 at 30 m, precomputed as tiles. Model
  output, not official ATES.
- **Bar:** it ships only if its macro F1 beats AutoATES v2 on held-out
  terrain in both regions, with recall for class 2 (challenging) the key
  number.
- **Labels:** Avalanche Canada's published ATES zones. They are not in this
  repo and must never be committed.
