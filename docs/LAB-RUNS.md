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
| 1 Introduction | ✅ clean 2026-12-21, 24 watchers | 1 note: the break also re-opens “shared” (expected) |
| 2 Files & text | ✅ clean 2026-12-21, 25 watchers | first run found the hard-link check passing on a fresh VM; fixed |
| 3 vi and vim | ✅ clean 2026-12-21, 16 watchers | the cloud image has full vim 9.1.0016. 2026-12-21: the lesson's own keys (tools/module3_keys.py) pass every check |
| 4 Software & services | ✅ clean 2026-12-21, 12 watchers | first run: 3 findings (hold un-ticked “tree installed”; figlet removal never in the log; crash test never done by the catch-up); fixed |
| 5 Users & security | ✅ clean 2026-12-21, 18 watchers |  |
| 6 Storage | ✅ clean 2026-12-21, 20 watchers | first run: blkid saw the GPT label as “a filesystem”, mkfs skipped, fstab got `UUID=  /data`; the report file missing after catch-up; fixed |
| 7 Networking | ✅ clean 2026-12-21, 11 watchers | note: “client reaches the page through the firewall” passes before ufw is on (another check keeps it open) |
| 8 Processes & scheduling | ✅ clean 2026-12-21, 12 watchers |  |
| 9 Scripting & backups | ✅ clean 2026-12-21, 19 watchers |  |
| 10 Web server | ✅ clean 2026-12-21, 17 watchers | one run: the catch-up's requests raced nginx's reload (went to the old site); now waits for the shop's log |
| 11 Capstone | ✅ clean 2026-12-21, 7 watchers |  |


## Runs

### 2026-12-21 — hints in every module; Module 3 with real keys (app 2026.12.21.1 before release)
- Modules 2–11 got step hints and watchers, each module run with check_the_checks as it was written. Findings,
  fixed: Module 5's sshd watcher fired everywhere (the image's own 60-cloudimg-settings.conf); Module 11's undo
  failed — lab-app had hit systemd's start limit (5 crashes in 10 s) and the restart was refused (reset-failed now).
- Then all 11 from `fresh`: **0 findings, the same 10 notes, 7 minutes.**
- Locked out for real: ufw on without the SSH rule → the checks get exit 255, libvirt says running, the lesson shows
  Module 7's "how to get back in" text.
- Module 3 with the lesson's keys, typed into vim in tmux with pauses: every check passes (all 8 exercises,
  including recovering the swap file with R). With `vim -s` the first exercise failed: keys that arrive at once
  make one undo block, so "u until your three lines are left" emptied the file — the tool's mistake, not the
  lesson's.

### 2026-12-20 — Modules 4–11, then all 11 twice (app 2026.12.20.3 before release)
- First run of 4–11 from `fresh`: 7 findings in Modules 4 and 6 (see the table), 3 minutes. Fixed and re-run.
- A full run 1–11 found Module 10's catch-up racing nginx's reload (its test requests reached the old default site,
  in access.log, not shop.access.log). Module 4's catch-up had the same pattern (fixed before it showed).
- Then two full runs 1–11 back to back: **0 findings, 10 notes each, 4 minutes each.** The notes: each break-fix
  that also re-opens other exercises (expected), and two checks that pass before their exercise while another check
  keeps it open (Module 4 nginx enabled since Module 1; Module 7 the client reaches the page before ufw is on).
- What this proves: every check fails before its exercise and passes on the done state; every catch-up works twice;
  every break is seen and undone. What it doesn't: that the lesson TEXT works step by step for a learner (next).

### 2026-12-20 — save points, Modules 2 and 3 (app 2026.12.20.3 before release)
- **Going back to a save point failed** ("Cannot access storage file …/virtinst-…-cloudinit.iso") and left both VMs
  shut off. virt-install's first-boot disc is deleted after setup, but the running VM still named it, so every
  save point taken before the VM's first restart held a missing file. Fixed: lab-up.sh ejects it when each VM is
  ready; the app ejects any disc before a save point; a failed revert starts the VM again and says why.
  Verified: rebuild → save point → change → revert (1.3 s) → running, change gone.
- Module 2: the first run found “config-hard.txt is a hard link” passing on a fresh VM: `test "$(stat …)" =
  "$(stat …)"` with both files missing compares two empty strings. Fixed with `test -ef`; a test now refuses the
  pattern in every module (it found two more in Module 6, safe by luck, changed too). Second run: clean.
- Module 3: clean. `vim --version`: 9.1 (2024 Jan 02), packages vim, vim-runtime, vim-tiny 2:9.1.0016-1ubuntu7.20.
- check_the_checks got `--save-point NAME` (both VMs back to it first): each module now runs from `fresh`.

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
