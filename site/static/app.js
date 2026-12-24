/* The Entry-Level Index: tooltips, reveal-on-scroll and the title lookup.
   The page reads fully without this file; it only adds hover detail and the search. */
(() => {
  "use strict";
  const $ = (s, c = document) => c.querySelector(s);
  const $$ = (s, c = document) => Array.from(c.querySelectorAll(s));
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const nf = new Intl.NumberFormat("en-US");
  const pct = (v, d = 0) => `${(v * 100).toFixed(d)}%`;

  requestAnimationFrame(() => document.documentElement.classList.add("ready"));

  /* ------------------------------------------- the hero grid: one square per role */
  const grid = $(".waffle__grid");
  const cells = grid ? Array.from(grid.children) : [];
  let roles = null, rolesLoading = null;
  const loadRoles = () =>
    rolesLoading ||
    (rolesLoading = fetch("/data/early.json")
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((j) => (roles = j))
      .catch(() => (rolesLoading = null)));
  const asks = (row) => {
    const g = roles.groups[row[2]];
    if (g === "none_needed") return "says no experience is needed";
    if (g === "not_stated") return "doesn't say how much experience";
    return `asks for ${row[3]} year${row[3] === 1 ? "" : "s"}`;
  };
  const cellText = (cell) => {
    if (!roles) {
      loadRoles().then(() => tipFor === cell && show(cell, lastX, lastY));
      return "Loading…";
    }
    const row = roles.rows[cells.indexOf(cell)];
    return row ? `${row[0]} · ${row[1]} · ${asks(row)}` : "";
  };

  /* ---------------------------------------------------------- tooltip */
  const tip = $("#tip");
  let tipFor = null, hot = null, lastX = 0, lastY = 0;
  const place = (x, y) => {
    const w = tip.offsetWidth, h = tip.offsetHeight;
    let left = x + 14, top = y - h - 12;
    if (left + w > innerWidth - 8) left = Math.max(8, x - w - 14);
    if (top < 8) top = y + 18;
    tip.style.transform = `translate(${Math.round(left)}px, ${Math.round(top)}px)`;
  };
  const target = (node) => (node.closest && (node.closest(".waffle__grid .w") || node.closest("[data-tip]"))) || null;
  const show = (el, x, y) => {
    lastX = x;
    lastY = y;
    const isCell = el.classList.contains("w");
    tip.textContent = isCell ? cellText(el) : el.dataset.tip;
    tipFor = el;
    if (hot !== el) {
      hot?.classList.remove("is-hot");
      hot = isCell ? el : null;
      hot?.classList.add("is-hot");
    }
    tip.classList.add("is-on");
    place(x, y);
  };
  const hide = () => {
    tip.classList.remove("is-on");
    hot?.classList.remove("is-hot");
    hot = null;
    tipFor = null;
  };
  document.addEventListener("pointermove", (e) => {
    if (e.pointerType === "touch") return;
    const el = target(e.target);
    if (el) show(el, e.clientX, e.clientY);
    else if (tipFor) hide();
  });
  document.addEventListener("pointerdown", (e) => {
    const el = target(e.target);
    if (el && e.pointerType === "touch") {
      const r = el.getBoundingClientRect();
      show(el, Math.min(e.clientX, innerWidth - 40), r.top);
    } else if (!el) hide();
  });
  if (grid) grid.addEventListener("pointerenter", () => loadRoles(), { once: true });

  // The keys under the grid light up one group; a click keeps it lit.
  const setFocus = (g) => (g == null ? grid.removeAttribute("data-focus") : grid.setAttribute("data-focus", g));
  let pinned = null;
  $$(".wl").forEach((b) => {
    const g = b.dataset.g;
    b.addEventListener("pointerenter", () => setFocus(g));
    b.addEventListener("pointerleave", () => setFocus(pinned));
    b.addEventListener("focus", () => setFocus(g));
    b.addEventListener("blur", () => setFocus(pinned));
    b.addEventListener("click", () => {
      pinned = pinned === g ? null : g;
      $$(".wl").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.g === pinned)));
      setFocus(pinned ?? (b.matches(":hover") ? g : null));
    });
  });
  document.addEventListener("focusin", (e) => {
    const el = e.target.closest("[data-tip]");
    if (!el) return hide();
    const r = el.getBoundingClientRect();
    show(el, r.left + Math.min(r.width / 2, 240), r.top);
  });
  document.addEventListener("focusout", hide);
  addEventListener("scroll", () => tipFor && hide(), { passive: true });

  /* ---------------------------------------------------------- reveal */
  const figs = $$(".fig");
  if ("IntersectionObserver" in window && document.documentElement.classList.contains("motion")) {
    const io = new IntersectionObserver(
      (es) => es.forEach((e) => {
        if (e.isIntersecting) {
          e.target.classList.add("is-in");
          io.unobserve(e.target);
        }
      }),
      { rootMargin: "0px 0px -12% 0px" },
    );
    figs.forEach((f) => io.observe(f));
  } else figs.forEach((f) => f.classList.add("is-in"));

  /* ---------------------------------------------------------- lookup */
  const input = $("#lk-q");
  const out = $("#lk-out");
  if (!input || !out) return;
  const LABEL = { none_needed: "No experience needed", 1: "1 year", 2: "2 years", 3: "3 years", 4: "4 years", "5+": "5 or more years", not_stated: "Doesn't say" };
  const STEP = { none_needed: 0, 1: 1, 2: 2, 3: 3, 4: 4, "5+": 5 };
  const ORDER = ["none_needed", "1", "2", "3", "4", "5+", "not_stated"];
  const norm = (s) => s.toLowerCase().normalize("NFKD").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
  let data = null, loading = null;
  const load = () =>
    loading ||
    (loading = fetch("/data/lookup.json")
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((j) => {
        data = { groups: j.groups, rows: j.rows.map((r) => ({ t: r[0], n: ` ${norm(r[0])} `, g: j.groups[r[1]], early: r[2] === 1, pay: r[3] })) };
        return data;
      })
      .catch((err) => {
        out.innerHTML = `<p class="lk__empty">The lookup data did not load (${esc(err.message)}). The full table is in the <a href="/data/roles.csv.gz" download>CSV</a>.</p>`;
        loading = null;
        throw err;
      }));

  const median = (xs) => {
    if (!xs.length) return null;
    const s = [...xs].sort((a, b) => a - b);
    const m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  };

  const render = (q) => {
    const words = norm(q).split(" ").filter(Boolean);
    if (!words.length) {
      out.innerHTML = "";
      return;
    }
    // Every word must start a word in the title: "ops" finds "Ops", "analyst" finds "Analyst II".
    const hits = data.rows.filter((r) => words.every((w) => r.n.includes(` ${w}`)));
    if (!hits.length) {
      out.innerHTML = `<p class="lk__empty">No business role in this edition matches “${esc(q.trim())}”. Titles outside business functions, such as engineering, are not in the Index.</p>`;
      return;
    }
    const counts = Object.fromEntries(ORDER.map((g) => [g, 0]));
    hits.forEach((r) => (counts[r.g] += 1));
    const n = hits.length;
    const asks2 = ["2", "3", "4", "5+"].reduce((a, g) => a + counts[g], 0) / n;
    const none = counts.none_needed / n;
    const pays = hits.filter((r) => r.pay > 0).map((r) => r.pay);
    const mid = median(pays);
    const early = hits.filter((r) => r.early).length;
    const segs = ORDER.filter((g) => counts[g])
      .map((g) => {
        const cls = g === "not_stated" ? "seg seg--ns" : `seg seg--${STEP[g]}`;
        return `<i class="${cls}" style="flex-grow:${((counts[g] / n) * 1000).toFixed(2)}" data-tip="${esc(`${LABEL[g]} · ${nf.format(counts[g])} roles · ${pct(counts[g] / n, 1)}`)}"></i>`;
      })
      .join("");
    // The most common exact titles among the matches.
    const byTitle = new Map();
    hits.forEach((r) => {
      const k = r.t.trim();
      const v = byTitle.get(k) || { n: 0, asks: 0 };
      v.n += 1;
      if (["2", "3", "4", "5+"].includes(r.g)) v.asks += 1;
      byTitle.set(k, v);
    });
    const top = [...byTitle.entries()].sort((a, b) => b[1].n - a[1].n || a[0].localeCompare(b[0])).slice(0, 8);
    const few = n < 20 ? `<p class="lk__note">Only ${nf.format(n)} role${n === 1 ? "" : "s"} match, so treat these shares as a rough read.</p>` : "";
    out.innerHTML = `
      <p class="lk__sum">${nf.format(n)} role${n === 1 ? "" : "s"} match “${esc(q.trim())}”${early ? `, ${nf.format(early)} with an early-career title` : ""}. <b>${pct(asks2)}</b> ask for two or more years and ${pct(none)} say no experience is needed.${mid ? ` The median posted midpoint is $${nf.format(Math.round(mid))}K across the ${nf.format(pays.length)} that post pay.` : ""}</p>
      <div class="lk__bar"><div class="dist__bar" role="img" aria-label="${esc(ORDER.map((g) => `${LABEL[g]} ${pct(counts[g] / n)}`).join("; "))}">${segs}</div></div>
      ${few}
      <ul class="lk__titles" aria-label="Most common matching titles">${top
        .map(([t, v]) => `<li><b>${esc(t)}</b><span>${nf.format(v.n)} role${v.n === 1 ? "" : "s"}</span><span>${v.asks ? `${nf.format(v.asks)} ask 2+` : "none ask 2+"}</span></li>`)
        .join("")}</ul>`;
  };

  let t = 0;
  const run = () => {
    clearTimeout(t);
    t = setTimeout(() => {
      const q = input.value;
      if (data) render(q);
      else {
        out.innerHTML = `<p class="lk__empty">Loading ${"the Index"}…</p>`;
        load().then(() => render(input.value), () => {});
      }
    }, 120);
  };
  input.addEventListener("input", run);
  input.addEventListener("focus", () => load().catch(() => {}), { once: true });
  $$(".lk__try").forEach((b) =>
    b.addEventListener("click", () => {
      input.value = b.textContent;
      input.focus();
      run();
    }),
  );
})();
