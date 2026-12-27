<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# User guide

## Check a plan before scanning

`preflight` checks the target, limits, output paths and tools, and sends nothing:

```bash
hostcensus preflight 192.168.1.0/24
```

It resolves options and profiles exactly as `scan` does, so when it passes, `scan` starts
with the same plan.

## Scan hosts and networks

```bash
hostcensus scan 192.168.1.10
hostcensus scan db.example.net
hostcensus scan 192.168.1.0/24 10.0.0.0/28 --exclude 192.168.1.1
hostcensus scan --targets-file targets.txt
```

A targets file holds one network or address per line, and `#` starts a comment. Targets
that overlap are scanned once. A hostname must be scanned on its own.

## What is checked

By default each host is checked for SSH (TCP 22), SNMP (UDP 161), MySQL (TCP 3306), HTTP (TCP 80) and HTTPS (TCP 443). TCP ports are tested with a full connect. SNMP is tested with an SNMPv3 engine-discovery request, which any SNMPv3 agent must answer without credentials; agents that only speak v1/v2c will not be detected by this probe. With the asyncio backend a host counts as alive when any probe gets an answer, including a refused connection, so a host that drops every probe has `alive=false` and the error "Host is down"; this does not prove it is physically down. With `--backend nmap`, nmap decides which hosts are alive (ICMP as root, TCP 80/443 otherwise).

See [fingerprints](fingerprints.md) for what is read from each service.

## Choose ports

```bash
hostcensus scan 192.168.1.0/24 --services ssh,https
hostcensus scan 192.168.1.0/24 --ports common --banners
hostcensus scan 192.168.1.10 --ports 1-65535
hostcensus scan mail.example.net --services smtp,imap
```

- `--services` picks from the known services. `smtp`, `ftp`, `pop3` and `imap` are checked
  only when named.
- `--ports` adds plain TCP checks: single ports, ranges, or `common` for about 60
  well-known ports. A port that a selected service covers keeps that service's check.
- `--banners` also reads what those servers say first, to name the protocol. It sends
  nothing, so servers that wait for the client stay unnamed.

## Skip empty addresses

On a network with many unused addresses, `--discover` saves most of the time. It connects to
TCP 22, 80, 443, 445 and 3389 first and checks only hosts that answer or refuse:

```bash
hostcensus scan 192.168.1.0/24 --discover --ports 1-1000
```

In one measurement, 1,000 ports on a `/24` with 2 live hosts took 1.7 seconds with
`--discover` and 313 seconds without it. A host that silently drops all five
connections is missed. If that matters, leave the option off or use `--backend nmap`,
which can also use ICMP and ARP when it runs as root.

On a lossy network, `--retries 1` repeats checks that got no answer.

## Save reports

```bash
hostcensus scan 10.0.0.0/24 -o report.json
hostcensus scan 10.0.0.0/24 -o report.csv
hostcensus scan 10.0.0.0/24 --format jsonl -o report.jsonl
hostcensus scan 10.0.0.0/24 --format json | jq '.devices[]'
```

The format follows the file extension, except that `jsonl` must be named with `--format`. JSON reports have a [published schema](json-output.md).
CSV has one row per host, with `services` and `versions` columns for open services. For
very large networks use `jsonl`; see [large networks](large-networks.md).

Reports are created so that only you can read them. Replacing a file keeps its
permissions.

## Track changes over time

Use snapshots and `diff` for two files, or a history database for a series:

```bash
hostcensus scan 192.168.1.0/24 --history inventory.sqlite3
hostcensus history --history inventory.sqlite3
hostcensus compare 1 2 --history inventory.sqlite3
```

See [comparing scans](comparing.md).

## Watch certificate expiry

```bash
hostcensus certs monday.json                         # expiring within 30 days
hostcensus certs monday.json --within 60d -f json    # JSON on stdout
hostcensus certs --history inventory.sqlite3         # latest recorded scan
```

`certs` reads a report, snapshot or history scan (`--scan ID`) and sends no traffic. It lists HTTPS certificates that have expired, expire within the window, are self-signed, or failed verification, soonest first. A scan does not record the dates of a certificate that failed verification, so those rows show the verification error instead. HTTPS services that could not be observed are listed as `unconfirmed`, not counted as healthy. A scan that did not check HTTPS exits 2.

## Run on a schedule

hostcensus has no background service. Run it from cron or a systemd timer. This script
prints a message only when something changed:

```sh
#!/bin/sh
cd /var/lib/hostcensus || exit 1
hostcensus scan --profile office --config hostcensus.toml -q --save-snapshot new.json || exit 1
if [ -e last.json ]; then
  hostcensus diff last.json new.json -f json > changes.json
  [ $? -eq 3 ] && echo "The network changed; see changes.json"
fi
mv new.json last.json
```

## Run in a container

Build the image from a checkout with `docker build -t hostcensus .`. The container runs as
UID 10001, needs no capabilities and works with a read-only root filesystem. Give that user
write access to the directory you mount:

```sh
docker run --rm --read-only --cap-drop ALL --security-opt no-new-privileges \
  --tmpfs /tmp -v "$PWD/out:/app/output" hostcensus scan 192.0.2.0/28 -o /app/output/report.json
```

## Use another language

Messages and tables are translated into 48 locales. hostcensus uses `--lang`, then
`LC_ALL`, `LC_MESSAGES` and `LANG`, and falls back to English. JSON, CSV and export
scripts are the same in every language.

```bash
hostcensus --lang de version
```
