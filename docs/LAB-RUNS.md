# Lab runs: what was really run on real VMs, and what it found

Every run of the lab on real VMs, newest first. What was run (app version, image, module), what passed, what
broke, and what was fixed. A module counts as "verified" only after a clean `tools/check_the_checks.py` run
here. Plain facts, numbers counted from the logs.

## Test bed

- **Laptop** (the owner's, offered 2026-12-20 as the test bed): Linux Mint 22.3 (Ubuntu 24.04 base), 12 cores,
  31 GB RAM, KVM + libvirt, no password-free sudo. Reached over SSH from the development machine.
- No sudo needed: the lab's folders (`/var/lib/libvirt/images/ll101-images` for the image cache,
  `/var/lib/libvirt/images/ll101` for the disks) were made by libvirt itself as two storage pools (`ll101-images`,
  `ll101`) owned by the user. To remove them later: `virsh -c qemu:///system pool-destroy NAME; pool-undefine NAME`
  (after `lab-down.sh --all`).
- The repo is copied to `~/ll101-testbed` on the laptop with rsync; the app's settings and lab folder are the
  normal ones there (`~/.config/learn-linux-101`, `~/learn-linux-101-lab`).

## Status per module

| Module | check_the_checks | Notes |
|---|---|---|
| 1 Introduction | ✅ clean 2026-12-20 (with 24 watchers) | 1 note: the break also re-opens “shared” (expected) |
| 2 Files & text | not yet | |
| 3 vi and vim | not yet | |
| 4 Software & services | not yet | |
| 5 Users & security | not yet | |
| 6 Storage | not yet | |
| 7 Networking | not yet | |
| 8 Processes & scheduling | not yet | |
| 9 Scripting & backups | not yet | |
| 10 Web server | not yet | |
| 11 Capstone | not yet | |

## Runs

### 2026-12-20 — Module 1 + the hints, Ubuntu 24.04 (app 2026.12.20.2 before release)
- Rebuilt both VMs (`lab-down.sh server`, `client`, `lab-up.sh`): ready 14 s after boot. Save points `fresh`
  created on both (libvirt, 0.8 s each, app's `save_point`).
- check_the_checks Module 1: clean twice (before and after adding watchers). 16 run watchers: quiet on the fresh
  VMs and the finished module, each fires on its example and is quiet after the undo. Run time about 1 minute.
- The command log, typed line by line over real `ssh -tt` sessions: lab's login shell, `su - sam` (noted as sam),
  `su maria` (noted as maria, via /etc/bash.bashrc), the client's shell: all noted with the right user, folder and
  exit code. Found: su returned maria's last exit code (127), so the general rule said "su: command not found";
  and typos crowded out the useful hints (only 3 show). Both fixed (session commands skipped, hints ranked).
- Typing ahead into `su`'s password prompt doesn't work (su discards it): a learner script must wait for prompts.

### 2026-12-20 — first build of the lab (app 2026.12.20.1 + local changes), Ubuntu 24.04
- lab-up.sh with a disk folder the user owns: before this, lab-up.sh called `sudo` directly for the system image
  copy even when `SUDO` was set, and `SUDO=` couldn't turn it off (`${SUDO:-sudo}`). Fixed: sudo only when the disk
  folder isn't writable.
