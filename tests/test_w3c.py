"""The four tasks on W3C's own demo site."""
import json
import re

import pytest

from taskpath import demo
from taskpath.browser import find_chrome
from taskpath.site import ROOT, serve
from taskpath.study import run_tasks

pytestmark = pytest.mark.skipif(not find_chrome(), reason="needs Chrome or Chromium")


@pytest.fixture(scope="module")
def w3c():
    with serve() as url:
        return run_tasks(url)


def test_w3c_inaccessible_site_blocks_the_expected_steps(w3c):
    where = {k: (r.blocked_at, r.steps[r.blocked_at - 1].reason if r.blocked_at else "") for k, r in w3c.items()}
    assert where["story", "before"] == where["tickets", "before"] == where["survey", "before"] == (1, "thrown")
    assert where["topic", "before"] == (None, "")
    assert w3c["topic", "before"].steps[0].warnings == ["early"]


def test_w3c_accessible_site_can_be_finished_without_trouble(w3c):
    for version in ("story", "tickets", "topic", "survey"):
        assert {s.status for s in w3c[version, "after"].steps} == {"ok"}


def test_steps_after_a_block_are_still_tested(w3c):
    r = w3c["survey", "before"]
    assert len(r.steps) == 8 and r.steps[-1].status == "ok"
    email = next(s for s in r.steps if s.say == "Type an email address")
    assert email.warnings == ["order"]  # W3C documents this wrong order in its own notes


def test_demo_page_is_self_contained(w3c):
    study = json.loads((ROOT / "study" / "results.json").read_text())
    page = demo.page(w3c, study, {"before": "", "after": ""})
    assert not re.search(r"<(script|link|iframe)|url\(|@import|src=\"http", page)
    assert "Keyboard stops at step 1 of 8" in page
