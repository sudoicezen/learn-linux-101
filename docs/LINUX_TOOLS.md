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
  daemon-reload. (Module 4 teaches User=nobody; see START-HERE.)
- **vim and undo blocks [v lab]:** keys from `vim -s` (or pasted in one go) form ONE undo block — a single u undoes
  all of it. Typed with pauses (tmux send-keys, 0.6 s), each change is its own block, as for a person.
- **sudoedit with EDITOR=vim [v lab]** works for lab (Module 3's motd).
