# Changelog

All notable changes to this project are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- The documented `main-status.yml` caller now grants `contents: read` as well as `issues: write`.
  With only `issues: write`, GitHub fails the caller's whole workflow at startup.

## [v0.8.0] - 2026-12-21

### Added

- `main-status.yml` opens one issue, "Tests failing on main", when the tests fail on a push to
  the default branch, rewrites it with the latest failing run, and closes it when they pass.
- `fix-lockfile-conflicts.yml` merges the default branch into open pull requests whose only
  conflicts are `uv.lock` or `package-lock.json`, regenerating each lockfile.
- `prepare-release.yml` collects changelog fragments from `changelog.d/` with scriv when there
  are any, and keeps its earlier behaviour when there are none. `templates/scriv.toml` holds
  the settings, and `unreleased-changes.yml` reports whether every waiting fragment is a fix.
- Tests for the scripts embedded in the workflows, run by `validate.yml`.

### Changed

- A draft pull request runs no jobs in `build.yml`, `tests.yml`, `docs.yml` or `validate.yml`.
  Callers add `ready_for_review` to their `pull_request` types.
- `tests.yml` starts with a `Scope` job and skips the suite when only documentation changed or
  the change is a release. The test legs still report under their usual names.
- `docs.yml`, `validate.yml` and `auto-merge-dependabot.yml` cancel a superseded run on a pull
  request.

## [v0.7.0] - 2026-11-28

### Added

- `templates/ruff-base.toml` selects ruff's pydocstyle rules (`D`) with the Google
  convention, plus `D401` so summaries are in the imperative. `D106` and `D107` are
  ignored, and tests, migrations and `conftest.py` are exempt.
- `pydoclint` in the `dev` bundle, and a `pydoclint` hook in
  `templates/pre-commit-config.yaml` that checks docstring sections against each
  signature.
- `parallel` and `timeout-minutes` inputs on the reusable tests workflow.
- A `browser-marker` input on the reusable tests workflow. With it set, the tests carrying
  that marker, and the Playwright install, run on the coverage leg only.

### Changed

- The files under `templates/` are copied from `main` rather than from a release tag, and a
  downstream copy is compared against `main`. Workflows and dependency bundles stay
  tag-pinned (ADR 0010).
- The reusable tests workflow runs pytest in parallel, with one pytest-xdist worker per
  logical core (`-n logical`), on every matrix leg including the coverage one. A repository without
  pytest-xdist installed still runs serially. A suite that only passes when run serially
  sets the new `parallel: false` input.
- The reusable tests workflow cancels a test job after 10 minutes instead of 20. A suite
  that needs longer sets the new `timeout-minutes` input.
- A package's own per-file ignores now go under
  `[tool.ruff.lint.extend-per-file-ignores]`. A `[tool.ruff.lint.per-file-ignores]` table
  replaces the base file's table, so the docstring exemptions for tests would be lost.

### Removed

- `django-coverage-plugin` from the `test` bundle. Templates are not measured for
  coverage. A package that enables the plugin in its own coverage configuration has to
  remove that setting when it moves to this release.

### Fixed

- The reusable tests workflow now reads the installed Playwright version correctly. A
  quoting error left it empty, so the browser cache was keyed `playwright-<os>-` and was
  never refreshed when Playwright was upgraded. The step now fails if the version cannot
  be read.
