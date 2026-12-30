"""Compare taskpath with W3C's own answers, and with a page scanner."""
from __future__ import annotations

import html
import json
import re
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .browser import Browser
from .site import ROOT, ZIP, serve
from .walk import Walker, criteria, load_task, tour

PAGES = [f"{v}/{p}.html" for v in ("before", "after") for p in ("home", "news", "tickets", "survey")]
CHECKED = ("2.1.1", "2.1.2", "2.4.7", "3.2.1", "3.2.2")
ACT_RULES = {"80af7b": "Focusable element has no keyboard trap",
             "oj04fd": "Element in sequential focus order has visible focus"}
DATA = ROOT / "data"


def w3c_verdicts(report: str) -> dict[str, bool]:
    """Read pass (True) or fail (False) for each criterion from a W3C report page."""
    out = {}
    for row in re.findall(r'(?is)<tr class="criterion.*?</tr>', report):
        cells = [html.unescape(re.sub(r"<[^>]+>", " ", c)).strip() for c in re.findall(r"(?is)<t[dh]\b.*?</t[dh]>", row)]
        if len(cells) > 2 and cells[1] in CHECKED and cells[-1] in ("Pass", "Fail"):
            out[cells[1]] = cells[-1] == "Pass"
    return out


def tasks() -> list[dict]:
    return json.loads((ROOT / "examples" / "tasks.json").read_text())


def run_tasks(base: str, picture=None) -> dict:
    """Walk every task on both versions. Returns {(task id, version): Report}."""
    def one(job):
        raw, version = job
        with Browser(offline=True) as b:
            shot = (lambda w, i, r: picture(raw["id"], version, w, i, r)) if picture else None
            return (raw["id"], version), Walker(b).run(load_task(raw[version], base), shot)

    jobs = [(t, v) for t in tasks() for v in ("before", "after")]
    with ThreadPoolExecutor(4) as pool:
        return dict(pool.map(one, jobs))


def axe_scan(b: Browser) -> list[dict]:
    b.js((DATA / "axe.min.js").read_text() + ";0")
    return b.js("""axe.run(document, {resultTypes: ['violations']}).then(r => r.violations.map(v =>
        ({id: v.id, tags: v.tags.filter(t => /^wcag\\d{3,}$/.test(t)),
          nodes: v.nodes.map(n => n.html.slice(0, 200)), selectors: v.nodes.map(n => n.target.flat(9)[0])})))""")


def tag_to_criterion(tag: str) -> str:
    d = tag.removeprefix("wcag")
    return f"{d[0]}.{d[1]}.{d[2:]}"


def score(answers: list[tuple[bool, bool]]) -> dict[str, int]:
    """Pairs of (truly fails, reported as failing)."""
    return {"found": sum(t and p for t, p in answers), "missed": sum(t and not p for t, p in answers),
            "false_alarm": sum(p and not t for t, p in answers), "right_pass": sum(not t and not p for t, p in answers)}


def study_pages(base: str) -> dict:
    with zipfile.ZipFile(ZIP) as z:
        truth = {p: w3c_verdicts(z.read(p.replace("/", "/reports/")).decode("utf-8", "replace")) for p in PAGES}

    def one(page):
        with Browser(offline=True) as b:
            found = tour(Walker(b), base + page)
            b.goto(base + page)
            return page, found, axe_scan(b)

    rows, ours, axe = [], [], []
    with ThreadPoolExecutor(4) as pool:
        for page, found, scan in pool.map(one, PAGES):
            mine = criteria(found)
            theirs = {tag_to_criterion(t) for v in scan for t in v["tags"]}
            rows.append({"page": page, "w3c_fail": sorted(c for c in CHECKED if not truth[page][c]),
                         "taskpath_fail": sorted(mine), "axe_fail": sorted(theirs & set(CHECKED)),
                         "axe_all": {v["id"]: len(v["nodes"]) for v in scan},
                         "thrown": len(found["thrown"]), "stops": len(found["stops"]),
                         "unseen": [s["name"] for s in found["unseen"]], "early": len(found["early"])})
            for c in CHECKED:
                ours.append((not truth[page][c], c in mine))
                axe.append((not truth[page][c], c in theirs))
    return {"rows": rows, "taskpath": score(ours), "axe": score(axe)}


def study_act() -> dict:
    cases = json.loads((DATA / "act" / "cases.json").read_text())
    pages = {f"{c['testcaseId']}.html": (DATA / "act" / f"{c['testcaseId']}.html").read_bytes() for c in cases}
    assets = DATA / "act" / "assets"
    pages |= {f.relative_to(assets).as_posix(): f.read_bytes() for f in assets.rglob("*") if f.is_file()}
    rows = []
    with serve(pages) as base:
        def one(case):
            with Browser(offline=True) as b:
                w = Walker(b)
                found = tour(w, f"{base}{case['testcaseId']}.html")
                b.goto(f"{base}{case['testcaseId']}.html")
                return case, found, axe_scan(b)

        with ThreadPoolExecutor(4) as pool:
            for case, found, scan in pool.map(one, cases):
                trap = bool(found["trap"]) and not found["trap"]["exit"]
                said = trap if case["ruleId"] == "80af7b" else bool(found["unseen"] or found["thrown"])
                want = {"80af7b": "wcag212", "oj04fd": "wcag247"}[case["ruleId"]]
                rows.append({"rule": case["ruleId"], "case": case["testcaseTitle"], "url": case["url"],
                             "expected": case["expected"], "taskpath_fails_it": said, "trap": found["trap"],
                             "axe_fails_it": any(want in v["tags"] for v in scan)})
    out = {"rows": rows}
    for rule in ACT_RULES:
        mine = [r for r in rows if r["rule"] == rule]
        out[rule] = {who: score([(r["expected"] == "failed", r[f"{who}_fails_it"]) for r in mine])
                     for who in ("taskpath", "axe")}
    return out


def run() -> dict:
    with serve() as base:
        pages = study_pages(base)
        walks = {f"{t}/{v}": r.as_dict() for (t, v), r in run_tasks(base).items()}
    result = {"pages": pages, "tasks": walks, "act": study_act()}
    (ROOT / "study").mkdir(exist_ok=True)
    (ROOT / "study" / "results.json").write_text(json.dumps(result, indent=1) + "\n")
    return result
