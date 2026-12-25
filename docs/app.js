const $ = (id) => document.getElementById(id);
const num = (x) => x.toLocaleString("en-US");
const usd = (x) =>
  x.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  });
const rate = (x) => "$" + x.toFixed(4);
const esc = (x) =>
  String(x)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
const put = (id, html) => ($(id).innerHTML = html);
const patterns = {
  A: "Rear impact",
  B: "Reversing vehicle",
  C: "Fixed object or road",
  D: "Pedicab or scooter",
  E: "Animal or debris",
  F: "Sideswipe or chain crash",
  G: "Cross traffic",
  H: "Parked vehicle",
  "?": "Pending review",
};
const monthName = (m) =>
  new Date(m + "-01T00:00:00Z").toLocaleString("en-US", {
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
function bars(id, rows) {
  const max = Math.max(...rows.map((r) => r[1] + (r[3] || 0)));
  put(
    id,
    rows
      .map(
        ([name, value, label, start = 0]) =>
          `<div class="bar"><span>${esc(name)}</span><div><i style="width:${(value / max) * 100}%;margin-left:${(start / max) * 100}%"></i></div><b>${label}</b></div>`,
      )
      .join(""),
  );
}
async function read(file) {
  const r = await fetch(file);
  if (!r.ok) throw Error(file);
  return r.json();
}
async function main() {
  const {
    incidents: all,
    miles: m,
    ratio,
    pending,
    bands,
    timeline,
  } = await read("data/cost.json");
  const matched = all.filter((r) => r.matched);
  const M = m.total;
  const sample = `${matched.length} reports approximately match ${num(M)} autonomous miles, or ${num(Math.round(M / matched.length))} miles per report. Tesla covers ${m.start} through ${m.end}. NHTSA publishes months only, so some final-month reports may fall outside the period.`;
  function tally(key, rows = all) {
    const totals = new Map();
    for (const r of rows) totals.set(r[key], (totals.get(r[key]) || 0) + 1);
    return [...totals].sort();
  }
  if ($("cities")) {
    put(
      "cities",
      `<h2>${m.headline} reported miles</h2><p><a href="${m.source}">Tesla</a> · ${m.start} – ${m.end} · Last verified ${m.verified}</p><small>City / miles / all-time reports</small><div id="citybars"></div>`,
    );
    bars(
      "citybars",
      Object.entries(m.cities)
        .sort((a, b) => b[1] - a[1])
        .map(([c, n]) => [
          c,
          n,
          num(n) + " / " + all.filter((r) => r.city === c).length,
        ]),
    );
  }
  if ($("months")) {
    $("rate").textContent = sample;
    bars(
      "months",
      tally("month").map(([k, n]) => [k, n, n]),
    );
  }
  if ($("mpi")) {
    const d = await read("data.json");
    $("austin").textContent =
      d.incident_count +
      " unique Austin reports across an estimated " +
      num(d.summary.total_miles) +
      " miles through the last modeled date.";
    bars(
      "mpi",
      [
        ...new Map(
          d.incidents.map((r) => [
            r.incident_date.slice(0, 7),
            r.cumulative_mpi,
          ]),
        ),
      ].map(([k, v]) => [k, v, num(Math.round(v))]),
    );
  }
  if (!$("price")) return;
  $("window").textContent =
    sample + " Last verified " + m.verified + ". " + m.scope + ".";
  put(
    "safety",
    esc(
      tally("city")
        .map(([c, n]) => c + " " + n)
        .join(" · "),
    ) +
      " · " +
      esc(
        tally("model")
          .map(([c, n]) => c + " " + n)
          .join(" · "),
      ) +
      ' across full history. <a href="tesla-robotaxi-crash-rate.html">Monthly reports</a> · <a href="expansion.html">City miles</a>',
  );
  if (pending.length)
    $("pending").textContent =
      pending.length +
      " reports await review. Costs exclude these reports and may understate losses.";
  put(
    "bands",
    Object.entries(bands)
      .map(
        ([t, v]) =>
          `<div class="line"><strong>T${t} · ${["", "Object ≤5 mph, pedicab or scooter", "Other drivable contact", "Tow, multi-area debris or multi-car damage", "Airbag in either vehicle"][t]}</strong><span>${v.map(usd).join(" / ")}</span></div>`,
      )
      .join(""),
  );
  const refs = [
    ["AAA", 2098 / 15000],
    ["ARK*", 0.01],
    ["UBS*", 0.15],
    ["Morgan Stanley*", 0.3],
  ];
  put(
    "compare",
    refs
      .map(
        ([k, v]) => `<option value="${v}">${k} · $${v.toFixed(3)}/mi</option>`,
      )
      .join(""),
  );
  const controls = [
    ["Scope", ["Unsupervised", "All ADS"]],
    ["Severity", ["Low", "Base", "High"]],
    ["Recovery", ["0%", "50%", "100%"]],
    ["Expense load", ["Pure loss", "1.49×"]],
  ];
  const inputs = [...document.querySelectorAll("input[type=range],#compare")];
  const params = new URLSearchParams(location.search);
  controls.forEach(([k, opts], i) => {
    const j = opts.indexOf(params.get(k));
    if (j >= 0)
      document.querySelectorAll("[name=g" + i + "]")[j].checked = true;
  });
  for (const e of inputs) {
    if (!params.has(e.id)) continue;
    const value = params.get(e.id);
    if (e.type === "range" || refs.some(([, v]) => String(v) === value))
      e.value = value;
  }
  const compact = matchMedia("(max-width: 640px)");
  function drawTrend(full, band, rec, loaded) {
    const months = full
      ? timeline.months
      : timeline.months.filter((t) => t.unsupervisedMiles > 0);
    let cumCost = 0,
      cumMiles = 0;
    const trend = months.map((t) => {
      const rows = all.filter(
        (r) => r.month === t.month && r.costs && (full || r.matched),
      );
      const gross = rows.reduce((a, r) => a + r.costs[band], 0);
      const eligible = rows
        .filter((r) => r.eligible)
        .reduce((a, r) => a + r.costs[band], 0);
      const net = gross - (eligible * rec) / 2;
      const cost = loaded ? net / ratio : net;
      const miles = full ? t.austinModeledMiles : t.unsupervisedMiles;
      cumCost += cost;
      cumMiles += miles;
      return {
        month: t.month,
        reports: rows.length,
        miles,
        monthly: miles ? cost / miles : 0,
        cumulative: cumMiles ? cumCost / cumMiles : 0,
      };
    });
    const narrow = compact.matches;
    const W = narrow ? 420 : 1000,
      H = narrow ? 300 : 360,
      L = narrow ? 62 : 78,
      R = narrow ? 12 : 24,
      T = 42,
      B = 46;
    const top = Math.max(
      0.01,
      ...trend.map((d) => Math.max(d.monthly, d.cumulative)),
    );
    const step = [0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5, 1, 2].find(
      (s) => top / s <= 5,
    );
    const ymax = Math.ceil(top / step) * step;
    const n = trend.length;
    const bw = (W - L - R) / n;
    const x = (i) => L + bw * (i + 0.5);
    const y = (v) => T + (H - T - B) * (1 - v / ymax);
    let svg = "";
    for (let v = 0; v <= ymax + 1e-9; v += step) {
      svg += `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="axis" x="${L - 10}" y="${y(v) + 4}" text-anchor="end">$${v.toFixed(2)}</text>`;
    }
    const stride = narrow ? (full ? 4 : 2) : (full ? 2 : 1);
    let lastYear;
    trend.forEach((d, i) => {
      const h = y(0) - y(d.monthly);
      svg += `<rect class="month" x="${x(i) - bw * 0.3}" y="${y(d.monthly)}" width="${bw * 0.6}" height="${Math.max(0, h)}"><title>${monthName(d.month)}: monthly ${rate(d.monthly)}/mi, cumulative ${rate(d.cumulative)}/mi, ${d.reports} reports, ${num(Math.round(d.miles))} miles</title></rect>`;
      // Keep year boundaries legible even with 18 months on a phone.
      if (i === n - 1 || (i % stride === 0 && n - i > stride)) {
        const label = monthName(d.month).slice(0, 3);
        const year = d.month.slice(2, 4);
        svg += `<text class="axis" x="${x(i)}" y="${H - B + 25}" text-anchor="middle">${label}${year !== lastYear ? " ’" + year : ""}</text>`;
        lastYear = year;
      }
    });
    svg += `<polyline class="cumul" points="${trend.map((d, i) => `${x(i)},${y(d.cumulative)}`).join(" ")}"/>`;
    trend.forEach((d, i) => {
      svg += `<circle class="cumul-dot" cx="${x(i)}" cy="${y(d.cumulative)}" r="4"><title>${monthName(d.month)}: cumulative ${rate(d.cumulative)}/mi</title></circle>`;
    });
    if (!full) {
      for (const ms of timeline.milestones) {
        const i = trend.findIndex((d) => d.month === ms.date.slice(0, 7));
        if (i < 0) continue;
        const day = Number(ms.date.slice(8));
        const dim = new Date(Date.UTC(+ms.date.slice(0, 4), +ms.date.slice(5, 7), 0)).getUTCDate();
        const mx = L + bw * (i + (day - 0.5) / dim);
        const end = ms.date === m.end;
        const label = monthName(trend[i].month).slice(0, 3) + " " + day;
        svg += `<line class="mark" x1="${mx}" x2="${mx}" y1="${T - 6}" y2="${y(0)}"/><text class="axis" x="${mx}" y="${T - 16}" text-anchor="${end ? "end" : "start"}">${ms.label} · ${label}</text>`;
      }
    }
    const chart = $("chart");
    chart.innerHTML = `<svg viewBox="0 0 ${W} ${H}" aria-hidden="true">${svg}</svg>`;
    const dots = chart.querySelectorAll(".cumul-dot");
    let selected;
    function inspect(i) {
      if (selected === i) return;
      dots[selected]?.classList.remove("selected");
      selected = i;
      dots[i].classList.add("selected");
      const d = trend[i];
      const exposure = `${d.reports} report${d.reports === 1 ? "" : "s"} · ${num(Math.round(d.miles))} miles`;
      $("trend-period").textContent = monthName(d.month);
      $("cumulative").textContent = rate(d.cumulative) + "/mi";
      $("monthly").textContent = rate(d.monthly) + "/mi";
      $("exposure").textContent = exposure;
      chart.setAttribute("aria-valuenow", i + 1);
      chart.setAttribute("aria-valuetext", `${monthName(d.month)}, cumulative ${rate(d.cumulative)}/mi, monthly ${rate(d.monthly)}/mi, ${exposure}`);
    }
    chart.setAttribute("aria-valuemax", n);
    chart.onpointerdown = chart.onpointermove = (event) => {
      const box = chart.getBoundingClientRect();
      const pos = (event.clientX - box.left) * W / box.width;
      inspect(Math.min(n - 1, Math.max(0, Math.floor((pos - L) / bw))));
    };
    chart.onpointerleave = (event) => {
      if (event.pointerType === "mouse") inspect(n - 1);
    };
    chart.onkeydown = (event) => {
      const next = {
        ArrowLeft: selected - 1, ArrowRight: selected + 1,
        ArrowDown: selected - 1, ArrowUp: selected + 1,
        Home: 0, End: n - 1,
      }[event.key];
      if (next === undefined) return;
      event.preventDefault();
      inspect(Math.max(0, Math.min(n - 1, next)));
    };
    inspect(n - 1);
    const millions = (miles) => (miles / 1e6).toFixed(2) + "M";
    const shortDate = (iso) => monthName(iso.slice(0, 7)).slice(0, 3) + " " + Number(iso.slice(8));
    $("attribution").hidden = full;
    $("trend-method").textContent = full
      ? `All ADS includes reports from every city and cars with monitors. The chart uses Austin fleet estimates (${timeline.dailyMilesPerVehicle} miles per car-day, excluding stoppages), which can inflate the rate. The headline uses Tesla’s unsupervised miles. November 2026 filings are incomplete.`
      : `The headline uses Tesla’s ${shortDate(m.end)} cutoff (${millions(M)} miles). The chart pairs October reports with the full month (${millions(cumMiles)} cumulative miles through ${shortDate(timeline.completeThrough)}, ${rate(trend[n - 1].cumulative)}/mi). November 2026 filings lag by about a month.`;
  }
  function calculate() {
    const [full, band, rec, loaded] = controls.map(
      (_, i) => +document.querySelector("input[name=g" + i + "]:checked").value,
    );
    const link = new URL(location.pathname, location.origin);
    controls.forEach(([k, opts], i) =>
      link.searchParams.set(k, opts[[full, band, rec, loaded][i]]),
    );
    for (const e of inputs) link.searchParams.set(e.id, e.value);
    $("share").href = link.href;
    const rows = (full ? all : matched).filter((r) => r.tier);
    const sum = (rs) => rs.reduce((a, r) => a + r.costs[band], 0);
    const gross = sum(rows),
      recovered = (sum(rows.filter((r) => r.eligible)) * rec) / 2;
    const net = gross - recovered,
      expense = loaded ? net / ratio - net : 0;
    const tail = [0, 250000, 1000000, 5000000][+$("tail").value];
    const total = net + expense + tail,
      cost = total / M;
    $("price").textContent = rate(cost);
    $("kind").textContent =
      "Modeled " +
      (loaded ? "insurance cost" : "pure loss") +
      (tail ? " + stress" : "");
    $("sample").textContent =
      rows.length + " priced reports / " + num(M) + " miles";
    $("warning").textContent = full
      ? "Mismatched exposure. All reports, including monitors, divided by a shorter period of unsupervised miles."
      : `${monthName(m.first_month).slice(0, 3)}–${monthName(m.end.slice(0, 7))} · ${all.filter(
          (r) => r.month >= m.first_month && r.month <= m.end.slice(0, 7) && r.monitor,
        ).length} monitor reports excluded. NHTSA gives only the month, so dates may overlap the cutoff.`;
    bars("scale", [
      ["Your model", cost, rate(cost)],
      ...refs.map(([k, v]) => [k, v, "$" + v.toFixed(3)]),
    ]);
    $("stress").textContent = usd(tail);
    $("shock").textContent = tail
      ? "Adds " + rate(tail / M) + " per mile."
      : "A $1 million settlement would add " + rate(1e6 / M) + " per mile.";
    bars(
      "waterfall",
      [
        ["Gross damage", gross],
        ["Recovery", recovered, net],
        ["Expenses", expense, net],
        ["Settlement", tail, net + expense],
        ["Final cost", total],
      ].map(([k, n, s]) => [
        k,
        n,
        (k === "Recovery" && n ? "−" : "") + rate(n / M),
        s,
      ]),
    );
    $("formula").textContent =
      usd(total) + " ÷ " + num(M) + " miles = " + rate(cost) + "/mi";
    const [fare, miles, paid, fleet] = ["fare", "miles", "paid", "fleet"].map(
      (id) => +$(id).value,
    );
    document
      .querySelectorAll("#dials b")
      .forEach(
        (b, i) =>
          (b.textContent = [usd(fare), num(miles), paid + "%", num(fleet)][i]),
      );
    const delta = +$("compare").value - cost,
      profit = miles * delta;
    put(
      "results",
      `<small>Annual gross profit change per Cybercab</small><h2>${usd(profit).replace("-", "−")}</h2><span>At ${rate(cost)}/mi · ${rate(Math.abs(delta))} ${delta < 0 ? "above" : "below"} reference</span><div class="line">Fleet profit change <b>${usd(Math.round(profit * fleet)).replace("-", "−")}</b></div><div class="line">Fleet revenue <b>${usd(Math.round(((fare * miles * paid) / 100) * fleet))}</b></div><div class="line">Operating margin change <b>${(((delta / fare) * 10000) / paid).toFixed(2).replace("-", "−")} pp</b></div>`,
    );
    drawTrend(full, band, rec, loaded);
  }
  compact.addEventListener("change", calculate);
  for (const id of ["controls", "tail", "dials"]) $(id).oninput = calculate;
  $("reset").onclick = () => {
    document
      .querySelectorAll("input[type=radio]")
      .forEach((e) => (e.checked = e.defaultChecked));
    document
      .querySelectorAll("input[type=range]")
      .forEach((e) => (e.value = e.defaultValue));
    $("compare").selectedIndex = 0;
    calculate();
  };
  calculate();

  const speeds = all
    .map((r) => r.speed)
    .filter((x) => x !== null)
    .sort((a, b) => a - b);
  $("median").textContent =
    "Median Tesla speed before impact: " +
    (speeds[Math.floor((speeds.length - 1) / 2)] +
      speeds[Math.floor(speeds.length / 2)]) /
      2 +
    " mph";
  $("physics").textContent =
    "In " +
    all.filter((r) => r.eligible).length +
    " of " +
    all.length +
    " reports, another road user appears to have struck a stopped or slow Tesla.";
  put(
    "patterns",
    tally("pattern")
      .sort((a, b) => b[1] - a[1])
      .map(
        ([key, n]) =>
          `<button data-key="${key}">${patterns[key]}<span class="${"ABDFG".includes(key) ? "eligible" : ""}">${"<i></i>".repeat(n)}</span><b>${n}</b></button>`,
      )
      .join(""),
  );
  for (const [id, key, title] of [
    ["city", "city", "All cities"],
    ["vehicle", "model", "All models"],
    ["tier", "tier", "All tiers"],
    ["pattern", "pattern", "All patterns"],
  ]) {
    $(id).length = 0;
    $(id).add(new Option(title, ""));
    for (const [k] of tally(key))
      $(id).add(
        new Option(
          id === "pattern" ? patterns[k] : id === "tier" ? "T" + k : k,
          k,
        ),
      );
  }
  function ledger() {
    const term = $("query").value.toLowerCase().trim();
    const list = all.filter(
      (r) =>
        (!$("subset").selectedIndex || r.matched) &&
        ["city", "tier", "pattern", "vehicle"].every(
          (k) =>
            !$(k).value ||
            $(k).value === String(r[k === "vehicle" ? "model" : k]),
        ) &&
        [r.id, r.summary, r.narrative, r.partner, r.injury]
          .join(" ")
          .toLowerCase()
          .includes(term),
    );
    $("count").textContent = list.length + " of " + all.length + " reports";
    put(
      "rows",
      list
        .map((r) => {
          const flags = [
            r.monitor ? "Monitor" : "",
            r.injury === "Minor W/ Hospitalization" ? "Hospitalization" : "",
            r.tier ? "" : "Pending",
          ].filter(Boolean);
          return `<details><summary><strong>${esc(r.id)}<br><span class="muted">${r.month}</span></strong><span>${esc(r.city)} · ${esc(r.model)}</span><span>${patterns[r.pattern]}${flags.length ? `<br><span class="flag">${flags.join(" · ")}</span>` : ""}</span><b>${r.tier ? "T" + r.tier + " · " + usd(r.costs[1]) : "Pending"}</b><span class="chev" aria-hidden="true">›</span></summary>
 <div><strong>${esc(r.summary)}</strong><p>${r.costs ? "T" + r.propertyTier + " property + " + r.injuryCosts.map(usd).join(" / ") + " injury = " + r.costs.map(usd).join(" / ") : "Unpriced"}</p>
 <p>Report version ${r.version} · Tesla speed ${r.speed ?? "—"} mph<br>Tesla contact · ${esc(r.teslaContact.join(", "))}. Partner · ${esc(r.partner)} · ${esc(r.partnerContact.join(", ") || "—")}<br>Tow · ${esc(r.tow)}<br>Airbags · ${esc(r.bag)}<br>Highest injury alleged · ${esc(r.injury)}</p>
 ${r.id === "13781-17554" ? "The narrative mentions Cybercab. We use the structured Model Y field." : ""}
 <p><small>NHTSA narrative · verbatim</small></p><blockquote>${esc(r.narrative)}</blockquote></div></details>`;
        })
        .join(""),
    );
  }
  $("filters").oninput = ledger;
  $("clear").onclick = () => {
    $("query").value = "";
    document
      .querySelectorAll("#filters select")
      .forEach((s) => (s.selectedIndex = 0));
    ledger();
  };
  $("patterns").onclick = (e) => {
    const b = e.target.closest("button");
    if (b) {
      $("clear").click();
      $("pattern").value = b.dataset.key;
      ledger();
      $("ledger").scrollIntoView();
    }
  };
  ledger();
}
main().catch((e) => {
  document
    .querySelector("main")
    .prepend("Data unavailable. Reload to try again.");
  console.error(e);
});
