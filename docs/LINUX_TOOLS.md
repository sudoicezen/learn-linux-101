# Linux tools: verified behaviour the lessons and the lab rely on

What a tool really does, as seen on a real run, so lessons don't promise output nobody has seen. Each entry:
**[v]** run on a real system (say where and which version), **[d]** read in the man page or upstream docs,
**[m]** from memory, not checked yet: check it before a lesson depends on it.

Machines: **dev** = the development machine (Ubuntu 24.04 base, itself a VM); **laptop** = the test bed
(Linux Mint 22.3 / Ubuntu 24.04 base); **lab** = the lab VMs (Ubuntu 24.04 cloud image).

## Sandboxes and containers (for the lab itself, not taught yet)

- **bubblewrap 0.9.0 [v dev]** (`bwrap`, what Flatpak sandboxes apps with): unprivileged, user namespaces.
  Inside `--unshare-all --uid 0`: `id` says root, but `chown 1001 file` fails with "Invalid argument" (one uid
  mapped); the network is loopback only; PID 1 is bwrap, not systemd. So: fine for running tests without network
  or session access, and for file/text/vim lessons; not for users/groups, services, networking or disks.
- **systemd-nspawn [m]**: real systemd inside, several users, its own network with root setup. Could host a
  "light lab" for most modules except disks (6) and ufw (firewall rules live in the shared kernel). Untested.

## podman (the container lab) [v this machine, podman 4.9.3 rootless, netavark, cgroups v2]

- A rootless network (`podman network create --subnet 192.168.124.0/24`) lives in the user's own network
  namespace: the containers reach each other, the host can't reach them (publish a port: `-p 127.0.0.1:2210:22`).
- On an eCryptfs home podman uses fuse-overlayfs (`podman info`: GraphStatus "Native Overlay Diff:false",
  `.has-mount-program` true), and a setgid folder's group is NOT inherited on the container's own disk (/tmp,
  a tmpfs, is fine). Native overlay on ext4: inherited. [v test bed, podman 4.9.3, Mint 22.3, 2026-12-23]
- podman caches that choice in the runroot (`$runroot/overlay/overlay-false`), not in the storage: a new `--root`
  with an old `--runroot` gets the old answer. [v test bed, 2026-12-23]
- Debian's official image has no /etc/hosts. `podman build` (buildah) leaves an empty one in the image, mode
  0700 (it mounts its own there during RUN); with `--no-hosts` the container keeps it: only root can look names
  up. Ubuntu's image ships an empty 0644 one. lab-up.sh chmods it. [v test bed, podman 4.9.3, 2026-12-23]
- But `network create` checks the HOST's routes first, rootless too: "subnet 192.168.124.0/24 is already used on
  the host or by another config" while libvirt's ll101 network is up [v test bed, podman 4.9.3, 2026-12-23]. No flag
  skips it.
- `--systemd=always` with `/sbin/init`: systemd runs as PID 1 ("running" once the image is right).
- The official ubuntu image is "minimized" (`man` says so; `unminimize` puts the pages back) and has
  /usr/sbin/policy-rc.d, which stops packages from starting services (nginx installed but "inactive").
- Without extra capabilities: ping "Operation not permitted" (NET_RAW), ufw "iptables … Permission denied (you must
  be root)" (NET_ADMIN), units with sandboxing fail 226/NAMESPACE (SYS_ADMIN: DynamicUser=yes, systemd-resolved).
  With them, ufw filters inside the container only; the host's rules are untouched.
- podman's /etc/hosts is a bind mount: `sed -i` fails ("cannot rename … Device or resource busy"). `--no-hosts` →
  the container's own file. `systemd-detect-virt -c` says "podman"; /run/.containerenv exists.
- Storage: see MISTAKES — only `--root/--runroot` moves it.

## libvirt (building the lab)

- **Storage pool to make a folder without sudo [v laptop, libvirt 10.0]**: a member of the `libvirt` group can
  `virsh -c qemu:///system pool-define` a dir pool with `<permissions><owner>UID</owner><group>GID</group>` and
  `pool-build` it: libvirtd (root) makes the folder, owned by that user. `/var/lib/libvirt/images` is mode 711 on
  Ubuntu, so `ls /var/lib/libvirt/images/ll101*` finds nothing (no read right on the parent) even when the folders
  exist: use the exact path.

## bash and su (the command log)

- **`history 1` in PROMPT_COMMAND [v dev bash 5.2.21, lab]**: gives "NUMBER  command" of the command just run; a plain
  Enter repeats the same number (so it's skipped); the first prompt of a shell shows the last command of an earlier
  session (from ~/.bash_history), so the hook notes nothing at the first prompt. A command over several lines comes
  back with newlines (the hook joins them). `$EPOCHSECONDS` (bash 5.0+) avoids running `date` at each prompt.
- **su's exit code [v lab, Ubuntu 24.04]**: `su - sam` / `su maria` exit with the exit code of the last command
  typed inside that session (127 after a typo). The same goes for any shell session (`bash`, `sudo -i`, `ssh`).
- **su discards typed-ahead input [v lab]**: lines sent before su's password prompt appears are lost (the
  session then hangs waiting for the password). Scripted sessions must wait for each prompt.
- **Which startup files [v lab, Ubuntu 24.04]**: SSH logins and `su -` are login shells (/etc/profile →
  /etc/profile.d/*.sh); `su NAME` without - is not, and reads /etc/bash.bashrc instead. Ubuntu's /etc/bash.bashrc
  returns early when not interactive. **[m]** On Rocky/Alma, /etc/bashrc reads /etc/profile.d/*.sh for
  non-login interactive shells, so a profile.d file alone covers both there.

## libvirt save points

- **`virsh snapshot-create-as DOMAIN NAME --atomic` [v laptop, libvirt 10.0]** on a running VM with qcow2 overlay
  disks (backing file = the base image) and four extra disks: worked in under a second. `snapshot-revert`: 1.3 s, the
  VM runs on with its memory. **Trap:** virt-install's `--cloud-init` disc (/var/lib/libvirt/boot/virtinst-*-cloudinit.iso)
  is deleted after the first boot while the running VM still names it; a snapshot then can't be reverted, and the
  failed revert leaves the VM shut off. `virsh change-media DOM sda --eject --live` first (virt-install 4.1.0).
- **The clock comes back too [v laptop, 2026-12-21]:** `snapshot-revert` of a running snapshot resumes the VM
  with the clock it had then (17 h behind after a day). apt then fails: "Release file for …noble-updates/InRelease
  is not valid yet (invalid for another 16h …)" — `apt-get update` exits 1, the older `noble` lists still work.
  systemd-timesyncd corrects it within minutes. `save_point()` now sets it at once over SSH (`date -u -s @EPOCH`,
  then restarts timesyncd/chronyd): right after going back the VMs were 0–5 s off and apt-get update worked.

## test and stat (writing checks)

- **`test A -ef B` [v dev, bash 5.2]**: true only if both exist and are the same file (device + inode); follows
  symlinks (so add `! test -L` to require a hard link); works for device nodes through /dev/disk/by-* links;
  `test "" -ef X` is false. Safer than comparing two `$(stat …)` outputs, which are both empty when the files
  are missing.

## The lab image (Ubuntu 24.04 cloud image, 2026-12-20)

- **vim [v lab]**: the full vim 9.1.0016 (packages vim, vim-runtime, vim-tiny), not only vim-tiny.

## Seen on the lab VMs while writing the hints (2026-12-21, Ubuntu 24.04)

- **sudo 1.9.15 and a broken file in /etc/sudoers.d [v lab]:** sudo keeps working (error recovery: it skips the bad
  line and prints the syntax error on every run); `visudo -c` exits 1. Older sudo refuses to run at all.
- **/etc/ssh/sshd_config.d on the cloud image [v lab]:** `50-cloud-init.conf` (PasswordAuthentication yes, from
  the lab's cloud-init) and `60-cloudimg-settings.conf` (PasswordAuthentication no, from the image). 50 is read
  first and wins.
- **systemd start limit [v lab]:** a unit that fails 5 times within 10 s (Restart=on-failure + a bad ExecStart)
  stops with "Start request repeated too quickly"; `systemctl restart` is refused until `systemctl reset-failed`
  (or the 10 s window has passed).
- **`systemctl daemon-reload` keeps NRestarts [v lab]** (Module 4's crash-test check still passed after one).
- **`findmnt --verify` [v lab]** exits non-zero for an fstab line whose UUID no disk has.
- **ufw on without an SSH rule [v lab]:** the open session keeps working, new SSH connections time out (the app's
  checks then get exit 255).
- **The network card is `enp1s0` [v lab]** on the lab VMs (virtio, q35).
- **User=nobody in a unit [v lab]:** systemd logs "Special user nobody configured, this is not safe!" on every
  daemon-reload — and it showed in the learner's own `journalctl -u lab-app`. Module 4 now uses DynamicUser=yes
  (DECISIONS 2026-12-21).
- **vim and undo blocks [v lab]:** keys from `vim -s` (or pasted in one go) form ONE undo block — a single u undoes
  all of it. Typed with pauses (tmux send-keys, 0.6 s), each change is its own block, as for a person.
- **sudoedit with EDITOR=vim [v lab]** works for lab (Module 3's motd).

## Seen while walking the lessons as a learner (2026-12-21, Ubuntu 24.04, tools/walk_lesson.py)

- **ufw dedupes by match, not action [v lab]:** with `allow from C to any port 80 proto tcp` in place,
  `ufw insert 1 deny from C to any port 80 proto tcp` prints "Skipping inserting existing rule" and adds nothing
  (exit 0). `deny from C to any port 80` (no proto) is a new rule and goes in at 1.
- **visudo -f on a new file [v lab, sudo 1.9.15p5]:** the file comes out 0640; sudo still uses it, but
  `visudo -c` says "bad permissions, should be mode 0440" and exits 1. A syntax error stops `visudo -c` at that file
  (later files aren't checked).
- **mount -a and nofail [v lab]:** a fstab line with nofail whose UUID no disk has: `mount -a` prints nothing and
  exits 0. `findmnt --verify` says "[E] unreachable on boot required source: UUID=…" (exit 1), and warns "[W]
  non-bind mount source /swapfile is a directory or regular file" for a swap file (harmless).
- **vim in a YAML file [v lab]:** with lab's .vimrc (defaults.vim: filetype indent on), each new line is indented
  by vim AND by the spaces the learner types — netplan: "Invalid YAML: inconsistent indentation". `:set paste`
  first. `netplan get` exits 1 on invalid YAML, naming file:line:col.
- **sudoedit on the client opens nano [v lab]:** Module 3 sets EDITOR=vim in the server's ~/.bashrc only.
- **umask [v lab]:** an SSH login (and `su -l`) gives lab umask 0002 (pam_umask, USERGROUPS_ENAB); `runuser`
  without -l gives 0022.
- **apt and background updates [v lab]:** right after boot, apt prints "Waiting for cache lock: Could not get lock
  /var/lib/dpkg/lock-frontend. It is held by process …" repeatedly, then carries on by itself.
- **The login greeting [v lab]:** "New release '26.04.1 LTS' available. Run 'do-release-upgrade'".
- **journalctl in 80 columns [v lab]:** long lines are cut with > (less -S); → scrolls right. sshd's key clue
  "Authentication refused: bad ownership or modes for file …" is cut.
- **tmux send-keys [v laptop]:** an argument ending in ; is tmux's command separator — the ; is lost. Send it as
  `send-keys -H 3b`.
- **apt-get update and its lock [v lab, apt 2.8.4]:** `-o DPkg::Lock::Timeout=N` does NOT cover
  /var/lib/apt/lists/lock: with another apt-get update running it fails at once (exit 100, "Could not get lock
  /var/lib/apt/lists/lock"). `-o Acquire::Lock::Timeout=N` waits for it. After going back to a save point (clock
  set forward), apt-daily's overdue update starts at once and holds that lock.
- **vim continues comments [v lab, vim 9.1 + defaults.vim]:** in a shell script (and any filetype with # comments),
  Enter or o after a line starting with # starts the new line with # — `#!/bin/bash` counts. Typed as printed,
  a whole script becomes comments. `:set paste` switches that off along with auto-indent.
- **restic forget keeps the oldest too [v lab, restic 0.16.4]:** `--keep-daily 7 --keep-weekly 4` with four
  snapshots, all from one day: keeps the newest AND the oldest (both marked "daily snapshot"), while there are
  fewer days than the policy asks for.
- **ufw enable over SSH only [v lab]:** "Command may disrupt existing ssh connections. Proceed with operation
  (y|n)?" is asked only when ufw runs in an SSH session; from a local login it just enables.

## The other images, with the lab's cloud-init (2026-12-21, test bed)

All five build with lab-up.sh and answer over SSH as lab with password-free sudo; the hosts file and the
server's four spare disks (serials spare…spare4) are there on each.
- **Rocky 9.9 / AlmaLinux 9.9 [v lab]:** with only `hostname: server`, cloud-init named both VMs `localhost`
  ("Updating hostname to localhost (server)": the Red Hat family prefers a full domain name and found none).
  `prefer_fqdn_over_hostname: false` fixes it (in user_data since 2026.12.21.4). Also: vi but no vim, no nano,
  tmux, lsof, nc, LVM tools or firewalld; SELinux Enforcing; umask 0022 at login; the card is eth0; home 700.
- **Debian 13 [v lab]:** netplan IS there (the genericcloud image), systemd-networkd + resolved; missing: ufw,
  tmux, lsof, parted, LVM, ZFS (contrib), Btrfs tools, tracepath, tree. Home folders drwx------ (Ubuntu:
  drwxr-x---). adduser asks the same questions; no "To run a command as administrator" note. Module 1 walked:
  all 15 checks pass.
  2026-12-22, Modules 2–11 checked there: also missing cron (crontab), rsync, restic, shellcheck, figlet, at,
  dig, bzip2, unzip, strace; `last` (wtmpdb). Package lists are EMPTY until the first apt update, and only the
  `main` section is on. ZFS: turn on contrib (`Components: main contrib` in /etc/apt/sources.list.d/
  debian.sources), apt update, `apt install linux-headers-cloud-amd64 zfs-dkms zfsutils-linux` (DKMS builds the
  module for the cloud kernel 6.12: 197 s on the lab's 2 vCPUs), `modprobe zfs` → ZFS 2.3.9; /dev/zfs is
  crw-rw-rw- (anyone may look, unlike 26.04). netplan 1.1.2: `netplan get` on invalid YAML prints "Invalid YAML"
  and exits 0; `netplan generate` exits 1.
- **Ubuntu 26.04.1 [v lab]:** sudo is sudo-rs 0.2.13: refusing sam it says "I'm sorry sam. I'm afraid I can't do
  that" WITHOUT asking for his password; maria's prompt is "[sudo: authenticate] Password:"; no "To run a command
  as administrator" note at login. coreutils are rust-coreutils: `test -w DIR` as a user who may write there
  through a supplementary group says NO (`touch` works) — checks use bash's builtin test (`bash -c 'test -w …'`).
  Missing: tree, shellcheck (both installed by lessons). Module 1 walked: all pass after that check change.
  2026-12-22, every module walked there: ZFS 2.4.1 makes zpool/zfs root-only (/dev/zfs is crw------- root;
  24.04's ZFS 2.2 let anyone look) — lessons use sudo for every zpool/zfs line. /usr/bin/sudo → /etc/alternatives
  → /usr/lib/cargo/bin/sudo (sudo-rs, setuid); the classic sudo 1.9.17 stays as /usr/bin/sudo.ws (visudo.ws).
  sudo-rs: rules files 640/664 accepted, only world-writable refused ("cannot be world-writable"); visudo -c
  prints one line "/etc/sudoers: parsed OK"; refused commands are NOT logged (allowed ones are: "sam : TTY=… ;
  COMMAND=…"); the classic sudo logs "sam : command not allowed ; … COMMAND=…" [v lab, both]. No /run/utmp: who
  prints nothing, w no rows; loginctl lists the sessions. last is in wtmpdb (universe, not installed); once
  installed it knows only logins from then on ("wtmpdb begins …"). Time: chrony, not systemd-timesyncd.

## A Rocky 9 container (2026-12-23, rootless podman 4.9 on Ubuntu, prototype for the roadmap)
- Image `docker.io/rockylinux/rockylinux:9` (Rocky 9.9) + `dnf install systemd openssh-server sudo firewalld …`,
  started with `/sbin/init` and `--cap-add NET_ADMIN,NET_RAW`: systemd reaches `running`; build ≈20 s.
- Works for real: `dnf install` / `dnf history`, `epel-release` → the `epel` repo, the `wheel` group, sshd,
  firewalld (`firewall-cmd --state` = running, `--add-service=http` = success; default services
  cockpit dhcpv6-client ssh), nginx from AppStream with `/etc/nginx/conf.d/` (no sites-available) and workers as
  user `nginx`.
- **SELinux can't be practised in a container:** `getenforce` = Disabled, `ls -Z` shows `?`. SELinux belongs to
  the host's kernel, and Ubuntu's uses AppArmor. Only a Rocky/Alma VM has it.

## The Rocky 9 VM (Module 12's machine, 2026-12-24, test bed, Rocky 9.9 GenericCloud image)
- Starts with SELinux Enforcing, auditd running, chronyd, sshd. NOT installed: firewalld, nginx, nano, vim-enhanced
  (only vim-minimal = vi), bash-completion, tmux. Installed: man-db, tar, curl, policycoreutils-python-utils,
  setroubleshoot-server. Repos: appstream, baseos, extras. Boots in ~25 s on the lab's cloud-init.
- `cloud-init status` as a normal user, once the VM has been up a while: a Python traceback, "PermissionError:
  /run/cloud-init/cloud.cfg" (lab can't even list /run/cloud-init). `sudo -n cloud-init status` works → lab-up.sh.
- dnf asks "Is this ok [y/N]: " (Enter = no). The first EPEL install asks a second time, to import the key
  "Fedora (epel9) <epel@fedoraproject.org>". `dnf info --installed htop` → "From repo    : epel". `dnf history`
  works as lab; `dnf history undo last` adds a line "history undo last" (Action Removed).
- `useradd maria` makes the home (CREATE_HOME). `/etc/sudoers`: `%wheel  ALL=(ALL)  ALL`; `sudo -l -U maria` →
  (ALL) ALL. passwd via a pipe printed no BAD PASSWORD for learnlinux (interactive: unverified).
- firewalld: default zone public (eth0), services cockpit dhcpv6-client ssh; zones block dmz drop external home
  internal nm-shared public trusted work. A blocked port: curl "(7) Failed to connect … after 0 ms: Couldn't
  connect to server" at once (REJECT), where ufw's deny makes it wait. `--add-service` alone is gone after
  `--reload`; `--permanent` alone does nothing until `--reload`.
- nginx: not started on install; /etc/nginx has conf.d and default.d, no sites-*; pages /usr/share/nginx/html
  (httpd_sys_content_t); workers run as nginx.
- SELinux: a file made in ~ and `sudo mv`ed into /usr/share/nginx/html keeps user_home_t → 403, error.log "(13:
  Permission denied)"; `ls -l` shows `-rw-r--r--.`. The AVC is in /var/log/audit/audit.log ("avc: denied { read }
  … comm="nginx" … tcontext=…user_home_t"), but **`ausearch -m avc` said "<no matches>"** (with -ts recent and
  today too) and setroubleshoot logged nothing: the lesson uses `grep denied` on the log. `restorecon -v` →
  "Relabeled … to …httpd_sys_content_t". `semanage port -l` failed: "SELinux policy is not managed or store cannot
  be accessed" (over ssh, sudo; not used). getsebool httpd_can_network_connect → off.
- **The Rocky container (2026-12-24, rootless podman 4.9, rockylinux:9 image) — three things the VM doesn't have:**
  1. The image has `curl-minimal`; `dnf install curl` conflicts ("cannot install the best candidate") — needs
     `--allowerasing` to swap in the full curl the VM has.
  2. /etc/shadow is mode 0000 (as on the VM), but in a rootless container the setuid helper `unix_chkpwd` can't read
     it: every SSH login refused, "could not obtain user info (lab)" + "Access denied … by PAM account
     configuration". Mode 0400 fixes it; useradd/chpasswd/userdel keep that mode.
  3. Every process has audit session id 1 (`/proc/self/sessionid`), and systemd 252's logind names a login's
     session after it: logins right after or beside another collide ("Couldn't move process … to
     session-1.scope: No such file or directory", session-1.scope "Failed with result 'resources'") and `su -l`
     hangs. Taking pam_systemd out of the PAM stacks: 6 parallel ssh logins + 3 quick `su -l` all fine.
  firewalld in it: `firewall-cmd --state` running, services work, a blocked port is refused at once as on the VM.
  podman's DNS answers for `rocky` inside the lab network, so the client resolves it without /etc/hosts.
