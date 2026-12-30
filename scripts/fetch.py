"""Download what the study needs into data/: W3C test cases, and the axe-core scanner (used, not shipped)."""
import io
import json
import re
import tarfile
import time
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
RULES = ("80af7b", "oj04fd")
AXE = "https://registry.npmjs.org/axe-core/-/axe-core-4.14.1.tgz"
INDEX = "https://www.w3.org/WAI/content-assets/wcag-act-rules/testcases.json"


def get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "taskpath-research/0.1"}), timeout=30) as r:
        return r.read()


act = DATA / "act"
act.mkdir(parents=True, exist_ok=True)
cases = [c for c in json.loads(get(INDEX))["testcases"] if c["ruleId"] in RULES]
for c in cases:
    path = act / f"{c['testcaseId']}.html"
    if not path.exists():
        path.write_bytes(get(c["url"]))
        time.sleep(1)
# Some cases load a script or a style sheet. Without them the page does not misbehave as intended.
site = "https://www.w3.org"
for link in sorted({m for f in act.glob("*.html") for m in re.findall(r'(?:src|href)="(/WAI/[^"]+)"', f.read_text())}):
    path = act / "assets" / link.lstrip("/")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(get(site + link))
        time.sleep(1)
(act / "cases.json").write_text(json.dumps(cases, indent=1))
with tarfile.open(fileobj=io.BytesIO(get(AXE))) as tar:
    (DATA / "axe.min.js").write_bytes(tar.extractfile("package/axe.min.js").read())
print(len(cases), "test cases and axe-core saved in", DATA)
