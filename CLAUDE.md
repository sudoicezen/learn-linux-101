# learn-linux-101 — notes for Claude

Learn Linux by doing: two throw-away Ubuntu 24.04 VMs (`server`, `client`) built with libvirt/KVM; modules
walk the learner through real tasks, check the VMs over SSH every few seconds, and end with a 💥 break-fix.
Sister project of backupmanager (its practice-lab engine was copied from there, then simplified).

## Layout

- `learn-linux-101.py` — the whole program, one file, Python 3.11+ stdlib only (tomllib). Writes the lab's
  plain bash scripts (`lab-up.sh`, `lab-down.sh`, `lab-ssh.sh`, `network.xml`, `user-data-*.yaml`) into a lab
  folder; runs the guide (`cmd_start`); catch-up (`catch_up`); progress in `<lab>/progress.json`, settings in
  `~/.config/learn-linux-101/config.json`.
- `modules/NN-name.toml` — one module per file; format in `modules/README.md`. Placeholders `{server_ip}`,
  `{client_ip}`, `{password}` are filled by `fill()`. Checks are bash run as root on a VM (exit 0 = done).
- Network `ll101` 192.168.124.0/24: server .10, client .20. VMs are named `ll-server`, `ll-client`.
  One lab password: `learnlinux`. The disk location (folder / ZFS zvol / Btrfs subvolume) is asked every time —
  no default.
- Placeholders in the VM user-data are `%%PUBKEY%%` / `%%PW%%` (NOT `@@…@@`: those are replaced in lab-up.sh
  itself — a clash here once broke every VM login).

## Tests and CI

- `python -m pytest -q tests` — module format, every command is valid bash, generated scripts, the guide
  walking a module with fake VMs, and Module 1's user/permission checks run for real (as root / passwordless
  sudo; in CI on an Ubuntu runner).
- GitHub Actions runs them on every push.

## Modules — each 1–2 hours, each builds on the one before

1. ✅ Introduction — terminal, users, groups/sudo, permissions, shared folder (setgid), network (hostname,
   /etc/hosts, DNS via netplan try), apt (nginx), ufw basics. 💥 team folder's group changed.
2. ✅ Files & text — find, less/head/tail, grep, pipes (nginx access log), nano/vim, links, tar + restore test.
   💥 nginx's sites-available/default renamed → broken sites-enabled symlink.
3. Users & security — sudo/sudoers, password rules, SSH keys, safer SSH
4. Software & services — packages/repos, systemd, journalctl
5. Storage — disks, partitions, filesystems, fstab, LVM, swap, ZFS (pools, mirror, datasets, snapshots, scrub,
   replacing a failed disk) and Btrfs. Each VM has ONE 2 GB spare disk (serial `spare`) today; ZFS mirrors need
   more: add small extra disks to lab-up.sh before writing this module. The owner chose to fold ZFS in here
   rather than give it its own module; it may run past 2 hours.
6. Networking, deeper — routes, ports, ss, DNS, troubleshooting
7. Processes & scheduling — ps/top, signals, cron, timers
8. Backups & scripting — 3-2-1 rule, rsync, restic/borg to the client VM, ZFS send/receive, a scheduled backup
   script, restore tests (builds on module 2's tar exercise and module 5's ZFS; cf. backupmanager).
9. Web server — nginx, self-signed HTTPS, logs, fixing 403/502
10. Capstone — several problems at once

Each module needs: an intro, 6–8 exercises (idea before command, one command per step), checks on the result
(not the command typed), a break-fix with `break` + `undo`, and an idempotent `catchup` so the next module can
be started directly. Test new checks against real Linux where possible.

## Not yet verified on real VMs

Building the VMs, and Module 1's network (netplan on `enp1s0`) and firewall exercises — the first real run is
the owner's. Expect fixes there.

## Rules (same as backupmanager)

- No personal information (names, usernames, home paths, hostnames, domains) in code, docs or commits.
- Never embed secrets. Destructive actions: warn and confirm. Plain, beginner-friendly language.
- Changes: bump `VERSION` in `learn-linux-101.py` (`YYYY.MM.DD.N`), run the tests, commit, push, check CI.
- Don't call it "Linux+" (CompTIA trademark).
