## Summary

<!-- What changed and why. -->

Closes #

## Type of change

- [ ] Feature (`feat`)
- [ ] Bug fix (`fix`)
- [ ] Tests (`test`)
- [ ] Refactor (`refactor`)
- [ ] Documentation (`docs`)
- [ ] CI / infrastructure (`ci`, `chore`)

## How has this been tested?

<!-- Commands run, endpoints exercised, evidence (logs, screenshots, CI links). -->

```bash
ruff check .
pytest -q -m "not postgres"
pytest -q -m postgres
```

## Checklist

- [ ] Branch is up to date with `develop` (or `main` for hotfixes)
- [ ] Commits follow Conventional Commits
- [ ] Tests added or updated for the behavior change
- [ ] `ruff check .` passes
- [ ] SQLite test suite passes (`pytest -q -m "not postgres"`)
- [ ] PostgreSQL test suite passes when the database layer changes (`pytest -q -m postgres`)
- [ ] Alembic migration validated (`upgrade head`, `downgrade -1`, `upgrade head`) when models or migrations change
- [ ] API contract and error `detail` messages unchanged (or the change is documented and agreed)
- [ ] README / docs updated when behavior or setup changes
- [ ] No secrets, `.env` files, or local databases included
