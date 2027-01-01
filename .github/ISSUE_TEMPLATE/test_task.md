---
name: Test task
about: Plan automated or manual test coverage for a feature, endpoint, or fix
title: "[TEST] "
labels: ["test"]
assignees: ""
---

## Scope

<!-- Which feature, endpoint, or flow should be covered? Link related issues or PRs. -->

## Test scenarios

- [ ] Happy path:
- [ ] Validation and bad input (4xx):
- [ ] Authentication and authorization:
- [ ] Edge cases and concurrency:
- [ ] Regression:

## Test type

- [ ] Unit
- [ ] Integration (API)
- [ ] E2E (Playwright)
- [ ] Load (k6)

## Acceptance criteria

- [ ] Tests run in CI and fail if the behavior regresses
- [ ] Deterministic fixtures and data (no flaky sleeps or shared state)
- [ ] Failures show enough detail to diagnose the problem
