"""Run with Chrome installed and docs served on 127.0.0.1:8317."""

import xml.etree.ElementTree as ET
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

base = "http://127.0.0.1:8317"
routes = [
    urlparse(e.text).path for e in ET.parse("docs/sitemap.xml").findall(".//{*}loc")
]
assert len(set(routes)) == 11
with sync_playwright() as pw:
    b = pw.chromium.launch(channel="chrome")
    for w, h in [(1440, 900), (390, 844)]:
        p = b.new_page(viewport=dict(width=w, height=h))
        p.add_init_script("""
            window.shifts = [];
            new PerformanceObserver(list => {
              for (const entry of list.getEntries()) {
                if (!entry.hadRecentInput) window.shifts.push({
                  value: entry.value,
                  nodes: entry.sources.map(s => s.node?.id || s.node?.nodeName)
                });
              }
            }).observe({type: "layout-shift", buffered: true});
        """)

        def check_layout():
            p.evaluate("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done())))")
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"), p.url
            shifts = p.evaluate("window.shifts")
            assert not shifts, (p.url, shifts)
            assert not errors, errors

        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        p.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
        for route in reversed(routes):
            assert p.goto(base + route, wait_until="networkidle").status == 200
            check_layout()
            p.screenshot(path=f"/tmp/rt-{w}-{route[1:] or 'home'}.png", full_page=True)

        def value(id):
            return p.locator("#" + id).inner_text()

        def slider(id, v):
            p.locator("#" + id).evaluate(
                '(e,v)=>{e.value=v;e.dispatchEvent(new Event("input",{bubbles:true}))}',
                v,
            )

        def choose(i, j):
            p.locator(f'[name=g{i}][value="{j}"] + span').click()

        assert value("price") == "$0.1706"
        assert p.locator("details").count() == 66
        assert p.locator(".month").count() == 10
        assert value("trend-period") == "Oct 2026"
        assert value("cumulative") == "$0.1095/mi"
        assert value("monthly") == "$0.1201/mi"
        assert value("exposure") == "21 reports · 2,574,020 miles"
        assert "November 2026" in value("trend-note")
        p.locator("#chart").press("ArrowLeft")
        assert value("trend-period") == "Sep 2026"
        p.locator("#chart").press("End")
        assert value("trend-period") == "Oct 2026"
        check_layout()
        choose(0, 1)
        assert p.locator(".month").count() == 18
        assert value("trend-period") == "Nov 2026"
        assert "Mismatched" in value("warning")
        choose(0, 0)
        assert value("cumulative") == "$0.1095/mi"
        check_layout()
        for j in (0, 2, 1):
            choose(1, j)
            assert (
                value("price") == f"${[227728.25,356319.5,537914][j]/.671/3112541:.4f}"
            )
        for j in (2, 1, 0):
            choose(2, j)
            assert value("price") == f"${(356319.5-276014*j/2)/.671/3112541:.4f}"
        choose(3, 0)
        for j, n in enumerate([0, 250000, 1000000, 5000000]):
            slider("tail", j)
            assert value("price") == f"${(356319.5+n)/3112541:.4f}"
        for id, v in [("fare", 2), ("miles", 100000), ("paid", 100), ("fleet", 100000)]:
            slider(id, v)
        p.select_option("#compare", index=2)
        assert "$20,000,000,000" in value("results")
        check_layout()
        link = p.locator("#share").get_attribute("href")
        p.goto(link, wait_until="networkidle")
        check_layout()
        assert "$20,000,000,000" in value("results")
        assert value("price") == f"${5356319.5/3112541:.4f}"
        p.click("#reset")
        assert value("price") == "$0.1706"
        p.click("[data-key=A]")
        assert p.locator("details").count() == 17
        p.click("#clear")
        for id, v, n in [
            ("city", "Austin", 50),
            ("vehicle", "Cybercab", 15),
            ("tier", "5", 4),
            ("subset", "Safety window", 45),
        ]:
            p.select_option("#" + id, v)
            assert p.locator("details").count() == n, id
            p.click("#clear")
        p.fill("#query", "11375")
        p.click("summary")
        assert "Minor W/ Hospitalization" in value("rows")
        assert p.locator("details[open]").count() == 1
        p.locator("summary").press("Enter")
        assert not p.locator("details[open]").count()
        check_layout()
        print(f"{w}×{h}: {len(routes)} routes and interactions passed, CLS = 0")
    b.close()
