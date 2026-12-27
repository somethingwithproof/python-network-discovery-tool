<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# Command reference

Run `hostcensus COMMAND --help` for the same information in the terminal.

| Command | Purpose |
| --- | --- |
| `scan` | Check hosts and record what they expose |
| `preflight` | Check a scan plan without sending anything |
| `profiles` | List the profiles in a configuration file |
| `history` | List scans in a history database |
| `compare` | Compare two scans in a history database |
| `diff` | Compare two saved files |
| `certs` | List certificates that need attention |
| `export` | Write a Kadupul import script |
| `version` | Print the version |

Two options come before the command: `--version` prints the version, and `--lang CODE`
sets the output language.

## Exit codes

Every command exits 0 when it did what you asked and 2 for invalid options, input or
configuration. The other codes are:

| Command | Code | Meaning |
| --- | --- | --- |
| `scan` | 1 | A preflight check, nmap, or writing the history, report or snapshot failed |
| `scan` | 4 | `--deadline` was reached; the report is partial, and no history or snapshot is written |
| `preflight` | 1 | A local check failed |
| `history` | 1 | The database is missing, invalid or unsupported |
| `compare` | 1 | The history cannot be read, the scans cannot be compared, or the file cannot be written |
| `diff` | 1 | The `-o` file cannot be written |
| `diff` | 3 | Something changed, could not be confirmed, or a scan was incomplete |
| `certs` | 3 | A certificate needs attention, or an HTTPS service could not be observed |
| `export` | 1 | The script cannot be written |

`certs` exits 2 for a scan that did not check HTTPS. `scan` exits 0 even when some hosts had errors; check each host's `errors`. `compare` exits
0 whether or not anything changed. `diff`, `certs` and `export` exit 2 for an incomplete
scan unless you pass `--allow-partial`.

## scan and preflight

`preflight` accepts the same options as `scan`, so you can check any scan command first.

| Option | Meaning |
| --- | --- |
| `NETWORK...` | CIDRs and IPs, or one hostname; optional with `--profile`. Overlapping targets are scanned once. IPv6 scope identifiers are rejected. |
| `--targets-file PATH` | More CIDRs and IPs, one per line; `#` starts a comment. |
| `-o, --output PATH` | Write a report. The format follows the extension (`.json`, `.csv`); other extensions fall back to JSON. |
| `-f, --format json\|jsonl\|csv\|kadupul\|auto` | Force the report format. `jsonl` writes each host as it finishes; see [Large networks](large-networks.md). Without `--output`, `json` and `jsonl` write to stdout, `auto` prints the default table, and `csv` and `kadupul` are ignored with a warning. `.sh` selects `kadupul`. |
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
| `--max-rate N` | Start at most N probes per second (default: no limit). Does not limit nmap's own sweep. |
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

## profiles

| Option | Meaning |
| --- | --- |
| `--config PATH` | Configuration file to read. |

## history

| Option | Meaning |
| --- | --- |
| `--history PATH` | History database (default `hostcensus-history.sqlite3`). |
| `--limit N` | List at most N scans, newest first. |

## compare

`hostcensus compare BEFORE AFTER` takes two scan IDs from `history`.

| Option | Meaning |
| --- | --- |
| `--history PATH` | History database (default `hostcensus-history.sqlite3`). |
| `-o, --output PATH` | Write the JSON result to a file instead of stdout. |

## diff

`hostcensus diff OLD NEW` takes two snapshots or JSON reports.

| Option | Meaning |
| --- | --- |
| `-f, --format table\|json` | What to print (default `table`). |
| `-o, --output PATH` | Also write the JSON form to a file. |
| `--allow-partial` | Accept a scan that stopped early. |

## certs

`hostcensus certs SCAN` takes a snapshot or report.

| Option | Meaning |
| --- | --- |
| `--history PATH` | Read a history database instead of a file. |
| `--scan ID` | Scan to read from the database (default: the latest). |
| `--within DAYSd` | Report certificates that expire this soon (default `30d`). |
| `-f, --format table\|json` | What to print (default `table`). |
| `--allow-partial` | Accept a scan that stopped early. |

## export

`hostcensus export SCAN` takes a snapshot or JSON report. See [Kadupul export](kadupul.md).

| Option | Meaning |
| --- | --- |
| `-o, --output PATH` | Script to write (required). |
| `--template ID` | Kadupul host template. |
| `--snmp-user` | SNMPv3 user. Env: `HOSTCENSUS_SNMP_USER`. |
| `--snmp-auth-protocol`, `--snmp-priv-protocol` | SNMPv3 protocols, as for `scan`. |
| `--include-credentials` | Write SNMP secrets into the script. |
| `--allow-partial` | Accept a scan that stopped early. |
