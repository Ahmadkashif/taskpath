import json

import pytest

from taskpath import cli
from taskpath.browser import Browser, find_chrome
from taskpath.site import serve, survey_errors
from taskpath.study import score, w3c_verdicts
from taskpath.walk import TaskError, Walker, criteria, exit_keys, load_task, tour

pytestmark = pytest.mark.skipif(not find_chrome(), reason="needs Chrome or Chromium")

PAGES = {
    "skip.html": """<a href="#1">one</a><div id=d onclick="this.textContent='done'">Buy</div><button>two</button>""",
    "dead.html": """<div id=d tabindex=0 onmousedown="document.body.append('done')">Buy</div><button>x</button>""",
    "ok.html": """<button id=d onclick="document.body.append('done')">Buy</button>""",
    "space.html": """<div id=d tabindex=0 role=button onclick="document.body.append('done')"
        onkeyup="if(event.key===' ')this.click()">Buy</div>""",
    "trap.html": """<button>one</button><button onblur="setTimeout(()=>this.focus(),10)">two</button>
        <button id=d onclick="document.body.append('done')">Buy</button>""",
    "oneway.html": """<button>one</button><button onkeydown="if(event.key==='Tab'&&!event.shiftKey)event.preventDefault()">two</button>
        <button id=d onclick="document.body.append('done')">Buy</button>""",
    "exit.html": """<p>Press Esc to leave the editor</p><textarea id=t onkeydown="
        if(event.key==='Tab'&&!window.out)event.preventDefault();if(event.key==='Escape')window.out=1"></textarea><button>x</button>""",
    "silent.html": """<textarea onkeydown="if(event.key==='Tab')event.preventDefault()"></textarea><button>x</button>""",
    "unseen.html": """<style>#d:focus{outline:none}</style><button>a</button><button id=d onclick="document.body.append('done')">Buy</button>""",
    "alt.html": """<div id=d onclick="document.body.append('done')">Buy</div>
        <button id=e onclick="document.body.append('done')">Buy now</button>""",
    "broken.html": """<button id=d>Buy</button>""",
    "blur.html": """<button id=d onfocus="blur()" onclick="document.body.append('done')">Buy</button><button>x</button>""",
}


@pytest.fixture(scope="module")
def base():
    with serve({k: ("<!doctype html><meta charset=utf-8><body>" + v).encode() for k, v in PAGES.items()}) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with Browser(offline=True) as b:
        yield b


def buy(base, name, target="#d"):
    return load_task({"name": "buy", "start": name, "steps": [
        {"say": "Buy", "do": "press", "target": target, "expect": {"text": "done"}}]}, base)


@pytest.mark.parametrize("page, status, reason", [
    ("ok.html", "ok", ""), ("space.html", "ok", ""), ("skip.html", "blocked", "skipped"),
    ("dead.html", "blocked", "dead"), ("blur.html", "blocked", "thrown")])
def test_each_kind_of_block_is_named(browser, base, page, status, reason):
    r = Walker(browser).run(buy(base, page))
    assert r.mouse_ok
    assert (r.steps[0].status, r.steps[0].reason) == (status, reason)


def test_control_behind_a_trap(browser, base):
    s = Walker(browser).run(buy(base, "trap.html")).steps[0]
    assert (s.status, s.reason) == ("blocked", "trap")
    s = Walker(browser).run(buy(base, "oneway.html")).steps[0]  # only Shift+Tab gets past it
    assert (s.status, s.warnings) == ("hard", ["backwards"])


def test_a_second_control_for_the_same_job_counts(browser, base):
    s = Walker(browser).run(buy(base, "alt.html", ["#d", "#e"])).steps[0]
    assert (s.status, s.selector) == ("ok", "#e")


def test_missing_focus_mark_is_a_warning_not_a_block(browser, base):
    s = Walker(browser).run(buy(base, "unseen.html")).steps[0]
    assert (s.status, s.warnings) == ("hard", ["unseen"])


def test_a_task_that_fails_by_mouse_is_not_blamed_on_the_keyboard(browser, base):
    r = Walker(browser).run(buy(base, "broken.html"))
    assert not r.mouse_ok and r.mouse_stopped_at == 1 and r.steps == []


def test_tour_tells_a_trap_from_a_normal_page(browser, base):
    w = Walker(browser)
    assert tour(w, base + "ok.html")["trap"] is None
    assert tour(w, base + "silent.html")["trap"] == {"exit": None}
    way_out = tour(w, base + "exit.html")
    assert way_out["trap"] == {"exit": "Escape"} and "2.1.2" not in criteria(way_out)


def test_exit_keys_are_read_from_the_page_text():
    assert exit_keys("Press Ctrl+M to Exit, or Esc.") == ["Control+m", "Escape"]
    assert exit_keys("Contact us at any time") == []


def test_form_checks_match_the_php_script():
    good = {"res": "3", "cc": "183", "t": "mrs", "n": "A", "em": "a@example.com", "ev": "a@example.com"}
    assert survey_errors(good) == [] and survey_errors({"res": "3", "cc": "1"}) == []
    assert survey_errors(good | {"ev": "b@example.com"}) and survey_errors({"res": "3", "cc": "0"})


def test_w3c_reports_are_read_correctly():
    row = "<tr class=\"criterion {}\"><td></td><td>{}</td><th>x</th><td>y</td><td>{}</td></tr>"
    assert w3c_verdicts(row.format("fail", "2.1.1", "Fail") + row.format("pass", "2.1.2", "Pass")) == {"2.1.1": False, "2.1.2": True}
    assert score([(True, True), (True, False), (False, True)]) == {"found": 1, "missed": 1, "false_alarm": 1, "right_pass": 0}


@pytest.mark.parametrize("step", [
    {"say": "x", "do": "hover", "target": "a"}, {"say": "x", "do": "press", "target": "a"},
    {"say": "x", "do": "type", "target": "a"}, {"do": "press", "target": "a"}])
def test_bad_task_files_are_refused(step):
    with pytest.raises(TaskError):
        load_task({"name": "n", "start": "u", "steps": [step]})


def test_command_line_exit_codes(base, tmp_path, capsys):
    for page, code in (("ok.html", 0), ("blur.html", 1), ("broken.html", 2)):
        f = tmp_path / "t.json"
        f.write_text(json.dumps({"name": "buy", "start": base + page, "steps": [
            {"say": "Buy", "do": "press", "target": "#d", "expect": {"text": "done"}}]}))
        assert cli.main(["run", str(f)]) == code
    assert "drops keyboard focus" in capsys.readouterr().out
    assert cli.main(["run", str(tmp_path / "missing.json")]) == 2
