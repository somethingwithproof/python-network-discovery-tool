<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# Configuration

A TOML file can define services and named profiles. `scan` reads it from `--config`, or from
`hostcensus.toml` in the current directory when you use `--profile`.

## Services

```toml
[services.ssh]          # same name as a built-in: replaces it
port = 2222
timeout = 0.5

[services.admin-ui]     # a new service, probed like HTTPS
port = 8443
probe = "https"
```

`probe` is one of `tcp`, `banner`, `ssh`, `smtp`, `mysql`, `http`, `https` or `snmp` and defaults to the service name when that is `ssh`, `mysql`, `http`, `https` or `snmp`, else `tcp`. Only `snmp` uses UDP. Service names are lowercase letters, digits, `-` and `_`. Two services cannot share a port and protocol; history records one state for that pair. `timeout` is optional, in seconds, and at least 0.05. Connect-style probes (`tcp`, `banner`, `ssh`, `smtp`, `mysql`, `http`) default to 0.3 seconds. `snmp` and `https` use the scan `--timeout` when the service does not set `timeout`. `--timeout` does not replace a budget the service already has.

## Profiles

Named profiles share a TOML file with the existing `[services]` definitions. Copy
[hostcensus.example.toml](https://github.com/somethingwithproof/python-network-discovery-tool/blob/main/hostcensus.example.toml) to `hostcensus.toml` and set networks
that you administer:

```toml
[profiles.office]
network = "192.168.1.0/24"
exclusions = ["192.168.1.1"]
services = "ssh,http,https,mysql"
concurrency = 32
timeout = 1.0
max_hosts = 256
backend = "asyncio"
```

```bash
hostcensus profiles --config hostcensus.toml
hostcensus preflight --profile office --config hostcensus.toml
hostcensus scan --profile office --config hostcensus.toml -o report.json
```

Profiles accept `network`, `exclusions`, `services`, `ports`, `backend`, `timeout`,
`concurrency`, `max_hosts`, `max_rate`,
`reverse_dns`, `discover`, `retries`, and `banners`. `services` and `ports` use the existing comma-list
syntax. Explicit CLI options override profile settings; repeated `--exclude`
options add to profile exclusions. An explicit network with `--profile` must be
contained in that profile's IP/CIDR scope. Hostnames remain supported for direct
scans, but cannot be combined with IP exclusions. Host limits apply before
exclusions; the total probe cap still applies afterward. Excluded hosts are
omitted from both service checks and optional Nmap discovery.


## Preflight checks

Every scan performs local preflight checks before target traffic: target/probe
limits, destination access, optional Nmap executable/wrapper availability, history
schema, and a configured TLS CA bundle. `preflight` reports JSON and does not scan
targets or create a history database. It temporarily writes a sibling file to test
destination access without changing existing contents. The default asyncio backend
still requires neither Nmap nor root. Destination paths must be distinct from each
other and the input configuration, including hard links; destination symlinks are
rejected. Failed checks return 1; invalid scope/configuration returns 2.


## SNMP credentials

SNMP secrets are read only from environment variables or from files (`--snmp-*-file`, or the matching `HOSTCENSUS_SNMP_*_FILE` variable), never from command-line values, which other local users can see in the process list. `--snmp-community`, `--snmp-auth-key` and `--snmp-priv-key` with a value exit with code 2 and name the replacement. A secret file must be non-empty UTF-8 of at most 4096 bytes; one trailing newline is ignored, and setting both a variable and a file for the same secret is an error. Errors name the file but never print its contents. Scan reports and history do not intentionally include credential values. The exporter has a separate, explicit `--include-credentials` option described in [Kadupul export](kadupul.md). A community selects SNMPv2c; a user selects SNMPv3, with authentication when an auth key is given and privacy when both keys are given (`snmp_security_level` records which). hostcensus refuses, with exit code 2, to combine a community with a v3 user, to use a privacy key without an auth key, or to use keys without a user, and it never retries a failed v3 query with v2c or a lower security level. Agents that only speak v1/v2c ignore the credential-free v3 discovery, so they show as open only when a community is supplied.

## Output files

Report and export writes require `O_NOFOLLOW` support. On platforms without it,
including Windows, these writes fail without opening or truncating the destination.
New reports and export scripts are owner-only (mode 0600); replacing an existing file preserves its
permissions. Writing to a named pipe with no reader fails at once instead of waiting. A new `--history` database is also created owner-only; an existing one keeps its mode. Log messages always go to stderr, so stdout carries only results. Exports containing credentials always force mode 0600.
