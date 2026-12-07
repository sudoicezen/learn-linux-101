"""Tests that need no VMs: the module files, the generated scripts, the guide's flow — and the module checks
run for real against this machine's Linux (in CI: an Ubuntu runner with passwordless sudo)."""
import importlib.util
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("ll", ROOT / "learn-linux-101.py")
LL = importlib.util.module_from_spec(spec)
spec.loader.exec_module(LL)
MODS = LL.load_modules()


def bash_ok(script: str) -> bool:
    return subprocess.run(["bash", "-n"], input=script, text=True, capture_output=True).returncode == 0


def test_modules_load_and_are_valid():
    assert MODS, "no modules found"
    assert [m["number"] for m in MODS] == sorted(m["number"] for m in MODS)
    for m in MODS:
        assert LL.module_problems(m) == [], m["id"]
        assert m["exercise"][-1].get("kind") == "breakfix", f"{m['id']} ends with a break-fix"
        assert m.get("catchup"), f"{m['id']} has a catch-up, so the next module can be started directly"


@pytest.mark.parametrize("m", MODS, ids=lambda m: m["id"])
def test_every_snippet_is_valid_bash_and_text_is_filled(m):
    for e in m["exercise"]:
        for c in e.get("check", []):
            assert bash_ok(LL.fill(c["run"])), (e["id"], c["run"])
        for k in ("break", "undo"):
            for vm, s in (e.get(k) or {}).items():
                assert vm in LL.VMS and bash_ok(LL.fill(s)), (e["id"], k)
        for k in ("intro", "steps", "hint", "solution", "done"):
            t = LL.fill(e.get(k, ""))
            assert "{server_ip}" not in t and "{client_ip}" not in t and "{password}" not in t
    for vm, s in m["catchup"].items():
        assert vm in LL.VMS and bash_ok(LL.fill(s))


@pytest.mark.parametrize("kind,where", [("dir", "/var/lib/libvirt/images/ll101"), ("zvol", "tank/ll101"),
                                         ("btrfs", "/data/ll101-vms")])
def test_lab_scripts(kind, where):
    files = LL.lab_files(kind, where)
    for name, text in files.items():
        if name.endswith(".sh"):
            assert bash_ok(text), name
    up = files["lab-up.sh"]
    assert "-C -" in up and "--speed-limit" in up and LL.PASSWORD in up and "@@" not in up
    assert "listen=127.0.0.1" in up and f"STORE_KIND={kind}" in up
    assert "%%PUBKEY%%" in files["user-data-server.yaml"] and "%%PW%%" in files["user-data-server.yaml"]
    assert 's|%%PUBKEY%%|$PUB|' in up and 's|%%PW%%|$PW|g' in up            # filled in when each VM is made


def test_guide_runs_a_module_to_the_end(tmp_path, monkeypatch, capsys):
    """The guide with fake VMs whose checks pass: every exercise is ticked, the module is marked done."""
    monkeypatch.setattr(LL, "CONFIG", tmp_path / "config.json")
    LL.save_cfg({"dir": str(tmp_path / "lab")})
    (tmp_path / "lab").mkdir()
    (tmp_path / "lab" / "id_lab").write_text("x")
    calls = []
    monkeypatch.setattr(LL, "run_on", lambda vm, s, cfg=None, timeout=60: (calls.append((vm, s)), (0, ""))[1])
    monkeypatch.setattr(LL, "open_terminal", lambda vm, d: False)
    monkeypatch.setattr("builtins.input", lambda *_a: "")
    assert LL.cmd_start(None) == 0
    prog = LL.load_progress()
    assert MODS[0]["id"] in prog["modules"]
    assert len(prog["done"]) == len(MODS[0]["exercise"])
    assert any(s == MODS[0]["exercise"][-1]["break"]["server"] for _vm, s in calls)     # it really broke something
    assert "done! 🎉" in capsys.readouterr().out


def test_storage_question_has_no_default(monkeypatch):
    answers = iter(["", "", "2"])
    monkeypatch.setattr("builtins.input", lambda *_a: next(answers))
    assert LL.choose("Where?", ["a", "b", "c"]) == 1                   # empty answers are refused


def _root_runner():
    if os.geteuid() == 0:
        return ["bash", "-s"]
    if shutil.which("sudo") and subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode == 0:
        return ["sudo", "bash", "-s"]
    return None


@pytest.mark.skipif(_root_runner() is None or not shutil.which("useradd"), reason="needs root on a real Linux")
def test_module1_checks_against_real_linux():
    """Module 1's catch-up (the users and permissions part) makes its checks pass; the break-fix breaks and the
    fix repairs — on this machine's real users, groups and permissions."""
    m = MODS[0]
    run = lambda s: subprocess.run(_root_runner(), input=LL.fill(s), text=True, capture_output=True).returncode
    ex = {e["id"]: e for e in m["exercise"]}
    cleanup = "userdel -r maria; userdel -r sam; groupdel team; rm -rf /srv/team /home/lab/practice; true"
    if run("id lab") != 0:
        run("useradd -m -s /bin/bash lab")
        cleanup += "; userdel -r lab"
    try:
        assert run(m["catchup"]["server"].split("hostnamectl")[0]) == 0
        for eid in ("around", "users", "groups", "perms", "shared", "breakfix"):
            for c in ex[eid]["check"]:
                assert run(c["run"]) == 0, (eid, c["says"])
        assert run(ex["breakfix"]["break"]["server"]) == 0
        assert run(ex["breakfix"]["check"][0]["run"]) != 0          # broken now
        assert run(ex["breakfix"]["undo"]["server"]) == 0
        assert run(ex["breakfix"]["check"][0]["run"]) == 0          # and fixed
    finally:
        run(cleanup)
