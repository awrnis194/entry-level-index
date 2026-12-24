#!/usr/bin/env python3
"""The Entry-Level Index, computed from the job engine's research capture (METHOD.md).

    python3 analyze.py                ->  site/data/index.json, site/data/summary.json, site/data/roles.csv.gz

Read-only on the capture database. Every number the site shows comes from index.json.
"""
import csv
import gzip
import io
import json
import os
import random
import re
import sqlite3
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("RESEARCH_DB", Path.home() / "claude/job-scrape/research/index.sqlite"))
OUT = ROOT / "site" / "data"
BENCH = Path(os.environ.get("BENCH_RESULTS", Path.home() / "claude/rules-vs-llm/report/data/summary.json"))
INLINE = ("greenhouse", "lever", "ashby")
BOOT, SEED = 1000, 20261003

EARLY = re.compile(
    r"\b(junior|jr\.?|entry[- ]level|associate|new[- ]grad(uate)?s?|recent grad\w*|graduates?|early[- ]careers?|"
    r"early talent|trainees?|apprentice\w*|rotational|campus|university|analyst program|"
    r"development program|summer analyst|class of 20\d\d)\b", re.I)
# A level I or 1 at the end of the title or before a comma, dash or bracket. Case-sensitive on
# purpose: a standalone capital I there is a level, never the pronoun. ("Data Entry" never matches:
# the pattern needs "entry level".)
LEVEL_ONE = re.compile(r"(?<![\w-])(?:I|1|Level 1|Level I)(?=\s*(?:$|[,(\-–|]))")


def early_title(title):
    t = title or ""
    return bool(EARLY.search(t) or LEVEL_ONE.search(t))


# Added 2026-10-20 (METHOD.md, "Changes"): words the title rule matches where they name the work,
# the rank or the employer rather than the job's level. The headline keeps the fixed rule; these
# drive the sensitivity check and keep such titles out of the quoted examples.
NOT_LEVEL = re.compile(
    r"\b(?:university|campus)(?:\s+relations)?\s+recruit\w*"
    r"|\bdevelopment program (?:manager|director|lead|specialist|coordinator)\b"
    r"|\bassociate (?:partner|principal|director|vice president|general counsel)\b"
    r"|\b(?:university|college) of\b", re.I)


def early_title_strict(title):
    return early_title(NOT_LEVEL.sub(" ", title or ""))


# Exploratory (not in the fixed plan): which word made a title early-career, in this order.
WORD_FAMILIES = (
    ("Says entry level, new grad or early career", re.compile(
        r"\b(entry[- ]level|new[- ]grad(uate)?s?|recent grad\w*|graduates?|early[- ]careers?|early talent|"
        r"trainees?|apprentice\w*|rotational|analyst program|development program|summer analyst|class of 20\d\d)\b", re.I)),
    ("Says junior", re.compile(r"\b(junior|jr\.?)\b", re.I)),
    ("Level I or 1", LEVEL_ONE),
    ("Says associate", re.compile(r"\bassociate\b", re.I)),
    ("Says university or campus", re.compile(r"\b(campus|university)\b", re.I)),
)


def word_family(title):
    for name, pat in WORD_FAMILIES:
        if pat.search(title or ""):
            return name
    return None


def floor_group(verdict, floor):
    if verdict in ("zero_explicit", "zero_floor"):
        return "none_needed"
    if verdict == "no_exp_mentioned":
        return "not_stated"
    if floor is None:
        return None
    return "1" if floor == 1 else "2" if floor == 2 else "3" if floor == 3 else "4" if floor == 4 else "5+"


GROUPS = ("none_needed", "not_stated", "1", "2", "3", "4", "5+")
ASKS_2 = {"2", "3", "4", "5+"}
ASKS_3 = {"3", "4", "5+"}

_DASH = re.compile(r"\s*[-–—|]\s*")
_PAREN = re.compile(r"\s*\((remote|hybrid|onsite|on-site|in office|in-office)[^)]*\)\s*$", re.I)


def norm(s):
    s = _PAREN.sub("", (s or "").lower())
    s = _DASH.sub(" - ", s)
    return re.sub(r"\s+", " ", re.sub(r"[^\w&+/ -]", " ", s)).strip()


def size_bucket(n):
    if n is None:
        return None
    return "under 25" if n < 25 else "25 to 99" if n < 100 else "100 to 499" if n < 500 else "500 or more"


def load(db=DB):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(
        f"SELECT * FROM postings WHERE ats IN ({','.join('?' * len(INLINE))})", INLINE)]
    sweeps = [dict(r) for r in con.execute("SELECT * FROM sweeps ORDER BY started")]
    return rows, sweeps


def in_population(p):
    return ((p["us"] or p["in_scope"]) and p["function"] != "Technical & engineering"
            and p["verdict"] not in ("dead", "off_target_title", "pay_too_senior"))


def roles_from(postings):
    """One record per company + title: the most recently seen posting's reading."""
    best = {}
    for p in postings:
        k = (norm(p["company"]), norm(p["title"]))
        cur = best.get(k)
        if cur is None or (p["last_seen"], p["times_seen"], p["key"]) > (cur["last_seen"], cur["times_seen"], cur["key"]):
            best[k] = p
    first_seen = defaultdict(lambda: "9999")
    n_posts = Counter()
    for p in postings:
        k = (norm(p["company"]), norm(p["title"]))
        first_seen[k] = min(first_seen[k], p["first_seen"])
        n_posts[k] += 1
    out = []
    for k, p in best.items():
        g = floor_group(p["verdict"], p["floor"])
        if g is None:
            continue
        out.append({**p, "group": g, "early": early_title(p["title"]), "early_strict": early_title_strict(p["title"]),
                    "role_first_seen": first_seen[k], "postings": n_posts[k], "company_key": k[0]})
    return out


def share(roles, groups):
    return sum(r["group"] in groups for r in roles) / len(roles) if roles else None


def cluster_ci(roles, stat, rng):
    """95% interval resampling companies with replacement."""
    by = defaultdict(list)
    for r in roles:
        by[r["company_key"]].append(r)
    comps = list(by)
    if len(comps) < 2:
        return None
    vals = []
    for _ in range(BOOT):
        sample = [r for c in (rng.choice(comps) for _ in comps) for r in by[c]]
        v = stat(sample)
        if v is not None:
            vals.append(v)
    vals.sort()
    return [vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]] if vals else None


def employer_weighted(roles, groups):
    by = defaultdict(list)
    for r in roles:
        by[r["company_key"]].append(r["group"] in groups)
    return statistics.mean(sum(v) / len(v) for v in by.values()) if by else None


def breakdown(roles, key, rng, min_n=30, top=None):
    by = defaultdict(list)
    for r in roles:
        if r.get(key):
            by[r[key]].append(r)
    rows = []
    for name, rs in sorted(by.items(), key=lambda kv: -len(kv[1])):
        if len(rs) < min_n:
            continue
        rows.append({"name": name, "n": len(rs), "asks_2": share(rs, ASKS_2),
                     "asks_2_ci": cluster_ci(rs, lambda s: share(s, ASKS_2), rng)})
    return rows[:top] if top else rows


def pay_model(roles):
    """OLS of log posted midpoint on floor groups, with function and metro fixed effects (HC1)."""
    data = [r for r in roles if r["pay_lo"] and r["pay_hi"] and 15000 <= r["pay_lo"] <= r["pay_hi"] <= 1_000_000]
    if len(data) < 60:
        return {"n": len(data), "note": "too few roles with posted pay"}
    base = "none_or_not_stated"
    lvl = lambda g: base if g in ("none_needed", "not_stated") else g
    levels = [g for g in ("1", "2", "3", "4", "5+") if any(lvl(r["group"]) == g for r in data)]
    funcs = sorted({r["function"] for r in data})[1:]
    metros = sorted({r["metro"] for r in data})[1:]
    X, y = [], []
    for r in data:
        row = [1.0] + [1.0 if lvl(r["group"]) == g else 0.0 for g in levels]
        row += [1.0 if r["function"] == f else 0.0 for f in funcs]
        row += [1.0 if r["metro"] == m else 0.0 for m in metros]
        X.append(row)
        y.append(np.log((r["pay_lo"] + r["pay_hi"]) / 2))
    X, y = np.array(X), np.array(y)
    n, k = X.shape
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    xtx_inv = np.linalg.pinv(X.T @ X)
    meat = (X * resid[:, None]).T @ (X * resid[:, None])
    cov = xtx_inv @ meat @ xtx_inv * (n / max(n - k, 1))
    se = np.sqrt(np.diag(cov))
    effects = []
    for i, g in enumerate(levels, start=1):
        b, s = float(beta[i]), float(se[i])
        effects.append({"floor": g, "n": sum(lvl(r["group"]) == g for r in data),
                        "pct": float(np.exp(b) - 1), "pct_ci": [float(np.exp(b - 1.96 * s) - 1), float(np.exp(b + 1.96 * s) - 1)]})
    medians = []
    for g in ("none_or_not_stated", "1", "2", "3", "4", "5+"):
        mids = [(r["pay_lo"] + r["pay_hi"]) / 2 for r in data if lvl(r["group"]) == g]
        if mids:
            medians.append({"floor": g, "n": len(mids), "median_mid": statistics.median(mids)})
    return {"n": len(data), "baseline": base, "effects": effects, "medians": medians,
            "controls": "function and metro fixed effects", "se": "HC1"}


def week_of(day):
    d = date.fromisoformat(day)
    return (d - timedelta(days=d.weekday())).isoformat()


def main(db=DB, out=OUT):
    rng = random.Random(SEED)
    postings, sweeps = load(db)
    pop = [p for p in postings if in_population(p)]
    roles = roles_from(pop)
    early = [r for r in roles if r["early"]]

    headline = {
        "asks_2": share(early, ASKS_2), "asks_2_ci": cluster_ci(early, lambda s: share(s, ASKS_2), rng),
        "asks_3": share(early, ASKS_3), "asks_3_ci": cluster_ci(early, lambda s: share(s, ASKS_3), rng),
        "none_needed": share(early, {"none_needed"}),
        "employer_weighted_asks_2": employer_weighted(early, ASKS_2),
        "n_roles": len(early), "n_companies": len({r["company_key"] for r in early}),
    }
    all_roles = {"asks_2": share(roles, ASKS_2), "asks_3": share(roles, ASKS_3), "n_roles": len(roles),
                 "n_companies": len({r["company_key"] for r in roles})}
    dist = {name: {g: sum(r["group"] == g for r in rs) for g in GROUPS} for name, rs in (("early", early), ("all", roles))}

    strict = [r for r in early if r["early_strict"]]
    headline["sensitivity"] = {
        "rule": "titles where the early-career word names the work, rank or employer removed (METHOD.md, Changes)",
        "n_roles": len(strict), "removed": len(early) - len(strict),
        "asks_2": share(strict, ASKS_2), "asks_2_ci": cluster_ci(strict, lambda s: share(s, ASKS_2), rng),
        "asks_3": share(strict, ASKS_3),
    }
    families = defaultdict(list)
    for r in early:
        families[word_family(r["title"])].append(r)
    words = [{"name": name, "n": len(families[name]), "asks_2": share(families[name], ASKS_2),
              "asks_2_ci": cluster_ci(families[name], lambda s: share(s, ASKS_2), rng),
              "none_needed": share(families[name], {"none_needed"})}
             for name, _ in WORD_FAMILIES if len(families.get(name, ())) >= 30]

    for r in roles:
        r["size"] = size_bucket(r["board_size"])
    weeks = defaultdict(list)
    for r in early:
        weeks[week_of(r["role_first_seen"])].append(r)
    series = [{"week": w, "n": len(rs), "asks_2": share(rs, ASKS_2),
               "asks_2_ci": cluster_ci(rs, lambda s: share(s, ASKS_2), rng) if len(rs) >= 30 else None}
              for w, rs in sorted(weeks.items())]

    # Examples come from the stricter title set, so a recruiter of university hires or the manager
    # of a development program is never quoted as an early-career job (METHOD.md, Changes).
    pick = [r for r in strict if r["group"] == "5+" and r["evidence"]]
    rng2 = random.Random(SEED)
    rng2.shuffle(pick)
    seen_companies, examples = set(), []
    for r in pick:
        if r["company_key"] in seen_companies:
            continue
        seen_companies.add(r["company_key"])
        examples.append({"company": r["company"], "title": r["title"], "floor": r["floor"],
                         "evidence": r["evidence"], "url": r["url"], "metro": r["metro"]})
        if len(examples) == 12:
            break

    paid = [r for r in roles if r["pay_lo"] and r["pay_hi"]]
    width = defaultdict(list)
    for r in paid:
        if r["pay_lo"] > 0:
            width[r["metro"]].append(r["pay_hi"] / r["pay_lo"])
    transparency = {"share_with_pay": len(paid) / len(roles) if roles else None,
                    "range_width_by_metro": sorted(
                        [{"metro": m, "n": len(v), "median_ratio": statistics.median(v)} for m, v in width.items() if len(v) >= 20],
                        key=lambda x: -x["n"])}

    bench = json.loads(BENCH.read_text()) if BENCH.exists() else None
    days = sorted({s["day"] for s in sweeps})
    result = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "coverage": {"first_day": days[0] if days else None, "last_day": days[-1] if days else None, "sweep_days": len(days),
                     "postings_captured": len(postings), "postings_in_population": len(pop)},
        "headline": headline, "all_roles": all_roles, "distribution": dist, "words": words,
        "by_function": breakdown(early, "function", rng), "by_metro": breakdown(early, "metro", rng),
        "by_size": breakdown(early, "size", rng),
        "pay": pay_model(roles), "transparency": transparency, "weekly": series, "examples": examples,
        "benchmark": bench,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.json").write_text(json.dumps(result, indent=1) + "\n")
    (out / "summary.json").write_text(json.dumps({
        "generated": result["generated"], "coverage": result["coverage"], "headline": headline,
        "all_roles": all_roles, "distribution": dist, "words": words}, indent=1) + "\n")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["company", "title", "function", "metro", "remote", "early_career_title", "experience_floor",
                "pay_low", "pay_high", "first_seen", "last_seen", "postings", "url"])
    for r in sorted(roles, key=lambda r: (r["company"].lower(), r["title"].lower())):
        w.writerow([r["company"], r["title"], r["function"], r["metro"], r["remote"], int(r["early"]), r["group"],
                    r["pay_lo"] or "", r["pay_hi"] or "", r["role_first_seen"], r["last_seen"], r["postings"], r["url"]])
    with gzip.open(out / "roles.csv.gz", "wt", encoding="utf-8") as fh:
        fh.write(buf.getvalue())
    # The title lookup on the site: one compact row per role, no company names or links (those are
    # in the CSV). Columns: title, floor group index (GROUPS), early flag, posted midpoint in $1k or 0.
    lookup = [[r["title"], GROUPS.index(r["group"]), int(r["early"]),
               round((r["pay_lo"] + r["pay_hi"]) / 2000) if r["pay_lo"] and r["pay_hi"] and r["pay_lo"] >= 15000 else 0]
              for r in sorted(roles, key=lambda r: r["title"].lower())]
    (out / "lookup.json").write_text(json.dumps({"groups": GROUPS, "rows": lookup}, separators=(",", ":")) + "\n")
    # The hero grid: every early-career role, one square each, sorted the way the bars run
    # (no floor, 1 … 5+, then the ones that don't say). Hovering a square reads its row here.
    bar_order = ("none_needed", "1", "2", "3", "4", "5+", "not_stated")
    grid = sorted(early, key=lambda r: (bar_order.index(r["group"]), r["title"].lower(), r["company"].lower()))
    (out / "early.json").write_text(json.dumps(
        {"groups": GROUPS, "rows": [[r["title"].strip(), r["company"].strip(), GROUPS.index(r["group"]), r["floor"]] for r in grid]},
        separators=(",", ":"), ensure_ascii=False) + "\n")
    h = headline
    fmt = lambda v: "n/a" if v is None else f"{v:.1%}"
    print(f"{result['coverage']['sweep_days']} sweep days · {len(pop)} postings in population · {len(roles)} roles "
          f"({len(early)} early-career) · asks 2+: {fmt(h['asks_2'])} {h['asks_2_ci']} · asks 3+: {fmt(h['asks_3'])}")
    return result


if __name__ == "__main__":
    main()
