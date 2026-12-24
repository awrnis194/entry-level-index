#!/usr/bin/env python3
"""Builds the Entry-Level Index site from site/data/index.json.

    python3 site/build.py            ->  site/dist/

Every number on the page is read from index.json (analyze.py). Charts are plain HTML and CSS, so
their labels stay real text at every width, and each one has a table beside it.
"""
import html
import json
import re
import shutil
from datetime import date
from pathlib import Path

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
DATA = SITE / "data"
DIST = SITE / "dist"
RESUME = "https://aramis-lopez-resume.pages.dev/"

E = lambda s: html.escape(str(s), quote=True)
GROUP_LABEL = {"none_needed": "No experience needed", "1": "1 year", "2": "2 years", "3": "3 years",
               "4": "4 years", "5+": "5 or more years", "not_stated": "Doesn't say"}
# Bars run from no floor to the highest, then the postings that say nothing, hatched.
ORDER = ("none_needed", "1", "2", "3", "4", "5+", "not_stated")
STEP = {"none_needed": 0, "1": 1, "2": 2, "3": 3, "4": 4, "5+": 5}


def pct(v, d=0):
    return "n/a" if v is None else f"{v * 100:.{d}f}%"


def num(n):
    return f"{n:,}"


def money(v):
    return f"${v / 1000:,.0f}K"


def day(iso, year=True):
    d = date.fromisoformat(iso)
    return d.strftime("%b %-d, %Y") if year else d.strftime("%b %-d")


def span(a, b):
    """Oct 3–20, 2026 or Sep 28 – Oct 4, 2026 (en dash, no em dashes anywhere)."""
    x, y = date.fromisoformat(a), date.fromisoformat(b)
    if x.month == y.month:
        return f"{x.strftime('%b')} {x.day}–{y.day}, {y.year}"
    return f"{x.strftime('%b')} {x.day} – {y.strftime('%b')} {y.day}, {y.year}"


def no_dash(s):
    """House style: no em dashes in the copy. Postings quoted verbatim keep their own punctuation."""
    copy = re.sub(r"<blockquote[\s\S]*?</blockquote>", "", s)
    if "—" in copy:
        at = copy.index("—")
        raise SystemExit(f"em dash in visible copy: …{copy[max(0, at - 80):at + 20]}…")
    return s


# ---------------------------------------------------------------- charts
def dist_bar(counts, label, sub):
    total = sum(counts.values())
    segs, left = [], 0.0
    for g in ORDER:
        n = counts.get(g, 0)
        if not n:
            continue
        w = n / total
        cls = "seg seg--ns" if g == "not_stated" else f"seg seg--{STEP[g]}"
        tip = f"{GROUP_LABEL[g]} · {num(n)} roles · {pct(w, 1)}"
        # flex-grow in proportion to the share: the 2px gaps come out of the free space first.
        segs.append(f'<i class="{cls}" style="flex-grow:{w * 1000:.2f}" data-tip="{E(tip)}"></i>')
        left += w
    asks2 = sum(counts.get(g, 0) for g in ("2", "3", "4", "5+")) / total
    before = sum(counts.get(g, 0) for g in ("none_needed", "1")) / total
    aria = "; ".join(f"{GROUP_LABEL[g]} {pct(counts.get(g, 0) / total)}" for g in ORDER)
    return f"""
      <div class="dist__row" tabindex="0" data-tip="{E(label)}: {pct(asks2, 1)} ask for 2 or more years">
        <p class="dist__label"><b>{E(label)}</b><span>{E(sub)}</span></p>
        <div class="dist__track">
          <span class="dist__brace" style="--l:{before * 100:.3f}%;--w:{asks2 * 100:.3f}%"><span>{pct(asks2, 1)} ask 2+ years</span></span>
          <div class="dist__bar" role="img" aria-label="{E(label)}: {E(aria)}">{''.join(segs)}</div>
        </div>
      </div>"""


def legend():
    items = []
    for g in ORDER:
        cls = "sw sw--ns" if g == "not_stated" else f"sw sw--{STEP[g]}"
        items.append(f'<li><i class="{cls}"></i>{GROUP_LABEL[g]}</li>')
    return f'<ul class="legend">{"".join(items)}</ul>'


def dist_table(dist):
    head = "".join(f"<th scope='col'>{GROUP_LABEL[g]}</th>" for g in ORDER)
    rows = []
    for key, name in (("early", "Early-career titles"), ("all", "All business roles")):
        c = dist[key]
        t = sum(c.values())
        cells = "".join(f"<td>{num(c[g])} <small>{pct(c[g] / t, 1)}</small></td>" for g in ORDER)
        rows.append(f"<tr><th scope='row'>{name}</th>{cells}<td>{num(t)}</td></tr>")
    return table(f"<tr><th scope='col'>Roles</th>{head}<th scope='col'>Total</th></tr>", rows)


def table(head, rows, caption="Show the numbers as a table"):
    return f"""<details class="tablev"><summary>{caption}</summary><div class="tablev__scroll"><table>
      <thead>{head}</thead><tbody>{''.join(rows)}</tbody></table></div></details>"""


def dot_rows(rows, ref=None, ref_label="", xmax=None, label_key="name", value_key="asks_2", ci_key="asks_2_ci",
             fmt=pct, tipper=None):
    """Horizontal dot-and-interval rows on a shared 0..xmax scale."""
    hi = max([r[ci_key][1] for r in rows if r.get(ci_key)] + [r[value_key] for r in rows] + [ref or 0])
    xmax = xmax or min(1.0, (int(hi * 10) + 1) / 10)
    X = lambda v: f"{max(0.0, min(v, xmax)) / xmax * 100:.3f}%"
    ticks = [i / 10 for i in range(0, int(round(xmax * 10)) + 1) if (i % 2 == 0 or xmax <= 0.5)]
    grid = "".join(f'<i class="dots__tick" style="--x:{X(t)}"><span>{fmt(t)}</span></i>' for t in ticks)
    out = []
    for r in rows:
        ci = r.get(ci_key)
        bar = f'<i class="dots__ci" style="--a:{X(ci[0])};--b:{X(ci[1])}"></i>' if ci else ""
        tip = tipper(r) if tipper else f"{r[label_key]} · {fmt(r[value_key])}"
        out.append(f"""
        <div class="dots__row" tabindex="0" data-tip="{E(tip)}">
          <p class="dots__label"><b>{E(r[label_key])}</b><span>{num(r['n'])} roles</span></p>
          <div class="dots__track">{bar}<i class="dots__dot" style="--x:{X(r[value_key])}"></i></div>
          <p class="dots__val">{fmt(r[value_key])}</p>
        </div>""")
    refline = (f'<i class="dots__ref" style="--x:{X(ref)}"><span>{E(ref_label)}</span></i>' if ref is not None else "")
    return f"""<div class="dots{' dots--ref' if ref is not None and ref_label else ''}">
        <div class="dots__axis"><div class="dots__grid">{grid}{refline}</div></div>
        {''.join(out)}
      </div>"""


def dots_table(rows, first="Group", value="Ask 2+ years"):
    body = [f"<tr><th scope='row'>{E(r['name'])}</th><td>{num(r['n'])}</td><td>{pct(r['asks_2'], 1)}</td>"
            f"<td>{pct(r['asks_2_ci'][0], 1)} to {pct(r['asks_2_ci'][1], 1)}</td></tr>" if r.get("asks_2_ci") else
            f"<tr><th scope='row'>{E(r['name'])}</th><td>{num(r['n'])}</td><td>{pct(r['asks_2'], 1)}</td><td>n/a</td></tr>"
            for r in rows]
    return table(f"<tr><th scope='col'>{first}</th><th scope='col'>Roles</th><th scope='col'>{value}</th>"
                 f"<th scope='col'>95% interval</th></tr>", body)


def pay_columns(medians):
    label = {"none_or_not_stated": "None or doesn't say", "1": "1 year", "2": "2 years", "3": "3 years",
             "4": "4 years", "5+": "5+ years"}
    top = max(m["median_mid"] for m in medians)
    cols = []
    for m in medians:
        step = 0 if m["floor"] == "none_or_not_stated" else STEP[m["floor"]]
        # 86% of the well at most, so the value on the tallest cap still has room above it.
        h = m["median_mid"] / top * 0.86
        cols.append(f"""
        <div class="cols__col" tabindex="0" data-tip="{E(label[m['floor']])} · median posted midpoint {E('$' + format(round(m['median_mid']), ','))} · {num(m['n'])} roles">
          <div class="cols__well" style="--h:{h * 100:.2f}%"><i class="cols__bar seg--{step}"></i><p class="cols__val">{money(m['median_mid'])}</p></div>
          <p class="cols__label">{E(label[m['floor']])}<span>{num(m['n'])} roles</span></p>
        </div>""")
    return f'<div class="cols" role="img" aria-label="Median posted pay midpoint by experience asked: ' + \
        E("; ".join(f"{label[m['floor']]} {money(m['median_mid'])}" for m in medians)) + f'">{"".join(cols)}</div>'


def effect_rows(effects):
    label = {"1": "Asks 1 year", "2": "Asks 2 years", "3": "Asks 3 years", "4": "Asks 4 years", "5+": "Asks 5+ years"}
    lo = min(min(e["pct_ci"][0] for e in effects), 0)
    hi = max(e["pct_ci"][1] for e in effects)
    lo, hi = (int(lo * 10) - 1) / 10, (int(hi * 10) + 1) / 10
    X = lambda v: f"{(v - lo) / (hi - lo) * 100:.3f}%"
    ticks = [round(lo + i / 10, 1) for i in range(int(round((hi - lo) * 10)) + 1)]
    sign = lambda v: ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(v) * 100:.0f}%"
    grid = "".join(f'<i class="dots__tick{" dots__tick--zero" if t == 0 else ""}" style="--x:{X(t)}"><span>{sign(t)}</span></i>'
                   for t in ticks if round(t * 10) % 2 == 0)
    out = []
    for e in effects:
        tip = f"{label[e['floor']]}: {sign(e['pct'])} vs none or doesn't say (95% interval {sign(e['pct_ci'][0])} to {sign(e['pct_ci'][1])})"
        out.append(f"""
        <div class="dots__row" tabindex="0" data-tip="{E(tip)}">
          <p class="dots__label"><b>{label[e['floor']]}</b><span>{num(e['n'])} roles</span></p>
          <div class="dots__track"><i class="dots__ci" style="--a:{X(e['pct_ci'][0])};--b:{X(e['pct_ci'][1])}"></i><i class="dots__dot" style="--x:{X(e['pct'])}"></i></div>
          <p class="dots__val">{sign(e['pct'])}</p>
        </div>""")
    return f"""<div class="dots dots--diverge">
        <div class="dots__axis"><div class="dots__grid">{grid}</div></div>
        {''.join(out)}
      </div>"""


YEARS = re.compile(r"(\b(?:minimum of |at least )?\d+\s*(?:\+|-|–|to)?\s*\d*\s*\+?\s*(?:years?|yrs?)\b(?:\s+of)?)", re.I)


def tidy(evidence):
    """The engine stores a 240-character window around the requirement, so it can start or end
    mid-word. For display only: drop those broken fragments and any leading bullet or stray quote."""
    s = evidence.strip()
    s = re.sub(r"^…\S*\s+", "…", s)
    s = re.sub(r"^[-–•”“\"'·\s]+", "", s)
    s = re.sub(r"\s+\S*…$", "…", s)
    return s


def quote(evidence):
    text = E(tidy(evidence))
    return YEARS.sub(lambda m: f"<mark>{m.group(1)}</mark>", text, count=1)


def waffle(counts):
    """Every early-career role as one square, in bar order. Hover detail comes from early.json."""
    order = ("none_needed", "1", "2", "3", "4", "5+", "not_stated")
    total = sum(counts.values())
    cols = max(10, round((total * 1.4) ** 0.5))
    cells = []
    for g in order:
        cls = "w w--ns" if g == "not_stated" else f"w w--{STEP[g]}"
        cells.append(f'<i class="{cls}"></i>' * counts.get(g, 0))
    keys = "".join(
        f'<li><button type="button" class="wl" data-g="{"ns" if g == "not_stated" else STEP[g]}" aria-pressed="false">'
        f'<i class="sw {"sw--ns" if g == "not_stated" else "sw--" + str(STEP[g])}"></i>{GROUP_LABEL[g]} <b>{num(counts.get(g, 0))}</b></button></li>'
        for g in order if counts.get(g))
    aria = "; ".join(f"{GROUP_LABEL[g]}: {num(counts.get(g, 0))}" for g in order)
    return f"""<figure class="waffle">
      <figcaption class="waffle__cap"><b>{num(total)} early-career roles, one square each.</b> <span class="waffle__how waffle__how--pointer">Hover a square to read it.</span><span class="waffle__how waffle__how--touch">Tap a square to read it.</span></figcaption>
      <div class="waffle__grid" style="--cols:{cols}" role="img" aria-label="{E(aria)}">{''.join(cells)}</div>
      <ul class="waffle__keys" aria-label="Show one group">{keys}</ul>
    </figure>"""


# ---------------------------------------------------------------- page
def page(d):
    cov, h, a = d["coverage"], d["headline"], d["all_roles"]
    dist = d["distribution"]
    sens = h["sensitivity"]
    ed_span = span(cov["first_day"], cov["last_day"])
    words = d["words"]
    word_short = {"Says entry level, new grad or early career": "Entry level, new grad, early career",
                  "Says junior": "Junior", "Level I or 1": "Level I or 1", "Says associate": "Associate"}
    for w in words:
        w["short"] = word_short.get(w["name"], w["name"])
    plain = next((w for w in words if w["name"].startswith("Says entry level")), None)
    assoc = next((w for w in words if w["name"] == "Says associate"), None)

    metro_name = {"Other US": "Other US metros"}
    by_metro = [dict(r, name=metro_name.get(r["name"], r["name"])) for r in d["by_metro"]]
    size_name = {"under 25": "Under 25 open postings", "25 to 99": "25 to 99", "100 to 499": "100 to 499",
                 "500 or more": "500 or more"}
    size_order = ["under 25", "25 to 99", "100 to 499", "500 or more"]
    by_size = sorted(d["by_size"], key=lambda r: size_order.index(r["name"]))
    by_size = [dict(r, name=size_name[r["name"]]) for r in by_size]
    tip_ci = lambda r: (f"{r['name']} · {pct(r['asks_2'], 1)} ask 2+ years · 95% interval "
                        f"{pct(r['asks_2_ci'][0], 1)} to {pct(r['asks_2_ci'][1], 1)} · {num(r['n'])} roles"
                        if r.get("asks_2_ci") else f"{r['name']} · {pct(r['asks_2'], 1)} · {num(r['n'])} roles")

    pay = d["pay"]
    tr = d["transparency"]
    widths = [{"name": metro_name.get(m["metro"], m["metro"]), "n": m["n"], "v": m["median_ratio"] - 1} for m in tr["range_width_by_metro"]]
    widths.sort(key=lambda r: -r["v"])
    wmax = (int(max(r["v"] for r in widths) * 10) + 1) / 10

    weeks = []
    for i, w in enumerate(d["weekly"]):
        end = date.fromisoformat(w["week"]).toordinal() + 6
        label = f"Week of {day(w['week'], year=False)}"
        weeks.append(dict(w, name=label + (" (already open)" if i == 0 else ""), asks_2_ci=w.get("asks_2_ci")))

    examples = d["examples"]
    cards = "".join(f"""
      <article class="card">
        <p class="card__tag">Asks {e['floor']}+ years</p>
        <h3 class="card__t">{E(e['title'])}</h3>
        <p class="card__co">{E(e['company'].strip())} · {E(metro_name.get(e['metro'], e['metro']))}</p>
        <blockquote class="card__q">{quote(e['evidence'])}</blockquote>
        <a class="card__a" href="{E(e['url'])}" target="_blank" rel="noopener nofollow">The posting<span class="sr"> for {E(e['title'])} (it may have closed)</span></a>
      </article>""" for e in examples)

    early_n = sum(dist["early"].values())
    all_n = sum(dist["all"].values())

    body = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>The Entry-Level Index · Edition 1</title>
<meta name="description" content="{pct(h['asks_2'], 1)} of US business jobs with an early-career title ask for two or more years of experience. A study of {num(cov['postings_in_population'])} postings from company job boards, {ed_span}.">
<meta name="author" content="Aramis Lopez">
<meta name="theme-color" content="#F6F5F0" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#141412" media="(prefers-color-scheme: dark)">
<meta property="og:type" content="article">
<meta property="og:title" content="The Entry-Level Index: {pct(h['asks_2'], 1)} of early-career business jobs ask for 2+ years">
<meta property="og:description" content="What the full description asks for, across {num(h['n_roles'])} early-career-titled roles at {num(h['n_companies'])} US companies.">
<meta property="og:image" content="https://entry-level-index.pages.dev/og.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:ital,wdth,wght@0,62..125,100..900;1,62..125,100..900&family=IBM+Plex+Mono:wght@400;500&display=swap">
<link rel="stylesheet" href="/style.css">
<script>(function(d){{d.classList.add("js");if(!matchMedia("(prefers-reduced-motion: reduce)").matches)d.classList.add("motion");setTimeout(function(){{d.classList.add("ready")}},2500)}})(document.documentElement)</script>
</head>
<body>
<a class="skip" href="#main">Skip to the findings</a>
<header class="mast">
  <div class="wrap mast__in">
    <a class="mast__word" href="/" aria-label="The Entry-Level Index, home">The Entry-Level <span>Index</span></a>
    <p class="mast__ed">Edition 1 · {ed_span}</p>
    <nav class="mast__nav" aria-label="Sections">
      <a href="#lookup">Look up a title</a>
      <a href="/method/">Method</a>
      <a href="/data/roles.csv.gz" download>Data</a>
    </nav>
  </div>
</header>

<main id="main">
<section class="hero wrap">
  <div class="hero__grid">
    <div class="hero__text">
      <p class="kicker">US business jobs with an early-career title</p>
      <h1 class="hero__q">When the title says early-career, how often does the job ask for <em>two years</em> of experience?</h1>
      <p class="hero__n" aria-label="{pct(h['asks_2'], 1)}"><span class="hero__mark">{pct(h['asks_2'], 1)}</span></p>
      <p class="hero__dek">of {num(h['n_roles'])} early-career-titled roles at {num(h['n_companies'])} US companies ask for two or more years in the full description. Posted on company job boards, <span class="nb">{ed_span}</span>.</p>
      <p class="hero__ci">95% interval {pct(h['asks_2_ci'][0], 1)} to {pct(h['asks_2_ci'][1], 1)}, resampling companies.</p>
    </div>
    {waffle(dist['early'])}
  </div>
  <dl class="tiles">
    <div><dt>Ask for three or more years</dt><dd>{pct(h['asks_3'], 1)}</dd></div>
    <div><dt>Say no experience is needed</dt><dd>{pct(h['none_needed'], 1)}</dd></div>
    <div><dt>All {num(a['n_roles'])} business roles, asking 2+ years</dt><dd>{pct(a['asks_2'], 1)}</dd></div>
  </dl>
</section>

<section class="ch wrap" id="fine-print" aria-labelledby="ch1">
  <header class="ch__head"><p class="ch__no">01</p><h2 id="ch1">What the fine print asks for</h2>
    <p class="ch__dek">Every role is read in full, not by its title. Early-career titles ask for less than other business roles, but not by as much as the title suggests: about one in three still sets a floor of two years or more.</p></header>
  <figure class="fig">
    <div class="dist">
      {dist_bar(dist['early'], 'Early-career titles', num(early_n) + ' roles')}
      {dist_bar(dist['all'], 'All business roles', num(all_n) + ' roles')}
    </div>
    {legend()}
    <figcaption class="fig__cap">One role is one company and one title, read from its most recent posting. “Doesn't say” means the description sets no floor at all.</figcaption>
    {dist_table(dist)}
  </figure>
</section>

<section class="ch wrap" id="words" aria-labelledby="ch2">
  <header class="ch__head"><p class="ch__no">02</p><h2 id="ch2">Which words mean it</h2>
    <p class="ch__dek">{"When a title says entry level, new grad or early career, it usually means it: " + pct(plain['asks_2']) + " of those roles ask for two or more years. " if plain else ""}{"“Associate” is a different word: " + pct(assoc['asks_2']) + " of associate roles do, and only " + pct(assoc['none_needed']) + " say no experience is needed." if assoc else ""}</p>
    <p class="ch__flag">Exploratory. This split was not in the fixed plan.</p></header>
  <figure class="fig">
    {dot_rows([dict(w, name=w['short']) for w in words], ref=h['asks_2'], ref_label='All early-career titles', tipper=tip_ci)}
    <figcaption class="fig__cap">Share asking for two or more years, by the word that made the title early-career, with a 95% interval that resamples companies. A title counts once, under the first word in this order.</figcaption>
    {dots_table([dict(w, name=w['short']) for w in words], first="Title word")}
  </figure>
</section>

<section class="ch wrap" id="where" aria-labelledby="ch3">
  <header class="ch__head"><p class="ch__no">03</p><h2 id="ch3">Where it happens most</h2>
    <p class="ch__dek">The share asking for two or more years, early-career titles only. The vertical line is all early-career titles together, {pct(h['asks_2'], 1)}. The intervals are wide where roles are few, so read the order loosely.</p></header>
  <div class="grid3">
    <figure class="fig"><figcaption class="fig__title">By function</figcaption>
      {dot_rows(d['by_function'], ref=h['asks_2'], xmax=0.7, tipper=tip_ci)}
      {dots_table(d['by_function'], first="Function")}</figure>
    <figure class="fig"><figcaption class="fig__title">By metro</figcaption>
      {dot_rows(by_metro, ref=h['asks_2'], xmax=0.7, tipper=tip_ci)}
      {dots_table(by_metro, first="Metro")}</figure>
    <figure class="fig"><figcaption class="fig__title">By company size</figcaption>
      {dot_rows(by_size, ref=h['asks_2'], xmax=0.7, tipper=tip_ci)}
      <p class="fig__note">Size is the number of open postings on the company's own job board.</p>
      {dots_table(by_size, first="Open postings")}</figure>
  </div>
</section>

<section class="ch wrap" id="pay" aria-labelledby="ch4">
  <header class="ch__head"><p class="ch__no">04</p><h2 id="ch4">What the years pay</h2>
    <p class="ch__dek">Among the {num(pay['n'])} business roles that post a pay range, every extra year asked lines up with a higher range, except one. The exception: roles asking for exactly one year post lower pay than roles that state no floor at all.</p></header>
  <div class="grid2">
    <figure class="fig"><figcaption class="fig__title">Median posted midpoint, by experience asked</figcaption>
      {pay_columns(pay['medians'])}
      {table("<tr><th scope='col'>Experience asked</th><th scope='col'>Roles</th><th scope='col'>Median midpoint</th></tr>",
             [f"<tr><th scope='row'>{E({'none_or_not_stated': 'None or doesn' + chr(39) + 't say'}.get(m['floor'], m['floor'] + ' years'))}</th><td>{num(m['n'])}</td><td>${round(m['median_mid']):,}</td></tr>" for m in pay['medians']])}</figure>
    <figure class="fig"><figcaption class="fig__title">The same, holding function and metro fixed</figcaption>
      {effect_rows(pay['effects'])}
      <p class="fig__note">Difference in the posted midpoint against roles that ask for nothing or don't say, from a regression with function and metro fixed effects and robust standard errors. Posted ranges are what employers advertise, so this describes postings; it does not measure what anyone is paid.</p>
      {table("<tr><th scope='col'>Experience asked</th><th scope='col'>Roles</th><th scope='col'>Difference</th><th scope='col'>95% interval</th></tr>",
             [f"<tr><th scope='row'>{e['floor']} years</th><td>{num(e['n'])}</td><td>{e['pct'] * 100:+.1f}%</td><td>{e['pct_ci'][0] * 100:+.1f}% to {e['pct_ci'][1] * 100:+.1f}%</td></tr>" for e in pay['effects']])}</figure>
  </div>
</section>

<section class="ch wrap" id="ranges" aria-labelledby="ch5">
  <header class="ch__head"><p class="ch__no">05</p><h2 id="ch5">How wide the ranges run</h2>
    <p class="ch__dek">{pct(tr['share_with_pay'])} of business roles post a pay range. The typical range tops out about a quarter above where it starts, and wider in some metros than others.</p></header>
  <figure class="fig fig--narrow"><figcaption class="fig__title">Top of the posted range, above its bottom (median)</figcaption>
    {dot_rows([dict(r, asks_2=r['v']) for r in widths], xmax=wmax, value_key='asks_2', ci_key='none',
              tipper=lambda r: f"{r['name']} · the top of the range is {pct(r['asks_2'])} above the bottom (median of {num(r['n'])} roles)")}
    {table("<tr><th scope='col'>Metro</th><th scope='col'>Roles with a range</th><th scope='col'>Top above bottom</th></tr>",
           [f"<tr><th scope='row'>{E(r['name'])}</th><td>{num(r['n'])}</td><td>{pct(r['v'], 1)}</td></tr>" for r in widths])}
  </figure>
</section>

<section class="ch wrap" id="weeks" aria-labelledby="ch6">
  <header class="ch__head"><p class="ch__no">06</p><h2 id="ch6">Week by week</h2>
    <p class="ch__dek">Early-career roles by the week they first appeared. The first week holds everything that was already open when the count began, so it is not comparable with the weeks after it, and later weeks are small. A trend needs more editions.</p></header>
  <figure class="fig fig--narrow">
    {dot_rows(weeks, xmax=0.7, tipper=tip_ci)}
    {dots_table(weeks, first="Week")}
  </figure>
</section>

<section class="ch wrap" id="examples" aria-labelledby="ch7">
  <header class="ch__head"><p class="ch__no">07</p><h2 id="ch7">In their own words</h2>
    <p class="ch__dek">Twelve early-career titles that ask for five years or more, one per company, drawn at random with a fixed seed. Each excerpt is quoted from the posting as the engine read it, trimmed to whole words.</p></header>
  <div class="cards">{cards}</div>
</section>

<section class="ch wrap lookup" id="lookup" aria-labelledby="ch8">
  <header class="ch__head"><p class="ch__no">08</p><h2 id="ch8">Look up a title</h2>
    <p class="ch__dek">Type any job title to see what its postings ask for, across all {num(all_n)} business roles in this edition.</p></header>
  <div class="lk">
    <label class="lk__label" for="lk-q">Job title</label>
    <div class="lk__box"><input id="lk-q" class="lk__input" type="search" autocomplete="off" spellcheck="false" placeholder="operations analyst" aria-describedby="lk-hint"></div>
    <p class="lk__hint" id="lk-hint">Try <button type="button" class="lk__try">operations analyst</button> <button type="button" class="lk__try">customer success</button> <button type="button" class="lk__try">data analyst</button> <button type="button" class="lk__try">associate</button></p>
    <div class="lk__out" id="lk-out" aria-live="polite"></div>
  </div>
</section>

<section class="ch wrap about" id="about" aria-labelledby="ch9">
  <header class="ch__head"><p class="ch__no">09</p><h2 id="ch9">How this was made</h2></header>
  <div class="about__grid">
    <div class="about__text">
      <p>Every morning a job engine I built reads the company job boards of thousands of US employers, the same engine behind <a href="https://firstrung.xyz" target="_blank" rel="noopener">FirstRung</a>. Since October 3 it has also kept a research record of every business posting it reads: the title, the location, the pay range, and the experience floor its rules find in the full description, with the sentence that set it.</p>
      <p>This edition uses {num(cov['postings_in_population'])} US postings from Greenhouse, Lever and Ashby boards, whose listings carry the full description, gathered over {cov['sweep_days']} daily sweeps. They collapse to {num(a['n_roles'])} distinct roles at {num(a['n_companies'])} companies. The definitions, the headline and the chapters were fixed on October 3 before any of this data existed; what changed since is listed, dated, at the end of the <a href="/method/">method</a>.</p>
      <p>Two checks travel with the headline. Counting every company once instead of every role gives {pct(h['employer_weighted_asks_2'], 1)}. Removing {num(sens['removed'])} titles where the early-career word names the work rather than the level, such as a university recruiter, gives {pct(sens['asks_2'], 1)}.</p>
      <p>The floors are read by rules, not by a person. How often those rules read a description correctly will be checked against hand labels, and that figure will appear here once it exists.</p>
    </div>
    <dl class="about__facts">
      <div><dt>Edition</dt><dd>1 · {ed_span}</dd></div>
      <div><dt>Postings</dt><dd>{num(cov['postings_in_population'])} in scope · {num(cov['postings_captured'])} read</dd></div>
      <div><dt>Roles</dt><dd>{num(a['n_roles'])} · {num(h['n_roles'])} with early-career titles</dd></div>
      <div><dt>Companies</dt><dd>{num(a['n_companies'])}</dd></div>
      <div><dt>Data</dt><dd><a href="/data/roles.csv.gz" download>roles.csv.gz</a>, one row per role</dd></div>
      <div><dt>By</dt><dd><a href="{RESUME}" target="_blank" rel="noopener">Aramis Lopez</a></dd></div>
    </dl>
  </div>
</section>
</main>

<footer class="foot">
  <div class="wrap foot__in">
    <p>The Entry-Level Index is an independent study by <a href="{RESUME}" target="_blank" rel="noopener">Aramis Lopez</a>. Postings are public listings on company job boards; quotes are short excerpts from them. Built {day(d['generated'][:10])}.</p>
    <p><a href="/method/">Method</a> · <a href="/data/roles.csv.gz" download>Data</a> · <a href="#main">Back to top</a></p>
  </div>
</footer>
<div class="tip" id="tip" role="status" aria-live="off"></div>
<script src="/app.js" defer></script>
</body>
</html>
"""
    return body


# ---------------------------------------------------------------- method page (METHOD.md)
def inline_md(s):
    s = E(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
    return s


def md(text):
    out, para, lst, quote_buf = [], [], None, []

    def flush():
        nonlocal para, lst, quote_buf
        if para:
            out.append(f"<p>{inline_md(' '.join(para))}</p>")
            para = []
        if lst:
            kind, items = lst
            out.append(f"<{kind}>" + "".join(f"<li>{inline_md(i)}</li>" for i in items) + f"</{kind}>")
            lst = None
        if quote_buf:
            out.append(f"<blockquote><p>{inline_md(' '.join(quote_buf))}</p></blockquote>")
            quote_buf = []

    for line in text.splitlines():
        if not line.strip():
            flush()
            continue
        m = re.match(r"^(#{1,3}) (.*)", line)
        if m:
            flush()
            n = len(m.group(1))
            out.append(f"<h{n}>{inline_md(m.group(2))}</h{n}>")
            continue
        if line.startswith("> "):
            if para or lst:
                flush()
            quote_buf.append(line[2:].strip())
            continue
        m = re.match(r"^(\s*)(-|\d+\.) (.*)", line)
        if m and not m.group(1):
            if para:
                flush()
            kind = "ul" if m.group(2) == "-" else "ol"
            if lst and lst[0] != kind:
                flush()
            lst = lst or (kind, [])
            lst[1].append(m.group(3))
            continue
        if lst and line.startswith("   "):
            lst[1][-1] += " " + line.strip()
            continue
        if quote_buf:
            quote_buf.append(line.strip())
            continue
        para.append(line.strip())
    flush()
    return "\n".join(out)


def method_page(text, d):
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Method · The Entry-Level Index</title>
<meta name="description" content="How the Entry-Level Index is computed: population, unit of analysis, measures, headline, and every change since the method was fixed.">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:ital,wdth,wght@0,62..125,100..900;1,62..125,100..900&family=IBM+Plex+Mono:wght@400;500&display=swap">
<link rel="stylesheet" href="/style.css">
</head>
<body class="doc">
<a class="skip" href="#main">Skip to the method</a>
<header class="mast">
  <div class="wrap mast__in">
    <a class="mast__word" href="/" aria-label="The Entry-Level Index, home">The Entry-Level <span>Index</span></a>
    <p class="mast__ed">Method</p>
    <nav class="mast__nav" aria-label="Sections"><a href="/">Findings</a><a href="/data/roles.csv.gz" download>Data</a></nav>
  </div>
</header>
<main id="main" class="wrap doc__body">
{md(text)}
<p class="doc__foot">This page is <code>METHOD.md</code> from the study's repository, rendered as written. <a href="/">Back to the findings</a>.</p>
</main>
</body>
</html>
"""


def main():
    d = json.loads((DATA / "index.json").read_text())
    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / "data").mkdir(parents=True)
    (DIST / "method").mkdir()
    (DIST / "index.html").write_text(no_dash(page(d)))
    method_text = (ROOT / "METHOD.md").read_text()
    (DIST / "method" / "index.html").write_text(no_dash(method_page(method_text, d)))
    for f in ("roles.csv.gz", "lookup.json", "early.json", "summary.json"):
        shutil.copy(DATA / f, DIST / "data" / f)
    for f in (SITE / "static").iterdir():
        shutil.copy(f, DIST / f.name)
    (DIST / "_headers").write_text(
        "/data/*\n  Cache-Control: public, max-age=3600\n  Access-Control-Allow-Origin: *\n"
        "/data/roles.csv.gz\n  Content-Type: application/gzip\n  Content-Disposition: attachment; filename=entry-level-index-roles.csv.gz\n"
        "/*\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: strict-origin-when-cross-origin\n")
    print(f"built {DIST} · {(DIST / 'index.html').stat().st_size // 1024} KB html")


if __name__ == "__main__":
    main()
