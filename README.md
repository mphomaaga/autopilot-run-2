# autopilot-run-2

An autopilot test run of the multi-agent pipeline from
[mphomaaga/lab-booking](https://github.com/mphomaaga/lab-booking).

One command builds the app from a plan in `plans/`: in Claude Code, send
`/autobuild plans/<plan>.md`. Intake writes the spec, the architect designs it and
files the build issues, builders and reviewers work them in parallel, and the
orchestrator merges each PR once CI passes and the reviewer finds nothing
blocking. The run report is posted on the plan issue.

This repo is test material and may be deleted at any time.
