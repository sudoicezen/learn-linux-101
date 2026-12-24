"""The module files: their format, that every command is valid bash, and Module 1's checks against a real Linux."""
import os
import re
import shutil
import subprocess

import pytest
from conftest import LL, MODS, ROOT


def bash_ok(script: str) -> bool:
    return subprocess.run(["bash", "-n"], input=script, text=True, capture_output=True).returncode == 0


def test_modules_load_and_are_valid():
    problems = []
    mods = LL.load_modules([ROOT / "modules"], problems)
    assert mods and not problems, problems
    assert [m["number"] for m in mods] == sorted({m["number"] for m in mods}), "numbers are unique and in order"
    for m in mods:
        assert m["exercise"][-1].get("kind") == "breakfix", f"{m['id']} ends with a break-fix"
        assert m.get("catchup"), f"{m['id']} has a catch-up, so the next module can be started directly"
        assert m["id"].startswith(f"{m['number']:02d}-"), "id starts with the number"


def test_catalog_is_up_to_date():
    """modules/index.json is what tools/build.py writes (CI also runs build.py --check)."""
    r = subprocess.run(["python3", str(ROOT / "tools" / "build.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("m", MODS, ids=lambda m: m["id"])
def test_every_snippet_is_valid_bash_and_text_is_filled(m):
    for e in m["exercise"]:
        for c in e.get("check", []):
            assert bash_ok(LL.fill(c["run"])), (e["id"], c["run"])
        for k in ("break", "undo"):
            for vm, s in (e.get(k) or {}).items():
                assert vm in LL.module_vms(m) and bash_ok(LL.fill(s)), (e["id"], k)
        for k in ("intro", "steps", "hint", "solution", "done", "unreachable"):
            t = LL.fill(e.get(k, ""))
            assert not re.search(r"\{(server_ip|client_ip|rocky_ip|password|lab_dir)\}", t), (e["id"], k)
    for vm, s in m["catchup"].items():
        if vm == "order":                      # which VM's catch-up runs first
            assert all(v in LL.module_vms(m) for v in s)
            continue
        assert vm in LL.module_vms(m) and bash_ok(LL.fill(s))


@pytest.mark.parametrize("m", MODS, ids=lambda m: m["id"])
def test_every_step_has_its_command_on_a_line_of_its_own(m):
    """'  5.    sudo vgs' hides the command after the number, with nothing said about it (found by the lesson walk,
    tools/walk_lesson.py, which types the 8-space-indented lines): the idea first, then the command, indented."""
    for e in m["exercise"]:
        bad = re.findall(r"(?m)^ {0,3}\d+\. {3,}\S.*$", e.get("steps", ""))
        assert not bad, (e["id"], bad)


def test_the_walk_types_a_familys_note_only_on_that_family():
    """Commands under an "On Debian…" note are Debian's: walk_lesson types them on a Debian lab and skips them on
    Ubuntu (2026-12-22: Module 6's ZFS steps from contrib would fail on Ubuntu). The next step ends the note."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("walk_lesson", ROOT / "tools" / "walk_lesson.py")
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    steps = ("── On: server · as: lab ──\n\n  1. Tools:\n\n        sudo apt install a\n\n"
             "     On Debian, it's elsewhere:\n\n        sudo apt install b\n\n"
             "     (On Rocky/Alma: dnf.)\n\n        sudo dnf install c\n\n  2. Next:\n\n        ls\n")
    got = {f: [c for _, c, _ in w.commands(steps, "server", {}, "x", f)] for f in ("ubuntu", "debian", "rocky")}
    assert got["ubuntu"] == ["sudo apt install a", "ls"]
    assert got["debian"] == ["sudo apt install a", "sudo apt install b", "ls"]
    assert got["rocky"] == ["sudo apt install a", "sudo dnf install c", "ls"]
    assert [w.family_of(i) for i in ("ubuntu-26.04", "debian-13", "alma-9", "")] == ["ubuntu", "debian", "rocky", "ubuntu"]


def test_the_walk_treats_a_pipe_into_less_as_a_pager_and_drops_the_container_lines():
    """nginx -T | less: nginx's stderr lands on less's ':' prompt, so the walk didn't see a pager and typed the next
    commands into less (container walk, 2026-12-23). And Module 11's 📦 note: the health check without its ZFS line."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("walk_lesson", ROOT / "tools" / "walk_lesson.py")
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    assert w.Walk.fullscreen("sudo nginx -T | less")
    assert w.Walk.fullscreen("journalctl -u ssh |  more")
    assert not w.Walk.fullscreen("ls -l | grep less")
    m11 = next(m for m in MODS if m["number"] == 11)
    hc = next(e for e in m11["exercise"] if e["id"] == "healthcheck")
    files = [c for _, cmd, c in w.commands(hc["steps"], hc.get("where", "server"), w.LINES.get(11, {}), "healthcheck") if c]
    zfs = [x for c in files for x in c if any(d in x for d in w.CONTAINER_DROP[11])]
    assert zfs, "the ZFS line moved: update CONTAINER_DROP so the container walk still leaves it out"


def test_the_walk_flags_errors_the_lesson_never_mentions():
    """The Debian containers' "Could not resolve host" sat in a transcript while every check passed (2026-12-23):
    the walk now says so. An error the lesson itself announces (Module 1's Permission denied) is not flagged."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("walk_lesson", ROOT / "tools" / "walk_lesson.py")
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    out = ["curl: (6) Could not resolve host: shop.lab", "curl: (6) Could not resolve host: shop.lab",
           "-bash: ./hello.sh: Permission denied", "Welcome to the shop"]
    assert w.surprises(out, "→ Permission denied: it isn't runnable yet") == ["curl: (6) Could not resolve host: shop.lab"]
    assert w.surprises(out, "Could not resolve host shows when… Permission denied") == []


def test_checks_of_what_the_learner_does_by_name_run_as_lab():
    """curl http://server / getent hosts www as root passed while lab couldn't even read /etc/hosts (Debian
    containers, 2026-12-23). A check or watcher that looks up a lab name runs it as lab: runuser -u lab --."""
    pat = re.compile(r"^(curl -sk? --max-time 5 https?://(server|www|shop\.lab)|getent hosts (server|www|shop\.lab) )")
    bad = [(m["number"], e["id"], x["run"][:50]) for m in MODS for e in m["exercise"]
           for x in e.get("check", []) + e.get("watch", []) if "run" in x and pat.match(x["run"])]
    assert not bad, bad


def test_no_check_compares_two_command_outputs():
    """test "$(cmd A)" = "$(cmd B)" passes when both commands fail and print nothing — on a fresh VM, before the
    learner did anything (found by check_the_checks in Module 2's hard-link check, 2026-12-20). Use test A -ef B,
    or check that the files exist first."""
    pat = re.compile(r'"\$\([^)]*\)"\s*!?=\s*"\$\(')
    bad = [(m["id"], e["id"], c["run"][:60]) for m in MODS for e in m["exercise"] for c in e.get("check", [])
           if pat.search(c["run"])]
    assert not bad, bad


def _root_runner():
    if os.geteuid() == 0:
        return ["bash", "-s"]
    if shutil.which("sudo") and subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode == 0:
        return ["sudo", "bash", "-s"]
    return None


# Changes real users, groups and folders: only where that's wanted (CI's throw-away runner), never on your computer
# by accident. Set LL101_REAL_LINUX=1 to run it anyway.
@pytest.mark.skipif(_root_runner() is None or not shutil.which("useradd") or not (os.environ.get("CI") or
                    os.environ.get("LL101_REAL_LINUX")), reason="needs root on a throw-away Linux (CI)")
def test_module1_checks_against_real_linux():
    """Module 1's catch-up (the users and permissions part) makes its checks pass; the break-fix breaks and the
    fix repairs — on this machine's real users, groups and permissions."""
    m = MODS[0]
    run = lambda s: subprocess.run(_root_runner(), input=LL.fill(s), text=True, capture_output=True).returncode
    ex = {e["id"]: e for e in m["exercise"]}
    cleanup = "userdel -r maria; userdel -r sam; groupdel team; rm -rf /srv/team /home/lab/practice /tmp/secret.txt; true"
    if run("id lab") != 0:
        run("useradd -m -s /bin/bash lab")
        cleanup += "; userdel -r lab"
    try:
        assert run(m["catchup"]["server"].split("DEBIAN_FRONTEND")[0]) == 0
        for eid in ("around", "files", "help", "users", "groups", "perms", "shared", "breakfix"):
            for c in ex[eid]["check"]:
                assert run(c["run"]) == 0, (eid, c["says"])
        assert run(ex["breakfix"]["break"]["server"]) == 0
        assert run(ex["breakfix"]["check"][0]["run"]) != 0          # broken now
        assert run(ex["breakfix"]["undo"]["server"]) == 0
        assert run(ex["breakfix"]["check"][0]["run"]) == 0          # and fixed
    finally:
        run(cleanup)


@pytest.mark.parametrize("m", MODS, ids=lambda m: m["id"])
def test_a_modules_systems_are_ones_the_app_offers(m):
    """`systems` names images the lab can build (a typo would warn every learner); Ubuntu 24.04, the default, first."""
    systems = LL.module_systems(m)
    assert systems and all(s in LL.IMAGES for s in systems)
    assert systems[0] == "ubuntu-24.04"
