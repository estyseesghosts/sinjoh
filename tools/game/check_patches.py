#!/usr/bin/env python3
"""Fail when a source tree under build/ is not its pin plus its patches.

`bootstrap.py` applies every patch with `git apply`, which leaves no commit
behind. A tree can also be copied, restored or edited by hand, and then the
build silently compiles something other than what patches/ describes. This
applies each stack, in order, to the pinned commit in a scratch git index and
compares the result with the files on disk. It finds a patch that was never
applied, a patch that no longer applies and an edit that no patch records. It
changes nothing in the tree.

    python3 tools/game/check_patches.py            # exit 1 on any difference
    python3 tools/game/check_patches.py --quiet    # only the exit status and errors
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent

# Patch folder and the tree it belongs to, as bootstrap.py prepares them.
PATCH_STACKS = (
    ("pokeplatinum", "upstream"),
    ("NitroSDK", "NitroSDK"),
    ("NitroSystem", "NitroSystem"),
)

# Files the game's build writes into the trees (prepare_game_headers.py).
GENERATED = frozenset({"include/nitro/fx/fx_const.h"})


def check_stack(tree: Path, patches: list[Path]) -> list[str]:
    """Compares one tree with its pinned commit plus its patches.

    Args:
        tree: The git work tree to check.
        patches: The patches that belong to it, in order.

    Returns:
        One line per problem, or an empty list when the tree matches.
    """
    if not (tree / ".git").exists():
        return [f"{tree} is missing: run python3 tools/game/bootstrap.py"]
    with tempfile.TemporaryDirectory() as scratch:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(scratch) / "index")}

        def git(*args: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                ["git", *args], cwd=tree, env=env, check=False, text=True, capture_output=True
            )

        read = git("read-tree", "HEAD")
        if read.returncode != 0:
            return [f"{tree}: {read.stderr.strip()}"]
        for patch in patches:
            applied = git("apply", "--cached", str(patch))
            if applied.returncode != 0:
                return [f"{patch.name} does not apply: {applied.stderr.strip()}"]
        git("update-index", "--refresh", "-q")
        changed = git("diff-files", "--name-status")
        untracked = git("ls-files", "--others", "--exclude-standard")
        problems = [f"{tree.name}: {line}" for line in changed.stdout.splitlines()]
        for line in untracked.stdout.splitlines():
            if line not in GENERATED:
                problems.append(f"{tree.name}: not in any patch: {line}")
        return problems


def check(root: Path, quiet: bool = False) -> int:
    """Checks every stack and returns the process exit status."""
    problems: list[str] = []
    total = 0
    for name, folder in PATCH_STACKS:
        patches = sorted((root / "patches" / name).glob("*.patch"))
        total += len(patches)
        problems += check_stack(root / "build" / folder, patches)
    for problem in problems:
        print(problem, file=sys.stderr)
    if not quiet and not problems:
        print(f"build/ matches its pins plus {total} patches")
    return 1 if problems else 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    raise SystemExit(check(args.root.resolve(), args.quiet))


if __name__ == "__main__":
    main()
