# AGENTS.md — Agent Configuration for mvp-shared

<!-- Thin index only — details live in the pointed-to files. -->

This repository is the development standard every django-mvp repository follows: reusable
CI workflows and composite actions that downstream repos call, the `mvp-shared`
meta-package whose extras pin one version of each tool across all those repositories, and
templates (pre-commit) that downstream repos copy. It ships no runtime code. See
`CONTEXT.md` for the vocabulary.

## Stack & commands

- **Stack:** uv-managed meta-package (Python >=3.12, hatchling build backend) + GitHub
  Actions workflows. No runtime source, no test suite — validation replaces testing here.
- **Install:** `uv sync`
- **Validate lock:** `uv lock --check`
- **Build:** `uv build`, then `uvx twine check dist/*`
- **Lint workflows:** `actionlint` (over `.github/workflows/`)
- **Re-lock after bundle edits:** `uv lock`
- **Bump the version:** `uv version` — never edit `pyproject.toml` alone, because `uv.lock`
  records the project's own version too

## Changelog

Record each change as a file in `changelog.d/` (`uvx scriv create`), with its entries under one
of `### Added`, `### Changed`, `### Deprecated`, `### Removed`, `### Fixed` or `### Security`.
Never edit `CHANGELOG.md`: Prepare Release collects the files into it under the new version
and deletes them.

## Agent skills

### Issue tracker

Issues tracked in GitHub Issues via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Canonical vocabulary (needs-triage, needs-info, ready-for-agent, ready-for-human,
wontfix). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout — `CONTEXT.md` at root, `docs/adr/` for standing decisions. See
`docs/agents/domain.md`. Reusable agent skills for downstream Django work live in
`.github/skills/`.

### CI checks

Required status checks (exact names): `["Validate Package", "Lint Workflows"]`.
Both come from `.github/workflows/validate.yml` on pull requests. The reusable workflows
in this repo are *called by downstream repos* and produce no checks here.

## Standards

The rules every change meets are in `CONSTITUTION.md`, with the testing and code
documentation rules in `docs/contributing/standards/`. Feature work that needs a
specification keeps it under `specs/NNN-slug/`.

**Change discipline specific to this repo:** every change lands via PR behind the
validation gate, becomes active downstream only when a new pin tag is released, and
reaches each downstream repository through its own propagation PR — never silently via
`@main`.
