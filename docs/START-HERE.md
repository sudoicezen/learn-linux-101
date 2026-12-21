# Start here: where things stand, and what's next

Read this first after a break (yours or Claude's). Update it at the end of every working session.

## Where things stand (2026-12-20)

- The owner handed the project to Claude: Claude builds the lab on the test bed (the owner's laptop, see
  `LAB-RUNS.md`), runs every module there, and fixes what it finds. The owner gives input.
- Every lesson check is tested on real VMs by `tools/check_the_checks.py` (each exercise open before, passing after
  the catch-up run twice, the break-fix check failing after the break, everything passing after the undo).
- Hints (👀) are in: mistake watchers, the command log, step hints. Module 1 has them for every exercise.
- Module status per module: `LAB-RUNS.md`. Releases 2026.12.20.1–.3 are committed locally, NOT pushed (the owner
  says yes to pushes).

## What's next, in order

1. ✅ done 2026-12-20: all 11 modules clean on the test bed (twice).
2. Watchers and step hints for Modules 2–11 (the lessons' "⚠ classic mistake" lines first), each proven by
   check_the_checks on the VMs.
3. Module 3 for real keys: feed each exercise's vim keystrokes with `vim -s` on the VM and check the result passes
   (the catch-ups write the files with sed, which proves the checks, not the lesson).
4. Walk through a module as a learner over SSH (typed line by line), reading the lesson text: does every step work
   as written, is the output what the lesson says? (Only Module 1's command-log path was tried so far.)
5. The other images (Ubuntu 26.04, Debian 13, Rocky/Alma 9) with the lab's cloud-init.
6. From the backupmanager lessons: a walk that presses the buttons inside windows; a shuffled and a messy-home test
   run; a test sandbox with bubblewrap; a weekly GitHub run that emails the owner.
7. Later, maybe: a "light lab" with systemd-nspawn containers where KVM isn't available (`LINUX_TOOLS.md`).

## What to run first

    git status && git log --oneline -5         # what's committed, what isn't
    python -m pytest -q tests                   # in a venv with tests/requirements.txt
    rsync -a --delete --exclude __pycache__ ./ 192.168.1.104:ll101-testbed/
    ssh 192.168.1.104 'cd ~/ll101-testbed && python3 tools/check_the_checks.py --save-point fresh --from N --to N --yes'
