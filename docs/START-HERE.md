# Start here: where things stand, and what's next

Read this first after a break (yours or Claude's). Update it at the end of every working session.

## Where things stand (2026-12-21, end of day)

- The owner handed the project to Claude: Claude builds the lab on the test bed (the owner's laptop, see
  `LAB-RUNS.md`), runs every module there, and fixes what it finds. The owner gives input.
- Every lesson check is tested on real VMs by `tools/check_the_checks.py`; all 11 modules clean on 2026-12-21.
- Hints (👀) in every module: a hint on every check, 183 watchers, every run watcher proven on the VMs.
- **Modules 1–7 walked as a learner** with `tools/walk_lesson.py` (types the steps into a real login, presses the
  lesson's keys, records the screen). Findings fixed — see LAB-RUNS 2026-12-21. Module 3's vim keys:
  tools/module3_keys.py.
- Module 4's lab-app: DynamicUser=yes (DECISIONS 2026-12-21).
- Releases up to 2026.12.21.1 are pushed. Later ones: see git log; ask before pushing.

## What's next, in order

1. Walk Modules 8–11 the same way (KEYS/LINES/AFTER entries in walk_lesson.py for tmux, crontab -e, the timers'
   units, nginx sites, the capstone's healthcheck script). Expect the same kinds of finds: editors, pagers,
   commands that print nothing, breaks that half-work.
2. The other images (Ubuntu 26.04, Debian 13, Rocky/Alma 9) with the lab's cloud-init. Watchers that name
   Ubuntu-only files (60-cloudimg-settings.conf, enp1s0) need a look per image; walk Module 1 on each.
3. From the backupmanager lessons: a walk that presses the buttons inside windows; a shuffled and a messy-home test
   run; a test sandbox with bubblewrap; a weekly GitHub run that emails the owner.
4. Later, maybe: a "light lab" with systemd-nspawn containers where KVM isn't available (`LINUX_TOOLS.md`).

## What to run first

    git status && git log --oneline -5         # what's committed, what isn't
    python -m pytest -q tests                   # in a venv with tests/requirements.txt (scratchpad venv/)
    rsync -a --delete --exclude __pycache__ ./ 192.168.1.104:ll101-testbed/
    ssh 192.168.1.104 'cd ~/ll101-testbed && python3 tools/check_the_checks.py --save-point fresh --from N --to N --yes'
    ssh 192.168.1.104 'cd ~/ll101-testbed && python3 tools/walk_lesson.py N --out ~/walkN.txt'   # then read it
