# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

import runpy
import subprocess
import sys
from unittest.mock import patch

import pytest


def test_python_dash_m_runs_cli(capsys):
    with patch("sys.argv", ["hostcensus", "version"]), pytest.raises(SystemExit) as exit_info:
        runpy.run_module("hostcensus", run_name="__main__")

    assert exit_info.value.code == 0
    assert "hostcensus" in capsys.readouterr().out


@pytest.mark.skipif(sys.version_info < (3, 15), reason="lazy imports need Python 3.15")
def test_cli_start_defers_heavy_imports():
    code = "import sys, hostcensus.cli; print(*sys.modules, sep='\\n')"
    loaded = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout.splitlines()

    assert "hostcensus.scanner" in loaded
    assert not {"cryptography", "defusedxml.ElementTree", "sqlite3", "pysnmp"} & set(loaded)
