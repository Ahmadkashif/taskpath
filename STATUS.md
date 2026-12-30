# Status: done

- **Tests:** `uv run pytest` gives `22 passed`, run from a clean copy without `data/`.
- **Demo:** `uv run taskpath demo`, offline, about 15 to 20 seconds. Needs Chrome or Chromium.
- **Checked:** 2026-12-30, with Chrome 158 on Linux.

| # | Acceptance criterion | Evidence |
|---|---|---|
| 1 | Each step gets a result and a reason | `test_each_kind_of_block_is_named`, `test_control_behind_a_trap` |
| 2 | Broken tasks are not blamed on the keyboard | `test_a_task_that_fails_by_mouse_is_not_blamed_on_the_keyboard` |
| 3 | Later steps are still tested | `test_steps_after_a_block_are_still_tested` |
| 4 | Other controls for the same job count | `test_a_second_control_for_the_same_job_counts` |
| 5 | Traps are told apart from normal laps and documented exits | `test_tour_tells_a_trap_from_a_normal_page` |
| 6 | W3C demo: accessible tasks finish, results compared with W3C | `tests/test_w3c.py`; `study/results.json`: 40 of 40 verdicts agree, on the site used to build the tool |
| 7 | Scored on unseen W3C cases next to a scanner | `study/results.json`: 6 of 6 failures found, 2 of 19 false alarms; axe-core found 0 of 6 |

## Known gaps

- The unseen cases are few (25) and simple. There is no test on a live commercial site.
- Two false alarms on unusual traps that W3C accepts.
- Only headless Chrome on Linux. No screen reader testing.
- People must write the task and its selectors.
