# --- 👀 WATCHING THE LESSON: hints when the learner goes off track (the app and the plain terminal share this) ---
# Three senses, all hints only: none ticks anything off, blocks anything or changes the VMs' state.
#   1. Mistake watchers  ([[exercise.watch]] with run = …): a small check on the VM for a known wrong turn
#      (exit 0 = the mistake is there); its hint shows while it's there.
#   2. The command log   (/etc/profile.d/ll101-watch.sh on each VM): each command typed in an interactive shell
#      is noted (time, user, folder, exit code, command). General rules (command not found, needs sudo, wrong VM)
#      and the module's own ([[exercise.watch]] with typed = 'regex') turn it into hints.
#   3. Step hints        (hint = … on an [[exercise.check]]): shown for the first check still failing, once the
#      learner has been on the exercise a while or the checks before it pass.

WATCH_LOG = "/var/log/ll101/commands.log"
WATCH_HOOK_PATH = "/etc/profile.d/ll101-watch.sh"
# Bash only, interactive shells only. history 1 gives the command just run; its number tells a new command from a
# plain Enter. The first prompt of a shell notes nothing (history 1 is then the last command of an earlier session).
WATCH_HOOK = r'''# learn-linux-101: notes each command you type (time, user, folder, exit code, the command) in
# /var/log/ll101/commands.log, so the lesson can spot a wrong turn and give a hint. Only root can read that log.
# To stop it: delete this file and the line that mentions it at the end of /etc/bash.bashrc.
[ -n "${BASH_VERSION:-}" ] || return 0
case $- in *i*) ;; *) return 0 ;; esac
__ll101_user=$(id -un 2>/dev/null)
__ll101_note() {
    local rc=$? n line
    line=$(HISTTIMEFORMAT= builtin history 1 2>/dev/null)
    line=${line#"${line%%[![:space:]]*}"}
    n=${line%%[!0-9]*}
    line=${line#"$n"}; line=${line#"${line%%[![:space:]]*}"}
    if [ -n "$n" ] && [ "$n" != "${__ll101_last:-}" ]; then
        line=${line//$'\t'/ }; line=${line//$'\n'/ }
        [ -n "${__ll101_last:-}" ] && printf '%s\t%s\t%s\t%s\t%s\n' "${EPOCHSECONDS:-0}" "$__ll101_user" "$PWD" "$rc" \
            "$line" >> /var/log/ll101/commands.log 2>/dev/null
        __ll101_last=$n
    fi
    [ -n "${__ll101_last:-}" ] || __ll101_last=0
    return $rc
}
case ";${PROMPT_COMMAND:-};" in
    *";__ll101_note;"*) ;;
    *) PROMPT_COMMAND="__ll101_note${PROMPT_COMMAND:+;$PROMPT_COMMAND}" ;;
esac
'''
# Run as root on each VM when a lesson starts (safe to run again). /etc/bash.bashrc covers shells that aren't
# login shells (su without -); on Rocky/Alma /etc/bashrc already reads /etc/profile.d for those.
WATCH_INSTALL = ("install -d -m 0755 /var/log/ll101\n"
                 f"[ -e {WATCH_LOG} ] || install -m 0622 /dev/null {WATCH_LOG}\n"
                 f"cat > {WATCH_HOOK_PATH}.new <<'LL101_WATCH_EOF'\n{WATCH_HOOK}LL101_WATCH_EOF\n"
                 f"chmod 0644 {WATCH_HOOK_PATH}.new && mv -f {WATCH_HOOK_PATH}.new {WATCH_HOOK_PATH}\n"
                 "if [ -f /etc/bash.bashrc ] && ! grep -q ll101-watch /etc/bash.bashrc; then\n"
                 f"    echo '[ -r {WATCH_HOOK_PATH} ] && . {WATCH_HOOK_PATH}   # learn-linux-101' >> /etc/bash.bashrc\n"
                 "fi\n")

# Commands that change the system: run by a normal user without sudo, a failure most likely means "needs root".
ROOT_CMDS = {"useradd", "adduser", "usermod", "userdel", "deluser", "groupadd", "groupdel", "groupmod", "gpasswd",
             "chpasswd", "chage", "visudo", "mount", "umount", "ufw", "firewall-cmd", "fdisk", "parted", "mkswap",
             "swapon", "swapoff", "pvcreate", "vgcreate", "lvcreate", "lvextend", "zpool", "zfs", "netplan",
             "hostnamectl", "reboot", "shutdown", "dnf", "yum"}
ROOT_SUBCMDS = {"apt": {"install", "remove", "purge", "update", "upgrade", "full-upgrade", "autoremove"},
                "apt-get": {"install", "remove", "purge", "update", "upgrade", "dist-upgrade", "autoremove"},
                "systemctl": {"start", "stop", "restart", "reload", "enable", "disable", "mask", "unmask",
                              "daemon-reload", "edit"},
                "apt-mark": {"hold", "unhold"}, "dpkg": {"-i", "--install", "-r", "--remove", "-P", "--purge"}}
SYSTEM_PATHS = ("/etc/", "/srv/", "/usr/", "/opt/", "/var/", "/root/", "/boot/")
WRITE_CMDS = {"nano", "vim", "vi", "tee", "cp", "mv", "rm", "mkdir", "rmdir", "touch", "chmod", "chown", "chgrp", "ln"}
# Commands that start a session: their exit code is the last command's INSIDE that session (su returns what
# maria's last command returned), so it says nothing about the command itself.
SESSION_CMDS = {"su", "bash", "sh", "zsh", "dash", "ssh", "tmux", "screen", "exec", "newgrp", "sg", "login"}
# Which hints win when there are more than fit: the module's own first, typos last.
P_MODULE, P_WRONG_VM, P_ROOT, P_RUN, P_TYPO = 0, 1, 2, 3, 4
MAX_HINTS = 3
HINT_SECONDS = 180                 # a hint from the command log shows this long after its command
STEP_HINT_AFTER = 90               # a step hint shows after this many seconds on the exercise (sooner if a check passes)


def parse_cmdlog(text: str) -> list[dict]:
    """Lines of the command log → [{t, user, cwd, rc, cmd}] (a damaged line is skipped)."""
    out = []
    for line in text.splitlines():
        p = line.split("\t", 4)
        if len(p) == 5 and p[3].lstrip("-").isdigit() and p[4].strip():
            out.append({"t": int(p[0]) if p[0].isdigit() else 0, "user": p[1], "cwd": p[2], "rc": int(p[3]),
                        "cmd": p[4].strip()})
    return out


def _words(cmd: str) -> list[str]:
    try:
        w = shlex.split(cmd, comments=True)
    except ValueError:              # an unfinished quote: good enough for a hint
        w = cmd.split()
    while w and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w[0]):      # VAR=value before the command
        w = w[1:]
    return w


def general_hints(entry: dict, vm: str, e: dict) -> list[str]:
    """The rules every module gets, for one noted command on one VM."""
    return [h for _p, h in general_hints_ranked(entry, vm, e)]


def general_hints_ranked(entry: dict, vm: str, e: dict) -> list[tuple[int, str]]:
    w = _words(entry["cmd"])
    if not w:
        return []
    out, rc, cmd = [], entry["rc"], w[0]
    where = e.get("where", "")
    if where in ALL_VMS and vm != where:
        out.append((P_WRONG_VM, f"You typed “{short(entry['cmd'], 40)}” on the {vm}, but this exercise is on the {where}. "
                   f"Use a terminal on the {where} (its prompt says @{where})."))
    if cmd in SESSION_CMDS or (cmd == "sudo" and len(w) > 1 and (w[1] in ("-i", "-s", "su") or w[1] in SESSION_CMDS)):
        return out                        # its exit code is the session's last command's
    if rc == 127:
        out.append((P_TYPO, f"“{short(cmd, 30)}: command not found”: check the spelling. Linux cares about capitals, "
                   "so ls and LS are different. (Or the program isn't installed yet.)"))
    elif rc == 126:
        out.append((P_RUN, f"“{short(cmd, 30)}” was found but can't be run. A script needs the x permission first "
                   "(chmod +x), and ./ in front to run it from this folder."))
    elif rc != 0 and entry["user"] != "root" and cmd != "sudo":
        sub = next((a for a in w[1:] if not a.startswith("-") or cmd == "dpkg"), "")
        needs_root = cmd in ROOT_CMDS or sub in ROOT_SUBCMDS.get(cmd, ()) or \
            (cmd in WRITE_CMDS and any(a.startswith(SYSTEM_PATHS) for a in w[1:]))
        if needs_root:
            out.append((P_ROOT, f"“{short(entry['cmd'], 40)}” failed: changing the system needs root. "
                       f"Run it again with sudo in front:  sudo {short(entry['cmd'], 50)}"))
        elif cmd in WRITE_CMDS and entry["user"] != "root" and not _own_place(entry["cwd"], entry["user"]) and \
                any(not a.startswith(("-", "/", "~")) for a in w[1:]):
            out.append((P_ROOT, f"“{short(entry['cmd'], 40)}” failed: you're in {entry['cwd']}, which isn't yours. "
                       "Check the prompt; cd on its own takes you home."))
    return out


def _own_place(cwd: str, user: str) -> bool:
    """A folder a normal user can usually write in: their home or /tmp."""
    home = "/root" if user == "root" else f"/home/{user}"
    return cwd == home or cwd.startswith((home + "/", "/tmp", "/var/tmp"))


def typed_hints(entry: dict, vm: str, e: dict) -> list[str]:
    """The module's own rules for this exercise: [[exercise.watch]] with typed = 'regex'. Optional: vm, user (a
    regex the user name must match), failed = true (only when the command failed)."""
    out = []
    for w in e.get("watch", []):
        if w.get("typed") and w.get("vm", vm) == vm and (not w.get("failed") or entry["rc"] != 0):
            try:
                if (not w.get("user") or re.fullmatch(w["user"], entry["user"])) and re.search(w["typed"], entry["cmd"]):
                    out.append(fill(w["says"]))
            except re.error:
                pass
    return out


def watch_script(e: dict, vm: str, offset: int | None) -> str:
    """One script per VM and tick: the new lines of the command log, then each mistake watcher's exit code.
    Each watcher runs from its own file, with no input and a time limit, so one can't spoil the others."""
    lines = [f"awk -v o={int(offset or 0)} 'NR>o {{print \"C\\t\" $0}} END {{print \"L \" NR}}' {WATCH_LOG} "
             "2>/dev/null || echo 'L 0'"]
    for i, w in enumerate(e.get("watch", [])):
        if w.get("run") and w.get("vm", "server") == vm:
            b64 = base64.b64encode(fill(w["run"]).encode()).decode()
            lines.append(f"t=$(mktemp); echo {b64} | base64 -d > \"$t\"; timeout 15 bash \"$t\" </dev/null "
                         f">/dev/null 2>&1; echo \"W {i} $?\"; rm -f \"$t\"")
    return "\n".join(lines) + "\n"


def parse_watch_output(out: str) -> tuple[int | None, list[dict], dict[int, int]]:
    """→ (lines in the log now, new log entries, {watcher index: exit code})."""
    count, entries, rcs = None, [], {}
    for line in out.splitlines():
        if line.startswith("L ") and line[2:].strip().isdigit():
            count = int(line[2:])
        elif line.startswith("W "):
            p = line.split()
            if len(p) == 3 and p[1].isdigit() and p[2].lstrip("-").isdigit():
                rcs[int(p[1])] = int(p[2])
        elif line.startswith("C\t"):
            entries += parse_cmdlog(line[2:])
    return count, entries, rcs


class LessonWatch:
    """What the lesson has seen on one exercise: where it is in each VM's log, and the hints still showing."""

    def __init__(self, key: str = ""):
        self.key = key
        self.opened = time.time()
        self.offsets: dict[str, int | None] = {}
        self.recent: dict[str, tuple[int, float]] = {}   # hint → (priority, when its command was seen)
        self.mistakes: list[str] = []            # hints of the mistake watchers that fire right now
        self.mistakes_on: dict[str, list[str]] = {}   # …per VM: a VM that doesn't answer keeps its last ones
        self.installed: set[str] = set()

    def vms(self, e: dict) -> list[str]:
        named = [v for v in ALL_VMS if v in e.get("where", "")] or ["server"]   # rocky only when named
        return list(dict.fromkeys(named + [w.get("vm", "server") for w in e.get("watch", []) if w.get("run")]
                                  + list(VMS)))   # every VM's log: a command on the wrong one is worth a hint

    def poll(self, e: dict, run) -> None:
        """One tick (in a worker thread). run(vm, script, timeout) → (exit code, output), like run_on."""
        for vm in self.vms(e):
            if vm not in self.installed:
                if run(vm, WATCH_INSTALL, 30)[0] == 0:
                    self.installed.add(vm)
            rc, out = run(vm, watch_script(e, vm, self.offsets.get(vm)), 60)
            if rc in (124, 255):
                continue                          # couldn't look: nothing is concluded, nothing cleared
            count, entries, rcs = parse_watch_output(out)
            first = self.offsets.get(vm) is None
            if count is not None:                 # emptied (a rebuilt VM): read it from the top next time
                self.offsets[vm] = 0 if count < (self.offsets.get(vm) or 0) else count
            if not first:                         # only commands typed since the exercise was opened
                for entry in entries:
                    for prio, h in general_hints_ranked(entry, vm, e) + [(P_MODULE, h) for h in typed_hints(entry, vm, e)]:
                        self.recent[h] = (prio, time.time())
            self.mistakes_on[vm] = [fill(e["watch"][i]["says"]) for i, r in sorted(rcs.items()) if r == 0]
        self.mistakes = list(dict.fromkeys(h for v in self.vms(e) for h in self.mistakes_on.get(v, [])))

    def hints(self, e: dict, results: list[tuple[bool, str]], now: float | None = None) -> list[str]:
        """What to show under the checks: mistakes first, then the most useful of the recent command hints (the
        module's own, wrong VM, needs sudo, then typos; newest first within each), then a step hint."""
        now = now or time.time()
        self.recent = {h: pt for h, pt in self.recent.items() if now - pt[1] < HINT_SECONDS}
        typed = [h for h, _pt in sorted(self.recent.items(), key=lambda x: (x[1][0], -x[1][1]))][:MAX_HINTS]
        out = self.mistakes + [h for h in typed if h not in self.mistakes]
        step = step_hint(e, results, now - self.opened)
        if step and step not in out:
            out.append(step)
        return out


def step_hint(e: dict, results: list[tuple[bool, str]], seconds_open: float) -> str | None:
    """The hint of the first check still failing — once a check before it passes, or after a while."""
    if not results or all(ok for ok, _s in results):
        return None
    ok_by_says = {s: ok for ok, s in results}
    any_ok = any(ok for ok, _s in results)
    for c in e.get("check", []):
        if not ok_by_says.get(fill(c["says"]), False):
            if c.get("hint") and (any_ok or seconds_open >= STEP_HINT_AFTER):
                return fill(c["hint"])
            return None
    return None


START_VMS_HOW = "Start the lab's VMs: 🖥 Lab VMs › ▶▶ Start both."
START_VMS = "The VMs aren't answering. " + START_VMS_HOW


def extra_machine(e: dict | None) -> str:
    """The extra machine an exercise is done on (Module 12's rocky), or ''."""
    return next((v for v in EXTRA_VMS if v in (e or {}).get("where", "")), "")


def EXTRA_HOW(vm: str) -> str:
    return (f"Module 12 has a machine of its own. Build it (or start it) in a terminal on your own computer:  "
            f"cd {fill('{lab_dir}')} && ./lab-up.sh {vm}")


def not_answering(e: dict, start: str) -> str:
    """What to say when the checks can't reach a VM. Off → how to start it (start: the app's or the CLI's way).
    Running but silent → the learner may have locked SSH out (a firewall, sshd's settings): the exercise's own
    `unreachable` text says how to get back in. libvirt not answering → the old advice."""
    x = extra_machine(e)
    if x and vm_info(x)["state"] != "running":     # Module 12's machine isn't built or is off
        return f"The {x} machine isn't {'running' if vm_info(x)['exists'] else 'built yet'}. {EXTRA_HOW(x)}"
    if lab_kind() == "container":    # checks use podman exec, not SSH: silent means a container isn't running
        off = [vm for vm in VMS if ct_info(vm)["state"] != "running"]
        return (f"The {' and '.join(off) or 'lab'} container{'s' if len(off) != 1 else ''} "
                f"{'are' if len(off) != 1 else 'is'}n't running. {start}")
    states = {}
    for vm in VMS:
        rc, out = virsh("domstate", dom(vm), timeout=15)
        if rc != 0:
            return f"The VMs aren't answering. {start}"
        states[vm] = out.strip().splitlines()[0] if out.strip() else ""
    off = [vm for vm, s in states.items() if s != "running"]
    if off:
        return f"The {' and '.join(off)} VM{'s' if len(off) > 1 else ''} isn't running. {start}".replace(
            "VMs isn't", "VMs aren't")
    return "The VMs are running, but SSH doesn't answer. " + (fill(e["unreachable"]) if e.get("unreachable") else
                                                              "If one is restarting, give it a minute.")
