#!/usr/bin/env python3
"""Check the lesson checks against the real lab VMs (ll-server, ll-client): does each one tell the truth?

For each module, in order, on VMs where the modules before it are done:

  1. before  — every exercise must still be OPEN (at least one of its checks fails). An exercise that is ticked
               off before the learner did anything teaches nothing, and the learner can't tell.
  2. catch-up — the module's catch-up runs, as the app's "skip ahead" does; it must work.
  3. after   — every check of every exercise must PASS now.
  4. again   — the catch-up runs a second time (it must be safe to run twice); every check still passes.
  5. break   — the break-fix's break runs; its check must FAIL now.
  6. undo    — the undo runs; every check passes again, so the next module starts from a clean state.

Mistake watchers ([[exercise.watch]] with run = …, they give hints) are checked too: silent on a fresh VM (1) and
on the finished module (3); and in 4b each one's example mistake is made — the watcher must see it — and undone.

A check has three answers: passed, failed, or "couldn't tell" (the VM didn't answer over SSH, or it timed out).
"Couldn't tell" is reported on its own and never counted as passed or failed.

It changes the VMs the way a learner would. Run it on freshly built VMs (🏗 Lab Setup), not on ones you're
learning on: take a save point first if you want to come back. It touches only the lab's own two VMs, over SSH
with the lab's key. Nothing on your own computer changes, except the log it writes into the lab folder.

  python3 tools/check_the_checks.py                 every module, from Module 1, on fresh VMs
  python3 tools/check_the_checks.py --from 4        catch up Modules 1–3 first (no checking), then check 4 onwards
  python3 tools/check_the_checks.py --from 4 --to 4 only Module 4
  python3 tools/check_the_checks.py --modules DIR   the modules in DIR (default: this repo's modules/)
  python3 tools/check_the_checks.py --save-point fresh   first take both VMs back to that save point

Exit code: 0 every check told the truth, 1 findings, 2 couldn't run (VMs not answering, catch-up failed…).
"""
import argparse
import hashlib
import importlib.util
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "learn-linux-101.py"
UNREACHABLE = (124, 255)            # run_on: 124 = timed out, 255 = ssh couldn't connect. Everything else is an answer.
# The same time limits the app uses (src/app/02_lesson.py, src/lib/05_vms.py): a check here is the check there.
T_CHECK, T_FAULT, T_CATCHUP = 40, 120, 900


def load_app():
    """learn-linux-101.py as a module, without its Textual bootstrap (as the plain-terminal commands do)."""
    spec = importlib.util.spec_from_file_location("ll101_app", APP)
    ll = importlib.util.module_from_spec(spec)
    argv, sys.argv = sys.argv, [str(APP), "start"]
    try:
        spec.loader.exec_module(ll)
    finally:
        sys.argv = argv
    return ll


class Report:
    """Findings (a check that lies), notes (worth a look), and "couldn't tell" (no answer) — kept apart."""

    def __init__(self, say=print):
        self.say = say
        self.findings: list[str] = []
        self.notes: list[str] = []
        self.unknown: list[str] = []

    def finding(self, text: str) -> None:
        self.findings.append(text)
        self.say(f"  ✘ {text}")

    def note(self, text: str) -> None:
        self.notes.append(text)
        self.say(f"  · {text}")

    def couldnt(self, text: str) -> None:
        self.unknown.append(text)
        self.say(f"  ? {text}")


def run_checks(m: dict, e: dict, run) -> list[tuple[dict, str]]:
    """Every check of one exercise → [(check, "pass" | "fail" | "unknown")]."""
    out = []
    for c in e.get("check", []):
        rc, _ = run(c["vm"], c["run"], T_CHECK)
        out.append((c, "unknown" if rc in UNREACHABLE else "pass" if rc == 0 else "fail"))
    return out


def ex_state(results: list[tuple[dict, str]]) -> str:
    """An exercise is done when ALL its checks pass (as in the lesson); "unknown" if any couldn't be asked."""
    states = {s for _, s in results}
    return "unknown" if "unknown" in states else "pass" if states <= {"pass"} else "fail"


def run_script(scripts: dict, run, order=None) -> tuple[bool, bool, str]:
    """A catch-up, break or undo ({vm: script}) → (worked, reached, message). Order: `order` first, then the rest."""
    for vm in dict.fromkeys([*(order or []), "server", "client", *scripts]):   # + Module 12's rocky
        if scripts.get(vm):
            rc, out = run(vm, scripts[vm], T_CATCHUP if order is not None else T_FAULT)
            if rc in UNREACHABLE:
                return False, False, f"{vm} didn't answer ({'timed out' if rc == 124 else 'ssh'})"
            if rc != 0:
                return False, True, f"failed on {vm} (exit {rc}): {out[-400:]}"
    return True, True, "done"


def catchup(m: dict, run) -> tuple[bool, bool, str]:
    cu = {k: v for k, v in (m.get("catchup") or {}).items() if k != "order"}
    return run_script(cu, run, order=(m.get("catchup") or {}).get("order") or [])


def all_pass(m: dict, run, rep: Report, when: str, known: set | None = None) -> bool:
    """Every check of every exercise must pass. Checks in `known` (already reported failing) aren't reported again;
    new failures are added to it. → False if something couldn't be asked (stop: no answers)."""
    known = set() if known is None else known
    for e in m["exercise"]:
        for c, s in run_checks(m, e, run):
            if s == "unknown":
                rep.couldnt(f"Module {m['number']} › {e['id']}: “{c['says']}” {when}: no answer from {c['vm']}")
                return False
            if s == "fail" and (e["id"], c["run"]) not in known:
                known.add((e["id"], c["run"]))
                rep.finding(f"Module {m['number']} › {e['id']}: “{c['says']}” fails {when}")
    return True


def watchers(e: dict) -> list[dict]:
    return [w for w in e.get("watch", []) if w.get("run")]


def watcher_fires(w: dict, run) -> str:
    """"fires" | "quiet" | "unknown"."""
    rc, _ = run(w.get("vm", "server"), w["run"], T_CHECK)
    return "unknown" if rc in UNREACHABLE else "fires" if rc == 0 else "quiet"


def quiet_watchers(m: dict, exs: list[dict], run, rep: Report, when: str) -> bool:
    """No mistake watcher may fire `when` (a false alarm). → False if a VM didn't answer."""
    for e in exs:
        for w in watchers(e):
            s = watcher_fires(w, run)
            if s == "unknown":
                rep.couldnt(f"Module {m['number']} › {e['id']}: watcher “{w['says'][:50]}” {when}: no answer")
                return False
            if s == "fires":
                rep.finding(f"Module {m['number']} › {e['id']}: watcher “{w['says'][:50]}” fires {when} — a false alarm")
    return True


def try_watchers(m: dict, run, rep: Report) -> bool:
    """4b. Each watcher's example mistake: it must fire then, and be quiet after example_undo. → False: no answer."""
    tried = False
    for e in m["exercise"]:
        for w in watchers(e):
            if not w.get("example"):
                continue
            tried, vm, name = True, w.get("vm", "server"), f"Module {m['number']} › {e['id']}: watcher “{w['says'][:50]}”"
            rc, out = run(vm, w["example"], T_FAULT)
            if rc in UNREACHABLE:
                rep.couldnt(f"{name}: its example: no answer")
                return False
            if rc != 0:
                rep.finding(f"{name}: its example failed (exit {rc}): {out[-200:]}")
            elif (s := watcher_fires(w, run)) == "quiet":
                rep.finding(f"{name} can't see its own example mistake")
            elif s == "unknown":
                rep.couldnt(f"{name}: no answer after its example")
                return False
            rc, out = run(vm, w.get("example_undo") or "true", T_FAULT)
            if rc in UNREACHABLE:
                rep.couldnt(f"{name}: its example_undo: no answer")
                return False
            if rc != 0:
                rep.finding(f"{name}: its example_undo failed (exit {rc}): {out[-200:]}")
            elif watcher_fires(w, run) == "fires":
                rep.finding(f"{name} still fires after its example_undo")
    return not tried or all_pass(m, run, rep, "after the watchers' examples were undone")


def check_module(m: dict, run, rep: Report) -> bool:
    """The six steps for one module. → False when it couldn't go on (no answer, or a step that must work didn't)."""
    n = m["number"]
    rep.say(f"Module {n}: {m['title']}")
    exercises = [e for e in m["exercise"] if e.get("kind") != "breakfix"]
    fixes = [e for e in m["exercise"] if e.get("kind") == "breakfix"]

    rep.say("  1. before: every exercise still open")
    for e in exercises:
        res = run_checks(m, e, run)
        state = ex_state(res)
        if state == "unknown":
            rep.couldnt(f"Module {n} › {e['id']}: no answer from the VMs before the exercise")
            return False
        if state == "pass":
            rep.finding(f"Module {n} › {e['id']}: already ticked off before the exercise — its checks prove nothing")
        else:
            for c, s in res:
                if s == "pass":                 # (only reached when another check keeps it open)
                    rep.note(f"Module {n} › {e['id']}: “{c['says']}” already passes before the exercise "
                             "(the exercise's other checks still keep it open)")
    if not quiet_watchers(m, exercises, run, rep, "on a fresh VM"):
        return False

    # 2–4. The catch-up, then every check; then the catch-up again (safe twice?).
    failing: set = set()                     # checks already reported failing: not reported again after the undo
    for first in (True, False):
        what = "the catch-up" if first else "the catch-up, run a second time"
        rep.say("  2. catch-up" if first else "  4. again: the catch-up a second time")
        worked, reached, msg = catchup(m, run)
        if not reached:
            rep.couldnt(f"Module {n}: {what}: {msg}")
            return False
        if not worked:
            rep.finding(f"Module {n}: {what} {msg}")
            return False
        rep.say("  3. after: every check passes" if first else "     …every check still passes")
        if not all_pass(m, run, rep, "after the catch-up" if first else "after a second catch-up", failing):
            return False
        if first and not quiet_watchers(m, m["exercise"], run, rep, "on the finished module"):
            return False
    if any(watchers(e) for e in m["exercise"]):
        rep.say("  4b. watchers: each one's example mistake, then its undo")
        if not try_watchers(m, run, rep):
            return False

    for e in fixes:
        rep.say(f"  5. break: {e['id']}")
        worked, reached, msg = run_script(e.get("break") or {}, run)
        if not reached:
            rep.couldnt(f"Module {n} › {e['id']}: the break: {msg}")
            return False
        if not worked:
            rep.finding(f"Module {n} › {e['id']}: the break {msg}")
        else:
            results = run_checks(m, e, run)
            state = ex_state(results)
            if state == "unknown":
                rep.couldnt(f"Module {n} › {e['id']}: no answer after the break")
                return False
            if state == "pass":
                rep.finding(f"Module {n} › {e['id']}: its check still passes after the break — it can't see the fault")
            elif len(results) > 1:
                # Module 7's break had two halves; ufw skipped one ("existing rule") and the other alone made the
                # exercise fail — the lesson's "TWO problems" was one. A check the break leaves passing says so.
                for c, s in results:
                    if s == "pass":
                        rep.note(f"Module {n} › {e['id']}: “{c['says']}” still passes after the break — "
                                 "did every part of the break work?")
            broken = [x["id"] for x in exercises if ex_state(run_checks(m, x, run)) == "fail"]
            if broken:
                rep.note(f"Module {n} › {e['id']}: the break also re-opens {', '.join(broken)}")
        rep.say("  6. undo: every check passes again")
        worked, reached, msg = run_script(e.get("undo") or {}, run)
        if not reached:
            rep.couldnt(f"Module {n} › {e['id']}: the undo: {msg}")
            return False
        if not worked:
            rep.finding(f"Module {n} › {e['id']}: the undo {msg}")
            return False
        if not all_pass(m, run, rep, "after the undo", failing):
            return False
    return True


def check_all(mods: list[dict], run, rep: Report, start: int = 1, stop: int | None = None) -> bool:
    """Modules before `start` are only caught up; `start`…`stop` are checked. → False if it had to stop early."""
    for m in mods:
        if stop is not None and m["number"] > stop:
            break
        if m["number"] < start:
            rep.say(f"Module {m['number']}: catching up (not checked)")
            worked, reached, msg = catchup(m, run)
            if not worked:
                (rep.finding if reached else rep.couldnt)(f"Module {m['number']}: the catch-up {msg}")
                return False
            continue
        if not check_module(m, run, rep):
            return False
    return True


def sha16(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--from", dest="start", type=int, default=1, help="first module to check (earlier: caught up)")
    ap.add_argument("--to", dest="stop", type=int, help="last module to check")
    ap.add_argument("--modules", type=Path, default=ROOT / "modules", help="folder with the module files")
    ap.add_argument("--yes", action="store_true", help="don't ask before changing the VMs")
    ap.add_argument("--save-point", help="take both VMs back to this save point first (e.g. one made right after "
                                        "building them)")
    a = ap.parse_args(argv)

    ll = load_app()
    problems: list[str] = []
    mods = ll.load_modules([a.modules], problems)
    if problems or not mods:
        print("The modules didn't load:", *problems, sep="\n  ")
        return 2
    cfg = ll.load_cfg()
    # the machines the checked modules use: server and client, and Module 12's rocky when it's among them
    vms = list(dict.fromkeys(v for m in mods if m["number"] >= a.start and (a.stop is None or m["number"] <= a.stop)
                             for v in ll.module_vms(m))) or list(ll.VMS)
    if a.save_point:
        for vm in vms:
            ok, msg = ll.save_point(vm, a.save_point, cfg, "revert")
            print(f"{vm}: back to save point {a.save_point}: {'done' if ok else msg}")
            if not ok:
                return 2
        for _ in range(30):                       # give SSH a moment after the VMs resume
            if all(ll.reachable(vm, cfg) for vm in vms):
                break
            time.sleep(2)
    for vm in vms:
        if not ll.reachable(vm, cfg):
            print(f"The {vm} VM isn't answering over SSH ({ll.ip_of(vm)}). Start the lab (🖥 Lab VMs) and try again.")
            return 2
    print("This changes ll-server and ll-client the way a learner would (catch-ups, break-fixes).\n"
          "Use freshly built VMs; take a save point first if you want to come back to where you are.")
    if not a.yes:
        try:
            if input("Go ahead? [y/N] ").strip().lower() not in ("y", "yes"):
                print("Nothing was changed.")
                return 1
        except (EOFError, KeyboardInterrupt):
            print("\nNothing was changed.")
            return 1

    if ll.lab_kind(cfg) == "container":      # the container lab: VM-only modules and exercises aren't checked
        kept = []
        for m in mods:
            if not ll.runs_here(m, cfg):
                print(f"Module {m['number']}: needs the VM lab — not checked here")
                continue
            exs = [e for e in m["exercise"] if ll.runs_here(e, cfg)]
            for e in m["exercise"]:
                if e not in exs:
                    print(f"Module {m['number']} › {e['id']}: needs the VM lab — not checked here")
            kept.append(ll.for_lab(dict(m, exercise=exs), cfg))
        mods = kept

    log_path = ll.lab_dir(cfg) / "check-the-checks.log"
    lines: list[str] = []

    def say(s: str) -> None:
        print(s, flush=True)
        lines.append(s)

    rep = Report(say)
    t0 = time.time()
    try:
        finished = check_all(mods, lambda vm, s, t: ll.run_on(vm, s, cfg, timeout=t), rep, a.start, a.stop)
    except KeyboardInterrupt:
        say("\nStopped (Ctrl+C). The VMs are wherever the run left them: rebuild them, or go back to a save point.")
        finished = False
    say("")
    say(f"{len(rep.findings)} finding(s), {len(rep.notes)} note(s), {len(rep.unknown)} couldn't tell — "
        f"{'finished' if finished else 'STOPPED EARLY'} in {int(time.time() - t0) // 60} min")
    for f in rep.findings:
        say(f"  ✘ {f}")
    for u in rep.unknown:
        say(f"  ? {u}")
    rng = f"modules {a.start}–{a.stop or mods[-1]['number']}"
    say(f"checked app {sha16(APP)} modules {sha16(a.modules / 'index.json') if (a.modules / 'index.json').exists() else '-'}"
        f": check-the-checks {rng} — {'clean' if finished and not rep.findings else 'NOT clean'}")
    try:
        log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Log: {log_path}")
    except OSError as e:
        print(f"Couldn't write the log ({e}).")
    if not finished:
        return 2
    return 1 if rep.findings else 0


if __name__ == "__main__":
    sys.exit(main())
