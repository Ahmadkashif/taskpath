"""Walk four tasks on W3C's demo site and write one self-contained page."""
from __future__ import annotations

import base64
import json
import time
from html import escape as esc
from itertools import groupby
from pathlib import Path

from .browser import Browser
from .site import ROOT, serve
from .study import run_tasks, tasks
from .walk import Report, StepResult, Walker, load_task

LABEL = {"ok": "Done", "hard": "Done, with trouble", "blocked": "Blocked here"}
SIDE = {"before": "Inaccessible version", "after": "Accessible version"}


def key_groups(step: StepResult) -> list[tuple[str, int]]:
    keys = [k.replace("Arrow", "Arrow ") for k in step.keys]
    return ([("Tab", step.tabs)] if step.tabs else []) + [(k, len(list(g))) for k, g in groupby(keys)]


def caps(step: StepResult) -> str:
    out = []
    for key, n in key_groups(step):
        body = f"<q>{esc(key[6:-1])}</q>" if key.startswith("type ") else f"<kbd>{esc(key)}</kbd>"
        out.append(f"<span class=k>{body}{f'<i>×{n}</i>' if n > 1 else ''}</span>")
    return "".join(out)


def lane(report: Report, version: str) -> str:
    rows, blocked, told = [], False, False
    for step in report.steps:
        why = "".join(f"<p>{esc(line)}</p>" for line in step.explain())
        wcag = f"<p class=sc>WCAG {', '.join(step.criteria)}</p>" if step.criteria else ""
        note = "<p class=note>We did that step by mouse, to test the rest by keyboard:</p>" if blocked and not told else ""
        told = told or blocked
        rows.append(f"<li class='{step.status}{' after' if blocked else ''}'>{note}<div class=say><b>{esc(step.say)}</b>"
                    f"<span class=st>{LABEL[step.status]}</span></div><div class=keys>{caps(step)}</div>{why}{wcag}</li>")
        blocked = blocked or step.status == "blocked"
    at = report.blocked_at
    verdict = f"Keyboard stops at step {at} of {len(report.steps)}" if at else "Keyboard can finish"
    return (f"<section class='lane {'stop' if at else 'go'}'><h3>{SIDE[version]}</h3><p class=verdict>{verdict}</p>"
            f"<ol>{''.join(rows)}</ol></section>")


def close_up(base: str, raw: dict, version: str) -> str:
    """Tab to the first control of a task and photograph the area around it."""
    task = load_task(raw[version], base)
    sel = task.steps[0].target[0]
    with Browser(offline=True) as b:
        w = Walker(b)
        b.goto(task.start)
        w.reach(sel, StepResult(""))
        x, y, wide, high = w.tp(f"box({json.dumps(sel)}, 0)")
        return base64.b64encode(b.screenshot([max(0, x - 30), max(0, y - 130), 460, 250])).decode()


CSS = """
:root{--ink:#22252b;--soft:#5d6470;--key:#fff;--edge:#b9bec8;--bg:#e4e6ea;--go:#0b6b58;--stop:#b3261e;--warn:#7a4d00}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 "Segoe UI",system-ui,sans-serif}
main{max-width:1060px;margin:auto;padding:36px 20px 60px}
h1{font-size:clamp(28px,5vw,44px);line-height:1.12;margin:0 0 12px;max-width:20ch;letter-spacing:-.02em}
.lead{max-width:62ch;margin:0 0 26px;font-size:18px}h2{font-size:23px;margin:46px 0 4px}h2+p{margin:0 0 14px;color:var(--soft);max-width:66ch}
kbd{font:600 13px/1 ui-monospace,Menlo,Consolas,monospace;background:var(--key);border:1px solid var(--edge);border-bottom-width:3px;border-radius:5px;padding:5px 8px;display:inline-block;white-space:nowrap}
.k{display:inline-flex;align-items:center;gap:4px;margin:3px 8px 3px 0}.k i{font-style:normal;font-size:14px;color:var(--soft)}
q{font:13px ui-monospace,Menlo,Consolas,monospace;overflow-wrap:anywhere}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:18px}.pair>*{min-width:0}
figure{margin:0}figure img{width:100%;display:block;border:1px solid var(--edge);border-radius:4px}figcaption{padding-top:8px}
.lane h3{margin:0;font-size:15px;color:var(--soft);font-weight:600}.verdict{margin:0 0 12px;font-size:19px;font-weight:700}
.stop .verdict{color:var(--stop)}.go .verdict{color:var(--go)}
ol{list-style:none;margin:0;padding:0 0 0 26px;position:relative}
li{position:relative;padding:0 0 18px}li:before{content:"";position:absolute;left:-26px;top:5px;width:14px;height:14px;border-radius:50%;background:var(--go);z-index:1}
li:after{content:"";position:absolute;left:-20px;top:12px;bottom:-12px;width:2px;background:var(--go)}li:last-child:after{display:none}
li.hard:before{background:var(--warn)}li.blocked:before{background:var(--stop);border-radius:2px}
li.blocked:after,li.after:after{background:none;border-left:2px dashed var(--edge)}
.say{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap}.st{font-size:14px;color:var(--go)}
.hard .st{color:var(--warn)}.blocked .st{color:var(--stop);font-weight:700}
li p{margin:4px 0 0;font-size:15px}li p.note{margin:0 0 12px;color:var(--soft);font-size:14px}li p.sc{color:var(--soft);font-size:14px}
.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;max-width:760px}th,td{text-align:left;padding:9px 14px 9px 0;border-bottom:1px solid var(--edge)}
td:not(:first-child),th:not(:first-child){text-align:right;font-variant-numeric:tabular-nums}
footer{margin-top:44px;font-size:14px;color:var(--soft);max-width:78ch}a{color:inherit}
@media(max-width:700px){.pair{grid-template-columns:1fr}.pair.shots{gap:24px}}
"""


def page(reports: dict, study: dict, shots: dict) -> str:
    blocks = []
    for raw in sorted(tasks(), key=lambda t: t["id"] != "survey"):
        lanes = "".join(lane(reports[raw["id"], v], v) for v in ("before", "after"))
        blocks.append(f"<h2>{esc(raw['name'])}</h2><div class=pair style='margin-top:14px'>{lanes}</div>")
    p, act = study["pages"], study["act"]

    def row(label: str, ours: dict, axe: dict) -> str:
        fails, fine = ours["found"] + ours["missed"], ours["false_alarm"] + ours["right_pass"]
        return (f"<tr><td>{label}</td><td>{ours['found']} of {fails}</td><td>{ours['false_alarm']} of {fine}</td>"
                f"<td>{axe['found']} of {fails}</td><td>{axe['false_alarm']} of {fine}</td></tr>")

    table = (row("This demo site, 5 keyboard rules on 8 pages", p["taskpath"], p["axe"])
             + row("W3C test cases: keyboard traps", act["80af7b"]["taskpath"], act["80af7b"]["axe"])
             + row("W3C test cases: visible focus", act["oj04fd"]["taskpath"], act["oj04fd"]["axe"]))
    survey = [reports["survey", v] for v in ("before", "after")]
    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>taskpath: where the keyboard stops</title><style>{CSS}</style><main>
<h1>The survey works. You just can't get to it.</h1>
<p class=lead>taskpath does a real task twice in a real browser: once with the mouse, once with only the keyboard. Then it names the step where the keyboard fails. Here it walks W3C's demo site, which has an inaccessible and an accessible version.</p>
<div class="pair shots">
<figure><img alt="The inaccessible menu. No item is highlighted after Tab reaches Survey." src="data:image/jpeg;base64,{shots['before']}"><figcaption><b>Inaccessible.</b> Tab has just reached Survey, {survey[0].steps[0].tabs} presses in. The page dropped the focus, so nothing is marked and Enter does nothing.</figcaption></figure>
<figure><img alt="The accessible menu. The Survey item is highlighted." src="data:image/jpeg;base64,{shots['after']}"><figcaption><b>Accessible.</b> Tab has just reached Survey, {survey[1].steps[0].tabs} presses in. The item is marked, and Enter opens it.</figcaption></figure></div>
{''.join(blocks)}
<h2>Does it agree with W3C?</h2><p>Compared with W3C's published answers. axe-core is a well-known page scanner. It reads a page without pressing keys, so these problems are outside what it looks for. We built the tool against this demo site, so only the last two rows are a fair test.</p>
<div class=wrap><table><tr><th></th><th>taskpath: failures found</th><th>False alarms</th><th>axe-core: failures found</th><th>False alarms</th></tr>{table}</table></div>
<footer>Key counts include the demo's own header links. In long lists the tool only uses arrow keys, while a person could type the first letters. This is a simulation with Tab, arrows, Enter and Space in headless Chrome. It does not test screen readers, and it does not replace a test with disabled people. No language model is used.<br><br>
Site shown: <a href="https://www.w3.org/WAI/demos/bad/">Before and After Demonstration</a>. Copyright © 2012 W3C (MIT, ERCIM, Keio), All Rights Reserved. W3C did not make or endorse this tool.</footer></main></html>"""


def run(out: Path | None = None) -> int:
    out = out or ROOT / "demo" / "index.html"
    began = time.monotonic()
    survey = next(t for t in tasks() if t["id"] == "survey")
    with serve() as base:
        reports = run_tasks(base)
        shots = {v: close_up(base, survey, v) for v in ("before", "after")}
    study = json.loads((ROOT / "study" / "results.json").read_text())
    for (name, version), r in reports.items():
        at = r.blocked_at
        first = r.steps[at - 1] if at else None
        print(f"{name:8} {version:7}", f"BLOCKED at step {at} of {len(r.steps)}: {first.say}. {first.explain()[0]}" if at
              else f"finished, {sum(s.status == 'hard' for s in r.steps)} step(s) with trouble")
    out.parent.mkdir(exist_ok=True)
    out.write_text(page(reports, study, shots))
    print(f"Wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out} in {time.monotonic() - began:.0f} s")
    return 0
