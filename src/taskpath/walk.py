"""Walk a task with real key presses and name the step where the keyboard stops working."""
from __future__ import annotations

import json
import re
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from importlib.resources import files

from .browser import KEYS, Browser

PROBE = (files("taskpath") / "probe.js").read_text()
MAX_STOPS = 400
# Going backwards, Chrome can wrap to the last control without a pause in between.
# So one repeat proves nothing. Three visits with no way out do.
STUCK = 3
SETTLE = 0.03  # scripts that pull focus back often wait a few milliseconds
DOES = ("press", "check", "choose", "type")

# reason: (what a person experiences, WCAG success criteria)
REASONS = {
    "thrown": ("The page drops keyboard focus the moment it arrives, so Enter does nothing.", ["2.1.1", "2.4.7", "3.2.1"]),
    "skipped": ("Tab never stops on it, in either direction.", ["2.1.1"]),
    "trap": ("Focus gets stuck in another part of the page and cannot get out.", ["2.1.2"]),
    "dead": ("Focus arrives, but Enter and Space do nothing.", ["2.1.1"]),
}
WARNINGS = {
    "unseen": ("Nothing on screen shows that it has focus.", ["2.4.7"]),
    "early": ("The first arrow key acts at once, before you reach your choice. "
              "It only works if you open the list first.", ["3.2.2"]),
    "order": ("It comes before the last step in the Tab order, so you must go all the way round the page or back up.",
              ["2.4.3"]),
    "backwards": ("Tab gets stuck before it. Only Shift+Tab gets there.", ["2.4.3"]),
}


class TaskError(ValueError):
    pass


@dataclass
class Step:
    say: str
    do: str
    target: list[str]
    value: str = ""
    expect: dict = field(default_factory=dict)


@dataclass
class Task:
    name: str
    start: str
    steps: list[Step]


@dataclass
class StepResult:
    say: str
    status: str = "ok"  # ok, hard, blocked
    reason: str = ""
    warnings: list[str] = field(default_factory=list)
    control: str = ""
    selector: str = ""
    tabs: int = 0
    keys: list[str] = field(default_factory=list)
    url: str = ""

    @property
    def criteria(self) -> list[str]:
        found = list(REASONS[self.reason][1]) if self.reason else []
        for w in self.warnings:
            found += WARNINGS[w][1]
        return sorted(set(found))

    def explain(self) -> list[str]:
        return ([REASONS[self.reason][0]] if self.reason else []) + [WARNINGS[w][0] for w in self.warnings]


@dataclass
class Report:
    task: str
    mouse_ok: bool
    mouse_stopped_at: int | None
    steps: list[StepResult]

    @property
    def blocked_at(self) -> int | None:
        return next((i for i, s in enumerate(self.steps, 1) if s.status == "blocked"), None)

    def as_dict(self) -> dict:
        d = asdict(self) | {"blocked_at": self.blocked_at}
        for raw, s in zip(d["steps"], self.steps):
            raw["criteria"] = s.criteria
        return d


def load_task(raw: dict, base: str = "") -> Task:
    try:
        steps = []
        for i, s in enumerate(raw["steps"], 1):
            target = [s["target"]] if isinstance(s["target"], str) else list(s["target"])
            step = Step(s["say"], s["do"], target, s.get("value", ""), s.get("expect", {}))
            if step.do not in DOES:
                raise TaskError(f"step {i}: 'do' must be one of {', '.join(DOES)}")
            if step.do == "press" and not step.expect:
                raise TaskError(f"step {i}: a press needs 'expect', or nothing shows that it worked")
            if step.do in ("choose", "type") and not step.value:
                raise TaskError(f"step {i}: '{step.do}' needs a 'value'")
            if set(step.expect) - {"url", "text", "visible"}:
                raise TaskError(f"step {i}: 'expect' may hold url, text or visible")
            steps.append(step)
        if not steps:
            raise TaskError("the task has no steps")
        return Task(raw["name"], base + raw["start"], steps)
    except (KeyError, TypeError) as err:
        raise TaskError(f"task file is missing {err}") from err


class Walker:
    def __init__(self, browser: Browser):
        self.b = browser
        self.b.on_new_page(PROBE)

    # -- looking --------------------------------------------------------------

    def tp(self, call: str):
        return self.b.js(f"window.__tp.{call}")

    def look(self, wait: float = SETTLE) -> dict:
        if wait:
            time.sleep(wait)
        return self.tp("look()")

    def met(self, step: Step, wait: float = 0.6) -> bool:
        """Did the step have its effect? Polls, because pages take time to react."""
        q = json.dumps
        tests = []
        if "url" in step.expect:
            tests.append(f"location.href.endsWith({q(step.expect['url'])})")
        if "text" in step.expect:
            tests.append(f"(document.body?.innerText || '').includes({q(step.expect['text'])})")
        if "visible" in step.expect:
            tests.append(f"!!document.querySelector({q(step.expect['visible'])})?.checkVisibility()")
        if not tests:
            sel = q(step.target[0])
            tests.append({"check": f"document.querySelector({sel})?.checked === true",
                          "type": f"document.querySelector({sel})?.value === {q(step.value)}",
                          "choose": f"(e => e && e.options[e.selectedIndex]?.label.replace(/\\s+/g, ' ').trim() === {q(step.value)})"
                                    f"(document.querySelector({sel}))"}[step.do])
        end = time.monotonic() + wait
        while True:
            if self.b.js(" && ".join(tests)):
                self.b.settle()
                return True
            if time.monotonic() > end:
                return False
            time.sleep(0.03)

    # -- mouse ----------------------------------------------------------------

    def by_mouse(self, step: Step) -> bool:
        sel = next((s for s in step.target if self.tp(f"find({json.dumps(s)})")), None)
        if sel is None:
            return False
        point = self.tp(f"point({json.dumps(sel)})")
        if not point:
            return False
        if step.do == "choose":
            # Headless Chrome draws no list to click, so the choice is set by script.
            index = self.option(sel, step.value)
            if index is None:
                return False
            self.tp(f"set({json.dumps(sel)}, {index})")
        else:
            self.b.click(*point)
            if step.do == "type":
                self.b.js(f"document.querySelector({json.dumps(sel)}).select?.()")
                for ch in step.value:
                    self.b.press(ch)
        return self.met(step)

    def option(self, sel: str, label: str) -> int | None:
        labels = self.tp(f"options({json.dumps(sel)})")["labels"]
        return labels.index(label) if label in labels else None

    def replay(self, task: Task, count: int) -> None:
        self.b.goto(task.start)
        for step in task.steps[:count]:
            self.by_mouse(step)

    # -- keyboard -------------------------------------------------------------

    def reach(self, sel: str, out: StepResult) -> str:
        """Tab until the target has focus. Returns '' or the reason it cannot be reached."""
        want = self.tp(f"find({json.dumps(sel)})")

        def hit(d: dict | None) -> bool:
            return bool(d) and (d["id"] == want["id"] or bool(want["group"]) and d["group"] == want["group"])

        state = self.look(0)
        if hit(state["now"]):
            return ""
        first_page = not state["now"]  # nothing has focus yet, so there is no "before"
        verdict, pulled = "skipped", False
        for key in ("Tab", "Shift+Tab"):
            exits, seen = 0, Counter()
            for _ in range(MAX_STOPS):
                self.b.press(key)
                out.tabs += 1
                state = self.look()
                if hit(state["now"]):
                    if verdict == "trap":
                        out.warnings.append("backwards")
                    elif exits and not first_page:
                        out.warnings.append("order")
                    return ""
                if any(hit(d) for d in state["got"]):
                    if not state["now"]:
                        return "thrown"
                    pulled = True  # another control took the focus back
                if state["left"] and not state["now"]:
                    exits += 1
                    if exits == 2:  # the first exit may come before a full lap
                        break
                    seen.clear()
                elif state["now"]:
                    seen[state["now"]["id"]] += 1
                    if seen[state["now"]["id"]] == STUCK:
                        verdict = "trap"
                        break
        return "thrown" if pulled and verdict == "skipped" else verdict

    def seen_change(self, box: list | None, before: bytes | None, sel: str) -> bool:
        """Compare the control's picture with and without focus."""
        if not box or self.tp(f"box({json.dumps(sel)}, 6)") != box:
            return True  # it moved, so the pictures cannot be compared
        return self.b.screenshot(box, "png") != before

    def act(self, step: Step, sel: str, out: StepResult, token: str) -> str:
        if step.do == "press":
            for key in ("Enter", "Space"):
                self.b.press(key)
                out.keys.append(key)
                if self.met(step):
                    return ""
            return "dead"
        if step.do == "check":
            if not self.met(step, 0):
                self.b.press("Space")
                out.keys.append("Space")
                for _ in range(60):  # radio buttons: arrow keys move inside the group
                    if self.met(step, 0.05):
                        break
                    self.b.press("ArrowDown")
                    out.keys.append("ArrowDown")
            return "" if self.met(step) else "dead"
        if step.do == "type":
            for ch in step.value:
                self.b.press(ch)
            out.keys.append(f"type '{step.value}'")
            return "" if self.met(step) else "dead"
        return self.pick(step, sel, out, token)

    def pick(self, step: Step, sel: str, out: StepResult, token: str) -> str:
        goal = self.option(sel, step.value)
        if goal is None:
            raise TaskError(f"'{step.value}' is not in the list {sel}")
        at = self.tp(f"options({json.dumps(sel)})")["index"]
        arrow = "ArrowDown" if goal > at else "ArrowUp"
        for i in range(abs(goal - at)):
            self.b.press(arrow)
            out.keys.append(arrow)
            time.sleep(0.005 if i else 0.15)
            if self.b.js("window.__tp.token") != token:
                return "" if i + 1 == abs(goal - at) and self.met(step) else "early"
        return "" if self.met(step) else "dead"

    def pick_open(self, step: Step, sel: str, out: StepResult) -> str:
        """Open the list first, then choose. Most people are never told about this way."""
        goal, at = self.option(sel, step.value), self.tp(f"options({json.dumps(sel)})")["index"]
        keys = ["Alt+ArrowDown"] + ["ArrowDown" if goal > at else "ArrowUp"] * abs(goal - at) + ["Enter"]
        out.keys = keys
        for key in keys:
            self.b.press(key)
            time.sleep(0.05)
        return "" if self.met(step, 1.5) else "dead"

    def by_keyboard(self, task: Task, i: int) -> StepResult:
        step = task.steps[i]
        out = StepResult(step.say, url=self.b.js("location.href"))
        for n, sel in enumerate(step.target):
            found = self.tp(f"find({json.dumps(sel)})")
            if not found:
                continue
            if n:
                self.replay(task, i)
            trial = StepResult(step.say, url=out.url, control=found["name"] or found["tag"], selector=sel)
            token = self.b.js("window.__tp.token")
            box = self.tp(f"box({json.dumps(sel)}, 6)")
            before = self.b.screenshot(box, "png") if box else None
            reason = self.reach(sel, trial)
            if reason == "thrown":  # prove it: press the key anyway
                self.b.press("Enter")
                trial.keys.append("Enter")
                if self.met(step, 0.3):
                    reason = ""
            elif not reason:
                if found["type"] != "radio" and not self.seen_change(box, before, sel):
                    trial.warnings.append("unseen")
                reason = self.act(step, sel, trial, token)
                if reason == "early":
                    trial.warnings.append("early")
                    self.replay(task, i)
                    spare = StepResult("")
                    reason = self.reach(sel, spare) or self.pick_open(step, sel, trial)
            trial.reason = reason
            trial.status = "blocked" if reason else "hard" if trial.warnings else "ok"
            if trial.status != "blocked":
                return trial
            if not out.control:
                out = trial
        if not out.control:
            raise TaskError(f"step {i + 1}: no element matches {' or '.join(step.target)}")
        return out

    # -- whole task -----------------------------------------------------------

    def run(self, task: Task, picture=None) -> Report:
        """Mouse first, to prove the task works at all. Then the keyboard."""
        self.b.goto(task.start)
        for i, step in enumerate(task.steps, 1):
            if not self.by_mouse(step):
                return Report(task.name, False, i, [])
        self.b.goto(task.start)
        results = []
        for i, step in enumerate(task.steps):
            result = self.by_keyboard(task, i)
            results.append(result)
            if picture:
                picture(self, i, result)
            if result.status == "blocked":
                # Carry on with the mouse, so later steps are tested too.
                self.replay(task, i + 1)
        return Report(task.name, True, None, results)


# -- one page, no task --------------------------------------------------------

EXIT_KEY = re.compile(r"\b((?:(?:ctrl|control|alt|shift)\s*\+\s*)*(?:esc(?:ape)?|f\d{1,2}|(?<=\+)\s*[a-z]))\b", re.I)


def exit_keys(text: str) -> list[str]:
    """Keys the page itself tells people to press, such as 'Esc' or 'Ctrl+M'."""
    found = []
    for m in EXIT_KEY.finditer(text):
        parts = [p.strip().lower() for p in m[1].split("+")]
        mods = [{"ctrl": "Control", "control": "Control", "alt": "Alt", "shift": "Shift"}[p] for p in parts[:-1]]
        last = "Escape" if parts[-1].startswith("esc") else parts[-1]
        key = "+".join([*mods, last])
        if key not in found and (last in KEYS or len(last) == 1):
            found.append(key)
    return found


def tour(w: Walker, url: str) -> dict:
    """Tab once through a page. Lists dropped focus, traps, unseen focus and jumpy lists."""
    w.b.goto(url)
    stops, thrown, unseen, trap = {}, {}, {}, None

    def picture(box):
        return w.b.screenshot(box, "png") if box and box[2] > 0 and box[3] > 0 else None

    def lap(key: str, look_at_focus: bool = False) -> bool:
        """True when Tab gets out of the page."""
        seen, last = Counter(), None
        for _ in range(MAX_STOPS):
            w.b.press(key)
            state = w.look()
            now = state["now"]
            if last and (not now or now["id"] != last[0]["id"]):
                stop, box, focused = last
                if focused and w.tp(f"box({stop['id']}, 6)") == box and picture(box) == focused:
                    unseen[stop["id"]] = stop
            last = None
            for d in state["got"]:
                if not now:
                    thrown.setdefault(d["id"], d)
            if state["left"] and not now:
                return True
            if now:
                if look_at_focus and now["id"] not in stops:
                    box = w.tp(f"box({now['id']}, 6)")
                    last = (now, box, picture(box))
                stops.setdefault(now["id"], now)
                seen[now["id"]] += 1
                if seen[now["id"]] == STUCK:
                    return False
        return False

    if not lap("Tab", True) and not lap("Shift+Tab"):
        trap = {"exit": None}
        for key in exit_keys(w.b.js("document.body.innerText")):
            w.b.press(key)
            if lap("Tab"):
                trap["exit"] = key
                break
    early = []
    for stop in [s for s in stops.values() if s["type"] == "select-one"]:
        token = w.b.js("window.__tp.token")
        w.tp(f"focus({stop['id']})")
        w.b.press("ArrowDown")
        time.sleep(0.2)
        if w.b.js("window.__tp.token") != token:
            early.append(stop)
            break  # the page is gone, and with it the other lists
    return {"url": url, "stops": list(stops.values()), "thrown": list(thrown.values()), "trap": trap,
            "unseen": list(unseen.values()), "early": early}


def criteria(found: dict) -> set[str]:
    """WCAG success criteria that a tour shows to fail."""
    out = set()
    if found["thrown"]:
        out |= set(REASONS["thrown"][1])
    if found["trap"] and not found["trap"]["exit"]:
        out |= set(REASONS["trap"][1])
    if found["unseen"]:
        out |= set(WARNINGS["unseen"][1])
    if found["early"]:
        out |= set(WARNINGS["early"][1])
    return out
