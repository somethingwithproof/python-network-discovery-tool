<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# Comparing scans

`diff` compares two files. `compare` compares two scans in a history database and also
requires the same target and ports. Neither treats a failed check as a change.

## Compare files with diff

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

## Keep a history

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
