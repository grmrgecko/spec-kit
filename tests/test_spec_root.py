"""Tests for the spec root: the directory that holds feature directories.

A project with one `.specify/` at its root can keep each sub project's specs
in its own spec root (for example `apps/web/specs`). The spec root is chosen
with `--spec-root` (`-SpecRoot` in PowerShell) or `SPECIFY_SPEC_ROOT`, and
defaults to `specs`. A relative value is joined to the project root, and the
spec root's parent must exist so a typo errors instead of creating a new tree.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import requires_bash
from tests.parity_helpers import (
    HAS_POWERSHELL,
    bash_cmd,
    clean_env,
    install_scripts,
    make_repo,
    ps_cmd,
    py_cmd,
    run,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = "create-new-feature"
GIT_EXT = PROJECT_ROOT / "extensions" / "git" / "scripts"
GIT_EXT_BASH = GIT_EXT / "bash" / "create-new-feature-branch.sh"
GIT_EXT_PY = GIT_EXT / "python" / "create_new_feature_branch.py"
GIT_EXT_PS = GIT_EXT / "powershell" / "create-new-feature-branch.ps1"

VARIANTS = [
    pytest.param("bash", marks=requires_bash),
    "python",
    pytest.param(
        "powershell",
        marks=pytest.mark.skipif(not HAS_POWERSHELL, reason="no PowerShell available"),
    ),
]


def _setup_repo(tmp_path: Path) -> Path:
    repo = make_repo(tmp_path)
    install_scripts(repo, SCRIPT)
    templates = repo / ".specify" / "templates"
    templates.mkdir(parents=True)
    (templates / "spec-template.md").write_text("# Spec\n", encoding="utf-8")
    (repo / "apps" / "web").mkdir(parents=True)
    return repo


def _create(
    variant: str,
    repo: Path,
    short_name: str,
    *,
    spec_root: str | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    if variant == "powershell":
        args = ["-Json", "-ShortName", short_name]
        if spec_root is not None:
            args += ["-SpecRoot", spec_root]
        return run(ps_cmd(repo, SCRIPT, *args, "feature"), repo, env=env)
    args = ["--json", "--short-name", short_name]
    if spec_root is not None:
        args += ["--spec-root", spec_root]
    build = bash_cmd if variant == "bash" else py_cmd
    return run(build(repo, SCRIPT, *args, "feature"), repo, env=env)


def _json(stdout: str) -> dict:
    for line in stdout.splitlines():
        if line.strip().startswith("{"):
            return json.loads(line)
    raise AssertionError(f"no JSON line in output: {stdout!r}")


def _feature_json(repo: Path) -> str:
    data = json.loads((repo / ".specify" / "feature.json").read_text(encoding="utf-8"))
    return data["feature_directory"]


# ── create-new-feature: positive ────────────────────────────────────────────


@pytest.mark.parametrize("variant", VARIANTS)
def test_spec_root_flag_creates_feature_in_sub_project(variant: str, tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)

    result = _create(variant, repo, "login", spec_root="apps/web/specs")

    assert result.returncode == 0, result.stderr
    assert (repo / "apps" / "web" / "specs" / "001-login" / "spec.md").is_file()
    assert not (repo / "specs").exists()
    assert _json(result.stdout)["FEATURE_NUM"] == "001"
    assert _feature_json(repo) == "apps/web/specs/001-login"


@pytest.mark.parametrize("variant", VARIANTS)
def test_each_spec_root_numbers_independently(variant: str, tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)
    (repo / "specs" / "007-root-feature").mkdir(parents=True)
    (repo / "apps" / "web" / "specs" / "002-web-feature").mkdir(parents=True)

    web = _create(variant, repo, "web-next", spec_root="apps/web/specs")
    root = _create(variant, repo, "root-next")

    assert web.returncode == 0, web.stderr
    assert root.returncode == 0, root.stderr
    assert _json(web.stdout)["FEATURE_NUM"] == "003"
    assert _json(root.stdout)["FEATURE_NUM"] == "008"


@pytest.mark.parametrize("variant", VARIANTS)
def test_env_var_selects_spec_root(variant: str, tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)
    env = {**clean_env(), "SPECIFY_SPEC_ROOT": "apps/web/specs"}

    result = _create(variant, repo, "from-env", env=env)

    assert result.returncode == 0, result.stderr
    assert (repo / "apps" / "web" / "specs" / "001-from-env").is_dir()


@pytest.mark.parametrize("variant", VARIANTS)
def test_flag_wins_over_env_var(variant: str, tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)
    (repo / "apps" / "api").mkdir(parents=True)
    env = {**clean_env(), "SPECIFY_SPEC_ROOT": "apps/web/specs"}

    result = _create(variant, repo, "flagged", spec_root="apps/api/specs", env=env)

    assert result.returncode == 0, result.stderr
    assert (repo / "apps" / "api" / "specs" / "001-flagged").is_dir()
    assert not (repo / "apps" / "web" / "specs").exists()


@pytest.mark.parametrize("variant", VARIANTS)
def test_relative_spec_root_is_joined_to_project_root_not_cwd(
    variant: str, tmp_path: Path
) -> None:
    repo = _setup_repo(tmp_path)
    if variant == "powershell":
        cmd = ps_cmd(repo, SCRIPT, "-Json", "-ShortName", "rel", "-SpecRoot", "apps/web/specs", "x")
    else:
        build = bash_cmd if variant == "bash" else py_cmd
        cmd = build(repo, SCRIPT, "--json", "--short-name", "rel", "--spec-root", "apps/web/specs", "x")
    cmd_result = subprocess.run(
        cmd,
        cwd=repo / "apps" / "web",
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        env=clean_env(),
    )

    assert cmd_result.returncode == 0, cmd_result.stderr
    assert (repo / "apps" / "web" / "specs" / "001-rel").is_dir()
    assert not (repo / "apps" / "web" / "apps").exists()


@pytest.mark.parametrize("variant", VARIANTS)
def test_absolute_spec_root_with_trailing_slash(variant: str, tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)
    target = repo / "apps" / "web" / "specs"

    result = _create(variant, repo, "abs", spec_root=str(target) + "/")

    assert result.returncode == 0, result.stderr
    assert (target / "001-abs").is_dir()
    assert _feature_json(repo) == "apps/web/specs/001-abs"


# ── create-new-feature: negative ────────────────────────────────────────────


@pytest.mark.parametrize("variant", VARIANTS)
def test_missing_parent_errors_without_creating_anything(variant: str, tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)

    result = _create(variant, repo, "typo", spec_root="apps/wbe/specs")

    assert result.returncode != 0
    assert "Spec root parent directory does not exist: apps/wbe/specs" in result.stderr
    assert not (repo / "apps" / "wbe").exists()
    assert not (repo / "specs").exists()
    assert not (repo / ".specify" / "feature.json").exists()


@pytest.mark.parametrize("variant", VARIANTS)
def test_spec_root_that_is_a_file_errors(variant: str, tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)
    (repo / "apps" / "web" / "specs").write_text("not a dir", encoding="utf-8")

    result = _create(variant, repo, "file", spec_root="apps/web/specs")

    assert result.returncode != 0
    assert "Spec root is not a directory: apps/web/specs" in result.stderr
    assert not (repo / ".specify" / "feature.json").exists()


@pytest.mark.parametrize("variant", VARIANTS)
def test_invalid_env_var_errors(variant: str, tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)
    env = {**clean_env(), "SPECIFY_SPEC_ROOT": "apps/nope/specs"}

    result = _create(variant, repo, "env-typo", env=env)

    assert result.returncode != 0
    assert "Spec root parent directory does not exist" in result.stderr
    assert not (repo / "specs").exists()


@pytest.mark.parametrize("variant", ["bash", "python"])
def test_spec_root_flag_requires_value(variant: str, tmp_path: Path) -> None:
    if variant == "bash" and shutil.which("bash") is None:
        pytest.skip("bash not available")
    repo = _setup_repo(tmp_path)
    build = bash_cmd if variant == "bash" else py_cmd

    for cmd in (
        build(repo, SCRIPT, "feature", "--spec-root"),
        build(repo, SCRIPT, "--spec-root", "--json", "feature"),
        build(repo, SCRIPT, "--spec-root", "", "feature"),
    ):
        result = run(cmd, repo)
        assert result.returncode != 0
        assert "--spec-root requires a value" in result.stderr

    assert not (repo / "specs").exists()


# ── git extension branch numbering ──────────────────────────────────────────


def _git_ext_cmd(variant: str, *args: str) -> list[str]:
    if variant == "bash":
        return ["bash", str(GIT_EXT_BASH), *args]
    if variant == "python":
        return [sys.executable, str(GIT_EXT_PY), *args]
    from tests.parity_helpers import POWERSHELL_EXE

    ps_args = [
        {"--json": "-Json", "--dry-run": "-DryRun", "--spec-root": "-SpecRoot"}.get(a, a)
        for a in args
    ]
    return [POWERSHELL_EXE, "-NoProfile", "-File", str(GIT_EXT_PS), *ps_args]


def _run_git_ext(
    variant: str, repo: Path, *args: str, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        _git_ext_cmd(variant, *args),
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        env=env if env is not None else clean_env(),
    )


@pytest.mark.parametrize("variant", VARIANTS)
def test_git_ext_numbers_from_spec_root(variant: str, tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)
    (repo / "specs" / "009-root").mkdir(parents=True)
    (repo / "apps" / "web" / "specs" / "004-web").mkdir(parents=True)

    flagged = _run_git_ext(
        variant, repo, "--json", "--dry-run", "--spec-root", "apps/web/specs", "next"
    )
    from_env = _run_git_ext(
        variant,
        repo,
        "--json",
        "--dry-run",
        "next",
        env={**clean_env(), "SPECIFY_SPEC_ROOT": "apps/web/specs"},
    )
    default = _run_git_ext(variant, repo, "--json", "--dry-run", "next")

    assert flagged.returncode == 0, flagged.stderr
    assert from_env.returncode == 0, from_env.stderr
    assert default.returncode == 0, default.stderr
    assert _json(flagged.stdout)["FEATURE_NUM"] == "005"
    assert _json(from_env.stdout)["FEATURE_NUM"] == "005"
    assert _json(default.stdout)["FEATURE_NUM"] == "010"


@pytest.mark.parametrize("variant", VARIANTS)
def test_git_ext_invalid_spec_root_errors(variant: str, tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)

    result = _run_git_ext(
        variant, repo, "--json", "--dry-run", "--spec-root", "apps/wbe/specs", "next"
    )

    assert result.returncode != 0
    assert "Spec root parent directory does not exist" in result.stderr


def _install_git_ext_without_core(tmp_path: Path) -> Path:
    """A project whose git extension cannot find the core scripts, as with an
    older core that predates resolve_spec_root."""
    repo = tmp_path / "proj"
    (repo / ".specify").mkdir(parents=True)
    (repo / "apps" / "web").mkdir(parents=True)
    for sub in ("bash", "python"):
        dest = repo / ".specify" / "extensions" / "git" / "scripts" / sub
        shutil.copytree(GIT_EXT / sub, dest, ignore=shutil.ignore_patterns("__pycache__"))
    return repo


@pytest.mark.parametrize("variant", [pytest.param("bash", marks=requires_bash), "python"])
def test_git_ext_refuses_spec_root_without_core_resolver(
    variant: str, tmp_path: Path
) -> None:
    repo = _install_git_ext_without_core(tmp_path)
    scripts = repo / ".specify" / "extensions" / "git" / "scripts"
    if variant == "bash":
        cmd = ["bash", str(scripts / "bash" / "create-new-feature-branch.sh")]
    else:
        cmd = [sys.executable, str(scripts / "python" / "create_new_feature_branch.py")]

    def _run(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [*cmd, *args],
            cwd=repo,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            env=env if env is not None else clean_env(),
        )

    flagged = _run("--json", "--dry-run", "--spec-root", "apps/web/specs", "next")
    from_env = _run(
        "--json", "--dry-run", "next", env={**clean_env(), "SPECIFY_SPEC_ROOT": "apps/web/specs"}
    )
    default = _run("--json", "--dry-run", "next")

    for result in (flagged, from_env):
        assert result.returncode != 0
        assert "require updated Spec Kit core scripts" in result.stderr
    assert default.returncode == 0, default.stderr
    assert _json(default.stdout)["FEATURE_NUM"] == "001"
