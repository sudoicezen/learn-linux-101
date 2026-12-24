"""The plain-terminal lesson (start, modules): fake VMs, typed input, and without Textual at all."""
import io
import os
import subprocess
import sys

import pytest
from conftest import MODS, ROOT

M1 = MODS[0]


@pytest.fixture
def lab(ll, tmp_path, monkeypatch):
    """Module 1 installed, the lab 'built', no windows; run_on: the VMs answer (state['up']), checks exit state['rc']."""
    (tmp_path / "lab").mkdir()
    (tmp_path / "lab" / "id_lab").write_text("key")
    (tmp_path / "modules").mkdir()
    (tmp_path / "modules" / "01.toml").write_bytes(open(M1["_file"], "rb").read())
    monkeypatch.setattr(ll, "graphical", lambda: False)
    calls, state = [], {"rc": 0, "up": True}

    def fake_run_on(vm, script, cfg=None, timeout=60):
        calls.append((vm, script))
        if script == "true":                          # reachable()
            return (0 if state["up"] else 255), ""
        return state["rc"], ""
    monkeypatch.setattr(ll, "run_on", fake_run_on)
    return ll, calls, state


def typed(monkeypatch, text):
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))


def test_start_works_through_module_1(lab, monkeypatch, capsys):
    ll, calls, _state = lab
    typed(monkeypatch, "c\n" * 40)
    assert ll.cli_start() == 0
    p = ll.load_progress()
    assert M1["id"] in p["modules"] and not p["broken"]
    assert all(ll.ex_key(M1, e) in p["done"] for e in M1["exercise"])
    bf = next(e for e in M1["exercise"] if e.get("kind") == "breakfix")
    assert any(script == bf["break"].get(vm) for vm, script in calls)        # the break-fix really broke something
    out = capsys.readouterr().out
    assert "done! 🎉" in out and "Module 2" not in out.split("done! 🎉")[0][-40:]


def test_quit_keeps_the_place_and_start_carries_on(lab, monkeypatch, capsys):
    ll, _calls, state = lab
    state["rc"] = 1                                   # nothing done on the VMs yet
    typed(monkeypatch, "h\nq\n")
    assert ll.cli_start("1") == 0
    p = ll.load_progress()
    assert p["current"] == {"module": M1["id"], "exercise": M1["exercise"][0]["id"]} and not p["done"]
    assert "Hint" in capsys.readouterr().out
    # done in the app (or by hand) meanwhile: the next start opens the second exercise
    ll.mark_done(p, M1, M1["exercise"][0])
    ll.save_progress(p)
    state["rc"] = 0
    typed(monkeypatch, "q\n" * 3)
    monkeypatch.setattr(ll, "_cli_exercise", lambda m, i, cfg, prog: (seen.append(i), "quit")[1])
    seen = []
    assert ll.cli_start() == 0 and seen == [1]


def test_start_needs_the_lab_and_the_vms(lab, tmp_path, monkeypatch, capsys):
    ll, _calls, state = lab
    state["up"] = False
    assert ll.cli_start() == 1 and "not answering" in capsys.readouterr().out
    (tmp_path / "lab" / "id_lab").unlink()
    assert ll.cli_start() == 1 and "isn't built" in capsys.readouterr().out
    assert ll.cli_start("99") == 1 and "no module 99" in capsys.readouterr().out


def test_modules_lists_installed_and_available(lab, capsys):
    ll, _calls, _state = lab
    ll._write_json(ll.CATALOG_CACHE, ll.local_catalog())
    assert ll.cli_modules() == 0
    out = capsys.readouterr().out
    assert "▶   1." in out and "Not installed yet" in out and "2. Files, text and the shell" in out


def test_plain_commands_run_without_textual(tmp_path):
    """No Textual, no rich: `modules` and `start` still work (and don't try to install anything)."""
    env = dict(os.environ, HOME=str(tmp_path), XDG_CONFIG_HOME=str(tmp_path / "c"), XDG_DATA_HOME=str(tmp_path / "d"),
               LL101_MODULES=str(ROOT / "modules"))
    code = ("import runpy, sys; sys.modules.update(textual=None, rich=None); sys.argv = ['ll', sys.argv[1]]; "
            "runpy.run_path(%r, run_name='__main__')" % str(ROOT / "learn-linux-101.py"))
    r = subprocess.run([sys.executable, "-c", code, "modules"], capture_output=True, text=True, env=env, timeout=60)
    assert r.returncode == 0 and "1. Introduction" in r.stdout, r.stderr
    r = subprocess.run([sys.executable, "-c", code, "start"], capture_output=True, text=True, env=env, timeout=60)
    assert r.returncode == 1 and "isn't built" in r.stdout, r.stderr
    assert not (tmp_path / "c" / "learn-linux-101" / "venv").exists()


def test_down_asks_for_i_agree(ll, tmp_path, monkeypatch, capsys):
    """./learn-linux-101.py down deletes the VMs: only after a typed "I agree"."""
    d = tmp_path / "lab"
    d.mkdir(exist_ok=True)
    (d / "lab-down.sh").write_text("exit 0")
    ran = []
    monkeypatch.setattr(ll.subprocess, "run", lambda cmd, **k: ran.append(cmd) or subprocess.CompletedProcess(cmd, 0))
    typed(monkeypatch, "yes\n")
    assert ll.main(["down"]) == 1 and not ran
    typed(monkeypatch, "I agree\n")
    assert ll.main(["down"]) == 0 and ran


def test_start_on_a_finished_module_begins_at_exercise_1(lab, monkeypatch, capsys):
    ll, _calls, _state = lab
    p = ll.load_progress()
    for e in M1["exercise"]:
        ll.mark_done(p, M1, e)
    ll.save_progress(p)
    typed(monkeypatch, "q\n")
    ll.cli_start("1")
    out = capsys.readouterr().out
    assert f"Exercise 1/{len(M1['exercise'])}" in out and "Break-fix" not in out.split("Exercise 1/")[0]


def test_plain_terminal_lesson_shows_watcher_hints(lab, monkeypatch, capsys):
    """👀 The plain-terminal lesson shows the same hints as the app: here a command typed on the wrong VM."""
    ll, _calls, _state = lab
    log = {"server": [], "client": []}
    ticks = {"n": 0}

    def run_on(vm, script, cfg=None, timeout=60):
        if script == "true":
            return 0, ""
        if script.startswith("awk -v o="):
            off = int(script.split("-v o=")[1].split()[0])
            return 0, "\n".join([f"C\t{x}" for x in log[vm][off:]] + [f"L {len(log[vm])}"])
        if script == ll.WATCH_INSTALL:
            return 0, ""
        ticks["n"] += 1
        if ticks["n"] == 3:
            log["client"].append("1\tlab\t/home/lab\t0\tmkdir practice")    # typed on the client
        return 1, ""
    monkeypatch.setattr(ll, "run_on", run_on)
    typed(monkeypatch, "c\nc\nc\nq\n")
    ll.cli_start("1")
    out = capsys.readouterr().out
    assert "💡 You typed “mkdir practice” on the client" in out


def test_start_warns_when_the_lab_runs_another_system(lab, monkeypatch, capsys):
    ll, _calls, _state = lab
    cfg = ll.load_cfg()
    cfg["image"] = "rocky-9"
    ll.save_cfg(cfg)
    typed(monkeypatch, "q\n")
    ll.cli_start()
    assert "your lab runs Rocky Linux 9" in capsys.readouterr().out


def test_start_shows_a_vm_only_exercise_as_a_note_in_the_container_lab(lab, monkeypatch, capsys):
    ll, calls, _state = lab
    cfg = ll.load_cfg()
    cfg["kind"] = "container"
    ll.save_cfg(cfg)
    m6file = next(m for m in MODS if m["number"] == 6)["_file"]
    (ll.MODULES_DIR / "06.toml").write_bytes(open(m6file, "rb").read())
    typed(monkeypatch, "n\n\nq\n")              # no catch-up; Enter at the note (skipped); quit
    ll.cli_start("6")
    out = capsys.readouterr().out
    assert "needs the VM lab" in out and "real disks" in out
    m6 = next(m for m in ll.load_modules() if m["number"] == 6)
    assert ll.ex_key(m6, m6["exercise"][0]) in ll.load_progress()["done"]


def test_start_12_says_how_to_build_the_rocky_machine(lab, tmp_path, capsys):
    """Module 12 needs rocky, built only on request: with server and client up but no rocky, the plain-terminal
    lesson stops and says how to build it — not "start the VMs"."""
    ll, calls, state = lab
    m12 = next(m for m in MODS if m["id"] == "12-red-hat-family")
    (tmp_path / "modules" / "12.toml").write_bytes(open(m12["_file"], "rb").read())
    orig = ll.run_on
    ll.run_on = lambda vm, s, cfg=None, timeout=60: (255, "") if vm == "rocky" else orig(vm, s, cfg, timeout)
    try:
        assert ll.cli_start("12") == 1
    finally:
        ll.run_on = orig
    out = capsys.readouterr().out
    assert "rocky machine isn't answering" in out and "./lab-up.sh rocky" in out
