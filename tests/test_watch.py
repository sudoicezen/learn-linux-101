"""👀 Watching the lesson: the command-log hook (in a real interactive bash), the hint rules, mistake watchers and
step hints — shared by the app and the plain-terminal lesson."""
import os
import re
import subprocess

import pytest
from conftest import LL, MODS


def entry(cmd, rc=0, user="lab", cwd="/home/lab"):
    return {"t": 0, "user": user, "cwd": cwd, "rc": rc, "cmd": cmd}


SERVER_EX = {"id": "x", "where": "server", "check": []}


def test_hook_notes_each_typed_command_in_a_real_interactive_bash(tmp_path):
    """Exit codes and folders are right; a plain Enter, and the history of an earlier session, note nothing; tabs
    and newlines can't break the log's columns; it never changes $? for the learner."""
    log = tmp_path / "commands.log"
    (tmp_path / "hook.sh").write_text(LL.WATCH_HOOK.replace(LL.WATCH_LOG, str(log)))
    (tmp_path / ".bash_history").write_text("echo from-an-earlier-session\n")
    script = "ls /nonexistent-ll101\n\n\nnot-a-command-ll101\ncd /tmp\nfalse\necho rc=$?\nfor i in 1 2; do\n:\ndone\nexit\n"
    r = subprocess.run(["bash", "--noprofile", "--rcfile", str(tmp_path / "hook.sh"), "-i"], input=script,
                       text=True, capture_output=True, timeout=30,
                       env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "TERM": "dumb"})
    assert "rc=1" in r.stdout + r.stderr, "the hook keeps $? as it was"
    got = LL.parse_cmdlog(log.read_text())
    assert [(e["cmd"], e["rc"]) for e in got][:4] == [("ls /nonexistent-ll101", 2), ("not-a-command-ll101", 127),
                                                       ("cd /tmp", 0), ("false", 1)]
    me = subprocess.run(["id", "-un"], capture_output=True, text=True).stdout.strip()
    assert got[2]["cwd"] == "/tmp" and {e["user"] for e in got} == {me}
    assert not any("earlier-session" in e["cmd"] for e in got)
    assert any(e["cmd"].startswith("for i in 1 2; do") for e in got), "a command over several lines is one line"
    assert all(len(line.split("\t")) == 5 for line in log.read_text().splitlines())


def test_hook_does_nothing_in_scripts_or_other_shells(tmp_path):
    log = tmp_path / "commands.log"
    hook = tmp_path / "hook.sh"
    hook.write_text(LL.WATCH_HOOK.replace(LL.WATCH_LOG, str(log)))
    subprocess.run(["bash", "-c", f". {hook}; ls /; false"], capture_output=True)            # not interactive
    subprocess.run(["sh", "-c", f". {hook}; true"], capture_output=True)                      # dash: no bash
    assert not log.exists()


def test_install_script_is_valid_and_safe_twice():
    assert subprocess.run(["bash", "-n"], input=LL.WATCH_INSTALL, text=True).returncode == 0
    assert LL.fill(LL.WATCH_INSTALL) == LL.WATCH_INSTALL, "nothing in it looks like a placeholder"
    assert "grep -q ll101-watch /etc/bash.bashrc" in LL.WATCH_INSTALL and "[ -e /var/log/ll101" in LL.WATCH_INSTALL
    assert "0622" in LL.WATCH_INSTALL, "anyone may add to the log, only root may read it"


@pytest.mark.parametrize("cmd, rc, user, vm, want", [
    ("useradd maria", 1, "lab", "server", "needs root"),
    ("apt install nginx", 100, "lab", "server", "needs root"),
    ("systemctl restart nginx", 1, "lab", "server", "needs root"),
    ("nano /etc/hosts", 1, "lab", "server", "needs root"),
    ("FOO=1 usermod -aG team sam", 6, "lab", "server", "needs root"),
    ("Ls", 127, "lab", "server", "not found"),
    ("./hello.sh", 126, "lab", "server", "x permission"),
    ("ls", 0, "lab", "client", "on the client"),
])
def test_general_hints(cmd, rc, user, vm, want):
    hints = LL.general_hints(entry(cmd, rc, user), vm, SERVER_EX)
    assert any(want in h for h in hints), hints


@pytest.mark.parametrize("cmd, rc, user, vm", [
    ("useradd maria", 0, "lab", "server"),              # worked
    ("useradd maria", 9, "root", "server"),             # root: not about sudo
    ("sudo useradd maria", 9, "lab", "server"),         # already sudo
    ("apt search nginx", 1, "lab", "server"),           # doesn't need root
    ("systemctl status nginx", 3, "lab", "server"),     # doesn't need root
    ("cat /etc/shadow", 1, "lab", "server"),            # reading: the lesson shows this on purpose
    ("ls", 0, "lab", "server"),
    ("", 0, "lab", "server"),
    ("su maria", 127, "lab", "server"),                 # the exit code of maria's last command, not of su
    ("su - sam", 1, "lab", "server"),
    ("sudo -i", 1, "lab", "server"),
    ("bash", 2, "lab", "server"),
    ("mkdir practice", 1, "lab", "server"),             # in its home (cwd /home/lab): another reason
])
def test_general_hints_stay_quiet(cmd, rc, user, vm):
    assert LL.general_hints(entry(cmd, rc, user), vm, SERVER_EX) == []


def test_folder_that_isnt_yours():
    hints = LL.general_hints(entry("mkdir practice", 1, "lab", "/"), "server", SERVER_EX)
    assert any("you're in /, which isn't yours" in h for h in hints), hints
    assert LL.general_hints(entry("mkdir practice", 1, "lab", "/home/lab/x"), "server", SERVER_EX) == []
    assert LL.general_hints(entry("mkdir /home/lab/x", 1, "lab", "/"), "server", SERVER_EX) == []   # absolute


def test_wrong_vm_hint_only_when_the_exercise_names_one_vm():
    both = {"where": "server, then client"}
    assert LL.general_hints(entry("curl http://server"), "client", both) == []


def test_typed_watchers_user_and_failed():
    e = {"watch": [{"typed": r"^hello\.sh", "failed": True, "says": "./ first"},
                   {"typed": r"^sudo usermod", "user": "maria|sam", "says": "exit first"}]}
    assert LL.typed_hints(entry("hello.sh", 127), "server", e) == ["./ first"]
    assert LL.typed_hints(entry("hello.sh", 0), "server", e) == []
    assert LL.typed_hints(entry("sudo usermod -aG team sam", 1, "sam"), "server", e) == ["exit first"]
    assert LL.typed_hints(entry("sudo usermod -aG team sam", 1, "lab"), "server", e) == []
    assert LL.typed_hints(entry("sudo usermod -aG team sam", 1, "samuel"), "server", e) == [], "whole name"


def test_typed_watchers_and_bad_regex():
    e = {"watch": [{"typed": r"chmod\s+777", "says": "777 lets everyone change it"},
                   {"typed": r"usermod\s+-G\b", "says": "-G without -a", "vm": "server"},
                   {"typed": "([", "says": "broken regex is ignored"}]}
    assert LL.typed_hints(entry("chmod 777 /tmp/secret.txt"), "server", e) == ["777 lets everyone change it"]
    assert LL.typed_hints(entry("sudo usermod -G team maria"), "server", e) == ["-G without -a"]
    assert LL.typed_hints(entry("sudo usermod -G team maria"), "client", e) == []


def test_watch_script_and_output_round_trip(tmp_path):
    """The script really runs: log lines after the offset, the count, each watcher's exit code."""
    e = {"watch": [{"vm": "server", "run": "exit 0", "says": "fires"},
                   {"vm": "server", "run": "read x; exit 3", "says": "no input, so it can't hang"},
                   {"vm": "client", "run": "exit 0", "says": "other VM: not in this script"},
                   {"typed": "x", "says": "typed: not a script"}]}
    log = tmp_path / "log"
    log.write_text("1\tlab\t/\t0\tls\n2\tlab\t/\t127\tLs\n3\tlab\t/tmp\t0\tcd /tmp\n")
    script = LL.watch_script(e, "server", 1).replace(LL.WATCH_LOG, str(log))
    out = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=60).stdout
    count, entries, rcs = LL.parse_watch_output(out)
    assert count == 3 and [x["cmd"] for x in entries] == ["Ls", "cd /tmp"] and rcs == {0: 0, 1: 3}
    none = subprocess.run(["bash", "-c", LL.watch_script({}, "server", None).replace(LL.WATCH_LOG, str(tmp_path / "no"))],
                          capture_output=True, text=True).stdout
    assert LL.parse_watch_output(none) == (0, [], {})


class FakeVMs:
    """run(vm, script, t) for LessonWatch: each VM has a command log (list) and watcher results."""

    def __init__(self):
        self.log = {"server": [], "client": []}
        self.fire = set()                   # watcher indexes that find their mistake
        self.down = set()
        self.ran = []

    def run(self, vm, script, timeout):
        self.ran.append((vm, script))
        if vm in self.down:
            return 255, ""
        if script == LL.WATCH_INSTALL:
            return 0, ""
        off = int(script.split("-v o=")[1].split()[0])
        out = [f"C\t{x}" for x in self.log[vm][off:]] + [f"L {len(self.log[vm])}"]
        for line in script.splitlines()[1:]:
            i = int(line.split('echo "W ')[1].split()[0])
            out.append(f"W {i} {0 if i in self.fire else 1}")
        return 0, "\n".join(out)


def test_lesson_watch_hints_only_for_commands_since_the_exercise_opened():
    vms = FakeVMs()
    vms.log["server"] = ["1\tlab\t/\t127\tLs"]                       # typed before: no hint
    w = LL.LessonWatch()
    w.poll(SERVER_EX, vms.run)
    assert w.hints(SERVER_EX, []) == []
    vms.log["server"].append("2\tlab\t/\t1\tuseradd maria")
    vms.log["client"].append("3\tlab\t/\t0\tls")
    w.poll(SERVER_EX, vms.run)
    hints = w.hints(SERVER_EX, [])
    assert any("sudo" in h for h in hints) and any("on the client" in h for h in hints)
    assert not any("command not found" in h for h in hints)
    assert all(LL.WATCH_INSTALL in s for v, s in vms.ran[:1]), "installed once, first"
    assert sum(s == LL.WATCH_INSTALL for _v, s in vms.ran) == 2, "once per VM, not every tick"


def test_lesson_watch_hints_expire_and_newest_come_first():
    vms = FakeVMs()
    w = LL.LessonWatch()
    w.poll(SERVER_EX, vms.run)
    vms.log["server"] += ["1\tlab\t/\t127\tfoo", "2\tlab\t/\t1\tuseradd x"]
    w.poll(SERVER_EX, vms.run)
    now = LL.time.time()
    assert "sudo" in w.hints(SERVER_EX, [], now)[0]
    assert w.hints(SERVER_EX, [], now + LL.HINT_SECONDS + 1) == []


def test_lesson_watch_mistake_watchers_show_while_the_mistake_is_there():
    e = {"where": "server", "check": [], "watch": [{"vm": "server", "run": "x", "says": "777 is too open"}]}
    vms = FakeVMs()
    w = LL.LessonWatch()
    vms.fire = {0}
    w.poll(e, vms.run)
    assert w.hints(e, []) == ["777 is too open"]
    vms.fire = set()
    w.poll(e, vms.run)
    assert w.hints(e, []) == []


def test_lesson_watch_no_answer_concludes_nothing():
    e = {"where": "server", "check": [], "watch": [{"vm": "server", "run": "x", "says": "mistake"}]}
    vms = FakeVMs()
    w = LL.LessonWatch()
    vms.fire = {0}
    w.poll(e, vms.run)
    vms.down = {"server"}
    w.poll(e, vms.run)
    assert w.hints(e, []) == ["mistake"], "no answer: the last thing seen stays, nothing is cleared"
    vms.down = set()
    vms.log["server"] = ["1\tlab\t/\t0\tls"] * 5            # five commands seen…
    w.poll(e, vms.run)
    vms.log["server"] = ["1\tlab\t/home/lab\t127\tLs"]   # …then emptied (VM rebuilt), and one new command
    w.poll(e, vms.run)
    w.poll(e, vms.run)
    assert any("command not found" in h for h in w.hints(e, [])), "commands after the emptying aren't lost"


def test_step_hint():
    e = {"check": [{"says": "a", "hint": "do a"}, {"says": "b", "hint": "do b"}, {"says": "c"}]}
    assert LL.step_hint(e, [(False, "a"), (False, "b"), (False, "c")], 10) is None        # too soon
    assert LL.step_hint(e, [(False, "a"), (False, "b"), (False, "c")], 100) == "do a"     # stuck a while
    assert LL.step_hint(e, [(True, "a"), (False, "b"), (False, "c")], 10) == "do b"       # progress: the next one
    assert LL.step_hint(e, [(True, "a"), (True, "b"), (False, "c")], 999) is None         # c has no hint
    assert LL.step_hint(e, [(True, "a"), (True, "b"), (True, "c")], 999) is None


def test_every_module_watch_is_well_formed():
    """[[exercise.watch]]: says, and run (+ vm) or typed (a valid regex). Every watcher has an example of its
    mistake: a typed one must match its example (and the user/failed filters must let it through); a run one's
    example and example_undo are valid bash (tools/check_the_checks.py runs them on the real VMs)."""
    for m in MODS:
        for e in m["exercise"]:
            for w in e.get("watch", []):
                where = (m["id"], e["id"], w.get("says", "")[:40])
                assert w.get("says") and bool(w.get("run")) != bool(w.get("typed")), where
                assert w.get("example"), (where, "every watcher needs an example of its mistake")
                assert w.get("vm", "server") in LL.module_vms(m), where
                if w.get("typed"):
                    user = (w.get("user") or "lab").split("|")[0]
                    hit = LL.typed_hints(entry(w["example"], 1, user), w.get("vm", "server"), {"watch": [w]})
                    assert hit == [LL.fill(w["says"])], (where, "the typed rule doesn't match its own example")
                else:
                    assert w.get("example_undo"), where
                    for k in ("run", "example", "example_undo"):
                        assert subprocess.run(["bash", "-n"], input=LL.fill(w[k]), text=True).returncode == 0, where


def _lesson_commands(e: dict) -> list[tuple[str, str]]:
    """(vm, command) for what an exercise tells the learner to type: the steps' lines indented 8 spaces, and the
    solution. The VM follows the "── On: client" headings (and "# client" lines in the solution)."""
    out = []
    for text, cmd_line in ((e.get("steps", ""), lambda ln: re.match(r" {8}\S", ln)),
                           (e.get("solution", ""), lambda ln: ln.strip() and not ln.lstrip().startswith("#"))):
        vm = "client" if e.get("where", "").startswith("client") else "server"
        for ln in text.splitlines():
            head = re.match(r"\s*(?:── On:|#)\s*(server|client)\b", ln)
            if head:
                vm = head.group(1)
            elif cmd_line(ln):
                out.append((vm, LL.fill(ln.split(" #")[0].strip())))
    return out


def test_no_typed_rule_fires_on_what_the_lesson_says_to_type():
    """A typed rule that matches the lesson's own command would scold a learner for doing it right. A failed=true
    rule may match it when it FAILED (it explains why: sudo swapon /swapfile fails without mkswap), never when it
    worked."""
    for m in MODS:
        for e in m["exercise"]:
            rules = [w for w in e.get("watch", []) if w.get("typed")]
            for vm, cmd in _lesson_commands(e) if rules else []:
                for w in rules:   # typed as lab, like the lesson (a user= rule is for someone else)
                    for rc in (0,) if w.get("failed") else (0, 1, 2):
                        hit = LL.typed_hints(entry(cmd, rc), vm, {"watch": [w]})
                        assert not hit, (m["id"], e["id"], vm, cmd, rc, w["typed"])


def test_the_most_useful_hints_win_when_there_are_too_many():
    """Seen on the real VMs (2026-12-20): three typos pushed "needs sudo" and the module's own hint out."""
    e = {"where": "server", "check": [], "watch": [{"typed": r"usermod\s+-G\b", "says": "-G without -a"}]}
    vms = FakeVMs()
    w = LL.LessonWatch()
    w.poll(e, vms.run)
    vms.log["server"] += ["1\tlab\t/\t1\tuseradd bob", "2\tlab\t/\t0\tsudo usermod -G team maria",
                          "3\tlab\t/\t127\tLs", "4\tlab\t/\t127\tPwd", "5\tlab\t/\t127\tCat x"]
    vms.log["client"] += ["6\tlab\t/\t0\tls"]
    w.poll(e, vms.run)
    hints = w.hints(e, [])
    assert len(hints) == LL.MAX_HINTS
    assert hints[0] == "-G without -a" and "on the client" in hints[1] and "sudo" in hints[2]


def test_damaged_log_lines_are_skipped_not_fatal():
    """Anyone may write to the log (it's 0622): a garbled line must not hide every other hint."""
    text = "1\tlab\t/\t0\tls\nrubbish\n2\tlab\t/\tx\tcd\n3\tlab\t/\t1\t   \n4\tlab\t/\t-1\tpwd\n\t\t\t\t\n"
    assert [e["cmd"] for e in LL.parse_cmdlog(text)] == ["ls", "pwd"]


@pytest.mark.parametrize("states,want", [
    (None, "The VMs aren't answering. Start: X"),                      # libvirt doesn't answer: the old advice
    ({"server": "shut off", "client": "running"}, "The server VM isn't running. Start: X"),
    ({"server": "shut off", "client": "paused"}, "The server and client VMs aren't running. Start: X"),
    ({"server": "running", "client": "running"}, "The VMs are running, but SSH doesn't answer. Locked out?"),
])
def test_not_answering_says_whether_the_vms_are_off_or_locked_out(monkeypatch, states, want):
    """Seen while writing Module 7's hints: a learner who switches ufw on before allowing SSH was told to "start
    the VMs" — they were running; the firewall shut the door. Off → start them; running → the exercise's own words."""
    def virsh(*a, timeout=30):
        if states is None:
            return 1, "error: failed to connect to the hypervisor"
        return 0, states[a[1].removeprefix("ll-")] + "\n"
    monkeypatch.setattr(LL, "virsh", virsh)
    assert LL.not_answering({"unreachable": "Locked out?"}, "Start: X") == want
    if states and set(states.values()) == {"running"}:
        assert "give it a minute" in LL.not_answering({}, "Start: X")


def test_not_answering_says_how_to_build_module_12s_machine(monkeypatch):
    """rocky is built only when the learner asks: an exercise on it says how (lab-up.sh rocky, in the lab's folder)
    when it isn't built or is off — not "start the VMs", which never builds it."""
    info = {"exists": False, "state": "not built"}
    monkeypatch.setattr(LL, "vm_info", lambda vm, cfg=None: dict(info, vm=vm))
    msg = LL.not_answering({"where": "rocky"}, "Start: X")
    assert "isn't built yet" in msg and "./lab-up.sh rocky" in msg and "Start: X" not in msg
    info.update(exists=True, state="shut off")
    assert "isn't running" in LL.not_answering({"where": "rocky, then client"}, "Start: X")
    assert LL.extra_machine({"where": "server, then client"}) == ""
