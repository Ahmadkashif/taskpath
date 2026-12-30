from __future__ import annotations

import argparse
import json
import sys

from .browser import Browser, BrowserError
from .walk import TaskError, Walker, criteria, load_task, tour


def show(report) -> int:
    print(report.task)
    if not report.mouse_ok:
        print(f"  The mouse could not do step {report.mouse_stopped_at} either. Check the task file or the site first.")
        return 2
    for i, s in enumerate(report.steps, 1):
        print(f"  {i}. {s.status.upper():8}{s.say}  [{s.control}, Tab x{s.tabs}]")
        for line in s.explain():
            print(f"       {line}")
        if s.criteria:
            print(f"       WCAG {', '.join(s.criteria)}   {s.selector}")
    at = report.blocked_at
    print(f"  Keyboard stops at step {at} of {len(report.steps)}." if at else "  A keyboard user can finish.")
    return 1 if at else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="taskpath", description="Find the step where a keyboard user is locked out of a task.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo", help="walk four tasks on W3C's demo site and write demo/index.html")
    r = sub.add_parser("run", help="walk one task file")
    r.add_argument("task")
    r.add_argument("--json", action="store_true")
    t = sub.add_parser("tour", help="press Tab once through a page and list focus problems")
    t.add_argument("url")
    t.add_argument("--json", action="store_true")
    sub.add_parser("study", help="compare with W3C's answers (needs scripts/fetch.py first)")
    a = p.parse_args(argv)
    try:
        if a.cmd == "demo":
            from .demo import run
            return run()
        if a.cmd == "study":
            from .study import run
            result = run()
            print(json.dumps({"demo site": {k: result["pages"][k] for k in ("taskpath", "axe")},
                              "test cases": {k: v for k, v in result["act"].items() if k != "rows"}}, indent=1))
            return 0
        if a.cmd == "run":
            with open(a.task) as f:
                task = load_task(json.load(f))
            with Browser() as b:
                report = Walker(b).run(task)
            if a.json:
                print(json.dumps(report.as_dict(), indent=1))
                return 2 if not report.mouse_ok else 1 if report.blocked_at else 0
            return show(report)
        with Browser() as b:
            found = tour(Walker(b), a.url)
        bad = sorted(criteria(found))
        if a.json:
            print(json.dumps(found | {"criteria": bad}, indent=1))
        else:
            print(f"{len(found['stops'])} Tab stops")
            for key, text in (("thrown", "drops focus"), ("unseen", "focus not visible"), ("early", "acts on the first arrow key")):
                for s in found[key]:
                    print(f"  {text}: {s['tag']} {s['name']!r}")
            if found["trap"]:
                print("  keyboard trap" + (f", the page says {found['trap']['exit']} gets out" if found["trap"]["exit"] else ""))
            print(f"Fails WCAG {', '.join(bad)}" if bad else "No focus problem found")
        return 1 if bad else 0
    except (TaskError, BrowserError, OSError, json.JSONDecodeError) as err:
        print(f"taskpath: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
