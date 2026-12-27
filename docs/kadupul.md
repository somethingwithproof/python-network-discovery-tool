<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# Kadupul export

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
