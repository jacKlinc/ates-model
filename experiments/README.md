# Experiments

One folder per experiment, named `YYYY-MM-DD-short-name`. Each holds:

- `README.md`: the question, how to rerun it, what it was run on, the
  results, and what they mean. Link it from the ADR the experiment informs.
- The raw results as JSON, copied out of the git-ignored `out/`.
- Any one-off analysis script. Code meant for reuse goes in `ates_model/`.

Never commit labels or anything a label can be rebuilt from. Aggregate
scores are fine.
