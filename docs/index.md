<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# hostcensus

hostcensus takes an inventory of the services on networks you administer. It records what
each host exposes, saves the result, and tells you what changed since the last scan. It
runs as an ordinary user and needs no agent on the hosts it checks.

- New here? Follow the [quick start](quick-start.md).
- Looking for an option or exit code? See the [command reference](cli.md).
- Deciding between hostcensus and nmap? See [how they compare](nmap.md).

Scan only networks that you administer or have permission to test.

```{toctree}
:caption: Using hostcensus
:maxdepth: 1

quick-start
user-guide
large-networks
troubleshooting
nmap
```

```{toctree}
:caption: Reference
:maxdepth: 1

cli
configuration
fingerprints
comparing
kadupul
json-output
migrating
```

```{toctree}
:caption: Project
:maxdepth: 1

architecture
releasing
dependency-maintenance
```
