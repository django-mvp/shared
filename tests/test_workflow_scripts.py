"""Run the scripts embedded in the reusable workflows against real git repositories.

The scripts live in the workflow files because a reusable workflow cannot read other files from
this repository. Each test pulls the script out of its step and runs it as the runner would.
"""

import os
import re
import shutil
import stat
import subprocess
import textwrap
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).parent.parent / ".github" / "workflows"


def step_run(workflow: str, *, step_id: str | None = None, name: str | None = None) -> str:
    data = yaml.safe_load((WORKFLOWS / workflow).read_text())
    for job in data["jobs"].values():
        for step in job["steps"]:
            if (step_id and step.get("id") == step_id) or (name and step.get("name") == name):
                return step["run"]
    raise LookupError(f"{workflow}: no such step")


def heredoc_python(run: str) -> str:
    return re.search(r"<<'PY'\n(.*)\nPY\s*$", run, re.DOTALL).group(1)


def load_module(source: str, tmp_path: Path):
    path = tmp_path / "embedded.py"
    path.write_text(source)
    namespace: dict = {"__name__": "embedded", "__file__": str(path)}
    exec(compile(source, str(path), "exec"), namespace)  # noqa: S102
    return namespace


def git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
    }
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=check, text=True, capture_output=True)


# --- scope -------------------------------------------------------------------------------------

PYPROJECT = '[project]\nname = "demo-pkg"\nversion = "0.1.0"\ndependencies = ["django>=5"]\n'
LOCK = (
    'version = 1\n\n[[package]]\nname = "django"\nversion = "5.2.1"\n\n'
    '[[package]]\nname = "demo-pkg"\nversion = "0.1.0"\nsource = { editable = "." }\n'
)


@pytest.fixture
def scope(tmp_path):
    return load_module(heredoc_python(step_run("tests.yml", step_id="scope")), tmp_path)


def diff_of(tmp_path: Path, changes: dict[str, str | None]) -> str:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    base = {
        "pyproject.toml": PYPROJECT, "uv.lock": LOCK, "CHANGELOG.md": "# Changelog\n\n## [Unreleased]\n",
        "README.md": "readme\n", "src/app.py": "x = 1\n", "docs/index.rst": "docs\n",
        "changelog.d/a.md": "### Fixed\n\n- thing\n",
    }
    for path, text in base.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "base")
    for path, text in changes.items():
        target = repo / path
        if text is None:
            target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
    git(repo, "add", "-A")
    return git(repo, "diff", "--cached", "--no-renames", "--unified=1").stdout


def decide(scope, tmp_path, changes):
    return scope["decide"](diff_of(tmp_path, changes), "demo_pkg")


def test_documentation_only_skips_tests(scope, tmp_path):
    run, _ = decide(scope, tmp_path, {"docs/index.rst": "new\n", "README.md": "new\n", "docs/new/page.md": "x\n"})
    assert run is False


def test_release_only_skips_tests(scope, tmp_path):
    run, reason = decide(scope, tmp_path, {
        "pyproject.toml": PYPROJECT.replace("0.1.0", "0.2.0"),
        "uv.lock": LOCK.replace('name = "demo-pkg"\nversion = "0.1.0"', 'name = "demo-pkg"\nversion = "0.2.0"'),
        "CHANGELOG.md": "# Changelog\n\n## [Unreleased]\n\n## [v0.2.0]\n",
        "changelog.d/a.md": None,
    })
    assert (run, reason) == (False, "only a release changed")


@pytest.mark.parametrize("changes", [
    {"src/app.py": "x = 2\n"},
    {"src/app.py": "x = 2\n", "docs/index.rst": "new\n"},
    {"pyproject.toml": PYPROJECT.replace('"django>=5"', '"django>=6"')},
    {"pyproject.toml": PYPROJECT.replace("0.1.0", "0.2.0").replace('"django>=5"', '"django>=6"')},
    {"uv.lock": LOCK.replace("5.2.1", "5.2.2")},
    {"pyproject.toml": PYPROJECT.replace("0.1.0", "0.2.0"), "src/app.py": "x = 2\n"},
    {"changelog.d/b.md": "### Added\n\n- x\n", ".github/workflows/ci.yml": "on: push\n"},
    {"tests/test_x.py": "def test_x(): pass\n"},
    {},
])
def test_anything_else_runs_tests(scope, tmp_path, changes):
    run, _ = decide(scope, tmp_path, changes)
    assert run is True


def test_unreadable_diff_runs_tests(scope):
    assert scope["decide"]("", "demo_pkg")[0] is True


# --- unreleased fragments ----------------------------------------------------------------------


@pytest.mark.parametrize(("fragments", "expected"), [
    ({}, (False, False)),
    ({"README.md": "# How\n"}, (False, False)),
    ({"a.md": "### Fixed\n\n- a\n"}, (True, True)),
    ({"a.md": "### Fixed\n\n- a\n", "b.md": "## Security\n\n- b\n"}, (True, True)),
    ({"a.md": "### Fixed\n\n- a\n", "b.md": "### Added\n\n- b\n"}, (True, False)),
    ({"a.md": "<!--\n### Added\n- template\n-->\n### Fixed\n\n- a\n"}, (True, True)),
    ({"a.md": "- an entry under no heading\n"}, (True, False)),
    ({"a.md": "### Fixed\n\n### Added\n\n- b\n"}, (True, False)),
])
def test_only_fixes(tmp_path, fragments, expected):
    run = step_run("unreleased-changes.yml", step_id="inspect")
    module = load_module(heredoc_python(run), tmp_path)
    directory = tmp_path / "changelog.d"
    directory.mkdir()
    for name, text in fragments.items():
        (directory / name).write_text(text)
    assert module["inspect"](directory) == expected


# --- lockfile conflicts ------------------------------------------------------------------------


def fake_tool(bin_dir: Path, name: str, body: str) -> None:
    path = bin_dir / name
    path.write_text("#!/usr/bin/env bash\n" + body)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


@pytest.fixture
def lock_repo(tmp_path):
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    work = tmp_path / "work"
    git(tmp_path, "clone", "-q", str(origin), str(work))
    git(work, "checkout", "-q", "-b", "main")
    (work / "uv.lock").write_text("a\nb\nc\n")
    (work / "pyproject.toml").write_text("deps = []\n")
    (work / "app.py").write_text("print(1)\n")
    git(work, "add", "-A")
    git(work, "commit", "-qm", "base")
    git(work, "push", "-q", "origin", "main")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_tool(bin_dir, "uv", 'echo "regenerated by uv" > uv.lock\n')
    fake_tool(bin_dir, "npm", 'echo "regenerated by npm" > package-lock.json\n')
    return work, bin_dir


def run_fix(work: Path, bin_dir: Path, branch: str) -> subprocess.CompletedProcess:
    script = step_run("fix-lockfile-conflicts.yml", step_id="fix")
    return subprocess.run(
        ["bash", "-c", script + f'\nresolve_branch "{branch}"\n'],
        cwd=work, text=True, capture_output=True,
        env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "LOCKFILE_FIX_SOURCE_ONLY": "1",
             "BASE": "main", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@e.com",
             "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@e.com"},
    )


def commit_on(work: Path, branch: str, files: dict[str, str], *, create: bool = False) -> None:
    git(work, "checkout", "-q", *(["-b"] if create else []), branch)
    for name, text in files.items():
        (work / name).write_text(text)
    git(work, "add", "-A")
    git(work, "commit", "-qm", f"change on {branch}")
    git(work, "push", "-q", "origin", branch)


def conflict_setup(work, branch_files, main_files):
    commit_on(work, "feature", branch_files, create=True)
    git(work, "checkout", "-q", "main")
    commit_on(work, "main", main_files)


def test_lockfile_only_conflict_is_merged_and_regenerated(lock_repo):
    work, bin_dir = lock_repo
    conflict_setup(work, {"uv.lock": "a\nB\nc\n", "app.py": "print(2)\n"}, {"uv.lock": "a\nb2\nc\n"})
    result = run_fix(work, bin_dir, "feature")
    assert "merged main and regenerated" in result.stdout, result.stdout + result.stderr
    git(work, "fetch", "-q", "origin")
    assert git(work, "show", "origin/feature:uv.lock").stdout == "regenerated by uv\n"
    assert git(work, "show", "origin/feature:app.py").stdout == "print(2)\n"
    assert git(work, "merge-base", "--is-ancestor", "origin/main", "origin/feature", check=False).returncode == 0


def test_other_conflicts_leave_the_branch_alone(lock_repo):
    work, bin_dir = lock_repo
    conflict_setup(work, {"uv.lock": "a\nB\nc\n", "app.py": "print(2)\n"}, {"uv.lock": "a\nb2\nc\n", "app.py": "print(3)\n"})
    before = git(work, "rev-parse", "origin/feature").stdout
    result = run_fix(work, bin_dir, "feature")
    assert "beyond the lockfiles" in result.stdout
    git(work, "fetch", "-q", "origin")
    assert git(work, "rev-parse", "origin/feature").stdout == before


def test_package_lock_in_a_subdirectory(lock_repo):
    work, bin_dir = lock_repo
    (work / "web").mkdir()
    (work / "web" / "package-lock.json").write_text("1\n2\n3\n")
    git(work, "add", "-A"); git(work, "commit", "-qm", "web"); git(work, "push", "-q", "origin", "main")
    conflict_setup(work, {"web/package-lock.json": "1\nB\n3\n"}, {"web/package-lock.json": "1\nb2\n3\n"})
    result = run_fix(work, bin_dir, "feature")
    assert "merged main and regenerated" in result.stdout, result.stdout + result.stderr
    git(work, "fetch", "-q", "origin")
    assert git(work, "show", "origin/feature:web/package-lock.json").stdout == "regenerated by npm\n"


# --- main status -------------------------------------------------------------------------------


def run_main_status(tmp_path, result, ran, open_issue):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    log = tmp_path / "gh.log"
    log.write_text("")
    listing = '[{"number": 7, "title": "Tests failing on main"}]' if open_issue else "[]"
    fake_tool(bin_dir, "gh", textwrap.dedent(f"""\
        printf '%s %s\\n' "$1" "$2" >> {log}
        if [ "$1 $2" = "issue list" ]; then echo '{listing}'; fi
        if [ "$1 $2" = "label list" ]; then echo other; fi
        """))
    script = step_run("main-status.yml", name="Open, update or close the issue")
    subprocess.run(["bash", "-eo", "pipefail", "-c", script], check=True, capture_output=True, text=True, env={
        **os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "GH_TOKEN": "x", "RESULT": result, "RAN": ran,
        "TITLE": "Tests failing on main", "LABEL": "main-failing", "REPO": "o/r", "SHA": "abcdef1234",
        "RUN_URL": "https://example.com/run/1", "GITHUB_REF_NAME": "main"})
    return [line.split()[:2] for line in log.read_text().splitlines()]


@pytest.mark.parametrize(("result", "ran", "open_issue", "expected_writes"), [
    ("failure", "true", False, [["label", "create"], ["issue", "create"]]),
    ("failure", "true", True, [["issue", "edit"]]),
    ("success", "true", True, [["issue", "close"]]),
    ("success", "false", True, []),
    ("success", "true", False, []),
    ("cancelled", "true", True, []),
])
def test_main_status(tmp_path, result, ran, open_issue, expected_writes):
    calls = run_main_status(tmp_path, result, ran, open_issue)
    writes = [c for c in calls if c not in (["issue", "list"], ["label", "list"])]
    assert writes == expected_writes


# --- changelog fragments -----------------------------------------------------------------------


@pytest.mark.skipif(shutil.which("uvx") is None, reason="needs uvx to fetch scriv")
def test_fragments_are_collected_into_the_existing_format(tmp_path):
    repo = tmp_path / "repo"
    (repo / "changelog.d").mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / "pyproject.toml").write_text('[project]\nname = "demo"\nversion = "0.2.0"\n')
    (repo / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n## [v0.1.0] - 2026-01-01\n\n### Added\n\n- old\n")
    (repo / "changelog.d" / "a.md").write_text("### Fixed\n\n- A fix.\n")
    (repo / "changelog.d" / "b.md").write_text("### Added\n\n- A feature.\n")
    git(repo, "add", "-A"); git(repo, "commit", "-qm", "base")
    script = step_run("prepare-release.yml", name="Update changelog")
    subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=repo, check=True, capture_output=True, text=True,
                   env={**os.environ, "VERSION": "0.2.0"})
    text = (repo / "CHANGELOG.md").read_text()
    assert re.search(r"## \[Unreleased\]\n\n<!-- scriv-insert-here -->\n\n## \[v0\.2\.0\] - \d{4}-\d\d-\d\d\n\n### Added\n\n- A feature\.\n\n### Fixed\n\n- A fix\.\n\n## \[v0\.1\.0\]", text), text
    assert not (repo / "changelog.d" / "a.md").exists()
    assert not (repo / "changelog.d" / "scriv.ini").exists()


def test_without_fragments_the_unreleased_section_is_renamed(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "CHANGELOG.md").write_text("## [Unreleased]\n\n### Added\n\n- x\n")
    script = step_run("prepare-release.yml", name="Update changelog")
    subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=repo, check=True, capture_output=True, text=True,
                   env={**os.environ, "VERSION": "0.2.0"})
    assert re.match(r"## \[Unreleased\]\n\n## \[v0\.2\.0\] - \d{4}-\d\d-\d\d\n\n### Added", (repo / "CHANGELOG.md").read_text())


def test_hand_written_entries_alongside_fragments_are_refused(tmp_path):
    repo = tmp_path / "repo"
    (repo / "changelog.d").mkdir(parents=True)
    (repo / "CHANGELOG.md").write_text("## [Unreleased]\n\n- written by hand\n")
    (repo / "changelog.d" / "a.md").write_text("### Fixed\n\n- A fix.\n")
    script = step_run("prepare-release.yml", name="Update changelog")
    result = subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=repo, capture_output=True, text=True,
                            env={**os.environ, "VERSION": "0.2.0"})
    assert result.returncode != 0
