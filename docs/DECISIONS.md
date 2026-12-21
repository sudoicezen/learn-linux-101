# Decisions — every non-obvious choice, newest first

Each: what was chosen, why, what was given up, what it means for people already using it. Written in the same
commit as the change. Before a fix, search here and `git log`: was this fixed before, did a patch cause it?
The fourth change of the same behaviour goes to the owner, with both outcomes and a recommendation.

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
