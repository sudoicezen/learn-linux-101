# Decisions — every non-obvious choice, newest first

Each: what was chosen, why, what was given up, what it means for people already using it. Written in the same
commit as the change. Before a fix, search here and `git log`: was this fixed before, did a patch cause it?
The fourth change of the same behaviour goes to the owner, with both outcomes and a recommendation.

## 2026-12-23 — Rocky becomes bonus Module 12, on a third machine of its own (owner's choice)
- **Why:** the owner put Rocky on the roadmap; a prototype showed dnf, EPEL, wheel, firewalld and nginx's layout all
  work in a Rocky container, and SELinux only in a VM. Asked: bonus module, try-it sandbox, or later → bonus module.
- **Chosen:** an extra machine `rocky` (EXTRA_VMS, .30), built only on request (`./lab-up.sh rocky`), always from
  Rocky's own image whatever the lab's system is. A module names it with `machines = ["rocky"]`; `module_vms(m)`
  is what catch-ups, faults, checks and the walk use. VM lab: a Rocky VM, so SELinux is real. Container lab: a Rocky
  container, and the SELinux exercise is VM-only.
- **Not chosen:** making rocky one of the always-built machines (a third VM for everyone, for one module), and a
  module that runs a Rocky container *inside* the server VM (nested podman fails in the container lab).
- The module doesn't depend on Modules 1–11's state; it builds on their ideas, and its catch-up is on rocky only.

## 2026-12-23 — A second kind of lab: two rootless podman containers (owner: "move forward", test on the laptop)
- **Why:** not every computer can run two VMs (no KVM, little memory, a VM itself). The owner asked for a light lab
  with nspawn or docker/podman.
- **Chosen: rootless podman.** No sudo and no daemon; the containers run as the learner's own user, so even with
  the three capabilities the lab needs (NET_ADMIN for ufw, NET_RAW for ping, SYS_ADMIN for systemd's sandboxing —
  DynamicUser in Module 4, resolved) they can't touch the host's firewall, disks or other users. nspawn needs root
  to run; Docker's group is root-equivalent and systemd in Docker needs more privilege — Docker maybe later.
- **Same addresses as the VMs** (192.168.124.10/.20, on a podman network that lives in the user's own network
  namespace): every module's text and checks stay as they are. Corrected 2026-12-23: podman refuses
  to create it while the computer uses the range (the VM lab's libvirt network, a home network) — lab-up.sh explains;
  one lab kind at a time.
- **Like the VMs:** systemd as PID 1, sshd, the lab user with password-free sudo, a plain /etc/hosts (--no-hosts,
  or sed -i can't replace podman's mounted one), manual pages back (the base image is "minimized"), services start
  when installed (the image's policy-rc.d removed). Login: ./lab-ssh.sh over a port published on 127.0.0.1 only.
  Checks: `podman exec` (no SSH). Save points: `podman commit`; going back = the container made again from it.
- **What a container can't do:** disks (Module 6; ZFS in 9 and 11) and netplan (Module 7's DNS: podman runs the
  DNS there). Those are marked VM-only (`labs`); the container lab shows them as "needs the VM lab", doesn't run
  their checks, and catch-ups skip them.
- **Prototype measured (2026-12-23, this machine):** check_the_checks clean on Modules 1–5 in containers; Module
  7 needed the plain hosts file; 8–11 to measure once built.
- **Its own podman storage (2026-12-23, after the test bed):** every podman call has `--root` (the lab folder, or a
  folder picked in Lab Setup) and a runroot per storage. Why: on an encrypted home podman's storage needs
  fuse-overlayfs, which breaks setgid (Module 1); the lab's storage can then go on another disk without touching
  the learner's own podman setup, and Remove can empty it without going near the learner's images. Guarded: a
  folder is the lab's only when it was new or empty (a mark file); `--all` removes only `root/` inside it.
  lab-up.sh tests setgid itself (the behaviour, not the filesystem name) and warns — don't block.
- **Feature freeze:** an exception — the owner asked for it, and it lets more people do the modules.

## 2026-12-23 — Rocky/Alma: mentions in the lessons, a real path later (owner's call)
- **Asked:** test the modules on Rocky/Alma too? Owner: "nah" — a later roadmap. For now, mention the differences
  in the lessons (dnf instead of apt), without the learner running them.
- **Done:** "On Rocky/Alma" sentences where a lesson differed and said nothing: Module 3 (vim-enhanced), 8 (cronie,
  crond), 9 (EPEL for shellcheck/restic, OpenZFS repo), 10 (conf.d instead of sites-*, user nginx, firewalld for
  https, SELinux's httpd_can_network_connect behind a 502). Sentences, not indented commands: never typed.
- **dnf on Ubuntu (owner's idea):** it installs (dnf 4.14 in universe on 24.04, checked on the lab), but it keeps
  its own RPM database, doesn't see what apt installed, and has no repositories; pointing it at Rocky's would pull
  libraries built for another system into Ubuntu. It would teach the syntax and risk the system — not a lesson.
  **For the roadmap instead:** a Rocky container (podman is in Ubuntu's main): the real dnf on a real Rocky,
  throw-away, in seconds, no third VM.

## 2026-12-22 — Debian 13 joins the tested systems: "On Debian" notes, not a prepared image
- **Why:** Debian 13's cloud image leaves out tools every module after 5 uses (parted, LVM, ufw, tracepath, cron,
  lsof, rsync) and has ZFS only in contrib, built by DKMS. Two ways: install them in the lab's cloud-init so
  Debian looks like Ubuntu, or let the lesson say so where it happens.
- **Chosen:** the lesson says so. At the step where a tool is first missing, an "On Debian" note shows the error
  the learner sees, then the install and the step again (indented, so tools/walk_lesson.py types them on a Debian
  lab and skips them elsewhere). ZFS gets the whole story: contrib, apt update, headers + zfs-dkms + zfsutils-linux,
  the licence page, modprobe. Catch-ups install what's missing (a no-op on Ubuntu). `debian-13` added to every
  module's `systems` after check_the_checks and a walk of all 11 modules there.
- **Why not the prepared image:** "when a command differs between families the lesson says so" (the owner's
  brief). A real Debian server doesn't have ufw either; finding out and fixing it is the lesson. The lab stays
  stock.
- **Given up:** a few minutes on Debian (ZFS builds for ~3½ minutes, twice: Modules 6 and 9) and some longer steps.
- **Rocky/Alma** stay unlisted: their notes are sentences (dnf, firewalld), not walked; the lesson warns there.

- **Why:** every module passed check_the_checks AND a learner's walk on 26.04 (LAB-RUNS 2026-12-22), with notes
  where 26.04 differs. The app still said "written for Ubuntu 24.04" only — and said nothing when a learner built
  the lab with Debian/Rocky/Alma, where whole steps fail (no ufw, no apt, no ZFS).
- **Chosen:** `systems = ["ubuntu-24.04", "ubuntu-26.04"]` in every module; `system_warning()` (src/lib, used by
  the lesson page and the plain terminal) shows a yellow ⚠ line naming the module's systems and the lab's. Warn,
  don't block: someone exploring Debian may still want to try. 24.04 stays first and the default image.
- **Rule:** a system goes into `systems` only after check_the_checks and a walk on it (modules/README.md).

## 2026-12-21 — Module 4's lab-app runs with DynamicUser=yes, not User=nobody
- **Seen on the lab:** systemd logs "Special user nobody configured, this is not safe!" on every daemon-reload —
  in the journal the learner reads in the very next steps. nobody is shared by every program that uses it, so
  each could reach the others' files.
- **Chosen:** `DynamicUser=yes` — systemd makes a user with no rights for the unit while it runs (named lab-app)
  and drops it afterwards. One line, as before; the lesson says why not nobody, and that installed programs get
  their own system user (www-data). Same on Rocky/Alma (systemd ≥ 235).
- **Given up:** User=nobody is what many older guides show; the lesson names it so learners recognise it.
- **People already past Module 4:** nothing changes for them — the checks ask "not root", which both pass, and
  Modules 8, 10 and 11 only touch lab-app's ExecStart line.
- **Alternative not taken:** a system user of our own (adduser --system): a fine habit, but a new command and a
  new account before Module 5 teaches accounts properly.

## 2026-12-21 — Going back to a save point sets the VM's clock
- **Found by the lesson walk:** right after going back, the VM's clock was 17 h behind (the save point keeps
  memory, clock included) and apt refused its lists ("not valid yet"); Module 1's catch-up failed.
- **Chosen:** `set_clock()` after a revert that resumed the VM: `date -u -s @EPOCH` over SSH (waits up to 90 s for
  SSH), then restart timesyncd/chronyd. If it can't, the result says why apt may complain, and how to hurry it.
  The ZFS way boots the VM, which reads the right time, so it needs nothing.
- **Given up:** qemu-guest-agent's `virsh domtime --sync` would need the agent in every image.

## 2026-12-21 — When the VMs don't answer, say whether they're off or locked out
- **Seen while writing Module 7's hints:** a learner who switches ufw on before allowing SSH can't be reached by
  the checks, and the lesson told them to "start the VMs" — they were running. Same for a broken sshd (Module 5)
  and netplan (Module 7).
- **Chosen:** `not_answering(e, start)` (src/lib/05w_watch.py, app + CLI) asks libvirt for each VM's state: off →
  how to start it; running → "SSH doesn't answer" plus the exercise's own `unreachable` text (how to get back in:
  the window still open, or the VM's own screen). libvirt not answering → the old advice. An app change under the
  feature freeze because it makes three modules' worst mistake recoverable.
- **Every module has hints now** (Modules 2–11 added 2026-12-21): a hint on every check, 7–25 watchers per module,
  each run watcher proven on the VMs. Rules: watch for clearly WRONG states (a file in the wrong folder, 777, the
  system disk), not for "not done yet"; a typed rule never fires on the lesson's own command (tested).

## 2026-12-20 — Save points: eject the first-boot disc (both in lab-up.sh and before each save point)
- **Chosen:** eject in lab-up.sh when a VM is ready (new labs), AND in the app before every save point (labs built
  before: no rebuild needed). A failed revert starts a VM that was running and explains a missing-file error.
- **Why both:** lab-up.sh alone leaves every existing lab broken; the app alone leaves a learner who uses virsh by
  hand with the trap. Ejecting an empty drive is harmless; the lab uses no discs.
- **Existing users:** save points made before this version on a VM that wasn't restarted since it was built can't be
  restored; the message says to delete them.

## 2026-12-20 — 👀 Hints when the learner goes off track (owner asked for "more senses")
- **Chosen (owner picked all three, 2026-12-20):** mistake watchers (bash on the VM, `[[exercise.watch]] run`),
  a command log on the VMs with general + module rules (`typed`), and step hints (`hint` on a check). Engine in
  `src/lib/05w_watch.py`, shared by the app and the CLI. Hints only: never tick, block or change anything.
- **The command log** is a bash PROMPT_COMMAND hook in /etc/profile.d (login shells: the app's terminals, `su -`)
  plus a line in /etc/bash.bashrc (`su` without -). Installed over SSH when a lesson starts (owner's choice), so
  labs built before get it without a rebuild. Log 0622: anyone appends, only root reads. Plain files the learner can
  read and delete ("guide, don't own").
- **Calls:** only commands typed after the exercise was opened count. A session command (su, sudo -i, bash, ssh…)
  isn't judged by its exit code — su returns the last exit code inside the session (seen on the real VMs). When
  there are more hints than fit (3), the module's own win, then wrong VM, needs sudo, can't run, typos. A VM that
  doesn't answer keeps its last mistake hints. Every watcher has an `example`: run watchers are proven on the real
  VMs by tools/check_the_checks.py (fires on its example, quiet after the undo, quiet on fresh and finished VMs),
  typed ones by the tests (the rule matches its example).
- **Given up:** typing in a shell that was open before the lesson started isn't seen until the next login; shells
  other than bash aren't watched; stderr isn't captured (exit codes only), so "Permission denied" is inferred.
- **Existing users:** the lesson adds two files and a line on the lab VMs (never the host).

## 2026-12-20 — The test bed: the owner's laptop, folders made by libvirt
- **Chosen:** test on the owner's laptop (offered 2026-12-20) rather than the dev machine (itself a VM, less RAM).
  No sudo there: the lab's folders are made by libvirt storage pools owned by the user, so the lab is built exactly
  as for a learner, at the app's usual paths.
- **Found on the first build:** lab-up.sh looked the image up in the publisher's checksum list under the cache's
  name (ubuntu-24.04.img), not the publisher's (noble-server-cloudimg-amd64.img): every download it did itself
  was refused. The app's 💿 page used the right name, so only lab-up.sh's twin was wrong. Also: sudo was called
  directly for the image copy (SUDO ignored); now sudo only when the disk folder isn't writable.

## 2026-12-20 — Lesson checks are tested on the real VMs by a tool, not by the app
- **Chosen:** `tools/check_the_checks.py`, a developer tool (not shipped in the app, which stays feature-frozen).
  On the lab VMs, per module: every exercise open before → catch-up → every check passes → catch-up again (safe
  twice) → break makes the break-fix check fail → undo makes everything pass. Uses the app's own `run_on`, time
  limits and catch-up order, so a check there is the check the learner gets.
- **Why:** Modules 2–11 have never run on real VMs. A check that passes on a fresh VM, or can't see its break,
  is invisible to the learner. Only real Ubuntu VMs can say (GitHub's runner can't host the two-VM lab, disks, ZFS).
- **Given up:** it isn't in CI; the owner runs it after a fresh build (about an hour or more for all modules).
  CI tests the tool itself on a fake lab, with each fault planted (`tests/test_check_the_checks.py`).
- **Calls:** the catch-up stands in for "the learner did the exercise" (it's what skipping ahead promises anyway).
  One check passing early while another keeps the exercise open is a note, not a finding. No answer from a VM
  stops the run as "couldn't tell", never a pass or fail. A failing check is reported once, not again after the undo.
- **Existing users:** none affected.

## Earlier decisions (recorded from CLAUDE.md and the changelog, 2026-12-20)
- **2026-12-12 — Course plan (owner):** 11 modules, lessons for Ubuntu with "On Rocky/Alma" notes, checks on
  Ubuntu (option A); vi/vim a module of its own; services before security.
- **2026-12-12.3 — `catchup.order`:** Modules 5 and 9 catch up the client first, so keys are copied while the
  other side still accepts a password, then SSH is hardened.
- **2026-12-12.3 — Scripts run from a temp file with stdin closed** on the VM, so a command that reads input
  can't swallow the rest; a script's own 124/255 becomes 1, so 255 always means "ssh couldn't connect".
- **2026-12-12.4 — lab-down.sh --all removes only the lab's own disks**, never the folder with `rm -rf` (it may
  hold other VMs). Everything that deletes asks for a typed "I agree".
- **2026-12-08 — The app is feature-frozen (owner):** the modules are the product; fix bugs, add nothing to the
  app unless it makes a module better.
- **Disk location asked every time, no default** (folder / ZFS zvol / Btrfs subvolume). The reason wasn't
  written down; likely that a wrong guess on the learner's own machine costs more than one question.
- **2026-12-07 — VM user-data placeholders are `%%…%%`**, because `@@…@@` are replaced inside lab-up.sh itself.
