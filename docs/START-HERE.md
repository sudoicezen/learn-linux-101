# Start here: where things stand, and what's next

Read this first after a break (yours or Claude's). Update it at the end of every working session.

## Where things stand (2026-12-22)

- The owner handed the project to Claude: Claude builds the lab on the test bed (the owner's laptop, see
  `LAB-RUNS.md`), runs every module there, and fixes what it finds. The owner gives input.
- Every lesson check is tested on real VMs by `tools/check_the_checks.py`; all 11 modules clean on 2026-12-21.
- Hints (👀) in every module: a hint on every check, 185 watchers, every run watcher proven on the VMs.
- **Every module walked as a learner** with `tools/walk_lesson.py` (types the steps into a real login, presses the
  lesson's keys, records the screen). Findings fixed — see LAB-RUNS 2026-12-21. Module 3's vim keys:
  tools/module3_keys.py.
- Module 4's lab-app: DynamicUser=yes (DECISIONS 2026-12-21).
- Ubuntu 26.04: all 11 modules clean and walked (2026-12-22); fixes for ZFS 2.4 and sudo-rs.
  Every module now lists both Ubuntus; a lesson warns when the lab runs another system (DECISIONS 2026-12-22).
- Debian 13: all 11 modules clean and walked (2026-12-22, evening); listed in every module's systems.
- Releases up to 2026.12.23.6 are pushed. Later ones: see git log; ask before pushing.

## What's next, in order

1. Walk a module again after every lesson change (walk_lesson.py N --out …), and read the record.
2. ✅ 2026-12-22: every module checked and walked on Ubuntu 26.04 and on Debian 13 ("On Debian" notes,
   DECISIONS 2026-12-22). Rocky/Alma: owner said not now (DECISIONS 2026-12-23) — mentions only, added
   2026-12-23. → Built as bonus Module 12 (owner's choice, 2026-12-23): a third machine `rocky`, VM or container
   (DECISIONS 2026-12-23). Checked and walked on the test bed's VMs and in containers here (LAB-RUNS 2026-12-24).
   The laptop's container lab too (2026-12-24: check_the_checks clean, walk 16/16).
3. From the backupmanager lessons — ✅ 2026-12-22: the shuffled run (5 seeds) and each file alone, the messy-home
   run (also from a learner-like home), the bubblewrap sandbox (every escape planted and blocked), the weekly
   GitHub run (run once on GitHub with practice = true on 2026-12-22: both test steps passed, issue #1
   opened and mentioned the owner, then closed so a real alert opens its own). And the walk inside the windows (test_app: 132 presses, 77 inside windows, a planted crash in
   the theme picker caught — it first missed the top bar). All clean.
4. The container lab (owner, 2026-12-23: podman/Docker; DECISIONS 2026-12-23) — built in 2026.12.23.2 with rootless
   podman: checked and walked here and on the laptop (2026.12.23.3: its own storage, setgid on encrypted homes;
   LAB-RUNS); 2026-12-23 evening: the 26.04 and Debian 13 images too (Debian's /etc/hosts fix). Docker maybe later.

## What to run first

    git status && git log --oneline -5         # what's committed, what isn't
    python -m pytest -q tests                   # in a venv with tests/requirements.txt (scratchpad venv/)
    rsync -a --delete --exclude __pycache__ ./ 192.168.1.104:ll101-testbed/
    ssh 192.168.1.104 'cd ~/ll101-testbed && python3 tools/check_the_checks.py --save-point fresh --from N --to N --yes'
    ssh 192.168.1.104 'cd ~/ll101-testbed && python3 tools/walk_lesson.py N --out ~/walkN.txt'   # then read it
