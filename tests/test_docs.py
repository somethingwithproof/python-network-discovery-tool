# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

"""The documentation names real commands and options, and the quick start works."""

import re
import shlex
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from hostcensus import cli

ROOT = Path(__file__).parents[1]
PAGES = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
FENCE = re.compile(r"```(?:bash|sh|console)\n(.*?)```", re.DOTALL)
APP = typer.main.get_command(cli.app)


def commands(page: Path) -> list[list[str]]:
    """Arguments of every hostcensus command in a page's shell examples."""
    found = []
    for block in FENCE.findall(page.read_text(encoding="utf-8")):
        for line in block.replace("\\\n", " ").splitlines():
            words = shlex.split(line.strip().removeprefix("$ "), comments=True)
            if words[:1] != ["hostcensus"]:
                continue
            stop = next((i for i, w in enumerate(words) if w in {"|", ">", "||", ";"}), None)
            found.append(words[1:stop])
    return found


EXAMPLES = [
    pytest.param(args, id=f"{page.name}: {shlex.join(args)}")
    for page in PAGES
    for args in commands(page)
]


@pytest.mark.parametrize("args", EXAMPLES)
def test_documented_command_parses(args: list[str]) -> None:
    """Parse as the program would, without running the command."""
    if args[0] == "--lang":
        args = args[2:]
    command = APP.commands[args[0]]  # type: ignore[attr-defined]
    command.make_context(args[0], list(args[1:]))


def test_examples_were_found() -> None:
    assert len(EXAMPLES) > 30


def test_every_option_is_in_the_command_reference() -> None:
    reference = (ROOT / "docs" / "cli.md").read_text(encoding="utf-8")
    documented = set(re.findall(r"--[a-z][a-z-]*", reference))
    for name, command in APP.commands.items():  # type: ignore[attr-defined]
        assert f"`{name}`" in reference
        options = {
            option
            for param in command.params
            if not getattr(param, "hidden", False)
            for option in param.opts
            if option.startswith("--")
        }
        assert options <= documented, f"{name}: {sorted(options - documented)}"


def test_quick_start_runs(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    steps = commands(ROOT / "docs" / "quick-start.md")
    assert [step[0] for step in steps] == ["scan", "scan", "diff"]
    for step in steps:
        result = CliRunner().invoke(cli.app, step)
        assert result.exit_code in ({0, 3} if step[0] == "diff" else {0}), result.output
