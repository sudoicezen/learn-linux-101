# Mistakes we keep making — read before any change (and give it to every helper agent)

One line each: the mistake, then what to do instead. A line leaves only when a test makes the mistake
impossible: then name the test in its place. Started 2026-12-20 from `LESSONS-FROM-BACKUPMANAGER.md`.

## Code and app

- **Fixed in one place, not its twins.** The lesson runs in two places: the app (`src/app/02_lesson.py`) and the
  plain terminal (`src/lib/09_cli.py`); a module has a server and a client side, and there are four images. Before a
  fix, `grep` for every place with the same cause. Put the fix in `src/lib/`, shared, with one test over all of them.
- **"✅" after a step that failed.** Whoever calls something that can fail (`run_on`, `catch_up`, a sudo command,
  a download) looks at its answer before saying "done".
- **"Couldn't look" taken for "nothing there".** Three answers: yes / no / couldn't tell. A VM that doesn't answer
  over SSH (`run_on` → 255 or 124) is not a learner who hasn't done the exercise, and it never deletes, resets or
  ticks anything off.
- **A window opened by a test, but nothing inside it pressed.** A window's test goes the whole way: fill it in,
  press its own buttons, OK. (test_app.py presses page buttons, not yet the ones inside windows.)
- **Testing on `-k` and committing.** One namespace: a name clash breaks a page far away. Run the whole suite.
- **Proposing what already exists, or calling built work "still to do".** `grep` the code and read `DECISIONS.md`
  before *proposing*, not only before building.
- **Numbers estimated, results assumed.** Count them; read the "N passed" line yourself; never
  `pytest … | tail && git push`.

- **A new test that passes the first time, trusted.** Twice on 2026-12-20 a new test passed on the old code too
  (a weak assert, a case that never reached the code). Prove it: break the code (stash, sed) and see it fail.
- **A shell session's exit code read as the command's.** `su`, `sudo -i`, `bash`, `ssh` return the last exit code
  INSIDE the session. (Command-log rules skip them: test_watch.py `test_general_hints_stay_quiet`.)

- **"server, client" written out where "every machine" was meant.** Module 12 added a third machine, and
  check_the_checks's own script runner skipped its catch-up (every check "failed after the catch-up"). Loop over
  `module_vms(m)` or the dict's own keys, never a hand-typed list (test_check_the_checks
  `test_scripts_run_on_every_machine_they_name`).
- **A save point older than the thing it should contain.** The test bed's `fresh` save points predated rocky, so
  going back took the client's `rocky` line away. When the lab grows, renew the save points, and make the module's
  catch-up repair what an older save point lacks.

## Modules and checks

- **A check trusted because it's green.** Every lesson check must fail on a fresh VM, pass after the exercise, and
  the break-fix's check must fail after `break` and pass after `undo`. Run `tools/check_the_checks.py` on fresh VMs
  after changing a module (the tool itself: `tests/test_check_the_checks.py`, which plants each fault).
- **`test "$(cmd A)" = "$(cmd B)"` in a check:** both fail, both print nothing, the check passes on a fresh VM.
  Now refused by `test_modules.py::test_no_check_compares_two_command_outputs`. Same family: any check that can pass
  on EMPTY output (`grep -c` = 0, `wc -l` of a missing file): check_the_checks step 1 finds those on real VMs.
- **`blkid DEVICE` to ask "is there a filesystem?"** It also answers for a GPT partition's own label/UUID. Ask
  `blkid -s TYPE -o value`; and never use an empty `$U` (`grep "^UUID=$U"` then matches a broken line).
- **Acting right after `systemctl reload`.** nginx (and others) finish a reload in the background: wait for the
  new state (the header, the log line), never a fixed sleep.
- **A catch-up that sets the result but not the evidence a check looks for** (dpkg.log lines, NRestarts, a file
  only the break script makes). Read every check of the module when writing its catch-up.
- **Promising output you haven't seen on the real VM** (an exact listing, an error message). Say "something
  like", or run it first.
- **Breaking the app's own way in.** Never touch lab's key, lab's sudo, or `90-cloud-init-users` in a module or a
  catch-up: every check logs in as lab.
- **A catch-up that isn't safe twice** (`mkdir` without `-p`, appending a line again, `useradd` of an existing
  user). tools/check_the_checks.py runs every catch-up twice.
- **A new idea used before it's explained**, or a step with two commands. See modules/README.md.
- **A watcher that only knows the files the lesson makes.** Module 5's "your sshd file won't be used" watcher fired
  on every VM: Ubuntu's cloud image ships `60-cloudimg-settings.conf` with `PasswordAuthentication no`. Before a
  watcher scans a system folder, list that folder on the real VM (`fresh` save point) and allow for what's there.
- **A typed rule that scolds the lesson's own command.** A "netplan try is safer than netplan apply" rule fired on
  Module 7's own solution. Now refused by `test_watch.py::test_no_typed_rule_fires_on_what_the_lesson_says_to_type`
  (a failed = true rule only when the command worked: it's there to explain why the lesson's command failed).
- **Restarting a service seconds after making it crash.** The capstone's typo in lab-app's unit makes it crash 5
  times in a row: systemd's start limit (5 starts in 10 s) then refuses the next start ("Start request repeated too
  quickly"). The undo passed for days only because it ran more than 10 s later. `systemctl reset-failed UNIT`
  before the restart, in the undo and the catch-up.
- **Testing typed keys by sending them all at once** (`vim -s`, one `tmux send-keys`). vim makes one undo block of
  everything, so `u` undoes more than a person's `u` would. Type like a person: pauses between commands
  (tools/module3_keys.py).
- **Telling the learner to start VMs that are running.** When SSH is shut (ufw on without the SSH rule, a broken
  sshd), the lesson said "Start them". Now `not_answering()` asks libvirt first and shows the exercise's
  `unreachable` text when they run.
- **Walking a lesson in a shell that isn't a real login.** The first lesson walk ran lab's shell with `runuser`,
  which skips the PAM session: umask 0022 instead of SSH's 0002, so Module 1's correct `-rwxrwxr-x` looked wrong.
  Act as the learner does: tools/walk_lesson.py logs in with `su -l lab` in an 80×24 tmux window (pagers like
  `systemctl status` only wait for q when the answer doesn't fit). Check a surprise against a real SSH login
  before changing the lesson.
- **Forgetting that a save point brings its clock back.** The libvirt save point keeps the VM's memory, clock
  included; apt refused its lists ("not valid yet") right after going back, and a catch-up failed. Anything that
  restores a VM must also restore its time (`set_clock()`).
- **A break that silently does nothing.** Module 7's break had two halves; ufw skipped the DENY as an "existing
  rule" (same match as the ALLOW) and the hosts half alone made the exercise fail — so "There are TWO problems"
  was one, for every learner, and check_the_checks saw nothing wrong. A break ends by checking its own effect
  (`… || { echo "…didn't go in"; exit 1; }`); check_the_checks notes each check that still passes after it.
- **Text to type that vim will indent too.** Typed YAML in vim with filetype indenting doubles the spaces.
  Before a step that types indented lines in vim: `:set paste`.
- **Leaving out a step the solution has.** Module 5's solution did chmod 440 on the sudoers file; the steps didn't,
  so `visudo -c` (the next step) complained for every learner. Walk the STEPS, not the solution
  (tools/walk_lesson.py).
- **A catch-up whose apt waits for the wrong lock.** `DPkg::Lock::Timeout` doesn't cover apt-get update's list
  lock; right after going back to a save point apt-daily holds it, and Module 1's catch-up failed — every later
  module then ran on a half-built lab. Both `DPkg::Lock::Timeout` and `Acquire::Lock::Timeout` in catch-ups.
- **Text to type in vim after a # line.** vim starts the next line with # too (comment continuation): typed
  scripts became all comments. Every step that types a script, or adds a line below a # line: `:set paste`.
- **A check that trusts one program's answer.** Ubuntu 26.04's Rust `test -w` ignores write access through a
  group; Module 1's check could never pass there. In checks, ask the kernel (bash's builtin `test`, run with
  `bash -c`), or do the thing itself.
- **Trusting one image's cloud-init.** `hostname:` alone named the Rocky/Alma VMs "localhost". Build every image
  the app offers after a change to user_data, and look at hostname, sudo, hosts and disks.
- **Trusting a check run as root to see what the learner sees.** Ubuntu 26.04's ZFS 2.4 lets only root run zpool
  and zfs — even to look; every lesson line without sudo failed there ("Permission denied … must be run as root"),
  Module 6's snapshot list came out empty, and check_the_checks was clean (its catch-ups run as root). On a new
  image, WALK the modules (walk_lesson.py), don't only check them.
- **A check that names one program's path.** On 26.04 /usr/bin/sudo is a link to sudo-rs; `find -type f` skips
  links, so "setuid.txt has /usr/bin/sudo" could never pass. Match what every system has (a name pattern).
- **A watcher that waits for one program's message.** sudo-rs's visudo -c never says "bad permissions" (it
  accepts 640), and it logs only what it ran, not refusals. Watchers look at the thing itself (the file's mode).
- **A watcher that trusts a tool's exit code.** Debian 13's netplan 1.1.2 prints "Invalid YAML" for `netplan get`
  and still exits 0 (Ubuntu's exits 1), so Module 7's YAML watcher never fired there. Look at what it SAYS too.
- **A family note with its commands in a sentence.** walk_lesson types only 8-space-indented lines; "sudo apt install
  parted" inside a sentence is never typed, so the walk can't prove the note. Notes for one family have the error,
  then the install and the step again, indented (walked on that family only — test_modules
  `test_the_walk_types_a_familys_note_only_on_that_family`).

- **"Can't clash" from a machine where the other thing wasn't there.** The container lab's notes said podman's
  network couldn't clash with libvirt's — tested only where no VM lab existed. On the test bed, with the VM lab's
  network up, `podman network create` refused the range (2026-12-23). Test a "these two can live side by side"
  claim with both present; until then write "unverified".
- **Checks run as root can't see what only the learner can't do.** In the Debian containers /etc/hosts was mode
  700: every check (root) passed, the learner's `curl http://shop.lab` (as lab) said "Could not resolve host"
  (2026-12-23). Only the walk, which types as lab, found it. Read a walk's output for errors even when its checks
  pass; when a new system or lab kind arrives, walk it, don't only check it.
- **A cache that outlives the thing it describes.** podman caches "its own overlay doesn't work" in the RUNROOT
  (`overlay/overlay-false`). One runroot for every storage folder carried an encrypted home's answer to a new
  storage on ext4: fuse-overlayfs again, setgid broken again (test bed, 2026-12-23). One runroot per storage. When
  a fix "doesn't work", look for state left by the run before it.
- **A setting the app's own first call breaks.** lab-up.sh refused the storage folder as "not empty": the app's
  preflight (`podman info`) had made it first. Whoever touches it first marks it (`ct_podman_cmd`).
- **Trusting a tool's settings file to move its data.** Rootless podman keeps its first storage folder in its own
  database: `CONTAINERS_STORAGE_CONF` (and a storage.conf under another XDG_CONFIG_HOME) were IGNORED, and a test
  build landed in the owner's own podman storage on a nearly full disk (2026-12-23; removed again, only what the
  test made). Only `podman --root … --runroot …` moves it. Check where it went (`podman info`) BEFORE the build.

- **Planting a fault in a module while check_the_checks runs it.** A test plant (Module 11's container guard
  removed for a few seconds, 2026-12-23) overlapped a background check run: had it loaded the file then, the
  break would have filled the drive. Nothing ran that time. Plant only when no run is going (or plant in a copy).

## Working with the owner

- **Running root or host-changing things yourself.** No sudo here: write the script, the owner runs it. Lab
  building and the lab check tool on the VMs are theirs to start.
- **Pushing without a yes.** Commit locally; ask before push / tag / release.
