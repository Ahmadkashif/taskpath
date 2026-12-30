# taskpath: specification

**User.** Someone who checks or fixes websites and needs to know which real tasks a keyboard user cannot finish, and where they get stuck.

**Core idea.** Test tasks, not pages. Do the task by mouse to prove it works, then do it with real key presses, and name the first step that fails.

## Acceptance criteria

1. Every step of a task ends as done, done with trouble, or blocked. A blocked step names the control and the reason: focus dropped, never reached, trapped, or keys do nothing.
2. A task that also fails by mouse is reported as a broken task, not as a keyboard problem.
3. After a blocked step the rest of the task is still tested.
4. If several controls do the same job, a step is blocked only when all of them are.
5. A keyboard trap is told apart from a normal lap of the page, and from a trap whose way out is written on the page.
6. On W3C's Before and After Demo, tasks on the accessible version finish, and the page results are compared with W3C's own reports.
7. Findings are scored on W3C test cases that were not used to write the rules, next to a common page scanner.

## Out of scope

Screen readers, voice control, touch, colour and text checks, sign-in, pop-up windows, and any claim that a site meets a standard.
