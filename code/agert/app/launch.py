"""Shared startup working-directory helpers and unified ``agert`` CLI entry point.

Provides ``add_cwd``, ``enter_cwd``, and ``prepare_config`` for the four front-end
module entry points (``cli``, ``web``, ``mcp``, ``sdk``), plus ``main`` backing
the ``agert`` console script. Direct ``--config`` runs stay pure Python without
loading ``.env``; recipe runs delegate to ``code/recipes/run.sh`` via
``os.execv`` so Bash ``.env`` setup and SGLang environment switching stay in one
place.
"""

from __future__ import annotations

import importlib
import os
from pathlib import Path
import shutil
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import argparse
    from collections.abc import Sequence

# Supported front-end and server subcommands accepted by ``agert``.
APPS: tuple[str, ...] = ("cli", "web", "mcp", "sdk", "serve")
# Recipe family prefixes used to distinguish recipe paths from SDK prompt text.
_RECIPE_PREFIXES: tuple[str, ...] = ("api/", "sglang/", "vllm/")

USAGE: str = """\
Usage:
  agert [-C DIR] [cli|web|mcp|sdk|serve] [RECIPE] [ARGS...]
  agert [-C DIR] [cli|web|mcp|sdk] --config PATH [ARGS...]

Options:
  -C, --cwd DIR   Run the agent in DIR instead of the current directory.
  -h, --help      Show this message and exit.

Without a subcommand, agert runs cli.
With --config (or AGERT_CONFIG in the shell), agert runs directly in Python
without reading AgeRT/.env. With a recipe—or with neither --config nor a
recipe—agert delegates to code/recipes/run.sh, which reads AgeRT/.env and
falls back to AGERT_RECIPE or AGERT_CONFIG when configured.
"""


def add_cwd(parser: argparse.ArgumentParser) -> None:
    """Register the ``-C`` / ``--cwd`` working-directory option on ``parser``.

    Args:
        parser: Front-end ``ArgumentParser`` accepting startup flags.
    """
    parser.add_argument(
        "-C",
        "--cwd",
        metavar="DIR",
        help="working directory for the agent instead of the current directory",
    )


def enter_cwd(cwd: str | os.PathLike[str] | None) -> Path | None:
    """Validate and switch the process working directory to ``cwd``.

    Args:
        cwd: Target working directory path, or ``None`` to keep the current
            directory unchanged.

    Returns:
        Resolved current working directory after switching, or ``None`` when
        ``cwd`` is ``None``.
    """
    if cwd is None:
        return None
    raw = os.fspath(cwd)
    if not raw:
        sys.exit("working directory must not be empty")
    target = Path(raw).expanduser()
    if not target.exists():
        sys.exit(f"working directory does not exist: {target}")
    if not target.is_dir():
        sys.exit(f"working directory is not a directory: {target}")
    try:
        os.chdir(target)
    except OSError as error:
        sys.exit(f"cannot enter working directory {target}: {error.strerror or error}")
    return Path.cwd()


def prepare_config(
    config: str | os.PathLike[str], cwd: str | os.PathLike[str] | None
) -> Path:
    """Resolve ``config`` against the caller directory, then switch to ``cwd``.

    Resolving ``config`` first ensures relative configuration paths passed
    alongside ``-C`` / ``--cwd`` still point to the caller's original location
    after ``os.chdir``.

    Args:
        config: Path to the JSON configuration file.
        cwd: Optional target working directory to enter before building the
            agent.

    Returns:
        Absolute resolved ``Path`` to the configuration file.
    """
    resolved = Path(config).expanduser().resolve()
    enter_cwd(cwd)
    return resolved


def find_run_script() -> Path | None:
    """Locate ``code/recipes/run.sh`` from ``AGERT_HOME`` or the editable tree.

    Returns:
        Resolved ``Path`` to ``run.sh`` if found, otherwise ``None``.
    """
    candidates: list[Path] = []
    home = os.environ.get("AGERT_HOME")
    if home:
        base = Path(home).expanduser()
        candidates.extend([base / "code" / "recipes" / "run.sh", base / "recipes" / "run.sh"])
    # Editable layout: <repo>/code/agert/app/launch.py -> <repo>/code/recipes/run.sh.
    candidates.append(Path(__file__).resolve().parents[2] / "recipes" / "run.sh")
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    return None


def _take_cwd(args: list[str]) -> tuple[str | None, list[str]]:
    """Consume leading ``-C`` / ``--cwd`` options before the next positional token.

    Args:
        args: Remaining command-line tokens.

    Returns:
        Pair ``(cwd, rest)`` where ``cwd`` is the last extracted directory (or
        ``None`` if absent) and ``rest`` holds the unconsumed trailing tokens.
    """
    cwd: str | None = None
    index = 0
    while index < len(args):
        token = args[index]
        if token in ("-C", "--cwd"):
            if index + 1 >= len(args):
                sys.exit(f"option {token} requires a directory")
            cwd = args[index + 1]
            index += 2
        elif token.startswith("--cwd="):
            cwd = token[len("--cwd=") :]
            index += 1
        elif token.startswith("-C") and len(token) > 2:
            cwd = token[2:]
            index += 1
        else:
            break
        if cwd == "":
            sys.exit("working directory must not be empty")
    return cwd, args[index:]


def _has_config_flag(args: Sequence[str]) -> bool:
    """Return whether ``--config`` appears in ``args`` before a ``--`` separator.

    Args:
        args: Remaining tokens after the subcommand.

    Returns:
        ``True`` if ``--config`` or ``--config=...`` is present before ``--``.
    """
    for token in args:
        if token == "--":
            return False
        if token == "--config" or token.startswith("--config="):
            return True
    return False


def _looks_like_recipe(app: str, args: Sequence[str], run_script: Path | None) -> bool:
    """Return whether ``args`` begins with an explicit recipe path for ``app``.

    For ``sdk``, trailing arguments may be literal prompts when using a default
    recipe, so only an existing recipe directory or a known recipe-family prefix
    counts as an explicit recipe.

    Args:
        app: Resolved subcommand name.
        args: Arguments following the subcommand and any leading ``-C`` flag.
        run_script: Located ``run.sh`` path, used to probe recipe directories.

    Returns:
        ``True`` when the first token of ``args`` should be treated as a recipe.
    """
    if not args or args[0] == "--" or args[0].startswith("-"):
        return False
    if app != "sdk":
        return True
    first = args[0]
    if first.startswith(_RECIPE_PREFIXES):
        return True
    return run_script is not None and any(
        (run_script.parent / first / name).is_file() for name in ("sdk.json", "cli.json")
    )


def _run_module(app: str, argv: list[str]) -> None:
    """Import ``agert.app.<app>.__main__`` lazily and invoke its ``main`` function.

    Args:
        app: Front-end module name (``cli``, ``web``, ``mcp``, or ``sdk``).
        argv: Argument list forwarded to that front end's ``main``.
    """
    module = importlib.import_module(f"agert.app.{app}.__main__")
    module.main(argv)


def _exec_run_script(run_script: Path, cwd: str | None, app: str, rest: list[str]) -> None:
    """Replace the current process with ``bash run.sh ...``.

    Args:
        run_script: Resolved path to ``code/recipes/run.sh``.
        cwd: Optional working directory forwarded via leading ``-C``.
        app: Target subcommand (``cli``, ``web``, ``mcp``, ``sdk``, or ``serve``).
        rest: Remaining recipe and front-end arguments.
    """
    bash = shutil.which("bash") or "/bin/bash"
    cmd = [bash, str(run_script)]
    if cwd is not None:
        cmd.extend(["-C", cwd])
    cmd.append(app)
    cmd.extend(rest)
    os.execv(bash, cmd)


def main(argv: Sequence[str] | None = None) -> None:
    """Dispatch ``agert`` invocations to direct Python front ends or ``run.sh``.

    Args:
        argv: Optional argument sequence overriding ``sys.argv[1:]``.
    """
    tokens = list(sys.argv[1:] if argv is None else argv)
    cwd, rest = _take_cwd(tokens)

    if rest and rest[0] in ("-h", "--help"):
        print(USAGE, end="")
        return

    if rest and rest[0] in APPS:
        app, rest = rest[0], rest[1:]
    else:
        app = "cli"

    # Accept -C / --cwd right after the subcommand as well (e.g. ``agert web -C DIR ...``).
    after_cwd, rest = _take_cwd(rest)
    if after_cwd is not None:
        cwd = after_cwd

    if rest in (["-h"], ["--help"]):
        if app == "serve":
            print(USAGE, end="")
            return
        _run_module(app, rest)
        return

    run_script = find_run_script()
    has_recipe = _looks_like_recipe(app, rest, run_script)

    # Direct --config invocations stay pure Python and do not read AgeRT/.env,
    # unless an explicit recipe precedes it (for example ``agert serve <recipe> --config ...``).
    if not has_recipe and _has_config_flag(rest):
        if app == "serve":
            sys.exit("serve requires a SGLang or vLLM recipe, not --config")
        forward = (["-C", cwd] if cwd is not None else []) + rest
        _run_module(app, forward)
        return

    # A shell-exported AGERT_CONFIG runs directly in Python unless overridden by
    # an explicit recipe or a shell-exported AGERT_RECIPE.
    shell_config = os.environ.get("AGERT_CONFIG", "")
    shell_recipe = os.environ.get("AGERT_RECIPE", "")
    if not has_recipe and not shell_recipe and shell_config:
        if app == "serve":
            sys.exit("serve requires a SGLang or vLLM recipe, not AGERT_CONFIG")
        forward = ["--config", shell_config]
        if cwd is not None:
            forward.extend(["-C", cwd])
        forward.extend(rest)
        _run_module(app, forward)
        return

    if run_script is None:
        sys.exit(
            "cannot find code/recipes/run.sh; pass --config PATH, set AGERT_CONFIG, "
            "or set AGERT_HOME to the AgeRT repository"
        )
    _exec_run_script(run_script, cwd, app, rest)
