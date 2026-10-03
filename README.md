# The Entry-Level Index

How much experience do US business-side job postings ask for, especially the ones titled as
early-career? Computed from the job engine's research capture (`~/claude/job-scrape`,
`research.py`). The method is fixed in [METHOD.md](METHOD.md).

```bash
python3 analyze.py               # capture database -> site/data/index.json, summary.json, roles.csv.gz
python3 tests/test_analyze.py    # definitions; SMOKE_DB=<capture db> also runs it end to end
```

Version 1 follows 7 daily sweeps (first capture: the 2026-10-03 morning sweep). The site in
`site/` reads every number from `site/data/index.json`.
