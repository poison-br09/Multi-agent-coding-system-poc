# User login: coverage and evidence

We need confidence that the login flow actually works end-to-end, not just
that the individual pieces exist.

## Description

Write and run tests that exercise the login flow built for this feature:
successful login with valid credentials, rejected login with invalid
credentials, and rejected login for a user that does not exist. Capture the
actual test run (command, exit code, and pass/fail summary) as evidence
rather than asserting success without running anything.

## Acceptance criteria

- Tests cover: valid login, invalid password, and unknown user.
- The test command is actually executed and its exit code is captured.
- A short summary of what passed/failed is produced alongside the run.
