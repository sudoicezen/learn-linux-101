# learn-linux-101

Learn Linux by doing. Two small practice machines run on your computer; each lab module walks you through real
tasks on them, **checks your work by itself**, and ends with a machine that's been **broken on purpose** for
you to fix — the part most tutorials skip.

- **Hands-on:** you type real commands on a real Linux server. Nothing is simulated.
- **Self-checking:** the lesson looks at the machines every few seconds and ticks each step off.
- **Break-fix:** every module ends with a problem to track down, like an admin's Monday morning.
- **Safe:** everything happens in throw-away VMs on a private network only your computer can reach. Save points
  let you go back; a broken VM is rebuilt in minutes.
- **Modular:** each module is one file you install and remove on its own from the app. New modules appear as
  they're written. A catch-up step sets the machines up as if you'd done the earlier modules.

## What you need

- Linux with KVM (most PCs; virtualization switched on in the BIOS/UEFI) and Python 3.11+
- About 10 GB of disk space and 3 GB of free memory
- The virtualization tools:

```bash
sudo apt install qemu-kvm libvirt-daemon-system virtinst qemu-utils curl openssh-client virt-viewer
sudo usermod -aG libvirt $USER      # then log out and back in
```

## Start

```bash
git clone https://github.com/sudoicezen/learn-linux-101.git
cd learn-linux-101
./learn-linux-101.py
```

The first start installs [Textual](https://textual.textualize.io/) (the library the app's screens are built
with) into `~/.config/learn-linux-101/venv` — just for this app, nothing system-wide.

Then, from the home page:

1. **🧩 Modules** — install module 1 (and any others you want).
2. **🏗 Lab Setup** — pick where the VMs' disks go (a folder, a **ZFS pool** or a **Btrfs** subvolume — it asks
   every time, nothing is picked for you) and build the lab: 10–20 minutes the first time.
3. **▶ Continue learning** — the lesson opens where you left off.

## The app

| Page | |
|---|---|
| 🏠 **Home** | what's next, the state of the lab, shortcuts |
| ▶ **Lesson** | the exercise you're on, its checks ticking off live, hint / solution, 💥 break-fix, terminals into the VMs |
| 📈 **Progress** | every module: exercises done, where you left off, when you last worked on it; start one over |
| 🧩 **Modules** | install, update and remove modules (checked against the catalog's SHA-256); your progress is kept |
| 🖥 **Lab VMs** | start, shut down, force off, reboot, log in, see the screen, 📸 save points to go back to, memory & CPUs, 🧱 rebuild one VM |
| 🏗 **Lab Setup** | where the VMs go, which system they run, memory; build / start / remove the lab |
| 💿 **OS Images** | the system images, downloaded once into a cache, checked against the publisher's checksum, resumable |
| ⬆ **Updates** | a newer version from GitHub (or `git pull` in a clone) |

Keys: **m** menu · **h** home · **l** lesson · **p** progress · **v** lab VMs · **F1** help · **q** quit.

Only the lab's own VMs (`ll-server`, `ll-client`) are ever touched — never other VMs on your computer.

One password for everything in the lab: `learnlinux` (on purpose: the lab is reachable only from your
computer, and never holds anything real).

### Without the app

The lab is plain bash scripts in the lab folder (`~/learn-linux-101-lab` unless you chose another):
`./lab-up.sh`, `./lab-down.sh [server|client] [--all]`, `./lab-ssh.sh server|client`. Or:
`./learn-linux-101.py up | down | ssh server`.

The lessons work without the app too — plain text in a terminal, no Textual needed (a bare server, SSH, tmux):

| Command | |
|---|---|
| `./learn-linux-101.py start [N]` | do module N (default: where you left off); the checks tick off as you go |
| `./learn-linux-101.py modules` | the modules and how far you are |

Same modules, same checks, same progress as the app: switch between them whenever you like. While a lesson
runs, type a letter and Enter: **h** hint · **s** solution · **c** check now · **t** a terminal into the VM ·
**n** skip · **u** put a break-fix back · **q** quit.

## OS images

The VMs are made from official cloud images, kept in a cache (`/var/lib/libvirt/images/ll101-images` — libvirt
must be able to read it) so they're downloaded once:

| System | |
|---|---|
| Ubuntu 24.04 LTS | what the modules are written for (and tested on) |
| Ubuntu 26.04 LTS | the newest LTS; every module is tested there too |
| Debian 13 | Ubuntu's parent; every module is tested here ("On Debian" notes add the tools it leaves out) |
| Rocky Linux 9, AlmaLinux 9 | the Red Hat family: dnf, firewalld, SELinux |

## Modules

| # | Module | Time |
|---|---|---|
| 1 | **Introduction** — your way around, files and nano, getting help (man, --help), users and groups, file permissions and a shared folder, installing software. 💥 *"We can't get into the team folder!"* | about 2 h |
| 2 | **Files, text and the shell** — history, variables, quotes and exit codes, find, grep, redirection and pipes, nano and a first taste of vim, links, archives and a restore test. 💥 *"The website is down!"* | about 2 h |
| 3 | **vi and vim** — modes, moving around, delete/copy/change/undo, search and replace, visual blocks, several files, sudoedit and your own .vimrc. 💥 *"My SSH connection dropped in the middle of an edit!"* | 1–2 h |
| 4 | **Software & services** — packages (search, install, remove, hold), repositories and updates, systemctl, journalctl, changing settings safely (test + reload), your own systemd service. 💥 *"The website died after someone changed a setting!"* | 1–2 h |
| 5 | **Users & security** — narrow sudo rules with visudo, password ageing and locked accounts, SSH keys, a safer sshd, who logged in, setuid files and AppArmor. 💥 *"My SSH key stopped working!"* | 1–2 h |
| 6 | **Storage** — disks and stable names, partitions, filesystems, fstab by UUID, swap, LVM (grow a live volume), a ZFS mirror with snapshots, scrub and a disk replacement, Btrfs subvolumes. 💥 *"Our reports in /data are gone!"* | about 3 h |
| 7 | **Networking** — addresses and routes, names and /etc/hosts, DNS with netplan try, listening ports, a ufw firewall, the troubleshooting ladder. 💥 *"The client can't reach the website!"* | 1–2 h |
| 8 | **Processes & scheduling** — ps and top, signals and nice, jobs and tmux, cron, systemd timers, what fills a disk. 💥 *"The server is crawling — and it keeps coming back!"* | 1–2 h |
| 9 | **Scripting & backups** — bash scripts (if, for, exit codes, set -euo pipefail, shellcheck), the 3-2-1 rule, rsync, restic, ZFS send/receive, a nightly backup on a timer, restore tests. 💥 *"Last week's backup is missing!"* | about 2 h |
| 10 | **Web server** — a second site chosen by name, logs with awk, HTTPS, fixing 403s and 502s, nginx in front of an app. 💥 *"Half the shop is broken!"* | 1–2 h |
| 11 | **Capstone** — a health-check script for the whole server, then seven problems at once (two without a ticket). | 1–2 h |

Want to write a module? The format is in [modules/README.md](modules/README.md).

## How it's built

`learn-linux-101.py` is one file (one-file install, updates itself by swapping that file), built from the
pieces in `src/` by `tools/build.py` — the same layout as its sister project
[backupmanager](https://github.com/sudoicezen/backupmanager). Modules are TOML files in `modules/`, listed with
their SHA-256 in `modules/index.json` (also written by the build). Tests (`python -m pytest tests`) cover the
module files, the lab scripts, the image cache, installing and removing modules, and every page of the app;
CI runs Module 1's checks against a real Ubuntu.

## Changelog

### 2026.12.24.1

- **The "On Rocky/Alma" notes now point to bonus Module 12.** Modules 1, 4, 5, 7 and 10 say where the Red Hat
  family differs; each of those notes now adds that Module 12 lets you try it for real on a Rocky machine (dnf,
  firewalld, SELinux's restorecon). Module 11's goodbye says the same. Only text changed: no command, check or
  hint did.

### 2026.12.23.6
- **New: bonus Module 12, the Red Hat family.** A third machine, `rocky` (Rocky Linux 9 at 192.168.124.30), built
  only when you reach the module: `./lab-up.sh rocky` in the lab's folder. On it you install with dnf and rpm,
  undo an install with `dnf history undo`, switch on EPEL, give a user sudo through the wheel group, run nginx the
  Red Hat way, set up firewalld (zones, runtime vs permanent) and fix an SELinux 403 with `restorecon`, instead
  of switching SELinux off. Break-fix: http allowed in the wrong firewalld zone.
- **Both kinds of lab:** in the VM lab, rocky is a VM made from Rocky's own cloud image, whatever system the
  other two run. In the container lab, it's a container made from Rocky's container image. SELinux can't run in a
  container (it belongs to your computer's kernel), so that exercise is a note to read there.
- lab-up.sh adds `rocky` to the server's and client's `/etc/hosts`. A plain `./lab-up.sh` starts rocky too once
  it's built, and `./lab-down.sh` removes it with the others.
- **Fix for labs built from Rocky or Alma:** running lab-up.sh again waited 25 minutes for VMs that were long
  ready. On Rocky, `cloud-init status` fails for a normal user once the VM has been up a while, so lab-up.sh now
  asks as root.

### 2026.12.23.5
- **Checks see what you see:** the checks that do what you do by name — the client opening `http://server` or
  `http://shop.lab`, looking up `www` — now run as you (the user lab), not as root. As root they could pass while
  you couldn't even look the name up (the Debian container lab's `/etc/hosts`, fixed in 2026.12.23.4). 17 checks
  and hints in Modules 1, 2, 4, 7, 10 and 11.
- **Module 10's break-fix:** the error log still holds the "Permission denied" from the 403 exercise. The lesson
  now says to look at each line's time and read only what's new since the break.
- For people working on it: the walk tool flags an error a lesson never mentions ("Could not resolve", "command
  not found", "Permission denied") even when every check passes. That's how the Module 10 note was found.

### 2026.12.23.4
- **Container lab with Debian 13:** `/etc/hosts` was readable only by root (Debian's image has none, and podman's
  build leaves an empty one, mode 700), so the learner couldn't look up `server`, `client` or `shop.lab` — though
  every check (run as root) passed. lab-up.sh now makes it readable. If you built a Debian container lab, run
  `./lab-down.sh` and `./lab-up.sh` once.
- The container lab is now checked and walked with all three systems: Ubuntu 24.04, Ubuntu 26.04 and Debian 13.

### 2026.12.23.3
- **The container lab keeps its own podman storage** (in the lab folder, or a folder you pick in 🏗 Lab Setup), apart
  from your own podman images: the lab never touches them, and 🧹 Remove (`./lab-down.sh --all`) empties only the
  lab's own storage. `lab-podman.sh` in the lab folder is podman with that storage (`./lab-podman.sh ps -a`).
- **Encrypted home folders:** there podman has to use fuse-overlayfs, which ignores a folder's setgid bit — Module 1's
  shared folder went wrong (found on the test bed). Lab Setup warns when the storage is on an encrypted home or a
  network disk, and lab-up.sh tries setgid in the containers and says what to do. Fix: storage on another disk
  (say `/var/tmp/ll101-podman`).
- **lab-up.sh explains** when your computer already uses the lab's addresses (192.168.124.x) — usually the VM lab's
  own network: one kind of lab at a time.
- If you built the container lab with 2026.12.23.2, its containers are in your own podman storage: remove them once
  with `podman rm -f ll-server ll-client; podman network rm ll101`, then build again.
- Checked and walked on the test bed in containers (encrypted home, storage on the system disk).

### 2026.12.23.2
- **A second kind of lab: two containers** (rootless podman) instead of two VMs — for computers without KVM or
  with little memory. No sudo, about 1 GB, built in a minute or two. 🏗 Lab Setup asks which kind. The containers
  have the same names, users and addresses as the VMs, so every lesson reads the same; they run as your own user,
  so even their firewall rules stay inside them.
- **What needs the VMs:** a container has no disks and no netplan. Module 6, the ZFS parts of Modules 9 and 11
  and the DNS exercise of Module 7 say "needs the VM lab" in the container lab, aren't checked there, and ⏭ Skip
  moves on. In a container, `/data` is a plain folder standing in for module 6's disk.
- **Module 11:** its "disk full" problem only happens on the VMs — in a container `/data` sits on your own
  computer's disk, and filling it would fill yours. A test runs every break and catch-up as if in a container and
  fails if anything could fill a disk.
- For people working on it: check_the_checks and the walk tools work on the container lab too.

### 2026.12.23.1
- **More "On Rocky/Alma" notes**, where the Red Hat family does something differently and the lesson didn't say:
  the full vim is `vim-enhanced` (Module 3); cron is `cronie` / `crond` (Module 8); shellcheck and restic come
  from EPEL (Module 9); nginx sites live in `conf.d`, firewalld opens HTTPS, and SELinux can cause a 502 behind
  the proxy (Module 10). They're mentions to read, not steps to type: the modules are still tested on Ubuntu and
  Debian only.

### 2026.12.22.3
- **Every module tried on Debian 13**, typed step by step as a learner: all checks pass there, and every module
  now lists Debian 13 next to the two Ubuntus.
- **"On Debian" notes in Modules 6–9.** Debian's cloud image leaves out tools the lessons use (parted, the LVM tools,
  ufw, tracepath, cron, lsof, rsync). Where one is first needed, the lesson shows the "command not found" you'll
  see, then the install and the step again. Why not install them in the lab for you: a real Debian server doesn't
  have them either, and finding out is part of learning it.
- **ZFS on Debian** (Modules 6 and 9) is in a section called contrib and is built on your machine (DKMS, about
  3–4 minutes). The lesson walks through it, including the licence page that comes up and what it means.
- **Module 7:** the "isn't valid YAML" hint now works on Debian too (its netplan reports the error but doesn't
  fail).
- For people working on it: the walk tool types a family's note commands only on that family, and presses Enter
  on a package's <Ok> page.

### 2026.12.22.2
- **Every module now says it's written and tested for Ubuntu 24.04 and Ubuntu 26.04** (the module details and the
  catalog show both).
- **A lesson warns when your lab runs another system** (Debian, Rocky, Alma): a yellow ⚠ line in the lesson page and
  in the plain-terminal lesson says which systems the module is tested on and how to rebuild the lab with one.
  It's a warning, not a block — you can still try.
- For people working on it: the tests can run in a random order (`LL101_SHUFFLE`), from a used home folder, and in a
  sandbox with no network (`tools/test_in_sandbox.sh`); all pass. A weekly GitHub run tests against the newest
  Textual too and opens an issue when something breaks.

### 2026.12.22.1
- **Every module tried on Ubuntu 26.04**, typed step by step as a learner: all checks pass there now.
- **ZFS on 26.04 (Modules 6, 9, 11):** its newer ZFS lets only root run `zpool` and `zfs`, even just to look. The
  lessons' look-only lines had no sudo, so on 26.04 they said "Permission denied", Module 6's snapshot list came out
  empty and Module 11's health check always reported ZFS as a problem. Every zpool/zfs line now uses sudo (that
  works on 24.04 too), and Module 6 says why.
- **Module 5 on 26.04's new sudo (sudo-rs):** the setuid exercise could never pass (/usr/bin/sudo is only a link
  there); the hint for a rules file that isn't read-only waited for a message sudo-rs never prints, and now looks at
  the file itself. The lesson says what sudo-rs does differently: visudo -c's one line, 640 accepted, its own words
  for "no", and no log line for a refused command (the sudo-log step now searches for sam's commands, which works on
  both). `who` and `w` show nobody on 26.04 and `last` isn't installed: the lesson says to use `loginctl` and the
  journal.

### 2026.12.21.4
- **The lab tried on every system the app offers** (Ubuntu 24.04 and 26.04, Debian 13, Rocky 9, AlmaLinux 9).
  All build, and Module 1 passes on Debian 13 and Ubuntu 26.04 too.
- **Rocky and Alma: the VMs were both called "localhost"**, so the prompt didn't say which machine you were on.
  cloud-init wanted a full domain name there; the lab now tells it to use the plain name.
- **Module 1 on Ubuntu 26.04:** the break-fix's check could never pass. 26.04's new `test` program says sam can't
  write to the team folder when he can. The check now asks the shell's own `test`. The lesson also says how 26.04's
  new sudo answers sam ("I'm sorry sam…", without asking for his password).
- Smaller: Debian's home folders are drwx------ (Module 1 says so); the app's note on Debian (it does have
  netplan).

### 2026.12.21.3
- **Modules 8–11 walked as a learner too** — every module now has been, and every check passes when you follow
  the lesson exactly.
  - **The scripts you type in vim came out as comments.** In a script, vim starts every line after a `#` line with
    `#` too, and `#!/bin/bash` is the first line. Typed as printed, hello.sh, checkdisk.sh, backup.sh and the
    capstone's healthcheck.sh did nothing at all. The steps now say `:set paste` first, including when you add a
    line below a `#` line. Two new hints spot a script that's all comments and a `#set -euo pipefail`.
  - **Catching up right after going back to a save point could fail.** With the clock set right again, Ubuntu's
    overdue daily update starts at once, and the catch-up's `apt-get update` gave up on its lock. It now waits.
  - Text: restic keeps the oldest snapshot as well as the newest while there are fewer days than the policy asks
    for; which `lsof +L1` line to look for; bash's "Terminated" notice; why the health check can count more
    problems than there are.

### 2026.12.21.2
- **Modules 1–7 walked as a learner.** A new tool (`tools/walk_lesson.py`) types every command of a lesson into a
  real terminal on the VM, answers the questions the way the lesson says, presses the lesson's keys in nano, vim
  and the pagers, and keeps a record of the screen. Each record was read against what the lesson promises. Every
  check now passes when you follow the lesson exactly. What it found and fixed:
  - **Module 7's break-fix had only one problem, not two.** Its firewall rule never went in: ufw calls a DENY that
    matches an existing ALLOW "an existing rule" and skips it. The break now uses a rule ufw accepts and checks that
    it went in. The lab check tool now also notes any check a break leaves passing, so this can't hide again.
  - **Module 7's netplan file came out broken in vim.** vim indents YAML lines by itself, on top of the spaces you
    type: netplan said "inconsistent indentation". The lesson now says `:set paste` first, and a new hint spots
    invalid YAML.
  - **Module 5: `sudo visudo -c` complained "bad permissions" for everyone.** visudo makes the new file 640, and
    sudo wants 440. The steps now include `sudo chmod 440` (the solution had it). The hint that called this a
    "syntax error" is now two hints, one per cause.
  - **Module 4's app runs with `DynamicUser=yes` instead of `User=nobody`.** systemd warned "this is not safe" about
    nobody, right in the journal you read in the next step. The lesson says why.
  - **Module 6's break-fix said "read the error" of `mount -a`, which prints none** (`nofail` skips a missing disk
    quietly). It now shows `findmnt --verify`, which names the bad line. Also explained: the harmless swap-file
    warning, and "Waiting for cache lock" when Ubuntu updates itself in the background.
  - Smaller fixes, all to match what the VM really shows: where `man ls` finds -S; the `users` group; Ubuntu's
    sudo note at login; q for long `systemctl` answers; → for lines journalctl cuts off; "(failed
    reverse-i-search)"; `tar tvzf` to see that links are kept; nano (not vim) opens on the client; tracepath's "no
    reply" lines; never run do-release-upgrade on the lab. Five steps in Module 6 had their command on the number
    line; a test keeps that from coming back.
- **Going back to a save point sets the VMs' clock.** A save point brings back the clock it had: 17 hours behind
  after a day, and apt refused to update ("not valid yet") until it caught up. The app now sets it at once.

### 2026.12.21.1
- **Hints in every module now (👀).** Modules 2–11 got what Module 1 had: a hint for each check (shown when you're
  stuck on it), and watchers for the classic mistakes — 181 in all. Some examples: `city = Paris` with spaces; the
  nonsense saved in vim with :wq instead of :q!; a journal saved without sudo ("No entries"); a file in
  /etc/sudoers.d with a dot in its name (sudo ignores it); the system disk named where the practice disk should be;
  a cron line with one > instead of >>; `rsync` without the / after the folder; restic's password file replaced by
  a new one; the web folder opened with 777. Each watcher was seen to fire on its mistake and stay quiet otherwise,
  on real VMs.
- **Locked out? The lesson says how to get back in.** Switching the firewall on before allowing SSH (Module 7), or
  an sshd setting that stops SSH (Module 5), made the lesson say "start the VMs" — they were running. Now it checks:
  off → how to start them; running → how to get back in (the window still open, or the VM's own screen).
- Module 11: putting the break-fix back (and catching up) could fail with "Start request repeated too quickly" —
  lab-app had crashed 5 times in a row, and systemd refuses more starts for a while. It now clears that first; the
  hint tells you how too.
- Module 3 was done with its own keys, typed into vim on the lab VM the way the lesson says: every check passes,
  swap-file recovery included.
- Module 5 explains the second file in /etc/ssh/sshd_config.d (60-cloudimg-settings.conf, from Ubuntu's image),
  and why its "no" loses to 50-cloud-init.conf's "yes".

### 2026.12.20.3
- **Every module has now run on real VMs, and every check tells the truth** — Modules 1–11, twice in a row with
  no problems found. Each check was seen to fail before its exercise and pass once it's done, every break-fix to
  break and be put back, every "catch up" to work twice. What the first runs found, and is now fixed:
  - Module 2: the hard-link check passed before you did anything.
  - Module 4: holding tree (apt-mark hold) un-ticked "tree is installed"; catching up didn't do the figlet
    removal or the crash test the checks look for; the figlet check could forget your removal when the log
    rotated at the end of a month.
  - Module 6: catching up left the data disk without a filesystem (and fstab with an empty UUID).
  - Module 10: catching up could test the new site before nginx had loaded it.
- **Save points can be restored.** Going back to a save point failed on every lab, and left the VM switched off:
  the save point still named the VM's first-boot disc, which is deleted after setup. lab-up.sh now takes the disc
  out, and so does the app before each save point (so labs built before this get it too). A save point made
  earlier on a VM that was never restarted can't be restored: the app says so; delete it and make a new one.
- Module 3 question answered: the Ubuntu 24.04 cloud image has the full vim 9.1.

### 2026.12.20.2
- **The lesson notices when you go off track, and gives a 💡 hint.** Three ways: it looks on the VM for the
  classic mistakes of each exercise (secret.txt left open to everyone, a file made in the wrong folder, a user
  made without a home folder, -G instead of -aG…); it notes the commands you type on the VMs and spots a typo, a
  missing sudo, a command typed on the wrong machine or as the wrong user; and when you're stuck on a step, it
  says what that step needs. Module 1 has hints for every exercise; the other modules get them as they're
  tested. Hints never tick anything off or change anything.
- The command notes: when a lesson starts, a small file is put on each lab VM (/etc/profile.d/ll101-watch.sh).
  It writes each command you type there into /var/log/ll101/commands.log, which only root can read. It's on the
  practice VMs only, never on your own computer, and you can read or delete it.
- **lab-up.sh can download the system image again:** it looked for the image under the wrong name in Ubuntu's
  checksum list, so a download it did itself was always refused. (The app's 💿 page was right.) After such a
  refusal it no longer downloads the whole image again: it checks the one it has.
- lab-up.sh uses sudo only when it needs it: not for a disk folder you can already write to.
- Module 1 ran on real VMs for the first time with the check tool: clean. Building the lab and save points
  worked too. Why it took until now: the lab now has a test bed where Claude runs every module before you do.

### 2026.12.20.1
For the people writing the modules (nothing changes in the app):
- **A tool that checks the lesson checks on the real VMs:** `python3 tools/check_the_checks.py` (on freshly built
  VMs; it asks first). For each module: every exercise must still be open before, every check must pass after the
  catch-up and after running the catch-up twice, the break-fix's check must fail after the break, and everything
  must pass after the undo. A check that's already green on a fresh VM teaches nothing, and the learner can't
  tell, so this has to be found before learners do. It writes a log into the lab folder. Why a separate tool and
  not CI: only the real two-VM lab (disks, ZFS, SSH between the VMs) can answer; CI tests the tool itself on a
  fake lab, with each fault it should find planted.
- `docs/MISTAKES.md` (mistakes to stop repeating) and `docs/DECISIONS.md` (choices and why), started from what the
  sister project backupmanager learned (`docs/LESSONS-FROM-BACKUPMANAGER.md`).

### 2026.12.12.4
A full Python review of the app (every file), and what it found, fixed:
- **lab-down.sh --all no longer deletes the whole disk folder.** It used to remove the folder you typed with
  `rm -rf` — dangerous if that folder holds other VMs (e.g. /var/lib/libvirt/images). Now it removes only the
  lab's own disks and image copy, and the folder only if it's then empty.
- **`./learn-linux-101.py down` asks for a typed "I agree"**, like the app. So do removing a module, deleting a
  save point, deleting a cached image and starting a module over (they asked a plain yes/no before).
- **lab-up.sh checks the system image** against the publisher's checksum when it downloads it itself (the app's
  💿 page always did).
- The lesson: "↩ Put it back" could tick a break-fix off as done (a check ran while the undo did); a catch-up
  was invisible and could be started twice; ⏭ Skip on a broken break-fix left the VMs broken; the text jumped
  to the top while you read. All fixed: while a break, undo or catch-up runs, the lesson says so and waits.
- "The VMs aren't answering" no longer shows when a check that runs ssh itself simply fails.
- Quitting during a download stops it; during work on the VMs the app says it'll close when that's done.
- Ctrl+C in a command the app runs (lab-up.sh, sudo) or in the plain-terminal lesson no longer crashes it.
- Settings and progress are written atomically; an unreadable progress file is kept aside, not overwritten.
- A broken module file is reported instead of crashing the app; an update only installs a complete, newer
  file; git pull can't hang waiting for a password; virsh's output is read the same in every language.
- ZFS save points work on labs built before the server's extra disks; a finished image download that was
  stopped while being checked is checked again instead of failing for ever.
- Tests pin Textual (8.2.8); 7 new tests cover the fixes.

### 2026.12.12.3
- **All 11 modules are written** — a first full version to work from. New: 5 Users & security, 6 Storage,
  7 Networking, 8 Processes & scheduling, 9 Scripting & backups, 10 Web server, 11 Capstone. Each has its
  exercises, checks on the result, a break-fix and a catch-up. None of 4–11 has been run on the lab VMs yet:
  expect fixes after the first real run.
- **The server gets three more small disks** (1 GB each, serials spare2–spare4) for the Storage module's ZFS
  mirror and disk replacement. Labs built before this version: rebuild the server (Lab VMs), then catch up —
  Module 6 says so if the disks are missing.
- The checks and catch-ups now run from a temporary file on the VM, with no input: a command in them that
  reads input (ssh, a "Wipe it? [y/n]" question) can no longer swallow the rest of the script.
- A module's catch-up can now say which VM goes first (Modules 5 and 9 do the client first: keys are copied
  while the other side still accepts a password, then SSH is hardened).

### 2026.12.12.2
- **Module 4 — Software & services (new).** Packages in depth (apt search/show, dpkg -L/-S, remove, holds),
  where packages come from and why repositories are signed, updates, systemctl (now vs at boot), journalctl,
  the edit → test (nginx -t) → reload routine, and a service of your own: a small web app on port 8000 that runs
  as nobody and comes back by itself after a crash (later modules put nginx in front of it). Break-fix: a
  missing semicolon in nginx's settings. "On Rocky/Alma" notes give the dnf/rpm commands. Not yet run on the
  lab VMs. nginx -t's message for the missing semicolon was checked with Ubuntu 24.04's own nginx: it names the
  line where it gave up (3 lines below the mistake), so the lesson tells you to look up from there.
- Catch-ups wait for automatic updates to finish instead of failing when apt is busy on a new VM.

### 2026.12.12.1
- New course plan: 11 modules. vi and vim get a module of their own (Module 3), and software & services now
  come before users & security, because hardening SSH means restarting a service and reading its log.
- **Module 3 — vi and vim (new).** Seven exercises and a break-fix: recover unsaved work from vim's swap file
  after a dropped SSH connection. Each exercise has you change a COPY of a real system file in ~/vim-lab, and the
  check compares it with what the change should give, so any keys that get there pass. Tested against vim 9.1
  from Ubuntu 24.04; not yet on the lab VMs.
- **Module 1** is lighter (about 2 hours): a new exercise on getting help (--help, man, apropos). Machine names,
  DNS and the firewall move to the Networking module (7). Why: changing DNS or the firewall on day one is where
  a beginner most easily locks themselves out, and they're network topics. If you're partway through, your
  progress is kept; those three exercises come back in Module 7.
- **Module 2** rewritten in Module 1's step-by-step style, with two new parts: the shell (history, variables,
  quotes, exit codes) and redirection (2>, 2>&1). vim is down to the essentials here (Module 3 has the rest).
  The client now reaches the server by its lab name, server, instead of web01.

### 2026.12.08.2
- Module 1 rewritten after its first real run: written for someone who's never used a terminal. Every exercise
  says which machine, which user and which folder; commands stand apart from the explanations; reading the
  prompt, paths and moving around get their own exercise; nano and less are taught before they're used; users,
  groups, permissions and owners go deeper (sudo -u, chown); hostname and DNS are separate exercises, with
  netplan try explained step by step. 2–3 hours now.
- The lesson no longer jumps to the next exercise as soon as the checks pass: it ticks it off and waits until
  you've done the rest (▶ Next in the app, Enter in the plain terminal).
- The exercise shows which VM to work on in big letters.

### 2026.12.08.1
- ⌨ The lessons work without the app again: `./learn-linux-101.py start [N]` and `modules` run in a plain
  terminal and don't need Textual. Same progress as the app.

### 2026.12.07.4
- learn-linux-101 is now an app (Textual) with a home page and a menu, like backupmanager.
- 🧩 Modules are installed and removed one by one from a catalog on GitHub (checked against its SHA-256);
  removing one keeps your progress.
- ▶ The lesson runs inside the app: live checks, hints, solutions, the break-fix, catch-up, terminals into the VMs.
- 📈 A progress page: how far you are in every module and where you left off.
- 🖥 Lab VMs: start, stop, reboot, log in, the VM's screen, save points (snapshots; ZFS snapshots on a ZFS lab),
  memory & CPUs, rebuild one VM.
- 💿 OS images are cached and checked: Ubuntu 24.04 and 26.04, Debian 13, Rocky Linux 9, AlmaLinux 9.
- ⬆ Updates from inside the app.
- Progress moved to `~/.config/learn-linux-101/progress.json` (read from the old place once).

### 2026.12.07.3
- Module 2: Files & text.

## License

MIT
