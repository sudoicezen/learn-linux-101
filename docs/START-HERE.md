# Start here: where things stand, and what's next

Read this first after a break (yours or Claude's). Update it at the end of every working session.

## Where things stand (2026-12-21)

- The owner handed the project to Claude: Claude builds the lab on the test bed (the owner's laptop, see
  `LAB-RUNS.md`), runs every module there, and fixes what it finds. The owner gives input.
- Every lesson check is tested on real VMs by `tools/check_the_checks.py` (each exercise open before, passing after
  the catch-up run twice, the break-fix check failing after the break, everything passing after the undo).
- Hints (👀) in every module: a hint on every check, 181 watchers; every run watcher proven on the VMs. When the VMs
  run but SSH doesn't answer, the lesson shows the exercise's `unreachable` text (Modules 5 and 7).
- Releases up to 2026.12.20.3 are pushed (owner said yes 2026-12-21). Later ones: see git log; ask before pushing.

## What's next, in order

1. ✅ done 2026-12-21: Module 3 with the lesson's own keys (tools/module3_keys.py) — every check passes.
2. Walk through a module as a learner over SSH (typed line by line), reading the lesson text: does every step work
   as written, is the output what the lesson says? Start with Module 1, then 2, 4, 5, 7 (most output promised).
3. Module 4 teaches `User=nobody`; systemd logs "Special user nobody configured, this is not safe!" on every
   daemon-reload, and a learner will see it in the journal. Decide: explain it in the lesson, or teach
   `DynamicUser=yes` (Modules 8, 10, 11 use lab-app too — their checks look at the user).
4. The other images (Ubuntu 26.04, Debian 13, Rocky/Alma 9) with the lab's cloud-init. Watchers that name
   Ubuntu-only files (60-cloudimg-settings.conf, enp1s0) need a look per image.
5. From the backupmanager lessons: a walk that presses the buttons inside windows; a shuffled and a messy-home test
   run; a test sandbox with bubblewrap; a weekly GitHub run that emails the owner.
6. Later, maybe: a "light lab" with systemd-nspawn containers where KVM isn't available (`LINUX_TOOLS.md`).

## What to run first

    git status && git log --oneline -5         # what's committed, what isn't
    python -m pytest -q tests                   # in a venv with tests/requirements.txt (scratchpad venv/)
    rsync -a --delete --exclude __pycache__ ./ 192.168.1.104:ll101-testbed/
    ssh 192.168.1.104 'cd ~/ll101-testbed && python3 tools/check_the_checks.py --save-point fresh --from N --to N --yes'
