# Writing a module

A module is one TOML file in this folder, named `NN-short-name.toml`. Modules are numbered and build on each
other: module N may assume everything modules 1…N-1 set up.

The server has four spare disks: /dev/disk/by-id/virtio-spare (2 GB) and virtio-spare2…4 (1 GB each,
since 2026.12.12.3); the client has virtio-spare only.

Learners install and remove modules one by one in the app (🧩 Modules). The list they choose from is
`index.json` in this folder — the catalog, with each file's SHA-256 — which `python3 tools/build.py` writes from
the .toml files. So after adding or changing a module: run the build, run the tests, commit both. Installed
modules live in `~/.local/share/learn-linux-101/modules/`.

While writing one, point the app at this folder instead of the installed modules:

```bash
LL101_MODULES=modules ./learn-linux-101.py
```

```toml
id = "02-files-and-text"          # unique, never changes (progress is stored by it)
number = 2
title = "Files & text"
time = "1–2 hours"                # aim for 1–2 hours: 6–8 exercises plus the break-fix
intro = '''What this module is about, and why.'''
summary = '''Shown when it's done: what they can do now, and what comes next.'''
about = "optional: one line for the catalog (default: the intro's first sentence)"
systems = ["ubuntu-24.04", "ubuntu-26.04", "debian-13"]  # optional: the systems it's written and tested for (default: Ubuntu
                                  # 24.04). Add one only after check_the_checks AND a walk on it; a lesson warns
                                  # when the lab runs a system that isn't listed.
requires = "2026.12.07.4"         # optional: the oldest learn-linux-101 that can run it
machines = ["rocky"]              # optional: an extra machine the module needs (Module 12's Rocky Linux, .30). It's
                                  # built only when the learner asks (./lab-up.sh rocky); checks, break, undo,
                                  # catchup and watchers may then name it (vm = "rocky").
labs = ["vm"]                     # optional, here or on an exercise: the kinds of lab it works in (default
                                  # both: "vm", "container"). VM-only = needs disks, netplan, a kernel module…
vm_only = "why, in a few words"   # with labs = ["vm"]: what the container lab says instead of checking it.
                                  # Catch-ups skip a VM-only module; inside a module's catch-up, guard VM-only
                                  # lines with  if ! systemd-detect-virt -cq; then … fi

[[exercise]]
id = "find"                       # unique within the module
title = "Find files"
where = "server"                  # shown to the learner: which VM to work on
intro = '''The idea behind it, in plain words — before any command.'''
steps = '''
  1. numbered steps, one command each, with what it does
'''
hint = "a nudge, not the answer"
solution = '''the commands, for when they're stuck'''
done = "optional: one line that sums up what they just learned"
unreachable = "optional: for an exercise that can shut SSH out (a firewall, sshd's settings) — how to get back in.
               Shown when the checks can't reach a VM that IS running (off → the lesson says to start it)"

[[exercise.check]]                # one or more; ALL must pass to tick the exercise off
vm = "server"                     # server or client
run = "test -f /home/lab/found.txt"   # bash, run as root on that VM; exit code 0 = done
says = "found.txt exists"         # what passing means, shown with ✔
# A check of something the LEARNER does by name (curl http://server, getent hosts www) runs it as lab:
#   runuser -u lab -- curl -s --max-time 5 http://server | grep -qi nginx
# as root it can pass where lab can't (a 700 /etc/hosts in the Debian containers, 2026-12-23; the tests check it).

hint = "optional: shown when this is the first check still failing (step hint), once a check before it
        passes or the learner has been on the exercise 90 seconds"

[[exercise.watch]]                # optional, any number: a classic MISTAKE, and the hint for it
vm = "server"                     # a watcher that looks at the VM:
run = "test -f /home/lab/notes.txt && ! test -f /home/lab/practice/notes.txt"   # exit 0 = the mistake is there
says = "notes.txt is in /home/lab, not in practice. Move it: mv ~/notes.txt ~/practice/"
example = "mv /home/lab/practice/notes.txt /home/lab/notes.txt"     # makes the mistake (tools/check_the_checks.py
example_undo = "mv /home/lab/notes.txt /home/lab/practice/notes.txt" #  proves the watcher sees it, then undoes it)

[[exercise.watch]]                # …or one that reads what the learner TYPED (the command log, see below)
typed = '\bchmod\s+(-R\s+)?0?777\b'      # a Python regex, searched in each command line
says = "777 lets everyone read, change and run it."
example = "chmod 777 /tmp/secret.txt"     # must match (the tests check it)
# optional: vm = "client" (only commands typed there), user = "maria|sam" (regex for the whole user name),
#           failed = true (only when the command failed)
# A typed rule must not fire on a command the lesson itself tells them to type (the tests check it; a failed =
# true rule only when that command worked).

[[exercise]]                      # the last exercise of every module is a break-fix
id = "breakfix"
kind = "breakfix"
title = "Something's wrong"
intro = '''The story: what the users report.'''
steps = '''Where to start looking.'''
[exercise.break]                  # run when the learner presses Enter
server = "commands that break something"
[exercise.undo]                   # "u" — give up and put it back
server = "commands that undo it"
[[exercise.check]]
vm = "server"
run = "a test that passes once it's fixed"
says = "fixed"

[catchup]                         # makes the VMs look as if this module was done (for skipping ahead)
server = '''idempotent commands'''
client = '''…'''
order = ["client", "server"]      # optional: which VM's catch-up runs first (default: server, then client)
```

In any text or command, `{server_ip}`, `{client_ip}`, `{rocky_ip}` and `{password}` are filled in, and
`{lab_dir}` — the lab's folder on the learner's own computer (where lab-up.sh is). A step done on the learner's own
computer goes under a heading that starts `── On: your computer`: tools/walk_lesson.py skips it.

## Hints when the learner goes off track (👀, since 2026.12.20.2)

While an exercise is open, the lesson looks for wrong turns and shows a 💡 hint under the checks. Hints only:
nothing is ticked off, blocked or changed. Three kinds, most useful first:

1. **Mistake watchers** (`[[exercise.watch]]` with `run`): a check for a known wrong state. Shown while it's there.
   It must be quiet on a fresh VM and on the finished exercise: watch for clearly WRONG states (777, the file in
   the wrong folder), not for "not done yet" (that's what the checks show). Every watcher needs an `example`.
2. **The command log**: when a lesson starts, `/etc/profile.d/ll101-watch.sh` is put on each VM. It notes every
   command typed in an interactive bash (time, user, folder, exit code) in `/var/log/ll101/commands.log` (only
   root can read it). Every module gets the general rules: command not found, can't be run (126), needs sudo,
   "you're in a folder that isn't yours", typed on the wrong VM (when `where` names one VM). The module adds its
   own with `typed` watchers. Commands typed before the exercise was opened are ignored.
3. **Step hints** (`hint` on a check).

Write watchers for the mistakes a beginner really makes in that exercise (the lesson's own "⚠ classic mistake"
lines are the first candidates), with a hint that says what happened AND the command that fixes it.
Then run `tools/check_the_checks.py`: it checks every `run` watcher's example on the real VMs.

Rules of thumb (from the first real run of Module 1 — the learner may never have used a terminal):

- Explain the idea before the command. Assume nothing beyond the earlier modules — not even how to use an
  editor, a pager or Tab. Introduce a tool (nano, less, sudo -u …) the first time it's needed, with its keys.
- One command per step. The explanation first, then the command on its own line, indented, with a blank line
  above and below, so the two don't blend. Then what they should see (→ …).
- Say WHERE, every time: a header line `── On: server · as: lab · in: ~/practice ──` at the start and wherever
  the machine, the user or the folder changes, plus the prompt they should see. Every `su -` gets its own
  `exit` step, and the next block says which prompt to check. Prefer `sudo -u NAME command` for one command as
  someone else.
- `where` names every VM the exercise uses ("server, then client").
- Checks look at the final RESULT of the exercise, where possible its last steps. (The lesson no longer moves on
  by itself when they pass, but an early tick still confuses.)
- Don't promise output you haven't seen on the real VM (an error that won't appear, an exact listing).
- Point out the classic mistake before they make it.
- Checks look at the *result* (the file, the setting, the service), not at which command was typed.
- The break-fix uses what this module taught, and has one clear cause.
- `catchup` must be safe to run twice.
- Check the checks on freshly built VMs: `python3 tools/check_the_checks.py --from N --to N`. Each exercise must
  be open before, done after the catch-up (run twice), and the break-fix check must fail after the break.
- Run the tests: `python -m pytest -q tests` — they check the format, that every command is valid bash, and
  run module checks against a real Linux.
