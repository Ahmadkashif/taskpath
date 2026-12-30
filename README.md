# taskpath

Accessibility scanners list faults on a page, but they don't say whether a person can finish what they came to do. taskpath does a task in a real browser with only the keyboard and names the exact step where a keyboard user gets stuck.

![Demo page: the same survey task on an inaccessible and an accessible site](demo/screenshot.png)

## Quick start

You need [uv](https://docs.astral.sh/uv/) and Chrome or Chromium. There are no other dependencies.

```sh
uv run taskpath demo              # offline, about 15 seconds, writes demo/index.html
uv run taskpath tour https://example.com/     # press Tab once through a page
uv run taskpath run task.json     # walk your own task
```

A task file says what to do and how to tell that it worked:

```json
{"name": "Buy a ticket", "start": "http://localhost:8000/", "steps": [
  {"say": "Open Tickets", "do": "press", "target": "#nav a.tickets", "expect": {"url": "tickets.html"}},
  {"say": "Choose Friday", "do": "choose", "target": "#day", "value": "Friday"},
  {"say": "Type a name", "do": "type", "target": "#name", "value": "Test Person"},
  {"say": "Send", "do": "press", "target": "#send", "expect": {"text": "Thank you"}}]}
```

`do` is `press`, `choose`, `check` or `type`. `target` is a CSS selector, or a list when several controls do the same job. The exit code is 0 when the keyboard can finish, 1 when it is blocked, and 2 when the task fails by mouse too. **The tool really sends forms, so use a test site.**

## How it works

1. **Mouse first.** If the mouse can't finish the task, the task or the site is broken, and the keyboard is not blamed.
2. **Then keys only.** It presses Tab until the control has focus, going backwards if needed. Then it uses Enter, Space, arrows or typing, and checks the result.
3. **If a step fails, it says why.** The page dropped the focus, Tab never stops there, focus is trapped elsewhere, or the keys do nothing.
4. **Then it carries on.** It does the blocked step by mouse and tests the rest, so you see every problem at once.

It also warns about steps that work but are hard: no visible focus, a list that acts on the first arrow key, or a confusing Tab order. Focus visibility is checked by comparing pictures of the control with and without focus.

These are fixed rules. No language model is used.

## Measured results

**Tasks.** We wrote four tasks for W3C's [Before and After Demonstration](https://www.w3.org/WAI/demos/bad/), a site with an inaccessible and an accessible version.

| Task | Inaccessible version | Accessible version |
|---|---|---|
| Vote in the survey (8 steps) | Blocked at step 1 | Finished |
| Read the top story | Blocked at step 1 | Finished |
| Find the ticket page | Blocked at step 1 | Finished |
| Jump to a topic | Finished with trouble | Finished |

The survey form itself works by keyboard. The block is the menu link that leads to it. A fix list for the form alone would miss that.

**Agreement with W3C.** We compared the tool with W3C's published answers. The baseline is [axe-core](https://github.com/dequelabs/axe-core) 4.14.1, a widely used page scanner.

| | taskpath: failures found | False alarms | axe-core: failures found | False alarms |
|---|---|---|---|---|
| Demo site: 5 keyboard rules on 8 pages | 16 of 16 | 0 of 24 | 0 of 16 | 0 of 24 |
| W3C test cases: keyboard trap | 5 of 5 | 2 of 11 | 0 of 5 | 0 of 11 |
| W3C test cases: visible focus | 1 of 1 | 0 of 8 | 0 of 1 | 0 of 8 |

- **The first row is not a fair test of accuracy.** We built the tool while looking at that site and its reports. The other two rows are test cases we had not opened when the rules were fixed. They are few and simple.
- **axe-core is not a rival here.** It reads a page without pressing keys, so these faults are outside what it looks for. It found other real problems on the same pages, such as pictures without text, that taskpath does not look for.
- In both false alarms, focus really does get stuck in our run. W3C passes one because a help link reveals the exit key, and the other because going backwards from the end of the page works.
- Our first run on the test cases scored worse, because our download had left out the scripts and styles that some of them load. We fetched those and ran again with the same rules. After that we changed how a task step names a trap. The scores in the table stayed the same.

To run it again:

```sh
uv run python scripts/fetch.py    # W3C test cases and axe-core, into data/
uv run taskpath study
```

## Limits

- It simulates a keyboard. It does not test screen readers, voice control or switches, and it can't replace testing with disabled people. A clean result does not mean that a site meets any standard.
- Only headless Chrome on Linux was tested. Other browsers and systems treat some keys differently.
- You write the task and the selectors. The tool does not find tasks for you.
- In long lists it uses only the arrow keys. A person could type the first letters, so key counts can look worse than real life.
- Links that open a new window, sign-in and shortcuts are not covered.
- W3C's survey needs PHP. We serve the site with a small local server that repeats the same form checks and shows a plain result page.
- The mouse run sets list choices by script, because headless Chrome draws no list to click.

## Data and licence

The W3C demo is included as the unmodified zip from W3C. See [DATA_LICENSES.md](DATA_LICENSES.md). Our code is MIT. W3C did not make or endorse this tool.
