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
| Ubuntu 24.04 LTS | what the modules are written for |
| Ubuntu 26.04 LTS | the newest LTS |
| Debian 13 | Ubuntu's parent |
| Rocky Linux 9, AlmaLinux 9 | the Red Hat family: dnf, firewalld, SELinux |

## Modules

| # | Module | Time |
|---|---|---|
| 1 | **Introduction** — your way around, files and nano, users and groups, file permissions and a shared folder, network settings, installing software, a basic firewall. 💥 *"We can't get into the team folder!"* | 2–3 h |
| 2 | **Files & text** — find files, grep, pipes, nano and vim, links, archives and a restore test. 💥 *"The website is down!"* | 1–2 h |
| 3 | vi and vim — the editor on every server: modes, moving, editing, search and replace, your own settings | coming |
| 4 | Software & services — packages and repositories, systemd, logs | coming |
| 5 | Users & security — sudo, password rules, SSH keys, safer SSH, AppArmor and SELinux | coming |
| 6 | Storage — disks, partitions, filesystems, fstab, LVM, swap, ZFS (pools, datasets, snapshots) and Btrfs | coming |
| 7 | Networking — addresses and routes, machine names, DNS, ports, the firewall, troubleshooting | coming |
| 8 | Processes & scheduling — ps/top, signals, cron and timers | coming |
| 9 | Scripting & backups — bash scripts, the 3-2-1 rule, rsync, restic to the other machine, ZFS send/receive, a scheduled backup, and restore tests | coming |
| 10 | Running a web server — nginx, HTTPS, logs, fixing 403s and 502s | coming |
| 11 | Capstone — a server with several problems at once | coming |

Want to write a module? The format is in [modules/README.md](modules/README.md).

## How it's built

`learn-linux-101.py` is one file (one-file install, updates itself by swapping that file), built from the
pieces in `src/` by `tools/build.py` — the same layout as its sister project
[backupmanager](https://github.com/sudoicezen/backupmanager). Modules are TOML files in `modules/`, listed with
their SHA-256 in `modules/index.json` (also written by the build). Tests (`python -m pytest tests`) cover the
module files, the lab scripts, the image cache, installing and removing modules, and every page of the app;
CI runs Module 1's checks against a real Ubuntu.

## Changelog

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
