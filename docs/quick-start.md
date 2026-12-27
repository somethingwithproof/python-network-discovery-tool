<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# Quick start

This page installs hostcensus and runs it against your own machine, so it is safe to
follow as written. You need Python 3.12 or newer.

## Install

hostcensus is not on PyPI yet. Install the current source with
[pipx](https://pipx.pypa.io/) or [uv](https://docs.astral.sh/uv/):

```bash
pipx install git+https://github.com/somethingwithproof/python-network-discovery-tool
```

```bash
uv tool install git+https://github.com/somethingwithproof/python-network-discovery-tool
```

To install a release instead, download its wheel from
[GitHub Releases](https://github.com/somethingwithproof/python-network-discovery-tool/releases/latest)
and pass the file to `pipx install`. A release can be older than this documentation.

## Scan

Check your own machine and save a snapshot:

```bash
hostcensus scan 127.0.0.1 --save-snapshot before.json
```

The table shows which services answered and what they said about themselves. Nothing is
sent to any other machine.

## See what changed

Start or stop a service, scan again, and compare:

```bash
hostcensus scan 127.0.0.1 --save-snapshot after.json
hostcensus diff before.json after.json
```

`diff` exits 0 when nothing changed and 3 when something did, so a script can act on it.

## Next

Replace `127.0.0.1` with a network you administer, such as `192.168.1.0/24`. The
[user guide](user-guide.md) covers choosing ports, saving reports and scheduling scans.
