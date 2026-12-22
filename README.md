# MVP Shared

[![Validate](https://github.com/django-mvp/shared/actions/workflows/validate.yml/badge.svg)](https://github.com/django-mvp/shared/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/django-mvp/shared/blob/main/LICENSE)

Shared tooling and reusable GitHub Actions workflows for downstream django-mvp repositories.

This repository provides:

- A single shared package for dev and test dependency bundles.
- Reusable CI workflows for build, test matrix, docs deploy, and release.
- Composite actions used by those workflows.
- A pre-commit template every downstream repository copies.
- A base ruff configuration every downstream repository copies and extends.

## Scope & philosophy

This repository is the single source of the development standard for the django-mvp
packages and any other repository that adopts it: how each one is built, tested, linted,
and released, and which tool versions it does that with. One tagged release here versions
the workflows and dependency bundles. The files under `templates/` are copied from `main`
(ADR 0010), so a change to them needs no release.

It deliberately ships no runtime code — the installable package is an empty shell whose
only job is carrying dependency bundles. It is not a Django app, not a general-purpose
actions library, and not a place for repo-specific configuration: anything only one
downstream repository needs belongs in that repository.

When choices collide: reproducibility beats convenience (pin workflows and bundles to tags, never `main`), one
standard applied identically in every downstream repository beats per-repo flexibility,
and automation is only as trusted as the validation gating it.

## Contents

- [Requirements](#requirements)
- [Use In Downstream Projects](#use-in-downstream-projects)
- [Release Flow](#release-flow)
- [Pre-commit Template](#pre-commit-template)
- [Shared Ruff Configuration](#shared-ruff-configuration)
- [Reusable Workflows](#reusable-workflows)
- [Composite Actions](#composite-actions)
- [Version Pinning Recommendation](#version-pinning-recommendation)
- [Contributing](#contributing)
- [Changelog](#changelog)
- [License](#license)

## Requirements

A downstream repository needs Python 3.12 or later and, from v0.5.0, a project managed
with [uv](https://docs.astral.sh/uv/).

## Use In Downstream Projects

This repository exposes shared dependency bundles through optional extras:

- dev
- test

Use a tagged release instead of main so downstream environments are reproducible.

From v0.5.0 the workflows, the pre-commit template and the release flow here all assume
the downstream repository is managed with [uv](https://docs.astral.sh/uv/): a
`pyproject.toml` with standard `[project]` metadata, a committed `uv.lock`, and uv
commands wherever a tool runs. A repository still on Poetry stays pinned to v0.4.x. See
[Moving from Poetry](#moving-from-poetry) for what changes when it moves.

### uv

Add both shared extras as a development dependency group, pinned to a tag:

```toml
[dependency-groups]
dev = ["mvp-shared[dev,test]"]

[tool.uv.sources]
mvp-shared = { git = "https://github.com/django-mvp/shared.git", tag = "v0.6.0" }
```

`uv sync` installs the `dev` group by default, so the whole toolchain arrives with it.

### pip

Install directly from a tag:

```bash
pip install "mvp-shared[dev,test] @ git+https://github.com/django-mvp/shared.git@v0.6.0"
```

### Recommended Update Flow

1. Update and release this shared repo.
2. Bump the tag in each downstream project's `[tool.uv.sources]` and its workflow callers.
3. Run `uv lock` in each downstream project and commit `uv.lock`.

A change under `templates/` needs none of this. Re-copy the file from `main` into each
downstream repository.

### Upgrading past v0.6.0

The next release changes three things a downstream repository has to act on:

- `django-coverage-plugin` is no longer in the `test` bundle. Remove
  `django_coverage_plugin` from the `plugins` list in the repository's coverage settings.
- The base ruff configuration turns on the docstring rules described under
  [Shared Ruff Configuration](#shared-ruff-configuration). Re-copy `ruff-base.toml`, and
  rename a `[tool.ruff.lint.per-file-ignores]` table in `pyproject.toml` to
  `[tool.ruff.lint.extend-per-file-ignores]`.
- Re-copy `templates/pre-commit-config.yaml` to pick up the pydoclint hook.

### Moving from Poetry

v0.5.0 removed Poetry support from everything here. A repository moving up from v0.4.x
makes these changes in one pull request, because the workflows it calls at v0.5.0 expect
all of them:

- **`pyproject.toml`.** Move any remaining `[tool.poetry]` metadata into `[project]`, with
  a static `version`. Turn `[tool.poetry.group.<name>.dependencies]` into
  `[dependency-groups]`, and git or path dependencies into `[tool.uv.sources]`.
  `[tool.poetry.scripts]` becomes `[project.scripts]` and `[tool.poetry.plugins]` becomes
  `[project.entry-points]`.
- **Build backend.** `poetry-core` goes. Use hatchling:

  ```toml
  [build-system]
  requires = ["hatchling"]
  build-backend = "hatchling.build"

  [tool.hatch.build.targets.wheel]
  packages = ["<package_dir>"]

  [tool.hatch.build.targets.sdist]
  include = ["/<package_dir>", "/README.md", "/LICENSE"]
  ```

  Set the sdist `include`. `poetry-core` published only the package directory, the readme
  and the licence. Hatchling defaults to publishing the whole working tree, so without it
  the source distribution that reaches PyPI carries the test suite, any demonstration
  project, documentation and CI configuration. The wheel is built from the declared
  packages either way. Hatchling always adds the repository's `.gitignore` to the source
  distribution, so that a build from it leaves out the same files, and no setting removes
  it.

  Start every `include` entry with a slash. The entries are gitignore-style patterns, so
  an unanchored `README.md` also matches `tests/README.md`, `demo/README.md` and any other
  nested copy, and ships them all.
- **Lockfile.** Delete `poetry.lock`, run `uv lock`, commit `uv.lock`. Expect some
  dependency versions to move: uv resolves afresh.
- **Workflow callers.** Repin to the latest release. Remove `poetry-install-args`, and remove
  `django-versions` too when it only repeats the default. Pass
  `uv-sync-args` only if the repository needs something beyond the default groups.
  A caller of `docs.yml` must grant `contents: read`, `pages: write` and `id-token: write`
  in a top-level `permissions` block. The deploy job needs them, and GitHub checks the
  grant when the run starts, even on a pull request where that job is skipped.
- **Pre-commit.** Re-copy `templates/pre-commit-config.yaml`. Its hooks run through
  `uv run`, and `uv-lock` replaces `poetry-check` and `poetry-lock`.
- **Dependabot.** Change the Python entry's `package-ecosystem` from `pip` to `uv`, so
  updates rewrite `uv.lock`.
- **Versioning.** Bump the version with `uv version`, never by editing `pyproject.toml`
  alone. `uv.lock` records the project's own version, and a lockfile left behind makes
  every `uv sync --locked` fail. The release workflows here already do this.

## Release Flow

Protected default branches mean version bumps land by PR and tags are cut afterwards —
never pushed together to main. Two workflows implement this; a release costs two actions:
dispatch, then merge.

1. **Prepare Release** (`.github/workflows/prepare-release.yml`, `workflow_dispatch`):
   choose a bump level (patch / minor / major, or an explicit version). It bumps the
   version with `uv version`, which updates `pyproject.toml` and `uv.lock` together, opens a
   `CHANGELOG.md` section when one exists, and opens a `release/vX.Y.Z` PR. Merging that PR **is** the release decision.
2. **Tag Release** (`.github/workflows/tag-release.yml`, on push to main): notices the
   project version has no matching tag and creates the `vX.Y.Z` tag plus the GitHub
   Release from the merge commit. Dependency-only pyproject changes no-op (tag exists).

Both are also `workflow_call`-reusable so downstream repositories can adopt the same flow
with thin callers.

Token note: these workflows need a personal access token, held as the `RELEASE_TOKEN` org
secret. Prepare Release refuses to run without one, because a release PR opened by
`GITHUB_TOKEN` triggers no CI, so its required checks never report and it can never merge.
The token also lets the created release fire `release`-event workflows.

Downstream callers pass it explicitly, because a reusable workflow sees only the secrets
its caller maps in:

```yaml
    secrets:
      RELEASE_TOKEN: ${{ secrets.RELEASE_TOKEN }}
```

`release-token` was the earlier name for the same secret. It is still honoured so a
repository can repin and rename in separate changes, but it is deprecated, warns when
used, and will be removed.

## Pre-commit Template

`templates/pre-commit-config.yaml` is the hook set every downstream repository runs: ruff
(lint + format), mypy, deptry and pydoclint running as local hooks through `uv run`, with
versions supplied by the `dev` bundle, plus `uv-lock` to keep `uv.lock` in step with
`pyproject.toml`. Copy it to the repository root as `.pre-commit-config.yaml`, replace the
package-directory placeholder, and enable ruff's `UP` rules in `[tool.ruff.lint]` (they
replace pyupgrade; `ruff format` replaces black). The template's comments explain the
serialised mypy hook and what runs where in CI.

The pydoclint hook checks that each docstring's `Args:`, `Returns:` and `Raises:` sections
match the function's signature and body, in the Google style. It skips one-line docstrings,
so an override of a framework method can keep a one-line summary, and it leaves type hints
to the signature rather than the docstring. Tests and migrations are excluded.

## Shared Ruff Configuration

`templates/ruff-base.toml` is the base ruff configuration every downstream repository
extends: the shared rule selection, the shared ignore list, and the shared format
settings. Ruff's `extend` option only accepts a local filesystem path, so a package cannot
point at this file across repositories directly — copy it to the repository root as
`ruff-base.toml` from `main` (re-copy on each change to this file, the same discipline as the
pre-commit template above, and with no release needed), then reference it from the package's own `pyproject.toml`:

```toml
[tool.ruff]
extend = "ruff-base.toml"

[tool.ruff.lint]
extend-ignore = []  # package-specific additions, if any

[tool.ruff.lint.extend-per-file-ignores]
"tests/*" = ["S101"]  # asserts are the point of a test
```

Use `extend-per-file-ignores` for a package's own carve-outs, not `per-file-ignores`. A
`per-file-ignores` table in `pyproject.toml` replaces the one in the base file rather than
adding to it, so the base file's exemptions for tests and migrations would stop applying.

The base selects ruff's pydocstyle rules (`D`) with the Google convention, so every module,
class, function and method needs a docstring in that style. `D401` is selected as well, so a
summary line is in the imperative ("Return the scheme.", not "Returns the scheme."). The Google
convention would otherwise turn it off. Two rules are off: `D107`,
because constructor arguments are documented in the class docstring, and `D106`, for a
model's or form's inner `Meta` class. Tests, migrations and `conftest.py` files are exempt
from all `D` rules.

This split is the standard, and the filename is part of it: the base config under a name
ruff does **not** auto-discover, and the package's own settings in `pyproject.toml`. Do not
rename the base file to `ruff.toml` or `.ruff.toml`. Ruff discovers both, and when either is
present in a directory it uses that file *instead of* the `[tool.ruff]` section in
`pyproject.toml` rather than merging the two, so the package's `extend`, per-file-ignores
and format settings would quietly stop applying while lint carried on reporting success.
Ruff's documentation gives the order: `.ruff.toml` takes precedence over `ruff.toml`, which
takes precedence over `pyproject.toml`. Confirmed against ruff 0.15.22.

Once extending, a package's own `[tool.ruff]` holds only its remainder: additional ignored
rules under `[tool.ruff.lint] extend-ignore`, additional excluded paths under
`extend-exclude`, per-file carve-outs for tests and examples under
`extend-per-file-ignores`, and any
`[tool.ruff.format]` keys that differ from the shared ones — never a restatement of the
shared rule set. `line-length` and `target-version` stay unset in both files: line length
defaults to 88 (matching Black), and target-version is inferred from the package's own
`requires-python`, so leaving both alone is what keeps them from drifting.

## Reusable Workflows

Downstream repositories can call these workflows directly from their own workflow files.

### How the workflows run

`build.yml`, `tests.yml` and `docs.yml` install uv with
[`astral-sh/setup-uv`](https://github.com/astral-sh/setup-uv), which also provides the
Python interpreter, then build the environment with `uv sync --locked`. `--locked` fails
the job when `uv.lock` is out of date with `pyproject.toml`, rather than re-resolving and
testing whatever that produces. That sync is the lockfile consistency check. Every tool
after it runs through `uv run` against the environment as synced.

The uv version is not pinned here. `setup-uv` uses the repository's
[`required-version`](https://docs.astral.sh/uv/reference/settings/#required-version) when
it sets one, and the latest release otherwise.

Package metadata is checked with `twine check` over the built wheel and sdist, which reads
it the way PyPI's upload endpoint does.

### Draft pull requests and skipped tests

A draft pull request runs no checks from `build.yml`, `tests.yml` or `docs.yml`. Callers
add `ready_for_review` to the `pull_request` types, so marking the pull request ready starts
them:

```yaml
on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]
  push:
    branches: [main]
```

Without it, a pull request marked ready has no checks until the next push.

`tests.yml` starts with a cheap `Scope` job that reads the diff. The tests are skipped when
every changed file is documentation (`docs/`, `*.md`, `*.rst`, `changelog.d/`,
`.readthedocs.yaml`), or when the change is a release and nothing else: the version line in
`pyproject.toml`, the project's own entry in `uv.lock`, `CHANGELOG.md` and `changelog.d/`.
The same rule applies to a push to the default branch, so merging a release pull request
does not run the suite again. A diff that cannot be read runs the tests.

Do not add `paths:` filters to the triggers. A workflow that never starts leaves its
required checks pending, and the pull request can never merge. A skipped test leg still
starts, runs no step, and reports success under its usual name, so required check names do
not change. (A matrix job skipped with `if:` reports under the unexpanded name,
`Test Python ${{ matrix.python-version }}, ...`, which no required check matches.) The
workflow's `ran` output says whether the tests ran.

### Failing tests on the default branch

`main-status.yml` keeps one open issue, "Tests failing on main", labelled `main-failing`.
It is opened, or its body rewritten with the latest failing run, when the tests fail on a
push to the default branch, and closed when they pass again. A push that needed no tests
leaves it as it is. No comment is added per run.

```yaml
  report-main:
    needs: call-tests
    if: ${{ always() && github.event_name == 'push' }}
    permissions:
      contents: read
      issues: write
    uses: django-mvp/shared/.github/workflows/main-status.yml@v0.8.0
    with:
      result: ${{ needs.call-tests.result }}
      ran: ${{ needs.call-tests.outputs.ran }}
```

### Conflicting lockfiles

`fix-lockfile-conflicts.yml` runs on a push to the default branch. For each open pull
request from a branch in the same repository that now conflicts with it, it merges the
default branch into the branch when the only conflicted files are `uv.lock` or
`package-lock.json`. It takes the default branch's copy, regenerates it with `uv lock` or
`npm install --package-lock-only`, and pushes the merge commit. Any other conflict, a fork
and a Dependabot branch are left alone.

```yaml
  fix-lockfiles:
    if: ${{ github.event_name == 'push' }}
    permissions:
      contents: write
      pull-requests: read
    uses: django-mvp/shared/.github/workflows/fix-lockfile-conflicts.yml@v0.8.0
```

It pushes with `GITHUB_TOKEN`, and GitHub starts no workflows for a push made with that
token. The branch's checks do not run on the merge commit until someone pushes to it or
closes and reopens the pull request.

### Changelog fragments

A repository can keep its changelog entries as files in `changelog.d/` instead of editing
`## [Unreleased]`, so two pull requests never conflict in `CHANGELOG.md`. Each change adds
a fragment (`uvx scriv create`) with its entries under a Keep a Changelog heading:
`### Added`, `### Changed`, `### Deprecated`, `### Removed`, `### Fixed` or `### Security`.

`prepare-release.yml` collects the fragments with [scriv](https://scriv.readthedocs.io/)
into a `## [vX.Y.Z] - date` section placed under `## [Unreleased]`, in the layout the
changelog already has, and deletes them. A repository with no `changelog.d/` fragments
keeps the earlier behaviour: whatever is under `## [Unreleased]` becomes the new section.
A changelog with entries under `## [Unreleased]` and fragments at once stops the release,
because the two would end up in separate sections.

To create fragments locally, paste `templates/scriv.toml` into `pyproject.toml`. The
release uses the same settings when a repository has none.

`unreleased-changes.yml` answers whether the waiting fragments are all fixes. Its
`only-fixes` output is `true` when there is at least one fragment and every entry is under
`### Fixed` or `### Security`, which a scheduled patch release can check before it runs
`prepare-release.yml`.

### Build

Reusable workflow: .github/workflows/build.yml

Required inputs:

- source-dir

Optional inputs:

- python-version (default: 3.13)
- uv-sync-args (default: empty)

Example caller workflow:

```yaml
name: Build

on:
  push:
    branches: [main]
  pull_request:

jobs:
  build:
    uses: django-mvp/shared/.github/workflows/build.yml@v0.6.0
    with:
      source-dir: mvp
      python-version: "3.13"
```

### Tests

Reusable workflow: .github/workflows/tests.yml

Required inputs:

- coverage-package

Optional inputs:

- python-versions (default: ["3.12", "3.13"])
- django-versions (default: ["5.2", "6.0", "6.1"])
- uv-sync-args (default: empty)
- coverage-python-version (default: 3.13)
- coverage-django-version (default: 5.2)
- install-playwright (default: false)
- browser-marker (default: empty)
- parallel (default: true)
- timeout-minutes (default: 10)

Each matrix leg installs the latest patch release of its Django series over the locked
environment and fails if the Django it then imports is not that series, so a leg labelled
6.0 cannot quietly run on 6.1.

The `django-versions` default is every Django release currently supported upstream, and it
moves with them. Leave it unset to keep testing against that set as it changes. Pass it only
to test a deliberately different set, for example a project that deploys one release.

The tests run in parallel, with one [pytest-xdist](https://pytest-xdist.readthedocs.io/)
worker per logical core (`pytest -n logical`), on every leg including the coverage one.
pytest-xdist comes with the `test` bundle. A repository that does not install it still
gets a serial run, with a notice in the job log. Under pytest-xdist each worker has its own
test database and its own live server, so tests have to be independent of each other and
of the order they run in. Set `parallel: false` for a suite that only passes when run
serially.

Browser tests behave the same on every Python and Django release and take most of a suite's
time. Set `browser-marker` to the marker they carry, for example `e2e`, and only the coverage
leg (`coverage-python-version`, `coverage-django-version`) installs Playwright and runs them.
Every other leg runs `pytest -m "not <marker>"`. Leave it empty to run every test on every
leg.

```yaml
jobs:
  call-tests:
    uses: django-mvp/shared/.github/workflows/tests.yml@v0.7.0
    with:
      coverage-package: mvp
      install-playwright: true
      browser-marker: e2e
```

The workflow passes `-n logical` on the command line, which takes precedence over a `-n`
in the repository's own pytest configuration. It sets nothing else. A repository that
wants a different distribution mode sets it in its own configuration, for example
`addopts = ["--dist=loadscope"]`.

Each test job is cancelled after `timeout-minutes`, so a run that hangs fails quickly
instead of holding a runner. Raise it for a suite that needs longer than ten minutes:

```yaml
jobs:
  tests:
    uses: django-mvp/shared/.github/workflows/tests.yml@v0.6.0
    secrets: inherit
    with:
      coverage-package: mvp
      timeout-minutes: 20
```

Example caller workflow:

```yaml
name: Tests

on:
  push:
    branches: [main]
  pull_request:

jobs:
  tests:
    uses: django-mvp/shared/.github/workflows/tests.yml@v0.6.0
    secrets: inherit
    with:
      coverage-package: mvp
```

### Docs Deployment

Reusable workflow: .github/workflows/docs.yml

Optional inputs:

- python-version (default: 3.13)
- uv-sync-args (default: empty)

Example caller workflow:

```yaml
name: Docs

on:
  push:
    branches: [main]

jobs:
  docs:
    uses: django-mvp/shared/.github/workflows/docs.yml@v0.6.0
    with:
      python-version: "3.13"
```

### Release

Reusable workflow: .github/workflows/release.yml

Behavior:

- Looks for a version tag (v*) on the triggering commit.
- Creates a GitHub Release only when a matching tag exists.

Outputs:

- tag

Example caller workflow:

```yaml
name: Release

on:
  workflow_run:
    workflows: ["Build"]
    types: [completed]

jobs:
  release:
    if: ${{ github.event.workflow_run.conclusion == 'success' }}
    uses: django-mvp/shared/.github/workflows/release.yml@v0.6.0
    secrets: inherit
```

## Composite Actions

### publish-pypi

Composite action: .github/actions/publish-pypi

Builds the package with `uv build` and publishes it to PyPI through trusted publishing. It
has to be called from the repository's own top-level workflow, not from a reusable one, so
that the workflow reference in the OIDC token matches the trusted publisher configured on
PyPI.

Required inputs:

- ref: the git ref to check out and build

Optional inputs:

- python-version (default: 3.13)
- skip-existing (default: false): skip the upload when this version is already on PyPI

## Version Pinning Recommendation

When referencing reusable workflows from downstream projects, pin to a tag instead of main:

- Recommended: @v0.6.0
- Avoid for production stability: @main

## Contributing

Every change follows [`CONSTITUTION.md`](https://github.com/django-mvp/shared/blob/main/CONSTITUTION.md), with the rules for tests
and code documentation in
[`docs/contributing/standards/`](https://github.com/django-mvp/shared/blob/main/docs/contributing/standards). Open an issue before
changing a workflow, a bundle or a template, and name the downstream surface it affects.

## Changelog

Released changes are in [`CHANGELOG.md`](https://github.com/django-mvp/shared/blob/main/CHANGELOG.md).
Record each change as a file in `changelog.d/` (`uvx scriv create`) and never edit `CHANGELOG.md`;
the release collects the files into it.

## License

MIT. See [`LICENSE`](https://github.com/django-mvp/shared/blob/main/LICENSE).
