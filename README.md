# learn-linux-101

Learn Linux by doing. Two small practice machines run on your computer; each module walks you through real
tasks on them, **checks your work by itself**, and ends with a machine that's been **broken on purpose** for
you to fix — the part most tutorials skip.

- **Hands-on:** you type real commands on a real Ubuntu server. Nothing is simulated.
- **Self-checking:** a guide window looks at the machines every few seconds and ticks each step off.
- **Break-fix:** every module ends with a problem to track down, like an admin's Monday morning.
- **Safe:** everything happens in throw-away VMs on a private network only your computer can reach.
  Break anything you like; rebuild in minutes.
- **Modular:** each module is one plain file and builds on the one before. Skipping ahead? A catch-up step
  sets the machines up as if you'd done the earlier modules.

## What you need

- Linux with KVM (most PCs; virtualization switched on in the BIOS/UEFI), Python 3.11+
- About 10 GB of disk space and 3 GB of free memory
- The virtualization tools:

```bash
sudo apt install qemu-kvm libvirt-daemon-system virtinst qemu-utils curl openssh-client
sudo usermod -aG libvirt $USER      # then log out and back in
```

## Start

```bash
git clone https://github.com/sudoicezen/learn-linux-101.git
cd learn-linux-101
./learn-linux-101.py
```

The menu asks where the VMs' disks should go — a folder, a **ZFS pool** (a zvol per disk) or a **Btrfs**
subvolume; it asks every time, nothing is picked for you — then builds the lab (a ~600 MB download, once) and
starts module 1.

You work in one terminal logged in to a VM (`./lab-ssh.sh server`); the guide runs in another and moves on as
you finish each step. Type `h` for a hint, `s` for a solution, `q` to stop — your progress is kept.

| Command | |
|---|---|
| `./learn-linux-101.py` | the menu |
| `./learn-linux-101.py start [N]` | do module N (default: the next one) |
| `./learn-linux-101.py modules` | the modules and your progress |
| `./learn-linux-101.py ssh server` | log in to a VM (`server` or `client`) |
| `./learn-linux-101.py up` / `down` | start the VMs / remove them and their disks |

One password for everything in the lab: `learnlinux` (on purpose: the lab is reachable only from your
computer, and never holds anything real).

## Modules

| # | Module | Time |
|---|---|---|
| 1 | **Introduction** — your way around, users and groups, file permissions and a shared folder, network settings, installing software, a basic firewall. 💥 *"We can't get into the team folder!"* | 1–2 h |
| 2 | **Files & text** — find files, grep, pipes, nano and vim, links, archives and a restore test. 💥 *"The website is down!"* | 1–2 h |
| 3 | Users & security — sudo, password rules, SSH keys, safer SSH | coming |
| 4 | Software & services — packages, systemd, logs | coming |
| 5 | Storage — disks, partitions, filesystems, fstab, LVM, swap, ZFS (pools, datasets, snapshots) and Btrfs | coming |
| 6 | Networking, deeper — routes, ports, DNS, troubleshooting | coming |
| 7 | Processes & scheduling — ps/top, signals, cron and timers | coming |
| 8 | Backups & scripting — the 3-2-1 rule, rsync, restic or borg to the other machine, ZFS send/receive, a scheduled backup script, and restore tests | coming |
| 9 | Running a web server — nginx, HTTPS, logs, fixing 403s and 502s | coming |
| 10 | Capstone — a server with several problems at once | coming |

Want to write a module? The format is in [modules/README.md](modules/README.md).

## How it's built

`learn-linux-101.py` is one file with no dependencies beyond Python. It writes the lab's scripts —
`lab-up.sh`, `lab-down.sh`, `lab-ssh.sh` — into a folder you choose; they're plain bash you can read and run
without it. The VMs are Ubuntu 24.04 cloud images, set up with cloud-init. Modules are TOML files in
`modules/`. Tests run every module's checks against a real Ubuntu in CI.

## License

MIT
