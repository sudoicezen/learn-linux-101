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
| 1 Introduction | ✅ clean 2026-12-21, 24 watchers; walked | 1 note: the break also re-opens “shared” (expected) |
| 2 Files & text | ✅ clean 2026-12-21, 25 watchers; walked | first run found the hard-link check passing on a fresh VM; fixed |
| 3 vi and vim | ✅ clean 2026-12-21, 16 watchers | the cloud image has full vim 9.1.0016. 2026-12-21: the lesson's own keys (tools/module3_keys.py) pass every check |
| 4 Software & services | ✅ clean 2026-12-21, 12 watchers; walked | first run: 3 findings (hold un-ticked “tree installed”; figlet removal never in the log; crash test never done by the catch-up); fixed |
| 5 Users & security | ✅ clean 2026-12-21, 19 watchers; walked |  |
| 6 Storage | ✅ clean 2026-12-21, 20 watchers; walked | first run: blkid saw the GPT label as “a filesystem”, mkfs skipped, fstab got `UUID=  /data`; the report file missing after catch-up; fixed |
| 7 Networking | ✅ clean 2026-12-21, 12 watchers; walked | note: “client reaches the page through the firewall” passes before ufw is on (another check keeps it open) |
| 8 Processes & scheduling | ✅ clean 2026-12-21, 12 watchers; walked |  |
| 9 Scripting & backups | ✅ clean 2026-12-21, 21 watchers; walked |  |
| 10 Web server | ✅ clean 2026-12-21, 17 watchers; walked | one run: the catch-up's requests raced nginx's reload (went to the old site); now waits for the shop's log |
| 11 Capstone | ✅ clean 2026-12-21, 7 watchers; walked |  |
| 12 Red Hat family (bonus) | ✅ clean 2026-12-24, 6 watchers; walked (Rocky VM 19/19, containers 16/16) | on the rocky machine; SELinux is VM-only |


Ubuntu 26.04.1 (2026-12-22): check_the_checks clean for 1–11 and every module walked (Module 3 with its keys).

## Runs

### 2026-12-24 (night) — Module 12 and the rocky machine (app 2026.12.23.6 before release)
- **Rocky VM on the test bed** (`./lab-up.sh rocky`, Rocky 9.9 GenericCloud, 28 s): first second run hung 25 min —
  `cloud-init status` as lab fails on Rocky once it's been up a while; lab-up.sh asks with `sudo -n` now. The old
  client had no `rocky` in /etc/hosts: lab-up.sh adds it to server and client.
- **check_the_checks 12 (VMs):** 1st run 38 findings — the tool's own runner never ran rocky's catch-up (fixed,
  test). 2nd: 8 — the client's `fresh` save point predated rocky, so going back lost its hosts line: catch-up for the
  client + a VM-only watcher, and the test bed's server/client `fresh` renewed with the line (as a new lab has
  it). 3rd: clean.
- **Walk 12 (VMs):** 19/19, text matched; fixed: no "BAD PASSWORD" appears, the first dnf downloads lists, EPEL's
  CRB hint, htop needs keys of its own in the walk. Walked again: 19/19, no warnings.
- **Container lab here** (own storage on the second disk): the Rocky image needed `--allowerasing` (curl-minimal),
  /etc/shadow 0400 (unix_chkpwd refused every SSH login at 0000) and no pam_systemd (every login shares audit
  session 1: logins collided and `su -l` hung — the first container walk lost its terminal at once).
  check_the_checks 12 clean; walk 16/16, SELinux a 📦 note.
- **Container lab on the laptop** (Ubuntu 26.04 server/client, storage /var/tmp/ll101-podman; VMs and their
  network stopped meanwhile, started again after): check_the_checks 12 clean; walk 16/16, no flags.

### 2026-12-23 (night) — checks as lab, the walk's error flag (Ubuntu 24.04 VMs, app 2026.12.23.5 before release)
- 17 checks/watchers that look up a lab name now run as lab (runuser). check_the_checks 1, 2, 4, 7, 10, 11: clean.
- New walk flag (an error the lesson never mentions): walks 1 (15/15), 2 (16/16), 4 (11/11), 7 (12/12), 10 (10/10),
  11 (8/8). One flag: Module 10's break-fix — `tail -n 10` of the error log shows the old 403 line from the
  "forbidden" exercise. A note added (read the times); Module 10 walked again: no flag.

### 2026-12-23 (evening) — container lab with Debian 13 and Ubuntu 26.04, test bed (app 2026.12.23.4 before release)
Storage /var/tmp/ll101-podman (native overlay). VM lab shut down and its network stopped meanwhile, back after.
- **Debian 13:** check_the_checks 1–11 clean, but Module 10's walk failed "client opens http://shop.lab"… then
  passed: the learner's `curl http://shop.lab` (as lab) couldn't resolve, the check (root) could. /etc/hosts was
  0700 — Debian's image has none; podman build leaves an empty 0700 one. lab-up.sh chmods it 644 (test_containers).
  Rebuilt: check_the_checks clean; walks 1 (15/15), 2 (16/16), 4 (11/11), 5 (11/11), 7 (11/11), 8 (8/8), 9 (10/10),
  10 (10/10), 11 (6/6), Module 3's keys pass; no "Could not resolve" left in any transcript.
- **Ubuntu 26.04 (sudo-rs 0.2.13):** check_the_checks clean; walks all pass, same counts; Module 3's keys pass.
  One walk warning (Module 4: no prompt in time after Ctrl+C in `sudo journalctl -f`): timed by hand, the prompt
  comes back in 0.5 s — the tool's timing, not the lesson.

### 2026-12-23 (afternoon) — the container lab on the test bed (app 2026.12.23.3 before release)
podman 4.9.3 installed on the laptop by the owner. Its home is eCryptfs. Container lab with its own settings
(`~/ll101-ct`, XDG_CONFIG_HOME) beside the VM lab.
- **lab-up, first try:** `subnet 192.168.124.0/24 is already used on the host` — the VM lab's libvirt network.
  lab-up.sh now explains; VMs shut down and `ll101` stopped for the container runs, started again after.
- **check_the_checks 1–11:** clean (VM-only parts skipped). **Walks:** Module 1 failed one check — maria's
  plan.txt got group maria in the setgid folder. Cause: podman's storage on eCryptfs → fuse-overlayfs, which ignores
  setgid (tested by hand: native overlay on ext4 → team, fuse-overlayfs → maria). Every other walk clean.
- **Fix:** the lab's own podman storage (`--root`, folder in Lab Setup), a setgid test in lab-up.sh, a preflight
  warning for encrypted/network disks. Real runs: storage on eCryptfs → both warnings; `lab-down.sh --all` emptied
  it; storage in /var/tmp (ext4) still got fuse-overlayfs — podman's cached "overlay-false" in the shared runroot.
  One runroot per storage → native overlay, no warning.
- **After the fix:** check_the_checks 1–11 clean; walks 1 (15/15), 2 (16/16), 4 (11/11), 5 (11/11), 7 (11/11),
  8 (8/8), 9 (10/10), 10 (10/10), 11 (6/6), Module 3's keys all pass. Containers kept (stopped) in /var/tmp.

### 2026-12-23 — the container lab (rootless podman, Ubuntu 24.04 image; app 2026.12.23.2 before release)
Run on the development machine (the laptop has no podman yet), storage on a data drive through a `--root` wrapper
(MISTAKES 2026-12-23). Lab built by the app's own lab-up.sh; fresh save points = `podman commit` images.
- **check_the_checks 1–11:** Modules 1–5, 8, 10 clean on the first run. VM-only parts left out as marked (Module 6;
  Module 7's DNS; Module 9's ZFS send). Findings: Module 7's names watcher example used `hostnamectl` (a container
  has no hostnamed) → falls back to `hostname`; Module 11 counted ZFS and filled /data → its ZFS line, check 6, the
  disk fault and the q4 watcher are VM-only, the 📦 notes say so. Second run 7 and 11: clean.
- **VM regression (laptop, Ubuntu 24.04 VMs):** check_the_checks 7, 9, 11 clean with the new guards.
- **Walks in containers:** 1 (15/15), 2 (16/16), 4 (11/11), 5 (11/11), 7 (11/11), 8 (8/8), 9 (10/10), 10 (10/10),
  11 (6/6, ten health-check lines, five faults + one follow-on); Module 3's keys: all pass. First walk of 7, 9, 10,
  11 failed in the TOOL: it typed VM-only exercises, and `nginx -T | less` — nginx's stderr covered less's `:`
  prompt, so it typed the next commands into less. walk_lesson now follows the 📦 notes and treats `| less` as a
  pager (test_modules).
- Not run yet: the 26.04 and Debian 13 container images; the laptop.

### 2026-12-22 (evening) — every module on Debian 13 (app 2026.12.22.3 before release)
Debian 13 lab built (lab-down, image debian-13, lab-up, fresh save point on both).
- **check_the_checks 2–11, first run:** Modules 2–5 clean; Module 6's catch-up stopped: `parted: command not found`.
  A survey of every command the modules use: missing parted, LVM, Btrfs tools, ZFS (contrib), ufw, tracepath,
  cron, lsof, rsync (and restic, shellcheck, tmux, which lessons already install). Package lists empty until the
  first apt update; only `main` on.
- ZFS from contrib timed by hand on the server: 197 s (headers + zfs-dkms build for 6.12 cloud kernel) → 2.3.9.
- Fixes: "On Debian" notes with typed commands (Modules 6, 7, 8, 9); catch-ups install what's missing.
- **Second run 6–11:** 1 finding — Module 7's YAML watcher couldn't see its example: Debian's netplan 1.1.2 says
  "Invalid YAML" but exits 0. Both YAML watchers now read the message too. Module 7 again: clean.
- **Walks:** 7 and 8 all pass first time. 6 and 9: the walk tool sat 10 minutes at zfs-dkms's licence page
  (a debconf page with one <Ok>; in a real terminal it waits) — the tool now presses Enter on such a page, and the
  lesson names the page and what it means. 9 also found a real lesson bug: `ssh -t lab@client sudo apt install
  rsync` → "Unable to locate package" (the client never ran apt update) — the note now runs apt update there first.
  Then: 6 10/10, 9 11/11. Modules 2 16/16, 4 11/11, 5 11/11, 10 10/10, 11 8/8; module3_keys 11/11 (it now
  installs its own tmux, as walk_lesson does). Module 1 walked there on 2026-12-21 (15/15).
- **Back on Ubuntu 24.04** (rebuilt, new `fresh`): check_the_checks 6–9 clean; walks 6 10/10, 7 12/12, 8 8/8,
  9 11/11, no Debian line typed.

### 2026-12-22 — every module on Ubuntu 26.04.1 (app 2026.12.22.1 before release)
- Lab built with lab-up.sh, `fresh` save point. check_the_checks 1–11: **5 findings**, then 0 after the fixes.
- **Module 5:** the setuid check wanted /usr/bin/sudo — a link on 26.04 (sudo-rs), skipped by `find -type f`;
  now any …/sudo or sudo.ws. The "file isn't 440" watcher read visudo -c's "bad permissions", which sudo-rs never
  says; it now looks at the mode. Walked: all checks pass. Text: visudo -c's one line and 640; sam's refusal in
  sudo-rs's words; the sudo-log step now searches for sam (sudo-rs doesn't log refusals — classic sudo's
  "command not allowed" checked with sudo.ws); who/w show nobody (no /run/utmp) → loginctl; last needs wtmpdb.
- **Modules 6, 9, 11:** **real bug** — ZFS 2.4 lets only root run zpool/zfs: every lesson line without sudo
  failed, Module 6's snapshots.txt came out empty, Module 11's health check always found "ZFS is healthy" a
  PROBLEM. sudo on all of them (works on 24.04 too). Walked: all checks pass.
- **Modules 2, 4, 7, 8, 10:** walked, all checks pass, no watcher fired, nothing on screen against the text.
- **Module 3:** tools/module3_keys.py: all 11 checks pass with the lesson's keys (sudoedit is sudo-rs's).
- **Back on Ubuntu 24.04** (rebuilt, new `fresh`): check_the_checks 1–11 clean; Modules 5, 6, 11 walked, all pass; the
  new sudo-log step shows sam's reload and "command not allowed" as the text says.

### 2026-12-21 (night) — the other images (app 2026.12.21.4 before release)
Each built with lab-up.sh (lab-down.sh first; the lab files written for that image), surveyed, and — for the apt
family — Module 1 walked. Then the Ubuntu 24.04 lab rebuilt with a new `fresh` save point.
- **Debian 13:** builds; Module 1: all 15 checks pass. Text: Debian's home folders are drwx------. The app's note
  said "no netplan" — it has netplan; fixed. (The walk tool now installs tmux itself where an image lacks it.)
- **Rocky 9.9:** **bug** — both VMs named `localhost` (cloud-init on the Red Hat family wants an FQDN); fixed with
  `prefer_fqdn_over_hostname: false`, rebuilt: server/client. Not walked (Module 1 is written for apt and the
  group sudo).
- **AlmaLinux 9.9:** builds with the fix; server/client, sudo, hosts, disks right.
- **Ubuntu 26.04.1:** builds; Module 1 walked: 14 of 15 passed — the break-fix check stayed red after the right
  fix: rust-coreutils' `test -w` says sam can't write /srv/team (he can: touch works). The check now uses bash's
  builtin test; tried there (0 fixed, 1 broken). Text: sudo-rs refuses sam without asking his password, and in
  other words; no "To run a command as administrator" note.
- **Ubuntu 24.04 again:** rebuilt with the new user_data, `fresh` save point new; check_the_checks Module 1 clean.

### 2026-12-21 (late) — Modules 8–11 walked as a learner (app 2026.12.21.3 before release)
- **Module 8:** all checks pass (Ctrl+Z/bg/fg, tmux detach/attach, crontab -e, timers as written). Text: bash's
  "[1]+ Terminated" notice; `lsof +L1` also lists unattended-upgrades' deleted files — which line to look for.
- **Module 9:** **real bug** — scripts typed in vim as printed became all comments (vim continues a # line:
  `#!/bin/bash`, then every line); hello.sh printed nothing, checkdisk.sh always exited 0. `:set paste` in every
  script step and in the step that adds a line below `#!/bin/bash`; watchers for an all-comments hello.sh and a
  `#set -euo pipefail`. **Real bug** — after going back to `fresh`, Module 1's catch-up failed: apt-daily (overdue
  after the clock jump) held /var/lib/apt/lists/lock, and `DPkg::Lock::Timeout` doesn't cover it; catch-ups now
  also pass `Acquire::Lock::Timeout=300` (tested: waits, then works). Text: restic forget keeps the oldest snapshot
  too (restic 0.16.4). All checks pass after.
- **Module 10:** all checks pass first time; text matches (self-signed error, 403, namei, 502).
- **Module 11:** all checks pass (healthcheck typed with :set paste; all 7 faults fixed by the solution). Text: the
  health check counts 8 problems for 7 faults (no app → two lines fail).
- **check_the_checks, all 11 from `fresh`:** 0 findings, the same 10 notes, 7 minutes.

### 2026-12-21 — the lessons walked as a learner (tools/walk_lesson.py; app 2026.12.21.2 before release)
Every command of the steps typed into a real login (tmux 80×24, `su -l lab`), prompts answered and editor keys
pressed as the lesson says, then the exercise's checks and watchers. Transcripts read against the → promises.
- **Module 1:** all 15 checks pass, no watcher fired. Text fixed: `man ls` /size — the first matches are
  --block-size, -h, -s (6 × n to -S); `id maria` also shows `users` (Ubuntu's adduser); no "usual lecture" from
  sudo — Ubuntu's own "To run a command as administrator…" at login instead; `systemctl status` waits for q only
  when the answer is longer than the window; a note about the login greeting ("New release … available": never
  do-release-upgrade on the lab).
- **Module 2:** all checks pass. Text: bash says "(failed reverse-i-search)"; `tar tvzf` so "the symlinks are kept"
  is visible (current.txt -> config-v2.txt).
- **Module 3:** its keys were proven by module3_keys.py; its shell steps read and checked (no output promises off).
- **Module 4:** all 11 checks pass. lab-app now DynamicUser=yes: runs as user `lab-app`, no "Special user nobody"
  warning in its journal (it was there, in the learner's own `journalctl -u lab-app`). Text: q for the long
  `list-units`; → scrolls right when journalctl cuts a line. The break-fix's nginx -t names line 44 while the
  broken `root` line is 41 — as the lesson warns.
- **Module 5:** all checks pass. **Real bug:** visudo -f makes a new sudoers.d file 640, `sudo visudo -c` then says
  "bad permissions, should be mode 0440" (exit 1) — the steps never said chmod 440 (only the solution did). New
  steps 5–6 (look, chmod 440); the "syntax error" watcher fired on it with the wrong reason — split into a
  syntax watcher and a permissions watcher (both tried on the VM: each fires on its own mistake only). Text: the
  break-fix's clue line is cut at 80 columns (→); `journalctl -t sudo -g 'not allowed'` finds your own command
  too; Ubuntu's AppArmor list names programs that aren't installed.
- **Module 6:** all checks pass. The break-fix said "read the error" of `sudo mount -a` — it prints none and exits
  0 (nofail skips the missing disk); now `findmnt --verify` ("[E] unreachable on boot required source: UUID=…").
  Explained: findmnt's harmless [W] for /swapfile; apt's "Waiting for cache lock" (background updates; also in
  Module 1). Layout: five steps had their command on the numbered line (`5.    sudo vgs`); fixed, and a test
  (`test_every_step_has_its_command_on_a_line_of_its_own`) keeps it so.
- **Module 7:** all checks pass. **Real bug:** the break-fix's server half never worked — ufw printed "Skipping
  inserting existing rule" (a DENY with the same match as the ALLOW), so "There are TWO problems" was one. Now `deny
  … port 80` (no proto), verified by the break itself; the catch-up and undo remove both forms; check_the_checks
  notes a check that still passes after a break. **Real bug:** the netplan YAML typed as printed came out with
  doubled indentation (vim's YAML indenting + the learner's spaces) → "Invalid YAML: inconsistent indentation";
  the lesson now says `:set paste`, a new watcher names invalid YAML, the card-name watcher only judges valid
  YAML. Text: sudoedit opens nano on the client (EDITOR=vim is the server's); tracepath's "no reply" lines.
- **check_the_checks afterwards:** Modules 4–7 from `fresh`: 0 findings, 6 notes; Modules 8–11: 0 findings,
  3 notes (lab-app with DynamicUser works for all of them).
- **The app:** going back to a save point resumed the VMs with their old clock (17 h behind); apt refused its lists
  ("not valid yet") and Module 1's catch-up failed. `set_clock()` now sets it over SSH: 0–5 s off afterwards.
- **The tool's own mistakes, found on the way** (none were the lesson's): runuser instead of a login (umask 0022,
  not 0002); `cd` to the heading's "in:" folder; tmux eats a trailing `;` (sent as a raw key now); the break-fix's
  solution on the wrong VM; su's 2 s wait after a wrong password.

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
