<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# hostcensus

[![CI](https://github.com/somethingwithproof/python-network-discovery-tool/actions/workflows/ci.yml/badge.svg)](https://github.com/somethingwithproof/python-network-discovery-tool/actions/workflows/ci.yml)
[![Coverage](https://codecov.io/gh/somethingwithproof/python-network-discovery-tool/graph/badge.svg)](https://codecov.io/gh/somethingwithproof/python-network-discovery-tool)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/somethingwithproof/python-network-discovery-tool/badge)](https://scorecard.dev/viewer/?uri=github.com/somethingwithproof/python-network-discovery-tool)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/15324/badge)](https://www.bestpractices.dev/en/projects/15324)

hostcensus takes an inventory of the services on networks you administer and tells you what
changed since the last scan.

- Identifies SSH, HTTP, HTTPS, MySQL, SNMP and mail services from what they send before login.
- Compares scans, and keeps "the check failed" separate from "the service is gone".
- Lists certificates that expire soon.
- Scans up to an IPv4 `/8`, with a rate limit and flat memory use.
- Runs as an ordinary user on Linux and macOS with Python 3.12 to 3.15.

It is not a replacement for nmap; see
[how they compare](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/docs/nmap.md).

## Install

```bash
pipx install git+https://github.com/somethingwithproof/python-network-discovery-tool
```

Wheels are on [GitHub Releases](https://github.com/somethingwithproof/python-network-discovery-tool/releases/latest).

## Example

```console
$ hostcensus scan 192.168.1.0/24 --save-snapshot tuesday.json
$ hostcensus diff monday.json tuesday.json
$ hostcensus certs tuesday.json --within 30d
```

`diff` and `certs` exit 3 when there is something to look at, so a scheduled script can act
on it. Scan only networks that you administer or have permission to test.

## Documentation

- [Quick start](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/docs/quick-start.md)
- [User guide](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/docs/user-guide.md)
- [Command reference](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/docs/cli.md)
- [Troubleshooting](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/docs/troubleshooting.md)
- [Moving from netprobe](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/docs/migrating.md)
- [Translated READMEs](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/docs/i18n/README.md)

## Project

[Contributing](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/CONTRIBUTING.md) ·
[Security policy](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/SECURITY.md) ·
[Changelog](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/CHANGES.md) ·
[Versioning and releases](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/docs/releasing.md)

hostcensus is released under the [MIT License](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/LICENSE).
