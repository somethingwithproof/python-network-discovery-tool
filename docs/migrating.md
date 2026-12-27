<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# Migrating from netprobe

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
