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
      ' across full history. <a href="tesla-robotaxi-crash-rate.html">Monthly reports →</a> · <a href="expansion.html">City miles →</a>',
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
  put(
    "controls",
    controls
      .map(
        ([k, opts], i) =>
          `<fieldset><legend>${k}</legend>${opts.map((o, j) => `<label><input type="radio" name="g${i}" value="${j}" ${[0, 1, 0, 1][i] === j ? "checked" : ""}><span>${o}</span></label>`).join("")}</fieldset>`,
      )
      .join(""),
  );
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
      ? "Mismatched exposure. All history, including monitors, divided by a shorter unsupervised period. Sensitivity only."
      : m.first_month +
        " to " +
        m.end.slice(0, 7) +
        " · " +
        all.filter(
          (r) =>
            r.month >= m.first_month &&
            r.month <= m.end.slice(0, 7) &&
            r.monitor,
        ).length +
        " monitor reports excluded. Month-only dates make this an approximate match.";
    bars("scale", [
      ["Your model", cost, rate(cost)],
      ...refs.map(([k, v]) => [k, v, "$" + v.toFixed(3)]),
    ]);
    $("stress").textContent = usd(tail);
    $("shock").textContent = tail
      ? "This adds " + rate(tail / M) + " per mile."
      : "Just one $1 million settlement would add " +
        rate(1e6 / M) +
        " per mile.";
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
      `<small>Annual gross profit change / Cybercab</small><h2>${usd(profit)}</h2>At ${rate(cost)}/mi · ${rate(Math.abs(delta))} ${delta < 0 ? "above" : "below"} reference<div class="line">Fleet profit change <b>${usd(Math.round(profit * fleet))}</b></div><div class="line">Fleet revenue <b>${usd(Math.round(((fare * miles * paid) / 100) * fleet))}</b></div><div class="line">Operating margin Δ <b>${(((delta / fare) * 10000) / paid).toFixed(2)} pp</b></div>`,
    );
  }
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
    "The median Tesla speed was " +
    (speeds[Math.floor((speeds.length - 1) / 2)] +
      speeds[Math.floor(speeds.length / 2)]) /
      2 +
    " mph.";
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
          `<button data-key="${key}">${patterns[key]}<span class="${"ABDFG".includes(key) ? "orange" : ""}">${"<i></i>".repeat(n)}</span><b>${n}</b></button>`,
      )
      .join(""),
  );
  for (const [id, key, title] of [
    ["city", "city", "All cities"],
    ["vehicle", "model", "All models"],
    ["tier", "tier", "All tiers"],
    ["pattern", "pattern", "All patterns"],
  ]) {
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
    $("count").textContent =
      list.length +
      " of " +
      all.length +
      " reports · Gross estimates show low / base / high";
    put(
      "rows",
      list
        .map((r) => {
          const badges = [
            r.monitor ? "Monitor" : "",
            r.tow.includes("Yes") ? "Towed" : "",
            r.bag.includes("Yes") ? "Airbag" : "",
            r.injury.startsWith("Minor")
              ? "Injury alleged"
              : r.injury === "Unknown"
                ? "Injury unknown"
                : "",
            r.eligible ? "Recovery case" : "",
          ].filter(Boolean);
          return `<details><summary><strong>${esc(r.id)} · v${r.version}<br>${r.month}</strong><span>${esc(r.city)} · ${esc(r.model)}<br>${r.speed ?? "—"} mph</span><span>${patterns[r.pattern]}<br><small>${badges.join(" · ")}</small></span><b>${r.tier ? "T" + r.tier + " · " + usd(r.costs[1]) : "Pending"} ＋</b></summary>
 <div><strong>${esc(r.summary)}</strong><p>${r.costs ? "T" + r.propertyTier + " property + " + r.injuryCosts.map(usd).join(" / ") + " injury = " + r.costs.map(usd).join(" / ") : "Unpriced"}</p>
 <p>Tesla contact · ${esc(r.teslaContact.join(", "))}. Partner · ${esc(r.partner)} · ${esc(r.partnerContact.join(", ") || "—")}<br>Tow · ${esc(r.tow)}<br>Airbags · ${esc(r.bag)}<br>Highest injury alleged · ${esc(r.injury)}</p>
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
