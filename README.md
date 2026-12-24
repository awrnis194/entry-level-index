# The Entry-Level Index

**How often do early-career jobs ask for years of experience?** This study reads the full description, not just the title.

**[entry-level-index.pages.dev](https://entry-level-index.pages.dev)** · Edition 1, October 3 to 20, 2026

![31.8% of 1,092 early-career roles ask for two or more years of experience](docs/index.jpg)

## What it found

| | Share of roles |
|---|---|
| Early-career titles that ask for two or more years | **31.8%** (95% interval 24.9% to 39.2%) |
| Early-career titles that ask for three or more years | 15.9% |
| Early-career titles that say no experience is needed | 11.0% |
| All business roles that ask for two or more years | 55.4% |

That's from 1,092 early-career roles at 545 US companies, out of 8,189 business roles at 2,109 companies.

## How it works

The method was fixed on October 3, 2026, before the first full capture. Later changes are dated, with reasons, at the end of [METHOD.md](METHOD.md).

- A **role** is one company and one title, so an employer that posts the same job 30 times counts once.
- Each role gets an experience floor from its full description: none needed, not stated, or a number of years.
- The interval comes from resampling companies, because roles at one employer tend to look alike.

## What's here

| Path | What it is |
|---|---|
| `METHOD.md` | The question, population, measures and changes |
| `analyze.py` | Turns captured postings into the published figures |
| `site/build.py` | Builds the website from `site/data`, with no build tools |
| `site/data/roles.csv.gz` | The data behind the figures |
| `tests/` | Checks on the definitions |

## Run it

You need Python 3 and numpy.

```bash
pip install numpy
python3 tests/test_analyze.py   # check the definitions
python3 site/build.py           # rebuild the website in site/dist
```

The build recreates the published site from the data in this repository. `analyze.py` reads the database behind my job-posting collector, which is private, so you can read it here but not run it.
