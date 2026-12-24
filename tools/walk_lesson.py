#!/usr/bin/env python3
"""Walk a module as a learner: type every command of the lesson's steps, in order, into a real terminal (tmux) on
the VM the step names — as lab, in one shell per VM, so cd, su - and exit carry over as they do for a person —
answer prompts the way the lesson says (passwords, Y, Enter through adduser's questions), press the keys the lesson
gives inside nano/less/man, and write down what the screen shows. After each exercise: its checks, and whether any
mistake watcher fired although the lesson was followed exactly.

check_the_checks.py proves the checks with the catch-up; this proves the LESSON TEXT: its commands work, in its
order, from where the learner stands. Read the transcript against the lesson's promises (→ lines).

Test bed only. Takes both VMs back to the save point `fresh`, catches up the modules before N, changes the VMs:
  python3 tools/walk_lesson.py N [--from EXERCISE_ID] [--out FILE]      (from the repo, with the lab built)
"""
import argparse
import re
import shlex
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_the_checks import load_app  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
# tmux runs as root; the shell in it is lab's LOGIN (su -l: PAM session, so umask 0002 as over SSH — runuser
# skips that and gives 0022, which made Module 1's -rwxrwxr-x look wrong).
T = "tmux -L ll101walk"

# Lines in steps that are drawings or placeholders, not commands — per module: line → None (skip) or what to type.
# A leading & = type it and don't wait for the prompt (it keeps running, like tail -f; AFTER stops it).
# A leading ! = run it in a SECOND terminal (a fresh login as lab), while the first one is busy.
LINES = {
    1: {"lab@server:~$": None, "getent group NAME          (NAME = the group ls -ld showed)": "getent group root"},
    2: {"sudo tail -f /var/log/nginx/access.log": "&sudo tail -f /var/log/nginx/access.log"},
    4: {"sudo journalctl -u nginx -f": "&sudo journalctl -u nginx -f",
        "sudo systemctl restart nginx": "!sudo systemctl restart nginx",
        # the unit file's lines are typed in vim (KEYS), not run
        **{x: None for x in ("[Unit]", "Description=The lab's little web app", "[Service]", "[Install]",
                             "ExecStart=/usr/bin/python3 -m http.server 8000 --bind 127.0.0.1 --directory /srv/app",
                             "DynamicUser=yes", "Restart=on-failure", "WantedBy=multi-user.target",
                             'add_header X-Lab "module4";')}},
    6: {x: None for x in (":r !lsblk -no UUID /dev/disk/by-id/virtio-spare-part1",
                          "UUID=…the uuid…  /data  ext4  defaults,nofail  0  2", "/swapfile  none  swap  sw  0  0",
                          "/dev/labvg/web  /srv/lvweb  ext4  defaults,nofail  0  2",
                          "LABEL=labbtr  /mnt/btr  btrfs  defaults,nofail  0  0")},
    7: {"{server_ip} server www": None, "sudo netplan try": "&sudo netplan try",
        **{x: None for x in ("network:", "version: 2", "ethernets:", "enp1s0:", "nameservers:",
                             "addresses: [1.1.1.1, 9.9.9.9]")}},
    8: {
        # the lesson's foreground sleep, then Ctrl+Z / fg / Ctrl+C (AFTER)
        "jobs:sleep 300": "&sleep 300", "jobs:fg": "&fg", "jobs:top": None,   # top runs inside tmux (KEYS)
        "* * * * * date >> /home/lab/practice/cron.log": None,
        "cat ~/practice/cron.log": "sleep 65; cat ~/practice/cron.log",     # "Wait a minute, then"
        "breakfix:systemctl status PID": "systemctl status $(pgrep -o -f lab-indexer)",   # the PID top showed
        **{x: None for x in ("[Unit]", "Description=Write a disk space report", "[Service]", "Type=oneshot",
                             "ExecStart=/bin/sh -c 'df -h > /var/log/lab-report.txt'",
                             "Description=Disk space report every 5 minutes", "[Timer]", "OnCalendar=*:0/5",
                             "Persistent=true", "[Install]", "WantedBy=timers.target")}},
    9: {"safe-scripts:set -euo pipefail": None,
        'safe-scripts:logger -t checkdisk "WARNING: $mnt is ${used}% full"': None},
    5: {x: None for x in ("%team ALL=(root) /usr/bin/systemctl reload nginx, /usr/bin/systemctl status nginx",
                          "PermitRootLogin no", "PasswordAuthentication no", "KbdInteractiveAuthentication no")},
    12: {"./lab-ssh.sh rocky": None,           # logging in from the learner's computer: the tool is logged in
         "htop": "&htop"},                     # it redraws all the time: never a still screen to wait for
}
# Keys a learner presses inside a full-screen program, per module: command (or "exercise:command") → [keys], or a
# list of key lists, one per time the command comes. "K:x" = tmux key name x, "@" = note the screen here, anything
# else is typed as text, "SH:cmd" types what cmd prints on the VM. Default for a screen: q. A first key "*" = use these keys at every screen of the command.
KEYS = {
    1: {
        "nano notes.txt": ["@", "K:End", "K:Enter", "written with nano", "K:C-o", "@", "K:Enter", "K:C-x"],
        "less /etc/services": ["@", "K:Space", "b", "/ssh", "K:Enter", "@", "q"],
        "man ls": ["@", "/size", "K:Enter", "@", "n", "n", "n", "n", "@", "q"],
    },
    2: {
        "nano todo.txt": ["@", "learn find", "K:Enter", "learn grep", "K:C-o", "K:Enter", "K:C-x"],
        "vim hello-vim.txt": [["@", "i", "@", "hello from vim", "K:Escape", "@", ":wq", "K:Enter"],
                              ["i", "nonsense", "K:Escape", ":q", "K:Enter", "@", ":q!", "K:Enter"]],
    },
    4: {
        "sudo apt upgrade": ["*", "@", "K:Enter"],
        "sudo journalctl -u nginx": ["@", "G", "@", "q"],
        "config:sudoedit /etc/nginx/sites-available/default": [
            "/server_name _", "K:Enter", "o", 'add_header X-Lab "module4";', "K:Escape", "@", ":wq", "K:Enter"],
        "breakfix:sudoedit /etc/nginx/sites-available/default": [
            "/root \\/var", "K:Enter", "@", "A;", "K:Escape", "@", ":wq", "K:Enter"],
        "sudoedit /etc/systemd/system/lab-app.service": [
            "@", "i", "[Unit]", "K:Enter", "Description=The lab's little web app", "K:Enter", "K:Enter",
            "[Service]", "K:Enter",
            "ExecStart=/usr/bin/python3 -m http.server 8000 --bind 127.0.0.1 --directory /srv/app", "K:Enter",
            "DynamicUser=yes", "K:Enter", "Restart=on-failure", "K:Enter", "K:Enter", "[Install]", "K:Enter",
            "WantedBy=multi-user.target", "K:Escape", "@", ":wq", "K:Enter"],
    },
    5: {
        "sudo EDITOR=vim visudo -f /etc/sudoers.d/web-team": [
            "@", "i", "%team ALL=(root) /usr/bin/systemctl reload nginx, /usr/bin/systemctl status nginx",
            "K:Escape", "@", ":wq", "K:Enter"],
        "sudoedit /etc/ssh/sshd_config.d/10-hardening.conf": [
            "i", "PermitRootLogin no", "K:Enter", "PasswordAuthentication no", "K:Enter",
            "KbdInteractiveAuthentication no", "K:Escape", "@", ":wq", "K:Enter"],
    },
    8: {
        "top": ["@", "P", "@", "q"],
        "tmux new -s work": ["@", "top", "K:Enter", "@", "K:C-b", "d"],
        "tmux attach -t work": ["@", "q", "K:C-b", "d"],
        "crontab -e": ["@", "G", "o", "* * * * * date >> /home/lab/practice/cron.log", "K:Escape", "@", ":wq",
                       "K:Enter"],
        "sudoedit /etc/systemd/system/lab-report.service": [
            "i", "[Unit]", "K:Enter", "Description=Write a disk space report", "K:Enter", "K:Enter", "[Service]",
            "K:Enter", "Type=oneshot", "K:Enter", "ExecStart=/bin/sh -c 'df -h > /var/log/lab-report.txt'",
            "K:Escape", "@", ":wq", "K:Enter"],
        "sudoedit /etc/systemd/system/lab-report.timer": [
            "i", "[Unit]", "K:Enter", "Description=Disk space report every 5 minutes", "K:Enter", "K:Enter",
            "[Timer]", "K:Enter", "OnCalendar=*:0/5", "K:Enter", "Persistent=true", "K:Enter", "K:Enter",
            "[Install]", "K:Enter", "WantedBy=timers.target", "K:Escape", "@", ":wq", "K:Enter"],
    },
    9: {
        # an existing file: below the #! line, and after the WARNING echo (vim keeps that line's indentation)
        "safe-scripts:vim ~/scripts/checkdisk.sh": [
            ":set paste", "K:Enter", "gg", "o", "set -euo pipefail", "K:Escape", '/echo "WARNING', "K:Enter", "o",
            'logger -t checkdisk "WARNING: $mnt is ${used}% full"', "K:Escape", "@", ":wq", "K:Enter"],
    },
    10: {
        "second-site:sudoedit /etc/hosts": [                 # the client: nano, the existing server line
            "K:C-w", "192.168.124.10 server", "K:Enter", "K:End", " shop.lab", "@", "K:C-o", "K:Enter", "K:C-x"],
        "https:sudoedit /etc/nginx/sites-available/shop": [
            r"/listen \[::\]:80;", "K:Enter", "o", "listen 443 ssl;", "K:Enter", "listen [::]:443 ssl;", "K:Enter",
            "ssl_certificate /etc/ssl/certs/shop.crt;", "K:Enter", "ssl_certificate_key /etc/ssl/private/shop.key;",
            "K:Escape", "@", ":wq", "K:Enter"],
        "proxy:sudoedit /etc/nginx/sites-available/shop": [
            "G", "O", "location /app/ {", "K:Enter", "proxy_pass http://127.0.0.1:8000/;", "K:Enter", "}",
            "K:Escape", "@", ":wq", "K:Enter"],
    },
    11: {   # the capstone's typo: the learner fixes it with a substitute (module 3)
        "breakfix:sudoedit /etc/systemd/system/lab-app.service": [
            "@", ":%s/pyhton3/python3/", "K:Enter", "@", ":wq", "K:Enter"],
    },
    6: {
        "fstab:sudoedit /etc/fstab": [
            ["G", ":r !lsblk -no UUID /dev/disk/by-id/virtio-spare-part1", "K:Enter", "0", "i", "UUID=", "K:Escape",
             "A", "  /data  ext4  defaults,nofail  0  2", "K:Escape", "@", ":wq", "K:Enter"],
            ["G", "o", "/swapfile  none  swap  sw  0  0", "K:Escape", "@", ":wq", "K:Enter"]],
        "lvm:sudoedit /etc/fstab": [
            "G", "o", "/dev/labvg/web  /srv/lvweb  ext4  defaults,nofail  0  2", "K:Escape", "@", ":wq", "K:Enter"],
        # the learner compares fstab's UUID with blkid's and fixes the one wrong character (the last)
        "breakfix:sudoedit /etc/fstab": [
            "/^UUID=", "K:Enter", "f ", "h", "@", "r",
            "SH:blkid -s UUID -o value /dev/disk/by-id/virtio-spare-part1 | tail -c 2", "K:Escape", "@", ":wq",
            "K:Enter"],
        "btrfs:sudoedit /etc/fstab": [
            "G", "o", "LABEL=labbtr  /mnt/btr  btrfs  defaults,nofail  0  0", "K:Escape", "@", ":wq", "K:Enter"],
    },
    7: {
        # the lesson's lines, typed as printed (with their leading spaces) — as a learner copies them
        "sudoedit /etc/netplan/60-dns.yaml": [
            ":set paste", "K:Enter", "i", "network:", "K:Enter", "  version: 2", "K:Enter", "  ethernets:", "K:Enter", "    enp1s0:",
            "K:Enter", "      nameservers:", "K:Enter", "        addresses: [1.1.1.1, 9.9.9.9]", "K:Escape", "@",
            ":wq", "K:Enter"],
        "breakfix:sudoedit /etc/hosts": [                # on the client: nano
            "K:C-w", "192.168.124.99", "K:Enter", "@", "K:C-k", "192.168.124.10 server www", "K:Enter", "@",
            "K:C-o", "K:Enter", "K:C-x"],
        "names:sudoedit /etc/hosts": [
            [r"/^192\.168\.124\.10 server", "K:Enter", "@", "A", " www", "K:Escape", "@", ":wq", "K:Enter"],
            # the client: nano (EDITOR=vim is only set on the server)
            ["@", "K:C-w", "192.168.124.10 server", "K:Enter", "K:End", " www", "@", "K:C-o", "K:Enter", "K:C-x"]],
    },
}
# Keys a step gives that aren't a command (Ctrl+R, Ctrl+C on a tail -f), pressed after a command comes back:
# command (or "exercise:command") → [(vm, keys)].
AFTER = {
    2: {
        "history": [("server", ["K:C-r", "mkdir", "@", "K:C-c"])],
        "reading:curl http://server": [("server", ["@", "K:C-c"])],
    },
    4: {"!sudo systemctl restart nginx": [("server", ["@", "K:C-c"])]},
    7: {"sudo netplan try": [("server", ["@", "K:Enter", "@"])]},
    8: {"jobs:sleep 300": [("server", ["K:C-z", "@"])], "jobs:fg": [("server", ["@", "K:C-c"])]},
    12: {"htop": [("rocky", ["@", "q"])]},
}

WAIT = r'''
end=$((SECONDS+%(t)d)); prev=""; same=0; state=timeout
while [ $SECONDS -lt $end ]; do
  sleep 0.6
  p=$(%(T)s capture-pane -p -t w 2>/dev/null) || { state=gone; break; }
  last=$(printf '%%s\n' "$p" | sed '/^[[:space:]]*$/d' | tail -n1)
  if [ "$p" = "$prev" ]; then same=$((same+1)); else same=0; prev=$p; fi
  # Ubuntu/Debian: lab@server:~$   Rocky: [lab@rocky ~]$
  if [[ $last =~ ^\[?[a-z]+@(server|client|rocky)[:\ ].*[\$#]$ ]]; then state=prompt; break; fi
  [ $same -ge 2 ] || continue
  if [[ $last =~ [Pp]assword[^:]*:$ ]]; then state=password; break; fi
  if [[ $last =~ \[[Yy]/[Nn]\]:?\ ?$|\(y\|n\)\?\ ?$|\(y,N\)\ ?$ ]]; then state=yn; break; fi   # dnf: "Is this ok [y/N]: "
  if [[ $last =~ \[\]:$|^Enter\ file\ in\ which|passphrase.*:$ ]]; then state=field; break; fi
  if [[ $last =~ \(yes/no.*\)\?$ ]]; then state=yesno; break; fi
  # a package's question page (debconf's dialog, e.g. zfs-dkms's licence notice on Debian): one <Ok> button
  if [ $same -ge 4 ] && [[ $p == *"<Ok>"* ]] && [[ $p != *"<Cancel>"* ]] && [[ $p != *"<No>"* ]]; then state=okpage; break; fi
  # a pager (less, man, systemctl) or an editor (nano, vim) — a slow, silent command is NOT a screen
  if [ $same -ge 4 ] && { [ %(full)d = 1 ] || [[ $last =~ ^:$|\(END\)|Manual\ page|^lines\ [0-9]|\^X\ Exit|^~|--\ INSERT ]]; }; then state=screen; break; fi
done
echo "STATE=$state"
%(T)s capture-pane -p -J -S -2000 -t w | sed -e :a -e '/^\n*$/{$d;N;ba' -e '}'
'''


# 📦 "leave out the ZFS line" (module 11's health check): lines a learner leaves out of a file in the container lab
CONTAINER_DROP = {11: ("zpool",)}


# Errors a learner shouldn't meet unless the lesson says so: the Debian containers' 700 /etc/hosts showed as "Could
# not resolve host" in the transcript while every check (root) passed (2026-12-23).
SURPRISE = re.compile(r"Could not resolve|Name or service not known|Temporary failure in name resolution|"
                      r"command not found|Permission denied")


def surprises(lines: list[str], lesson: str) -> list[str]:
    """Output lines with an error the lesson's own text never mentions (each kind of error once)."""
    out, kinds = [], set()
    for x in lines:
        m = SURPRISE.search(x)
        if m and m.group(0).lower() not in lesson.lower() and m.group(0) not in kinds:
            kinds.add(m.group(0))
            out.append(x.strip()[:120])
    return out


PASTE = "\x00:set paste"          # marks content whose step says ":set paste" first
EDITOR_CMD = re.compile(r"^(sudo\s+)?(\w+=\S+\s+)*(vim?|nano|sudoedit|visudo)\b")


FAMILY_NOTE = re.compile(r"^\s*\(?On (Debian|Rocky|Alma)\b")


def family_of(image: str) -> str:
    """ubuntu-24.04 → ubuntu, debian-13 → debian, rocky-9 / alma-9 → rocky (the lessons' "On Rocky/Alma")."""
    f = (image or "ubuntu").split("-")[0]
    return "rocky" if f in ("rocky", "alma") else f


def commands(steps: str, where: str, skip: dict, ex: str = "", family: str = "ubuntu") -> list[tuple[str, str, list[str]]]:
    """(vm, command, content) for each 8-space-indented line of the steps, following the '── On: X' headings.
    `skip` (LINES) is looked up as "exercise:line" first, then "line". After an editor command, the indented
    lines right below it (until the text goes on) are what the learner TYPES into the file: they become
    `content`, not commands. Commands under an "On Debian…" / "On Rocky/Alma…" note (until the next step or
    heading) are that family's: typed only when the lab runs it (`family`)."""
    vm = next((v for v in ("client", "rocky") if where.startswith(v)), "server")
    out = []
    lines = steps.splitlines()
    note = None
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if re.match(r"^ {0,3}\d+\.", line) or line.startswith("──"):
            note = None
        n = FAMILY_NOTE.match(line)
        if n and not line.startswith("        "):
            note = family_of(n.group(1).lower())
        if line.startswith("── On: your computer"):    # lab-up.sh on the learner's own computer: the tool did it
            vm = "host"
            continue
        m = re.match(r"── On: (server|client|rocky)", line)
        if m:
            vm = m.group(1)
            d = re.search(r"· in: (\S+)", line)         # "Your prompt should end in …: cd there first"
            if d:
                out.append((vm, "cd" if d.group(1) == "~" else f"cd {d.group(1)}", []))
            continue
        m = re.match(r"^ {8}(\S.*)$", line)
        if not m:
            continue
        cmd = m.group(1).rstrip()
        if note and note != family or vm == "host":
            continue
        key = f"{ex}:{cmd}" if f"{ex}:{cmd}" in skip else cmd
        if key in skip:
            cmd = skip[key]
            if cmd is None:
                continue
        if cmd[0] in "^|→" or "└──" in cmd:
            continue
        content: list[str] = []
        if EDITOR_CMD.match(cmd.lstrip("&!")):
            # does this step (from its number to the command) say ":set paste"? Then the learner types it.
            k = i - 2
            while k > 0 and not re.match(r"^ {0,3}\d+\.", lines[k]) and not lines[k].startswith("──"):
                k -= 1
            if ":set paste" in "\n".join(lines[max(k, 0):i]):
                content.append(PASTE)
            j = i
            while j < len(lines) and not lines[j].strip():
                j += 1
            # the file's text: a block of lines indented 8+, after the command (maybe after a "Type:" line)
            if j < len(lines) and not lines[j].startswith("        ") and re.match(r"^ {3,7}\S.*:$", lines[j]):
                j += 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
            if j < len(lines) and lines[j].startswith("        "):
                while j < len(lines) and (lines[j].startswith("        ") or not lines[j].strip()):
                    content.append(lines[j][8:] if lines[j].strip() else "")
                    j += 1
                while content and not content[-1]:
                    content.pop()
                i = j
        out.append((vm, cmd, content))
    return out


class Walk:
    def __init__(self, ll, cfg, n: int, log):
        self.ll, self.cfg, self.n, self.log = ll, cfg, n, log
        self.started = set()
        self.seen: list[str] = []          # this exercise's output, for surprises()
        self.ex = ""

    def tmux(self, vm: str, args: str) -> None:
        self.ll.run_on(vm, f"{T} {args}", self.cfg, timeout=30)

    def start(self, vm: str) -> None:
        if vm in self.started:
            return
        # the tool's own terminal: some images (Debian 13's cloud image) don't have tmux. Not part of the lesson.
        rc, out = self.ll.run_on(vm, "command -v tmux >/dev/null && exit 0\n"
                                     "if command -v apt-get >/dev/null; then DEBIAN_FRONTEND=noninteractive apt-get -o "
                                     "Acquire::Lock::Timeout=300 -o DPkg::Lock::Timeout=300 install -y -qq tmux >/dev/null "
                                     "|| { apt-get -o Acquire::Lock::Timeout=300 update -qq && DEBIAN_FRONTEND=noninteractive "
                                     "apt-get -o DPkg::Lock::Timeout=300 install -y -qq tmux >/dev/null; }\n"
                                     "else dnf -y -q install tmux >/dev/null; fi\necho installed", self.cfg, timeout=600)
        if "installed" in out:
            self.log(f"(the tool installed tmux on {vm}: the image doesn't have it — not part of the lesson)")
        elif rc != 0:
            self.log(f"⚠ no tmux on {vm}, and it couldn't be installed: {out[-200:]}")
        self.ll.run_on(vm, f"{T} kill-server 2>/dev/null; {T} new-session -d -s w -x 80 -y 24 'su -l lab'; "
                           "sleep 1", self.cfg, timeout=30)
        self.started.add(vm)

    def wait(self, vm: str, t: int = 90, full: bool = False) -> tuple[str, str]:
        rc, out = self.ll.run_on(vm, WAIT % {"t": t, "T": T, "full": int(full)}, self.cfg, timeout=t + 30)
        state, _, screen = out.partition("\n")
        return state.removeprefix("STATE="), screen

    def type_text(self, vm: str, text: str) -> None:
        """Type text as it is. tmux reads a ; at the end of an argument as ITS command separator (it ate the ; of
        Module 4's add_header line), so every ; goes as a raw key (-H 3b)."""
        parts = text.split(";")
        cmds = []
        for i, part in enumerate(parts):
            if part:
                cmds.append(f"{T} send-keys -t w -l {shlex.quote(part)}")
            if i < len(parts) - 1:
                cmds.append(f"{T} send-keys -t w -H 3b")
        self.ll.run_on(vm, "\n".join(cmds) + "\n", self.cfg, timeout=30)

    def keys(self, vm: str, ks: list[str]) -> list[str]:
        """Press keys; return the screens noted at '@'."""
        snaps = []
        for k in ks:
            if k == "@":
                time.sleep(0.8)
                snaps.append(self.ll.run_on(vm, f"{T} capture-pane -p -t w", self.cfg, timeout=30)[1])
            elif k.startswith("K:"):
                self.tmux(vm, f"send-keys -t w {k[2:]}")
            elif k.startswith("SH:"):                 # type what a command on the VM prints (what the learner reads)
                self.type_text(vm, self.ll.run_on(vm, k[3:], self.cfg, timeout=30)[1].strip())
            else:
                self.type_text(vm, k)
            time.sleep(0.4)
        return snaps

    @staticmethod
    def fullscreen(cmd: str) -> bool:
        """A command that opens a pager or an editor: a still screen there means it waits for keys."""
        if re.search(r"\|\s*(less|more)\b", cmd):      # piped into a pager: stderr can hide its ':' prompt
            return True
        w = cmd.split()
        while w and (w[0] in ("sudo", "sudoedit") or "=" in w[0] or w[0].startswith("-")):
            if w[0] == "sudoedit":
                return True
            w = w[1:]
        return bool(w) and w[0] in ("less", "more", "man", "nano", "vim", "vi", "view", "top", "htop", "tmux",
                                    "systemctl", "journalctl", "crontab", "visudo", "vipw", "watch")

    def lookup(self, table: dict, cmd: str):
        d = table.get(self.n, {})
        return d.get(f"{self.ex}:{cmd}", d.get(cmd))

    def run(self, vm: str, cmd: str, content: list[str] | None = None) -> None:
        self.start(vm)
        self.ll.run_on(vm, f"{T} send-keys -t w C-l; sleep 0.4; {T} clear-history -t w", self.cfg, timeout=30)
        if cmd.startswith("!"):                       # a second terminal
            rc, out = self.ll.run_on(vm, f"su -l lab -c {shlex.quote(self.ll.fill(cmd[1:]))}", self.cfg, timeout=120)
            self.log(f"\n[{vm}, second terminal] $ {cmd[1:]}    (rc={rc})")
            for x in out.splitlines()[:30]:
                self.log("    │ " + x)
                self.seen.append(x)
            self.after(cmd)
            return
        keep_running = cmd.startswith("&")
        cmd = cmd.removeprefix("&")
        self.type_text(vm, self.ll.fill(cmd))
        self.tmux(vm, "send-keys -t w Enter")
        if keep_running:
            time.sleep(3)
            self.log(f"\n[{vm}] $ {cmd}    (left running)")
            self.after(cmd)
            return
        notes, special = [], self.lookup(KEYS, cmd)
        if special and isinstance(special[0], list):
            special = special.pop(0)
        paste = bool(content) and content[0] == PASTE
        content = [c for c in content or [] if c != PASTE]
        if not special and content:                   # type the file's text the way the lesson prints it
            typed = [k for line in content for k in (self.ll.fill(line), "K:Enter")][:-1]
            nano = cmd.startswith("nano") or (vm == "client" and not re.match(r"^(sudo\s+)?vim?\b", cmd))
            special = (["@"] + typed + ["@", "K:C-o", "K:Enter", "K:C-x"] if nano else
                       ["@"] + ([":set paste", "K:Enter"] if paste else []) + ["i"] + typed +
                       ["K:Escape", "@", ":wq", "K:Enter"])
        repeat = bool(special) and special[0] == "*"
        if repeat:
            special = special[1:]
        for _ in range(15):
            state, screen = self.wait(vm, 600 if re.search(r"\b(apt|dnf)\b", cmd) else 90, full=self.fullscreen(cmd))
            if state == "prompt":
                break
            if state == "password":
                notes.append("⌨ typed the password at: " + screen.splitlines()[-1].strip())
                self.keys(vm, [self.ll.fill("{password}"), "K:Enter"])
                time.sleep(3.5)                       # a wrong password: PAM waits ~2 s before saying so
            elif state == "yn":
                notes.append("⌨ answered y to: " + screen.splitlines()[-1].strip())
                self.keys(vm, ["y", "K:Enter"])
            elif state == "yesno":
                notes.append("⌨ answered yes to: " + screen.splitlines()[-1].strip())
                self.keys(vm, ["yes", "K:Enter"])
            elif state == "okpage":
                title = re.search(r"┤ (.+?) ├", screen)
                notes.append("⌨ Enter (<Ok>) on the page: " + (title.group(1) if title else "?"))
                self.keys(vm, ["K:Enter"])
            elif state == "field":
                notes.append("⌨ Enter at: " + screen.splitlines()[-1].strip())
                self.keys(vm, ["K:Enter"])
            elif state == "screen":
                for s in self.keys(vm, special or ["@", "q"]):
                    notes.append("📺 screen:\n" + "\n".join("   ║ " + x for x in s.rstrip().splitlines() if x.strip()))
                if not repeat:
                    special = ["q"]                   # still a screen after the keys: leave it
            else:
                notes.append(f"⚠ {state}: the command didn't come back to a prompt")
                self.keys(vm, ["K:C-c"])
                break
        else:
            notes.append("⚠ gave up waiting for a prompt")
        self.log(f"\n[{vm}] $ {cmd}")
        for n_ in notes:
            self.log("    " + n_)
        body = [x for x in screen.splitlines()]
        if body and re.search(r"[$#]$", body[-1]):
            body = body[:-1]                          # the next prompt
        if body and body[0].rstrip().endswith(cmd[-20:].rstrip()):
            body = body[1:]                           # the command line itself
        self.seen += body
        for x in body[:60]:
            self.log("    │ " + x)
        if len(body) > 60:
            self.log(f"    │ … {len(body) - 60} more lines")
        self.after(cmd)

    def after(self, cmd: str) -> None:
        for vm2, ks in self.lookup(AFTER, cmd) or []:
            self.start(vm2)
            self.log(f"    [{vm2}] keys: {' '.join(k for k in ks if k != '@')}")
            for s in self.keys(vm2, ks):
                self.log("    📺 screen:\n" + "\n".join("   ║ " + x for x in s.rstrip().splitlines() if x.strip()))
            state, _s = self.wait(vm2, 30)
            if state != "prompt":
                self.log(f"    ⚠ {state} after the keys")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("n", type=int)
    ap.add_argument("--from", dest="start", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--no-reset", action="store_true", help="keep the VMs as they are (with --from)")
    a = ap.parse_args()
    ll = load_app()
    cfg = ll.load_cfg()
    mods = sorted(ll.load_modules([REPO / "modules"], []), key=lambda m: m["number"])
    mod = next(m for m in mods if m["number"] == a.n)
    container = ll.lab_kind(cfg) == "container"
    if container:                                     # what the lesson page shows in a container lab
        notes = {e["id"]: ll.vm_only_note(mod, e, cfg) for e in mod["exercise"]}
        mod = ll.for_lab(mod, cfg)
    fh = open(a.out, "w") if a.out else None

    def log(s: str) -> None:
        print(s, flush=True)
        if fh:
            fh.write(s + "\n")
            fh.flush()

    if not a.no_reset:
        for vm in ll.module_vms(mod):
            ok, msg = ll.save_point(vm, "fresh", cfg, "revert")
            log(f"{vm}: back to fresh: {'done' if ok else msg}")
        for _ in range(80):
            if all(ll.reachable(vm, cfg) for vm in ll.module_vms(mod)):
                break
            time.sleep(3)
        before = [m for m in mods if m["number"] < a.n]
        if before:
            ok, msg = ll.catch_up(before, cfg, lambda s: None)
            log(f"catch-up 1–{a.n - 1}: {'ok' if ok else msg}")
    w = Walk(ll, cfg, a.n, log)
    going = not a.start
    for e in mod["exercise"]:
        going = going or e["id"] == a.start
        if not going:
            continue
        log(f"\n━━━━ {e['id']}: {e['title']} ━━━━")
        if container and notes.get(e["id"]):
            log("(📦 a note in the container lab, skipped as the lesson says)")
            continue
        if e.get("kind") == "breakfix":
            for vm, s in e.get("break", {}).items():
                rc, out = ll.run_on(vm, ll.fill(s), cfg, timeout=180)
                log(f"(break on {vm}: rc={rc})")
            if a.start == e["id"] or not a.start:
                time.sleep(1)
        w.ex = e["id"]
        w.seen = []
        last_vm = next((v for v in ("client", "rocky") if e.get("where", "server").startswith(v)), "server")
        for vm, cmd, content in commands(e.get("steps", ""), e.get("where", "server"), LINES.get(a.n, {}), e["id"],
                                         family_of(cfg.get("image", ""))):
            if container and content:                 # the 📦 notes: leave out the lines a container can't have
                content = [x for x in content if not any(d in x for d in CONTAINER_DROP.get(a.n, ()))]
            w.run(vm, cmd, content)
            last_vm = vm
        if e.get("kind") == "breakfix":
            log("\n(break-fix: running its solution as a learner would after finding the fault)")
            for line in e.get("solution", "").splitlines():
                m = re.match(r"#\s*(client|server|rocky)\b", line.strip())
                if m:                                 # "# client: …" — the next lines are for that VM
                    last_vm = m.group(1)
                    continue
                line = line.split("  #")[0].strip()
                line = LINES.get(a.n, {}).get(f"{e['id']}:{line}", line)
                if line and not line.startswith("#"):
                    w.run(last_vm, line)              # where the steps ended up: the VM with the fault
        lesson = "\n".join(str(e.get(k, "")) for k in ("steps", "intro", "hint", "solution"))
        for x in surprises(w.seen, lesson):
            log(f"  ⚠ an error the lesson doesn't mention: {x}")
        for c in e.get("check", []):
            rc, _o = ll.run_on(c["vm"], ll.fill(c["run"]), cfg, timeout=60)
            log(f"  {'✔' if rc == 0 else '✘'} check: {c['says']}")
        for wt in e.get("watch", []):
            if "run" in wt:
                rc, _o = ll.run_on(wt.get("vm", "server"), ll.fill(wt["run"]), cfg, timeout=60)
                if rc == 0:
                    log(f"  👀 WATCHER FIRED (lesson followed!): {wt['says']}")
    for vm in w.started:
        ll.run_on(vm, f"{T} kill-server 2>/dev/null; true", cfg, timeout=30)
    return 0


if __name__ == "__main__":
    sys.exit(main())
