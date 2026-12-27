<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# hostcensus

[![CI](https://github.com/somethingwithproof/python-network-discovery-tool/actions/workflows/ci.yml/badge.svg)](https://github.com/somethingwithproof/python-network-discovery-tool/actions/workflows/ci.yml)
[![Docker](https://github.com/somethingwithproof/python-network-discovery-tool/actions/workflows/docker-build.yml/badge.svg)](https://github.com/somethingwithproof/python-network-discovery-tool/actions/workflows/docker-build.yml)
[![Release workflow](https://github.com/somethingwithproof/python-network-discovery-tool/actions/workflows/release.yml/badge.svg)](https://github.com/somethingwithproof/python-network-discovery-tool/actions/workflows/release.yml)
[![Latest published release](https://img.shields.io/github/v/release/somethingwithproof/python-network-discovery-tool?label=published%20release)](https://github.com/somethingwithproof/python-network-discovery-tool/releases)
[![Bandit](https://github.com/somethingwithproof/python-network-discovery-tool/actions/workflows/bandit.yml/badge.svg)](https://github.com/somethingwithproof/python-network-discovery-tool/actions/workflows/bandit.yml)
[![Python compatibility](https://img.shields.io/badge/Python-3.12%E2%80%933.15-blue)](./.github/workflows/ci.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/somethingwithproof/python-network-discovery-tool/badge)](https://scorecard.dev/viewer/?uri=github.com/somethingwithproof/python-network-discovery-tool)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/15324/badge)](https://www.bestpractices.dev/en/projects/15324)
[![Strict typing](https://img.shields.io/badge/mypy-strict-blue)](./pyproject.toml)

**Languages:** **English** · [Deutsch](docs/i18n/de/README.md) · [Español](docs/i18n/es/README.md) · [Français](docs/i18n/fr/README.md) · [Italiano](docs/i18n/it/README.md) · [Português (BR)](docs/i18n/pt-BR/README.md) · [Nederlands](docs/i18n/nl/README.md) · [Русский](docs/i18n/ru/README.md) · [Українська](docs/i18n/uk/README.md) · [日本語](docs/i18n/ja/README.md) · [한국어](docs/i18n/ko/README.md) · [简体中文](docs/i18n/zh-CN/README.md) · [繁體中文](docs/i18n/zh-TW/README.md) · [العربية](docs/i18n/ar/README.md) · [हिन्दी](docs/i18n/hi/README.md) · [Polski](docs/i18n/pl/README.md) · [Türkçe](docs/i18n/tr/README.md) · [Svenska](docs/i18n/sv/README.md) · [Tiếng Việt](docs/i18n/vi/README.md) · [Bahasa Indonesia](docs/i18n/id/README.md)

<details><summary>More languages (28 locales)</summary>

[Afrikaans](docs/i18n/af-ZA/README.md) · [አማርኛ](docs/i18n/am-ET/README.md) · [العربية (مصر)](docs/i18n/ar-EG/README.md) · [العربية (المغرب)](docs/i18n/ar-MA/README.md) · [বাংলা](docs/i18n/bn/README.md) · [Bosanski](docs/i18n/bs/README.md) · [فارسی](docs/i18n/fa/README.md) · [Filipino](docs/i18n/fil/README.md) · [Français (Maroc)](docs/i18n/fr-MA/README.md) · [Français (Sénégal)](docs/i18n/fr-SN/README.md) · [Hausa](docs/i18n/ha-NG/README.md) · [עברית](docs/i18n/he/README.md) · [Hrvatski](docs/i18n/hr/README.md) · [Igbo](docs/i18n/ig-NG/README.md) · [Malagasy](docs/i18n/mg-MG/README.md) · [मराठी](docs/i18n/mr/README.md) · [Bahasa Melayu](docs/i18n/ms/README.md) · [Kinyarwanda](docs/i18n/rw-RW/README.md) · [Soomaali](docs/i18n/so-SO/README.md) · [Српски](docs/i18n/sr/README.md) · [Kiswahili](docs/i18n/sw-KE/README.md) · [தமிழ்](docs/i18n/ta/README.md) · [తెలుగు](docs/i18n/te/README.md) · [ไทย](docs/i18n/th/README.md) · [اردو](docs/i18n/ur/README.md) · [isiXhosa](docs/i18n/xh-ZA/README.md) · [Yorùbá](docs/i18n/yo-NG/README.md) · [isiZulu](docs/i18n/zu-ZA/README.md)

</details>

hostcensus is a Python CLI for repeatable service inventory on networks you administer.
It records what devices expose, compares observations over time, and generates
Kadupul import scripts. The default backend uses asyncio sockets without root;
optional Nmap discovery can identify hosts beyond the configured service ports.

## Why hostcensus

A one-off port report does not explain whether the next observation changed or
simply failed. hostcensus combines explicit service states, bounded probes, reusable
scan profiles, and local history. Operators can repeat the same scope, inspect
errors, and distinguish uncertain observations from confirmed changes.

- **Service evidence:** SSH identification, MySQL greetings, HTTP headers, TLS
  certificate observations, and SNMP discovery or credentialed system-MIB queries.
- **Repeatable scope:** named TOML profiles, additive exclusions, configurable
  services, host/probe caps, and bounded workers.
- **Checks before traffic:** local preflight validates targets, tools, destination
  access, history schema, and configured TLS CA bundles.
- **Inventory history:** transactional SQLite snapshots retain all observations;
  comparisons keep scanner failures and unknown states visible.
- **Interoperable output:** terminal, JSON and CSV reports, versioned file snapshots,
  and Kadupul import scripts.

CI covers Python 3.12, 3.13, 3.14 and 3.15 on Linux and macOS, plus a controlled Compose
integration lab. The code uses modern type aliases, typed preflight results,
keyword-only slotted profiles and structured async cleanup while retaining those
runtime versions. See [Versioning and releases](docs/releasing.md) for the SemVer
compatibility contract and GitHub release process. The release badge describes
published artifacts, not the checkout, which can be newer. To install a release,
download its wheel from
[GitHub Releases](https://github.com/somethingwithproof/python-network-discovery-tool/releases/latest)
and pass the file to `python -m pip install`. The package is not on PyPI. The
`v3.1.1` release notes explain how to move from `v0.3.0`.

Start with [installation](#install), then [profiles and history](#inventory-profiles-preflight-and-local-history).
For integration details, see [service fingerprints](#fingerprints),
[file comparisons](#inventory-diff), and [Kadupul export](#kadupul-export).

## Install

Python 3.12 or newer is required; Python 3.12–3.15 is the tested matrix. From this
checkout, install the locked runtime dependencies:

```bash
uv sync --locked
uv run hostcensus --help
uv run hostcensus --version
uv run hostcensus preflight 127.0.0.1
uv run hostcensus scan 127.0.0.1 --services ssh -o loopback.json
```

For optional Nmap host discovery, install the Nmap executable using your platform's
package manager; no extra Python package is needed. Nmap's XML output is parsed with
defusedxml, a core dependency, so entity expansion is refused. hostcensus runs
the `nmap` found on `PATH` directly with a fixed argument list, a deadline that grows
with the prefix size, and a 64 MiB output cap. Nmap is not needed for the default backend.

## Migrating from netprobe

hostcensus is the new name of netprobe, released in 3.0.0. The project was never
published to PyPI under either name, so installs came from a checkout or a GitHub
release. The GitHub repository keeps its name.

| Was | Now | Compatibility |
| --- | --- | --- |
| Distribution `netprobe` | `hostcensus` | Reinstall from the checkout; there is no old-name package. |
| `netprobe` command | `hostcensus` | `netprobe` still runs and prints one deprecation line on stderr. Exit codes and stdout are unchanged. Removed in the next major release. |
| `NETPROBE_*` environment variables | `HOSTCENSUS_*` | A `NETPROBE_*` variable is used when its `HOSTCENSUS_*` twin is unset, with one stderr warning that names the variables and never their values. `HOSTCENSUS_*` wins when both are set. Removed in the next major release. |
| `import netprobe`, `python -m netprobe` | `import hostcensus`, `python -m hostcensus` | **Breaking.** No import shim is installed; update imports. |
| Docker image tag `network-discovery:test` (CI only) and container user `netprobe` | `hostcensus:test`, user `hostcensus` | No registry image was ever published. Build the image again and use the `hostcensus` entrypoint. |
| `netprobe.toml`, `netprobe-history.sqlite3` | `hostcensus.toml`, `hostcensus-history.sqlite3` | An existing file with the old default name is still used, with a warning, while the new name does not exist. Explicit `--config` and `--history` paths are untouched. |
| Reports and snapshots with `"format": "netprobe-report"` or `"netprobe-snapshot"`, and the `netprobe_version` field | `hostcensus-report`, `hostcensus-snapshot`, `hostcensus_version` | `diff` and `export` still load files written under the old name, and the published JSON Schemas accept both spellings. New files use the new names. SQLite history databases are unchanged and load as before. |
| Kadupul scripts from `netprobe export` | Scripts from `hostcensus export` | Old scripts keep working and still read `NETPROBE_SNMP_*` when they run. New scripts read `HOSTCENSUS_SNMP_*`. |

## Quick example

Run from the tester container of the integration lab described under Development; output trimmed:

```console
$ hostcensus scan 172.30.57.8/29 --services ssh,http,snmp --save-snapshot after.json
┃ IP Address   ┃ Hostname       ┃ SSH ┃ SNMP ┃ MySQL ┃ Open services  ┃ Status ┃
│ 172.30.57.10 │ hostcensus-it-s… │ ✅  │  ❌  │  ❌   │ ssh:22         │ UP     │
│              │                │     │      │       │ OpenSSH_10.0   │        │
│ 172.30.57.13 │ hostcensus-it-w… │ ❌  │  ❌  │  ❌   │ http:80        │ UP     │
│              │                │     │      │       │ nginx/1.28.3   │        │

$ hostcensus diff before.json after.json; echo "exit=$?"
Warning: targets differ: 172.30.57.10 vs 172.30.57.8/29
│ new host │ 172.30.57.13 │ http:80/tcp  │ hostcensus-it-web-1.hostcensus-it_lab   │
exit=3

$ hostcensus export after.json -o kadupul-import.sh --template 1
$ grep 57.13 kadupul-import.sh
add --description=hostcensus-it-web-1.hostcensus-it_lab --ip=172.30.57.13 --template=1 --version=0 --avail=ping --ping_method=tcp --ping_port=80 '--notes=hostcensus: http:80/tcp nginx/1.28.3'
```

## Exit codes

| Command | 0 | 1 | 2 | 3 | 4 |
| --- | --- | --- | --- | --- | --- |
| `scan` | observations/report recorded | failed preflight/backend, history, or report/snapshot write | invalid target, options, configuration, or limits | — | `--deadline` reached; partial report written, history and snapshot skipped |
| `preflight` | checks passed | local check failed | invalid target/configuration or conflicting destinations | — | — |
| `profiles` | validated profiles listed | — | unreadable/invalid configuration or selection | — | — |
| `history` | summaries listed | missing, invalid, or unsupported history | invalid CLI options | — | — |
| `compare` | comparison produced, including when changes exist | unreadable history, incompatible scope/order, or write failure | invalid CLI options | — | — |
| `diff` | no changes | `-o` file could not be written | missing, unreadable or unsupported input, or an incomplete scan without `--allow-partial` | changes found, unconfirmed observations, or an incomplete scan | — |
| `certs` | no certificate needs attention | — | invalid options, or a missing, unreadable, unsupported or incomplete scan | findings, or HTTPS services that could not be observed | — |
| `export` | script written | script could not be written | unreadable input, an incomplete scan without `--allow-partial`, or data that cannot be exported safely | — | — |

## Layout

| Module | Responsibility |
| --- | --- |
| `cli.py` | Command options, profile resolution, preflight, scanning and reporting |
| `scanner.py`, `probes.py` | Target expansion, bounded workers, host discovery and service observations |
| `config.py`, `profiles.py` | Service definitions and validated inventory profiles |
| `models.py`, `output.py` | Result types and terminal/JSON/CSV rendering |
| `history.py`, `diff.py` | SQLite history and versioned file-snapshot comparisons |
| `certs.py` | Certificates in a saved scan that need attention |
| `preflight.py` | Local checks and bounded Nmap version lookup |
| `export.py` | Validated and quoted Kadupul import scripts |

Each service observation records its state separately from its advertised identity.
Reads and deadlines are bounded; probe exceptions remain in host errors. SQLite
history uses transactions, explicit connection cleanup, and read-only listing and
comparison paths. SNMP secrets enter only through environment variables or secret
files; inventory history stores the effective non-secret settings. See
[Architecture](docs/architecture.md) for the scan pipeline, its limits and trust
boundaries, and [SECURITY.md](SECURITY.md#authorized-use) for authorized use.


## Usage

Scan only networks you administer.

```bash
hostcensus scan 192.168.1.0/24              # table of alive hosts
hostcensus scan 192.168.1.1 -o results.json # JSON report
hostcensus scan 10.0.0.0/24 -o report.csv   # CSV report
hostcensus scan 10.0.0.0/24 -q -o out.json  # no table, file only
hostcensus scan 10.0.0.0/24 --format json | jq '.devices[]'  # JSON report on stdout
```

| Option | Meaning |
| --- | --- |
| `NETWORK...` | CIDRs and IPs, or one hostname; optional with `--profile`. Overlapping targets are scanned once. IPv6 scope identifiers are rejected. |
| `--targets-file PATH` | More CIDRs and IPs, one per line; `#` starts a comment. |
| `-o, --output PATH` | Write a report. The format follows the extension (`.json`, `.csv`); other extensions fall back to JSON. |
| `-f, --format json\|jsonl\|csv\|kadupul\|auto` | Force the report format. `jsonl` writes each host as it finishes; see [Large networks](#large-networks). Without `--output`, `json` and `jsonl` write to stdout, `auto` prints the default table, and `csv` and `kadupul` are ignored with a warning. `.sh` selects `kadupul`. |
| `-v, --verbose` | Debug logging. |
| `-q, --quiet` | Suppress results, progress and informational logs; warnings and errors still appear on stderr. |
| `--backend asyncio\|nmap` | Host discovery. `asyncio` (default) probes the service ports directly; `nmap` runs an nmap ping sweep first and needs the `nmap` executable on `PATH`. |
| `--timeout SECONDS` | Wait for probes that do not set their own budget (default 1.0). Built-in connect probes use 0.3s unless the service table sets `timeout`. |
| `--concurrency N` | Probes in flight at once (default 256). |
| `--deadline SECONDS` | Stop the whole scan, nmap sweep included, after this long (default 3600, at most 604800; env `HOSTCENSUS_DEADLINE`). Hosts that finished are written to the report with `"complete": false`, no history or snapshot is written, and `scan` exits 4. |
| `--config PATH` | TOML service definitions and optional named `[profiles]` settings. |
| `--profile NAME` | Use a named profile; defaults to `hostcensus.toml` when `--config` is omitted. |
| `--exclude IP/CIDR` | Add an exclusion; repeat as needed. An excluded IPv4 host also excludes the IPv6 addresses that reach it: IPv4-mapped (`::ffff:a.b.c.d`), NAT64 (`64:ff9b::/96`) and 6to4. IPv4-mapped targets and exclusions are treated as the IPv4 addresses they denote. |
| `--max-hosts N` | Address limit checked before exclusions (default 65,536; up to 16,777,216 with `--format jsonl`). |
| `--max-rate N` | Start at most N probes per second (default: no limit). |
| `--dns`, `--no-dns` | Look up the DNS name of each host that answers (default: on). |
| `--history PATH` | Record the completed scan in an opt-in SQLite history database. |
| `--services NAMES` | Comma list of service names to check, in that order (default: all). `smtp`, `ftp`, `pop3` and `imap` are checked only when named here. |
| `--ports SPEC` | Comma list of `NAME=PORT` (move a service), `PORT` or `FIRST-LAST` (add plain TCP checks named `tcp-PORT`), or `common` (add about 60 well-known ports). |
| `--discover` | First connect to TCP 22, 80, 443, 445 and 3389, and probe only hosts that answer or refuse. Misses hosts that drop all five. |
| `--banners` | On plain TCP checks, also read what the server says first and name the protocol when it is SSH, SMTP, FTP, POP3 or IMAP. Sends nothing. |
| `--retries N` | Repeat a probe that got no answer up to N times (default 0, at most 10). |
| `--snmp-community-file PATH` | File holding the SNMPv2c community for the system MIB query. Env: `HOSTCENSUS_SNMP_COMMUNITY` (the value) or `HOSTCENSUS_SNMP_COMMUNITY_FILE` (the path). |
| `--snmp-user` | SNMPv3 user. Env: `HOSTCENSUS_SNMP_USER`. |
| `--snmp-auth-protocol`, `--snmp-auth-key-file PATH` | `MD5`, `SHA` (default), `SHA224`, `SHA256`, `SHA384`, `SHA512` and a file holding the passphrase. Env: `HOSTCENSUS_SNMP_AUTH_PROTOCOL`, `HOSTCENSUS_SNMP_AUTH_KEY` or `HOSTCENSUS_SNMP_AUTH_KEY_FILE`. |
| `--snmp-priv-protocol`, `--snmp-priv-key-file PATH` | `DES`, `AES` (default), `AES128`, `AES192`, `AES192C`, `AES256`, `AES256C` and a file holding the passphrase. Env: `HOSTCENSUS_SNMP_PRIV_PROTOCOL`, `HOSTCENSUS_SNMP_PRIV_KEY` or `HOSTCENSUS_SNMP_PRIV_KEY_FILE`. |
| `--save-snapshot PATH` | Also write a versioned snapshot for `hostcensus diff`. |
| `--tls-ca-file PATH` | Verify HTTPS certificates against this PEM bundle instead of the system store. Env: `HOSTCENSUS_TLS_CA_FILE`. |

By default each host is checked for SSH (TCP 22), SNMP (UDP 161), MySQL (TCP 3306), HTTP (TCP 80) and HTTPS (TCP 443). TCP ports are tested with a full connect. SNMP is tested with an SNMPv3 engine-discovery request, which any SNMPv3 agent must answer without credentials; agents that only speak v1/v2c will not be detected by this probe. With the asyncio backend a host counts as alive when any probe gets an answer, including a refused connection, so a host that drops every probe has `alive=false` and the error "Host is down"; this does not prove it is physically down. With `--backend nmap`, nmap decides which hosts are alive (ICMP as root, TCP 80/443 otherwise).

### Fingerprints

Each open service is fingerprinted from what it sends before any login. Nothing authenticates except the SNMP query, and only when you supply credentials.

| Probe | Reads | `version` | `details` keys |
| --- | --- | --- | --- |
| `ssh` | RFC 4253 identification line | software, e.g. `OpenSSH_10.0` | `protocol`, `software`, `comments` |
| `smtp` | `220` greeting; no `EHLO`, `STARTTLS` or mail command is sent | text after the host name, e.g. `ESMTP Postfix` | `host`, `software`, `banner`, or `error` |
| `banner` | First line the server sends unprompted | software text when the protocol is recognized | `banner`, and `protocol`, `software`, `host` when recognized |
| `mysql` | MySQL/MariaDB initial handshake | server version | `server_version`, `flavor`, `auth_plugin`, or `error_code`/`error` |
| `http` | `HEAD /` response | `Server` header | `status`, `server` |
| `https` | TLS handshake, certificate, `HEAD /` | `Server` header | `tls_version`, `cert_verified`, `cert_verify_error`, `cert_subject`, `cert_issuer`, `cert_sans`, `cert_not_before`, `cert_not_after` (UTC ISO 8601), `cert_self_signed`, `status`, `server` |
| `snmp` | SNMPv3 discovery; with credentials, GET of sysDescr, sysObjectID, sysName | sysDescr | `engine_id`; with credentials `snmp_version`, `sys_descr`, `sys_object_id`, `sys_name`, or `snmp_error` |

A hostname target is resolved once per host and every probe connects to that address, recorded as `address` in the results; the name is used only for TLS SNI, certificate verification and the HTTP `Host` header. A name that does not resolve gives `unknown` states and a `Cannot resolve` error. Reverse DNS names are kept only when they contain hostname characters, and at most 16 lookups run at once. HTTPS uses certificate and hostname verification against the system store or `--tls-ca-file`. The trust store is loaded once for the scan and reused for every HTTPS probe. The TCP connect and the TLS handshake are timed separately, so a port that accepts connections but stalls the handshake is `open` with `tls_error`, not `filtered`. If verification fails, the result records `cert_verified: false` and `cert_verify_error`; it does not retry with weaker settings or send an HTTP request. Certificate details and HTTP headers are collected only after verification succeeds. Supply the correct CA bundle for private-CA services. Older reports may contain `cert_read_unverified`, which current probes no longer produce.

SNMP secrets are read only from environment variables or from files (`--snmp-*-file`, or the matching `HOSTCENSUS_SNMP_*_FILE` variable), never from command-line values, which other local users can see in the process list. `--snmp-community`, `--snmp-auth-key` and `--snmp-priv-key` with a value exit with code 2 and name the replacement. A secret file must be non-empty UTF-8 of at most 4096 bytes; one trailing newline is ignored, and setting both a variable and a file for the same secret is an error. Errors name the file but never print its contents. Scan reports and history do not intentionally include credential values. The exporter has a separate, explicit `--include-credentials` option described below. A community selects SNMPv2c; a user selects SNMPv3, with authentication when an auth key is given and privacy when both keys are given (`snmp_security_level` records which). hostcensus refuses, with exit code 2, to combine a community with a v3 user, to use a privacy key without an auth key, or to use keys without a user, and it never retries a failed v3 query with v2c or a lower security level. Agents that only speak v1/v2c ignore the credential-free v3 discovery, so they show as open only when a community is supplied.

The `version` of a mail or FTP greeting leaves out times and session IDs, which would look like a change in every comparison; `banner` keeps the whole line.

Banner text is reduced to printable characters and capped at 256 characters before it is stored or shown. Reads are bounded too: 4 KiB per line, 4 KiB for a MySQL greeting, 16 KiB of HTTP headers. An SNMP engine ID longer than 32 octets is truncated before it is stored. HTTP and HTTPS send a Host header with an IPv6 address in brackets and with the port when it is not 80 or 443. CSV cells that start with a spreadsheet formula trigger are prefixed so the cell stays text.

### Limits

One run accepts at most 65,536 addresses, 64 services defined in TOML plus any ports from `--ports`, and 524,288 probes (hosts times services), or 16,777,216 addresses and 268,435,456 probes with `--format jsonl`; larger requests exit with code 2 before anything is sent. `--concurrency` is capped at 4096 sockets. Each probe has a hard deadline of four times its own budget. Connect probes (`tcp`, `ssh`, `mysql`, `http`) use 0.3 seconds unless that service sets `timeout`. SNMP and HTTPS use `--timeout` (default 1.0) when they do not set one. A probe that hits the deadline is reported as `unknown` with "probe timed out" in `errors`. Local socket failures (for example running out of file descriptors) are also `unknown` with the error recorded; they never count as a filtered port or a down host. Before probing, hostcensus raises the open-file soft limit toward the hard limit to fit `--concurrency` plus 64 descriptors; when it cannot, the `open files` preflight check fails and `scan` exits 1 before sending traffic. Nmap discovery uses a 30-second host timeout. A prefix is passed to nmap in CIDR form, and a sweep fails with exit 1 when nmap reports fewer addresses than it was given (for example a name it cannot resolve) rather than marking hosts down. A hostname target is resolved once and nmap is given that address, so discovery and the probes reach the same machine. A full prefix is one nmap process whose subprocess deadline is 35 seconds for every 256 addresses, rounded up. Sweeps with exclusions use batches of 256 hosts and a 35-second deadline for each batch. Worker creation is bounded independently of range size. Reverse DNS and hostname resolution have a separate two-second deadline; a resolver call that never returns is abandoned on its own thread, so it cannot keep hostcensus running past these limits. At most 16 lookups run at once, and an abandoned call keeps its slot until it returns, so the number of stuck threads stays bounded; if all 16 hang, later lookups queue for a slot outside the two-second deadline (which starts once a slot is free) until `--deadline` stops the scan. `NetworkScanner` used as a library without a `deadline` can wait for such a slot indefinitely. `--deadline` (default one hour) bounds the whole run on top of these.

### Large networks

Most formats hold every result until the scan ends, so they stop at 65,536 addresses.
`--format jsonl` writes each host as it finishes and keeps none of them, so it accepts
networks up to an IPv4 `/8`:

```bash
hostcensus scan 10.0.0.0/12 --max-hosts 1048576 --concurrency 2048 \
  --max-rate 5000 --no-dns --deadline 14400 --format jsonl -o scan.jsonl
```

The first line describes the scan, each host has a line of its own, and the last line
is a summary. Hosts that never answered are counted in the summary and have no line.
`diff` and `export` read the file directly. A file without a complete summary comes
from a scan that stopped early, and they refuse it unless you pass `--allow-partial`.

- `--max-rate` limits how many probes start each second. Use it to stay within what
  firewalls and connection-tracking tables on the path can handle. It does not limit
  the sweep that nmap runs with `--backend nmap`.
- `--discover` skips the full set of probes for hosts that stay silent on five common
  ports, which saves the most time when many ports are checked. Reports record that it
  was used, and comparisons warn when only one side used it.
- `--no-dns` skips reverse lookups. At most 16 run at once and each can wait 2 seconds,
  so on a large network they can take longer than the probes.
- `--deadline` defaults to one hour. Raise it for a scan that needs longer.
- `jsonl` cannot be combined with `--history` or `--save-snapshot`.

### Configuring services

Services can be changed with a TOML file:

```toml
[services.ssh]          # same name as a built-in: replaces it
port = 2222
timeout = 0.5

[services.admin-ui]     # a new service, probed like HTTPS
port = 8443
probe = "https"
```

`probe` is one of `tcp`, `banner`, `ssh`, `smtp`, `mysql`, `http`, `https` or `snmp` and defaults to the service name when that is `ssh`, `mysql`, `http`, `https` or `snmp`, else `tcp`. Only `snmp` uses UDP. Service names are lowercase letters, digits, `-` and `_`. Two services cannot share a port and protocol; history records one state for that pair. `timeout` is optional, in seconds, and at least 0.05. Connect-style probes (`tcp`, `banner`, `ssh`, `smtp`, `mysql`, `http`) default to 0.3 seconds. `snmp` and `https` use the scan `--timeout` when the service does not set `timeout`. `--timeout` does not replace a budget the service already has.

JSON reports are versioned documents (`"format": "hostcensus-report"`, `"version": 1`) that record the target, probed services and settings next to `devices`; `--format json` without `-o` writes the report to stdout instead of the table. Every JSON output has a published schema; see [JSON output](docs/json-output.md). Devices keep the original `ip`, `alive`, `ssh`, `snmp`, `mysql`, `hostname` and `errors` fields and add a `services` list with each probe's `name`, `port`, `protocol`, `state` (`open`, `closed`, `filtered`, or `unknown` when the probe failed locally or hit its deadline), `version` and `details`. CSV output gains trailing `services` and `versions` columns for the open ones. The `ssh`, `snmp` and `mysql` booleans follow the services with exactly those names.


## Inventory profiles, preflight, and local history

Named profiles share a TOML file with the existing `[services]` definitions. Copy
[hostcensus.example.toml](hostcensus.example.toml) to `hostcensus.toml` and set networks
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

`preflight` resolves options and profiles exactly as `scan` does, including
`--concurrency` for the open-file check, so a passing preflight means `scan` will
start with the same plan.

Profiles accept `network`, `exclusions`, `services`, `ports`, `backend`, `timeout`,
`concurrency`, `max_hosts`, `max_rate`,
`reverse_dns`, `discover`, `retries`, and `banners`. `services` and `ports` use the existing comma-list
syntax. Explicit CLI options override profile settings; repeated `--exclude`
options add to profile exclusions. An explicit network with `--profile` must be
contained in that profile's IP/CIDR scope. Hostnames remain supported for direct
scans, but cannot be combined with IP exclusions. Host limits apply before
exclusions; the total probe cap still applies afterward. Excluded hosts are
omitted from both service checks and optional Nmap discovery.

Every scan performs local preflight checks before target traffic: target/probe
limits, destination access, optional Nmap executable/wrapper availability, history
schema, and a configured TLS CA bundle. `preflight` reports JSON and does not scan
targets or create a history database. It temporarily writes a sibling file to test
destination access without changing existing contents. The default asyncio backend
still requires neither Nmap nor root. Destination paths must be distinct from each
other and the input configuration, including hard links; destination symlinks are
rejected. Failed checks return 1; invalid scope/configuration returns 2.

Report and export writes require `O_NOFOLLOW` support. On platforms without it,
including Windows, these writes fail without opening or truncating the destination.
New reports and export scripts are owner-only (mode 0600); replacing an existing file preserves its
permissions. Writing to a named pipe with no reader fails at once instead of waiting. A new `--history` database is also created owner-only; an existing one keeps its mode. Log messages always go to stderr, so stdout carries only results. Exports containing credentials always force mode 0600.

History is opt-in and complements the existing JSON snapshots and `diff` command:

```bash
mkdir -p output
hostcensus scan --profile office --history output/inventory.sqlite3
# Repeat later with the same targets and service selection.
hostcensus scan --profile office --history output/inventory.sqlite3
hostcensus history --history output/inventory.sqlite3 --limit 20
hostcensus compare 1 2 --history output/inventory.sqlite3
hostcensus compare 1 2 --history output/inventory.sqlite3 -o output/changes.json
```

Use IDs from `history`; the example assumes a new database. Snapshots are stored
transactionally with UTC start/end times, package version, effective non-secret
settings, summaries, and all host/service observations, including per-host errors.
Incomplete host observations are retained. Cancelled runs are not saved. Existing
report, snapshot, export, and scan exit-code contracts are preserved.

`history` lists JSON summaries without reading all historical device payloads.
`compare` reads two saved scans, requires identical target identities and selected
ports, and reports responsiveness, status, and port-state changes. The earlier
scan ID must precede the later ID. When both scans recorded `timeout` or `backend`
and those values differ, the report lists a warning and still compares the
observations. A different wait can make a filtered port look open. Scanner errors
and unknown port observations are flagged as uncertain rather than treated as
confirmed disappearance or closure: hosts with errors appear in `uncertain_hosts`, and
every port transition involving `unknown` (including unknown in both scans) is listed
in `unconfirmed_ports` instead of `port_changes`, except a port that is open in the
later scan, which is a port change. `compare` and `diff` classify ports with the same rule.
`no_longer_responding` means lack of a response, not proof of device removal.
Scan exit code 0 does not guarantee every host responded: inspect per-host errors. Comparison success returns 0 whether or not changes exist; existing file `diff`
retains its exit code 3 contract. Unsupported or corrupt history returns 1.

History stores inventory information, so choose an appropriately protected local
directory. Profile files and stored settings do not contain SNMP credentials;
credential handling continues through the existing runtime options/environment.

## Inventory diff

```bash
hostcensus scan 10.0.0.0/24 -q --save-snapshot monday.json
hostcensus scan 10.0.0.0/24 -q --save-snapshot tuesday.json
hostcensus diff monday.json tuesday.json             # table
hostcensus diff monday.json tuesday.json -f json     # JSON on stdout
```

A snapshot is JSON with `format: "hostcensus-snapshot"`, `version: 1`, the hostcensus version, the UTC creation time, the target, the scan `timeout` and `backend` when the scan recorded them, the services that were probed, and the alive hosts in the same shape as the `-o` report. Down hosts are left out. `diff` also accepts plain `scan -o` JSON reports, including ones from before the `services` field existed.

`diff` reports new and vanished hosts, ports that opened or closed on hosts present in both, and services whose `version` changed. Ports that were probed in only one of the two scans are not compared, and a warning says so. Failed observations never read as "no change": a port that is `unknown` in either scan and not open in the later one is listed under `unconfirmed`, not `closed`, with `before` of `open`, `unknown` or `not-open` (probed and closed or filtered) and `after` of `unknown` or `not-open`; a port that is open now is reported under `opened` even if the earlier probe failed. A host whose probes all failed without an answer in either scan is listed under `unsettled_hosts` (with `before`/`after` of `up`, `uncertain` or `absent`, including when it failed in both scans or is missing from the other file) instead of `vanished_hosts`; if it answers in the later scan it is also reported as a new host with its open ports. Snapshots keep those failed hosts for this reason. A warning also appears when the targets differ, and when both files recorded a timeout or backend and those values differ. `-o PATH` writes the JSON form to a file as well.

A report from a scan stopped by `--deadline` (`"complete": false`) lists only the hosts it reached, so `diff` and `export` refuse it with exit code 2. `--allow-partial` accepts it with a warning on stderr: `diff` then lists hosts the incomplete scan did not list at all under `unsettled_hosts` as `unscanned` instead of vanished (a host it listed as down is still vanished), sets `partial` to true and never reports no change, and `export` writes a warning into the script header.

`diff` exit codes: `0` no changes, `3` changes found, observations that could not be confirmed, or an incomplete input (`changed` is true whenever any list, including `unsettled_hosts` and `unconfirmed`, is non-empty, or `partial` is true), `2` a file is missing, unreadable, not a supported snapshot, or incomplete without `--allow-partial`, `1` the `-o` file could not be written.

## Certificate expiry

```bash
hostcensus certs monday.json                         # expiring within 30 days
hostcensus certs monday.json --within 60d -f json    # JSON on stdout
hostcensus certs --history inventory.sqlite3         # latest recorded scan
```

`certs` reads a report, snapshot or history scan (`--scan ID`) and sends no traffic. It lists HTTPS certificates that have expired, expire within the window, are self-signed, or failed verification, soonest first. A scan does not record the dates of a certificate that failed verification, so those rows show the verification error instead. HTTPS services that could not be observed are listed as `unconfirmed`, not counted as healthy. A scan that did not check HTTPS exits 2.

## Kadupul export

[Kadupul](https://github.com/kadupulhq/kadupul) (a fork of Cacti 1.2.31) has no bulk device file import. Its supported way to add devices from a script is `cli/add_device.php`, one device per call, with `--option=value` arguments. `hostcensus export` writes a POSIX `sh` script of those calls:

```bash
hostcensus scan 10.0.0.0/24 -q --save-snapshot inventory.json
hostcensus export inventory.json -o kadupul-import.sh --template 1
# or in one step, with template 0: hostcensus scan 10.0.0.0/24 -q -o kadupul-import.sh

# on the Kadupul server, as the user that owns the install:
export HOSTCENSUS_SNMP_COMMUNITY=...        # only if the script asks for it
KADUPUL_ROOT=/var/www/html/kadupul sh kadupul-import.sh
```

Each alive host becomes `php "$KADUPUL_ROOT/cli/add_device.php" --description=... --ip=... --template=N ...`:

- Hosts where the scan's SNMP query succeeded get `--version=2 --community=...` or `--version=3 --username=... --authproto=... --password=...` (plus `--privproto`/`--privpass` for authPriv), `--port` and `--avail=snmp`. SNMPv3 export needs `--snmp-user`, and noAuthNoPriv is refused because `add_device.php` requires a v3 password.
- Other hosts get `--version=0 --avail=ping`, with `--ping_method=tcp --ping_port=` the first open TCP port, or ICMP if none.
- `--notes` lists the open services and versions. `--description` is the reverse-DNS name when it is plain (letters, digits, `.`, `_`, `-`), else the IP, and is made unique, because `add_device.php` treats an existing description as an update to that device.

Every value is validated and shell-quoted with `shlex.quote`. By default no SNMP secret is written: the script expands `HOSTCENSUS_SNMP_COMMUNITY`, `HOSTCENSUS_SNMP_AUTH_KEY` or `HOSTCENSUS_SNMP_PRIV_KEY` at run time and stops if one is unset. `--include-credentials` writes the values from those environment variables into the script instead, creates it with mode 0600, and logs a warning. `add_device.php` itself prints the community and receives secrets as arguments, which are visible in the Kadupul server's process list while each call runs.

`add_device.php` exits 1 for duplicates and errors; the script continues, counts failures, and exits 1 if any device was not added. Template ids come from `php cli/add_device.php --list-host-templates`. `export` exit codes: `0` written, `2` unreadable input, an incomplete scan without `--allow-partial`, or data that cannot be exported safely, `1` the script could not be written.

## Versioning and release process

hostcensus follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html): compatible
fixes increment the patch version, compatible features/deprecations increment the
minor version, and breaking compatibility changes increment the major version.
Commands and options, exit codes and the JSON schemas are the public contract;
deprecated behavior keeps working until the next major release, unless a
security fix requires changing it sooner (the changelog then says why).

release-please opens a release PR from the Conventional Commit titles on `main`,
bumping `pyproject.toml`, `uv.lock` and `CHANGES.md`. Merging it creates the
`vMAJOR.MINOR.PATCH` tag and a draft GitHub release, to which CI attaches a tested
wheel, source distribution and checksums; GitHub stores build attestations for
those files through its attestations API. A maintainer reviews and publishes the
draft once the files are attached. Releases are never replaced.

PyPI trusted publishing is opt-in and requires project ownership, a trusted
publisher and the `pypi` environment. It publishes the same checked release artifacts
without rebuilding or storing an API token. Tagged releases in this public
repository generate GitHub artifact attestations; private forks require a supported
plan and explicit opt-in. See the
[complete release guide](docs/releasing.md) for setup, exact commands and retries.

## Development

```bash
uv sync --locked                 # runtime plus the default `dev` group
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov=hostcensus
uv build --no-build-isolation
uv run twine check --strict dist/*.whl dist/*.tar.gz
```

Development tools live in [PEP 735](https://peps.python.org/pep-0735/) dependency
groups in `pyproject.toml` (`dev`, `fuzz`, `build`), so they never appear in the
published package metadata. `uv.lock` is the single lockfile; CI installs with
`uv sync --locked` and fails when the lockfile is stale. Select the interpreter with
`uv python`, mise (`mise exec python@3.14 -- uv sync --locked`), or any Python 3.12+.

CI enforces a 90% package coverage floor. Unit tests include controlled loopback
servers and offline profile/history/release-validator cases; the Compose lab runs
OpenSSH, MariaDB, nginx and net-snmp on an isolated bridge. Run it with
`make test-integration`. See [CONTRIBUTING.md](CONTRIBUTING.md) and
[release tooling](scripts/README.md).

The runtime container runs as UID/GID 10001 with no home directory, no shell
login and no pip, and can write to `/app/output`. Give that user write access to
any mounted output directory. It needs no capabilities and works with a
read-only root filesystem, so it can run as:

```sh
docker run --rm --read-only --cap-drop ALL --security-opt no-new-privileges \
  --tmpfs /tmp -v "$PWD/out:/app/output" IMAGE scan 192.0.2.0/28 -o /app/output/report.json
```

Nmap uses its unprivileged TCP discovery behavior in this container. CI fails
the image build on any fixable HIGH or CRITICAL vulnerability that Trivy reports.

## Supply-chain checks

[OpenSSF Scorecard](https://scorecard.dev/viewer/?uri=github.com/somethingwithproof/python-network-discovery-tool)
runs on main and weekly, publishes its real score, and uploads findings to GitHub
code scanning. Actions and container bases are pinned by immutable hashes; Python
dependencies are resolved in `uv.lock`. Bandit failures fail CI, and bounded Atheris
fuzzing exercises the SSH, MySQL, HTTP, certificate and SNMPv3 BER parsers
without network access.

Scorecard also measures historical review activity, contributor diversity, and
release provenance. Those scores reflect actual evidence; they are not claims
that every governance or historical-release check is satisfied. See
[SECURITY.md](SECURITY.md) and [release provenance](docs/releasing.md).

## Localization

CLI messages and terminal summary/diff tables support 48 locales (`en`, `de`, `es`, `fr`, `it`, `pt-BR`, `nl`, `ru`, `uk`, `ja`, `ko`, `zh-CN`, `zh-TW`, `ar`, `hi`, `pl`, `tr`, `sv`, `vi`, `id`, `af-ZA`, `am-ET`, `ar-EG`, `ar-MA`, `fr-MA`, `fr-SN`, `ha-NG`, `ig-NG`, `mg-MG`, `rw-RW`, `so-SO`, `sw-KE`, `xh-ZA`, `yo-NG`, `zu-ZA`, `bn`, `fa`, `he`, `mr`, `ta`, `te`, `th`, `ur`, `ms`, `fil`, `bs`, `hr`, `sr`) with zero additional runtime dependencies. Resolution honors `--lang`, then `LC_ALL`, `LC_MESSAGES`, and `LANG`, falling back to `en`. JSON schemas, CSV columns, and export scripts remain unchanged across all locales.

```bash
hostcensus --lang de version
LANG=ja_JP.UTF-8 hostcensus scan 192.0.2.0/28
```

## Contributing

Contributions should include a reproducible case, preserve the documented CLI and
data-format contracts, and pass the quality checks above. See
[CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow and
[the release guide](docs/releasing.md) for compatibility and versioning decisions.

## Security and license status

See [SECURITY.md](SECURITY.md) for private reporting and supported versions.
hostcensus is licensed under the [MIT License](LICENSE).

Source headers use SPDX identifiers and preserve contributor credits from Git
history. See [AUTHORS.md](AUTHORS.md) for attribution. Binary test captures and the
generated lockfile use adjacent `.license` files; MIT text is in `LICENSES/MIT.txt`.
