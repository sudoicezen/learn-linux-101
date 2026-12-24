"""tools/check_the_checks.py — the tool that checks the lesson checks on the real VMs — tested on a fake lab.

Each fake VM is a folder; scripts run locally with $D pointing at it. Every test plants one known fault in a
made-up module and proves the tool reports it (a check nobody has tested is only a promise).
"""
import copy
import importlib.util
import subprocess
import sys

import pytest
from conftest import MODS, ROOT

_spec = importlib.util.spec_from_file_location("check_the_checks", ROOT / "tools" / "check_the_checks.py")
CC = importlib.util.module_from_spec(_spec)
sys.modules["check_the_checks"] = CC
_spec.loader.exec_module(CC)


def module(number=1):
    """A module that tells the truth: two exercises, a break-fix, an idempotent catch-up."""
    return {
        "number": number, "title": f"Fake {number}", "id": f"{number:02d}-fake",
        "exercise": [
            {"id": "make", "check": [{"vm": "server", "run": f"test -f $D/made{number}", "says": "made"}]},
            {"id": "both", "check": [{"vm": "server", "run": f"test -d $D/dir{number}", "says": "dir on server"},
                                     {"vm": "client", "run": f"test -f $D/c{number}", "says": "file on client"}]},
            {"id": "breakfix", "kind": "breakfix",
             "break": {"server": f"rm $D/ok{number}"}, "undo": {"server": f"touch $D/ok{number}"},
             "check": [{"vm": "server", "run": f"test -f $D/ok{number}", "says": "fixed"}]},
        ],
        "catchup": {"server": f"touch $D/made{number} $D/ok{number}; mkdir -p $D/dir{number}",
                    "client": f"touch $D/c{number}"},
    }


@pytest.fixture
def lab(tmp_path):
    """run(vm, script, timeout) on the fake lab; lab.down = VMs that don't answer (→ 255, like ssh); lab.log."""
    class Lab:
        down: set = set()
        log: list = []

        def run(self, vm, script, timeout):
            self.log.append((vm, script))
            if vm in self.down:
                return 255, ""
            d = tmp_path / vm
            d.mkdir(exist_ok=True)
            r = subprocess.run(["bash", "-c", script], env={"D": str(d), "PATH": "/usr/bin:/bin"},
                               capture_output=True, text=True, timeout=timeout)
            return r.returncode, r.stdout + r.stderr
    lab = Lab()
    lab.down, lab.log = set(), []
    return lab


def go(mods, lab, **kw):
    rep = CC.Report(say=lambda s: None)
    finished = CC.check_all(mods if isinstance(mods, list) else [mods], lab.run, rep, **kw)
    return finished, rep


def test_a_truthful_module_has_no_findings(lab):
    finished, rep = go([module(1), module(2)], lab)
    assert finished and not rep.findings and not rep.unknown and not rep.notes


def test_a_check_that_passes_before_the_exercise_is_a_finding(lab):
    m = module()
    m["exercise"][0]["check"][0]["run"] = "true"
    finished, rep = go(m, lab)
    assert finished and len(rep.findings) == 1 and "make: already ticked off" in rep.findings[0]


def test_one_blind_check_among_others_is_a_note_not_a_finding(lab):
    m = module()
    m["exercise"][1]["check"][1]["run"] = "true"          # the client check alone proves nothing
    finished, rep = go(m, lab)
    assert finished and not rep.findings and len(rep.notes) == 1 and "file on client" in rep.notes[0]


def test_a_catchup_that_misses_an_exercise_is_a_finding(lab):
    m = module()
    m["catchup"]["client"] = "true"
    finished, rep = go(m, lab)
    assert len(rep.findings) == 1 and "“file on client” fails after the catch-up" in rep.findings[0]


def test_a_catchup_that_isnt_safe_twice_is_a_finding(lab):
    m = module()
    m["catchup"]["server"] = "touch $D/made1 $D/ok1; mkdir $D/dir1"   # no -p: fails the second time
    finished, rep = go(m, lab)
    assert not finished and len(rep.findings) == 1 and "second time failed on server" in rep.findings[0]


def test_a_catchup_that_fails_stops_the_run(lab):
    m = module()
    m["catchup"]["server"] = "exit 3"
    finished, rep = go([m, module(2)], lab)
    assert not finished and "the catch-up failed on server (exit 3)" in rep.findings[0]
    assert not any("dir2" in s for _, s in lab.log), "Module 2 isn't touched after Module 1 couldn't catch up"


def test_a_break_its_check_cant_see_is_a_finding(lab):
    m = module()
    m["exercise"][2]["break"] = {"server": "touch $D/unrelated"}
    finished, rep = go(m, lab)
    assert finished and len(rep.findings) == 1 and "still passes after the break" in rep.findings[0]


def test_a_break_whose_second_half_did_nothing_is_noted(lab):
    """Module 7 (2026-12-21): two faults, one check each; one half of the break silently did nothing."""
    m = module()
    fx = m["exercise"][2]
    fx["check"].append({"vm": "client", "run": "test -f $D/ok2c", "says": "client fixed"})
    m["catchup"]["client"] += "; touch $D/ok2c"
    fx["undo"] = {"server": "touch $D/ok1", "client": "touch $D/ok2c"}
    fx["break"] = {"server": "rm $D/ok1", "client": "true"}       # the client half "worked" but changed nothing
    finished, rep = go(m, lab)
    assert finished and not rep.findings
    assert rep.notes == ["Module 1 › breakfix: “client fixed” still passes after the break — did every part of the "
                         "break work?"]


def test_a_break_that_fails_is_a_finding(lab):
    m = module()
    m["exercise"][2]["break"] = {"server": "false"}
    finished, rep = go(m, lab)
    assert len(rep.findings) == 1 and "the break failed on server" in rep.findings[0]


def test_an_undo_that_doesnt_repair_is_a_finding(lab):
    m = module()
    m["exercise"][2]["undo"] = {"server": "true"}
    finished, rep = go(m, lab)
    assert finished and rep.findings == ["Module 1 › breakfix: “fixed” fails after the undo"]


def test_an_undo_that_leaves_another_exercise_broken_is_a_finding(lab):
    m = module()
    m["exercise"][2]["break"] = {"server": "rm $D/ok1 $D/made1"}   # breaks exercise "make" too, undo doesn't fix it
    finished, rep = go(m, lab)
    assert finished and rep.findings == ["Module 1 › make: “made” fails after the undo"]


def test_a_break_that_reopens_other_exercises_is_noted(lab):
    m = module()
    m["exercise"][2]["break"] = {"server": "rm $D/ok1 $D/made1"}   # also undoes exercise "make"…
    m["exercise"][2]["undo"] = {"server": "touch $D/ok1 $D/made1"}  # …and puts it back
    finished, rep = go(m, lab)
    assert finished and not rep.findings and rep.notes == ["Module 1 › breakfix: the break also re-opens make"]


def test_no_answer_is_couldnt_tell_never_a_pass_or_a_fail(lab):
    lab.down = {"client"}
    finished, rep = go(module(), lab)
    assert not finished and not rep.findings and rep.unknown
    assert "both" in rep.unknown[0] and "no answer" in rep.unknown[0]


def test_a_vm_that_stops_answering_mid_run_stops_it_without_findings(lab):
    m = module()
    m["exercise"][2]["break"] = {"client": "true"}         # the break goes to the client…
    lab.down = set()
    orig = lab.run

    def run(vm, script, t):                                # …which stops answering once the module is caught up
        if script == "true" and vm == "client":
            lab.down = {"client"}
        return orig(vm, script, t)
    lab.run = run
    finished, rep = go(m, lab)
    assert not finished and not rep.findings and "the break: client didn't answer" in rep.unknown[0]


def test_from_catches_up_earlier_modules_without_checking_them(lab):
    m1 = module(1)
    m1["exercise"][0]["check"][0]["run"] = "true"          # would be a finding if Module 1 were checked
    finished, rep = go([m1, module(2), module(3)], lab, start=2, stop=2)
    assert finished and not rep.findings
    assert not any("made3" in s for _, s in lab.log), "--to 2 stops before Module 3"


def test_catchup_order_runs_that_vm_first(lab):
    m = module()
    m["catchup"]["order"] = ["client"]
    go(m, lab)
    cu = [vm for vm, s in lab.log if s in (m["catchup"]["server"], m["catchup"]["client"])]
    assert cu[:2] == ["client", "server"]


def with_watcher(**over):
    m = module()
    w = {"vm": "server", "run": "test -f $D/oops", "says": "an oops file", "example": "touch $D/oops",
         "example_undo": "rm $D/oops"}
    w.update(over)
    m["exercise"][0]["watch"] = [w]
    return m


def test_a_truthful_watcher_has_no_findings(lab):
    finished, rep = go(with_watcher(), lab)
    assert finished and not rep.findings and not rep.unknown
    assert any(s == "touch $D/oops" for _vm, s in lab.log), "its example was really made"


def test_a_watcher_that_fires_on_a_fresh_vm_is_a_finding(lab):
    finished, rep = go(with_watcher(run="true"), lab)
    assert any("fires on a fresh VM" in f for f in rep.findings)


def test_a_watcher_that_fires_on_the_finished_module_is_a_finding(lab):
    finished, rep = go(with_watcher(run="test -f $D/made1"), lab)
    assert [f for f in rep.findings if "false alarm" in f] and any("finished module" in f for f in rep.findings)
    assert not any("fresh VM" in f for f in rep.findings)


def test_a_watcher_blind_to_its_example_is_a_finding(lab):
    finished, rep = go(with_watcher(run="test -f $D/other"), lab)
    assert finished and rep.findings == ["Module 1 › make: watcher “an oops file” can't see its own example mistake"]


def test_an_example_undo_that_doesnt_undo_is_a_finding(lab):
    finished, rep = go(with_watcher(example_undo="true"), lab)
    assert any("still fires after its example_undo" in f for f in rep.findings)


def test_an_example_undo_that_breaks_a_check_is_a_finding(lab):
    finished, rep = go(with_watcher(example_undo="rm $D/oops $D/made1"), lab)
    assert any("“made” fails after the watchers' examples were undone" in f for f in rep.findings)


def test_the_real_modules_go_through_the_tool_on_a_lab_that_does_nothing(lab):
    """Every real module, against VMs where every script 'works' but nothing changes (all checks fail): the tool
    must get through all of them without crashing, reporting only checks that fail after a catch-up or undo."""
    looks = {c["run"] for m in MODS for e in m["exercise"] for c in e.get("check", [])} | \
        {w["run"] for m in MODS for e in m["exercise"] for w in e.get("watch", []) if w.get("run")}
    lab.run = lambda vm, script, t: (1, "") if script in looks else (0, "")
    finished, rep = go(copy.deepcopy(MODS), lab)
    assert finished and not rep.unknown
    assert rep.findings and all(" fails after the " in f or "can't see its own example" in f for f in rep.findings)
    assert {f.split(" ›")[0] for f in rep.findings} == {f"Module {m['number']}" for m in MODS}, "every module checked"


def test_the_app_loads_without_its_textual_bootstrap():
    ll = CC.load_app()
    assert ll.APP_VERSION and callable(ll.run_on) and sys.argv[0] != str(CC.APP)


class FakeApp:
    """What main() uses of learn-linux-101.py, over the fake lab."""
    VMS = {"server": 10, "client": 20}

    def __init__(self, lab, mods, tmp_path, up=True):
        self.lab, self.mods, self.tmp, self.up = lab, mods, tmp_path, up

    def load_modules(self, dirs, problems):
        return self.mods

    def load_cfg(self):
        return {}

    def lab_kind(self, cfg):
        return "vm"

    def reachable(self, vm, cfg):
        return self.up

    def module_vms(self, m):
        return list(self.VMS) + list(m.get("machines", []))

    def ip_of(self, vm):
        return f"192.0.2.{self.VMS[vm]}"

    def lab_dir(self, cfg):
        return self.tmp

    def run_on(self, vm, script, cfg, timeout=60):
        return self.lab.run(vm, script, timeout)


@pytest.mark.parametrize("plant, code", [(None, 0), ("blind", 1), ("down", 2)])
def test_main_exit_code_and_log(lab, tmp_path, monkeypatch, capsys, plant, code):
    m = module()
    if plant == "blind":
        m["exercise"][0]["check"][0]["run"] = "true"
    app = FakeApp(lab, [m], tmp_path, up=plant != "down")
    monkeypatch.setattr(CC, "load_app", lambda: app)
    assert CC.main(["--yes"]) == code
    if plant == "down":
        assert not lab.log and "isn't answering" in capsys.readouterr().out
        return
    last = (tmp_path / "check-the-checks.log").read_text().splitlines()[-1]
    assert last.startswith(f"checked app {CC.sha16(CC.APP)} ")
    assert last.endswith("clean" if code == 0 else "NOT clean") and "modules 1–1" in last


def test_main_asks_first_and_no_changes_nothing(lab, tmp_path, monkeypatch):
    monkeypatch.setattr(CC, "load_app", lambda: FakeApp(lab, [module()], tmp_path))
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    assert CC.main([]) == 1 and not lab.log and not (tmp_path / "check-the-checks.log").exists()


def test_scripts_run_on_every_machine_they_name():
    """Module 12's catch-up, break and undo are on rocky: the first real run skipped them (it only knew server and
    client), and every check failed "after the catch-up" (test bed, 2026-12-24)."""
    ran = []
    ok, reached, _ = CC.run_script({"rocky": "true", "client": "true"}, lambda vm, s, t: (ran.append(vm), (0, ""))[1],
                                    order=[])
    assert ok and reached and ran == ["client", "rocky"]
