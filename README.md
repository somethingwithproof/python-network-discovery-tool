<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# hostcensus

[![CI](https://github.com/somethingwithproof/python-network-discovery-tool/actions/workflows/ci.yml/badge.svg)](https://github.com/somethingwithproof/python-network-discovery-tool/actions/workflows/ci.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/somethingwithproof/python-network-discovery-tool/badge)](https://scorecard.dev/viewer/?uri=github.com/somethingwithproof/python-network-discovery-tool)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/15324/badge)](https://www.bestpractices.dev/en/projects/15324)
[![Docs](https://github.com/somethingwithproof/python-network-discovery-tool/actions/workflows/docs.yml/badge.svg)](https://somethingwithproof.github.io/python-network-discovery-tool/)
[![Release](https://img.shields.io/github/v/release/somethingwithproof/python-network-discovery-tool)](https://github.com/somethingwithproof/python-network-discovery-tool/releases/latest)
[![Python 3.12 to 3.15](https://img.shields.io/badge/python-3.12%20to%203.15-blue)](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/pyproject.toml)
[![License: MIT](https://img.shields.io/github/license/somethingwithproof/python-network-discovery-tool)](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/LICENSE)

**Know what is running on your network, and what changed since last week.**

hostcensus scans the networks you administer, identifies the services it finds, and compares
each scan with the last one. A new SSH server, a database that disappeared or a certificate
about to expire shows up as one line in a report.

![hostcensus scans a small network, compares two scans and lists an expiring certificate](https://raw.githubusercontent.com/somethingwithproof/python-network-discovery-tool/main/docs/images/demo.svg)

*Real output, recorded in a Docker test network.*

## Why hostcensus

- **It doesn't cry wolf.** A check that failed is listed as unconfirmed, not as a service that is
  gone.
- **It fits in a cron job.** `diff` and `certs` exit 3 when there is something to look at, and
  every report is also available as JSON.
- **It doesn't need root, a login or an agent.** It reads what services say before login, using
  ordinary connections. SNMP uses the credentials you give it.
- **It handles big networks.** `--format jsonl` accepts up to an IPv4 `/8`. A test of
  1,048,574 loopback addresses on one port took 66 seconds and 57 MB of memory.
  [See how it was measured](https://somethingwithproof.github.io/python-network-discovery-tool/large-networks.html).

It identifies SSH, HTTP, HTTPS, MySQL, SNMP and mail services on Linux and macOS.

## Install

```bash
pipx install git+https://github.com/somethingwithproof/python-network-discovery-tool
```

Wheels are on [GitHub Releases](https://github.com/somethingwithproof/python-network-discovery-tool/releases/latest).

## Try it

Scan only networks that you administer or have permission to test.

```bash
hostcensus scan 192.168.1.0/24 --save-snapshot monday.json
hostcensus scan 192.168.1.0/24 --save-snapshot tuesday.json
hostcensus diff monday.json tuesday.json
hostcensus certs tuesday.json --within 30d
```

The [quick start](https://somethingwithproof.github.io/python-network-discovery-tool/quick-start.html)
explains the output.

## hostcensus or nmap?

Use nmap to investigate a host: it knows thousands of services, scans UDP and detects operating
systems. Use hostcensus to run the same inventory every day and see what changed. hostcensus
can also use nmap to find hosts.
[Compare them in detail](https://somethingwithproof.github.io/python-network-discovery-tool/nmap.html).

## Documentation

- [User guide](https://somethingwithproof.github.io/python-network-discovery-tool/user-guide.html)
- [Command reference](https://somethingwithproof.github.io/python-network-discovery-tool/cli.html)
- [Troubleshooting](https://somethingwithproof.github.io/python-network-discovery-tool/troubleshooting.html)
- [Moving from netprobe](https://somethingwithproof.github.io/python-network-discovery-tool/migrating.html)
- [Translated READMEs](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/docs/i18n/README.md)

## Project

Every release has checksums and signed build provenance.
[Verify a release](https://somethingwithproof.github.io/python-network-discovery-tool/releasing.html) ·
[Roadmap](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/ROADMAP.md) ·
[Contributing](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/CONTRIBUTING.md) ·
[Security policy](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/SECURITY.md) ·
[Changelog](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/CHANGES.md)

hostcensus is released under the [MIT License](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/LICENSE).
