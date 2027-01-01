# Contributing

This project follows a lightweight Gitflow-style workflow. All issues, pull requests, branches, commit messages, and documentation are written in **English**.

## Branch model

| Branch | Purpose |
| --- | --- |
| `main` | Production-ready code. Every commit is a release, tagged `vX.Y.Z`. Protected. |
| `develop` | Integration branch and staging candidate. All feature work lands here first. Protected. |
| `feat/<issue>-<slug>` | New feature (e.g. `feat/12-playwright-e2e`). |
| `fix/<issue>-<slug>` | Bug fix (e.g. `fix/18-stock-race`). |
| `test/<issue>-<slug>` | Test-only work. |
| `docs/<issue>-<slug>` | Documentation-only work. |
| `refactor/<issue>-<slug>` | Behavior-preserving refactor. |
| `chore/<issue>-<slug>` | Tooling, dependencies, CI, or infrastructure. |

Rules:

- Branch from `develop` (or from `main` for hotfixes) and open the branch name with the issue number.
- Keep branches short-lived and small; delete them after merge.
- Never commit directly to `main` or `develop`. Changes go through a pull request.
- `main` only receives merges from `develop` (releases) or from a `fix/*` hotfix branch.

## Backlog and planning

- **Issues** are the source of truth for work. Use the issue templates (bug report, feature request, test task).
- **Labels**:
  - Type: `bug`, `enhancement`, `test`, `documentation`, `refactor`, `ci`, `infra`
  - Area: `api`, `qa`, `db`
  - Priority: `priority: high`, `priority: medium`, `priority: low`
- **Milestones** map to releases (e.g. `v1.2.0`).
- **Projects** board columns: `Backlog`, `In progress`, `In review`, `Done`.
- Every pull request must close or reference an issue (`Closes #12`).

## Commit messages

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/):

```text
<type>(<optional scope>): <short description>
```

- Types: `feat`, `fix`, `test`, `docs`, `refactor`, `perf`, `ci`, `chore`.
- Optional scopes: `auth`, `orders`, `products`, `db`, `qa`, `ci`, `docs`.
- Use the imperative mood, lowercase, no trailing period, and at most 72 characters in the subject.
- Explain the *why* in the body when it is not obvious.
- Use `!` or a `BREAKING CHANGE:` footer for breaking API changes.

Examples:

```text
feat(orders): add Idempotency-Key support to write routes
test(qa): cover concurrent stock reservation with 20 requests
ci: run pipeline on develop and main
```

## Pull requests

1. Sync with the base branch:
   ```bash
   git checkout develop
   git pull origin develop
   git checkout -b feat/<issue>-<slug>
   ```
2. Commit in small, logical steps.
3. Push and open a pull request **into `develop`** using the PR template.
4. Make sure CI is green:
   - `test` job: `ruff check .`, SQLite suite, PostgreSQL suite
   - `load` job: migrations + API boot + k6 smoke test against PostgreSQL
5. Merge with **Create a merge commit** (`--no-ff`), not squash, to preserve commit history.
6. Delete the branch after merge.

CI must pass before merging. Never merge with failing or skipped required checks.

## Releases

1. When the milestone is complete, open a release pull request from `develop` into `main` titled `chore(release): vX.Y.Z`.
2. Merge it with a merge commit:
   ```bash
   git checkout main
   git pull origin main
   git merge --no-ff develop -m "chore(release): vX.Y.Z"
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin main --tags
   ```
3. Publish a GitHub Release from the tag with release notes (highlights, fixes, migrations, breaking changes).

### Hotfixes

1. Branch from `main`: `fix/<issue>-<slug>`.
2. Open a PR into `main`, merge, and tag a patch release (`vX.Y.Z`).
3. Back-merge `main` into `develop` so the fix is not lost in the next release.

## Staging

`develop` is the staging candidate. Today the `load` CI job is the staging gate: it starts PostgreSQL, applies Alembic migrations, boots the API, and runs the k6 smoke test against `add_item`. When a cloud staging environment is configured, it will deploy automatically from `develop`, while `main` will deploy to production.

## Definition of done

- [ ] Tests added or updated for the behavior change
- [ ] `ruff check .` passes
- [ ] `pytest -q -m "not postgres"` passes (SQLite)
- [ ] `pytest -q -m postgres` passes when the database layer changes
- [ ] Alembic migration validated (`alembic upgrade head`, `alembic downgrade -1`, `alembic upgrade head`) when models or migrations change
- [ ] API contract and error `detail` messages unchanged (or the change is documented and agreed)
- [ ] README / docs updated when behavior or setup changes
- [ ] No secrets, `.env` files, or local databases committed

## Local checks

```bash
ruff check .
pytest -q -m "not postgres"

# PostgreSQL suite
docker compose up -d db
# Windows PowerShell: $env:POSTGRES_TEST_URL="postgresql+psycopg://orders:orders@127.0.0.1:5432/orders"
# Linux/macOS:       export POSTGRES_TEST_URL=postgresql+psycopg://orders:orders@127.0.0.1:5432/orders
pytest -q -m postgres
```

## Repository settings

Branch protection on GitHub should require:

- Pull request before merging into `main` and `develop`
- Required status checks: `test` and `load`
- No force pushes and no branch deletion
