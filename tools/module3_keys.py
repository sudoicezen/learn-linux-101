#!/usr/bin/env python3
"""Module 3 with real keys: type each exercise's keystrokes, as the lesson says them, into vim on ll-server — as
lab, in a real terminal (tmux), with pauses like a person's — then run the module's own checks.

check_the_checks.py proves the checks with the catch-up (which writes the files with sed); this proves the LESSON:
its keys give files the checks accept. Why tmux and pauses: with `vim -s` (or keys sent all at once) vim makes one
undo block of everything, so the lesson's "press u until only your three lines are left" empties the file.

It takes both VMs back to the save point `fresh`, catches up Modules 1–2, and changes the VMs. Test bed only:
  python3 tools/module3_keys.py           (from the repo, with the lab built; exit 0 = every check passed)
"""
import base64
import sys
import time
import tomllib

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from check_the_checks import load_app  # noqa: E402

ESC, CR, CV, CW = "\x1b", "\r", "\x16", "\x17"
D = "/home/lab/vim-lab"

# (exercise id, shell setup as lab in ~/vim-lab, [(vim command line, keys)], shell after as lab)
STEPS = [
    ("modes", "mkdir -p ~/vim-lab", [
        ("vim first.txt",
         "iNormal mode: keys are commands" + CR + "Insert mode: keys are text" + CR +
         "Command-line mode: starts with a colon" + CR + ESC + ":w" + CR +
         "ihello" + ESC + "aworld" + ESC + "Aend" + ESC + "onew line" + ESC + "Oabove" + ESC +
         "u\0u\0u\0u\0u\0" + ":wq" + CR)], ""),
    ("moving", "cp /etc/passwd passwd", [
        ("vim passwd", "jjjkwwbe0$" + "G" + "A # last" + ESC + "gg" + "A # first" + ESC + ":10" + CR +
         "A # ten" + ESC + ":set number" + CR + ":wq" + CR)], ""),
    ("changing", "cp /etc/passwd passwd2", [
        ("vim passwd2", "xddjdwuuu" + "gg3dd" + "yy" + "Gp" + "gg" + "cwchanged" + ESC + ":wq" + CR)], ""),
    ("search", "cp /etc/nginx/sites-available/default site.conf", [
        ("vim site.conf", "/server_name" + CR + "nnN" + ":%s/80/8080/g" + CR +
         ":%s/server_name _/server_name lab.example/gc" + CR + "y" + ":g/^\\s*#/d" + CR + ":wq" + CR)], ""),
    ("visual", "cp /etc/os-release os-release", [
        ("vim os-release", "Vjj" + ESC + "gg" + CV + "jj" + "I#" + ESC + "G" + "Vk" + ">" + ":wq" + CR)], ""),
    ("files", "", [
        ("vim report.txt", "iServer report" + ESC + ":r !hostname" + CR + ":split first.txt" + CR + "gg" + "yy" +
         CW + "w" + "G" + "p" + ":wqa" + CR)], ""),
    ("config", "", [
        ("vim ~/.bashrc", "G" + "oexport EDITOR=vim" + ESC + ":wq" + CR),
        ("SUDO_EDITOR sudoedit /etc/motd", "iWelcome to the lab server. Be nice." + ESC + ":wq" + CR),
        ("vim ~/.vimrc", "iunlet! skip_defaults_vim" + CR + "source $VIMRUNTIME/defaults.vim" + CR + "set number" +
         CR + "set expandtab" + CR + "set shiftwidth=4" + ESC + ":wq" + CR),
        ("vim site.conf", ":set list" + CR + ":q" + CR)], ""),
    ("breakfix", "BREAK", [
        ("vim app.conf", "R" + CR + "/backpus" + CR + "cwbackups" + ESC + ":wq" + CR)],
     "rm -f ~/vim-lab/.app.conf.swp"),
]


def chunks(keys: str) -> list[str]:
    """Split keys where a person would pause: after Esc, Enter, and between normal-mode commands we can't tell
    apart — so simply after every Esc and Enter, and every single key outside insert/command text."""
    out, buf = [], ""
    for ch in keys:
        if ch == "\0":           # a pause marker
            if buf:
                out.append(buf)
            buf = ""
            continue
        buf += ch
        if ch in (ESC, CR):
            out.append(buf)
            buf = ""
    if buf:
        out.append(buf)
    return out


def tmux_lines(cmd: str, keys: str, ex: str) -> list[str]:
    """bash lines (run as root on the server) that start vim as lab in tmux and type the keys with pauses."""
    t = "runuser -u lab -- env HOME=/home/lab tmux -L ll101keys"
    lines = [f"{t} kill-server 2>/dev/null || true",
             f"{t} new-session -d -s k -x 120 -y 40 -c {D} \"{cmd}\"", "sleep 1.5"]
    for c in chunks(keys):
        # normal-mode letters one by one; text after i/a/A/o/O/: / goes as a whole (a person types it in one go)
        lines.append(f"{t} send-keys -t k -l {__import__('shlex').quote(c.rstrip(ESC + CR))}" if c.rstrip(ESC + CR) else "true")
        if c.endswith(ESC):
            lines.append(f"{t} send-keys -t k Escape")
        elif c.endswith(CR):
            lines.append(f"{t} send-keys -t k Enter")
        lines.append("sleep 0.6")
    lines += ["sleep 1",
              f"if pgrep -u lab -x vim >/dev/null; then echo '  [{ex}] vim still open — the screen:'; "
              f"{t} capture-pane -p -t k | sed '/^$/d' | tail -n 12 | sed 's/^/      | /'; {t} kill-server; fi"]
    return lines


def main() -> int:
    ll = load_app()
    cfg = ll.load_cfg()
    mods = {m["id"]: m for m in ll.load_modules([__import__("pathlib").Path(__file__).resolve().parent.parent / "modules"], [])}
    m3 = mods["03-vi-and-vim"]
    for vm in ll.VMS:
        ok, msg = ll.save_point(vm, "fresh", cfg, "revert")
        print(f"{vm}: back to fresh: {'done' if ok else msg}")
    for _ in range(60):
        if all(ll.reachable(vm, cfg) for vm in ll.VMS):
            break
        time.sleep(3)
    ok, msg = ll.catch_up([mods["01-introduction"], mods["02-files-and-text"]], cfg, lambda s: None)
    print("catch-up 1–2:", "ok" if ok else msg)
    # the tool's own terminal: Debian 13's cloud image has no tmux. Not part of the lesson.
    rc, out = ll.run_on("server", "command -v tmux >/dev/null || { export DEBIAN_FRONTEND=noninteractive; "
                        "apt-get -o DPkg::Lock::Timeout=300 install -y -qq tmux >/dev/null 2>&1 || "
                        "{ apt-get update -qq && apt-get -o DPkg::Lock::Timeout=300 install -y -qq tmux >/dev/null; }; }; "
                        "command -v tmux", cfg, timeout=600)
    if rc != 0:
        print("couldn't install tmux on the server:", out.strip()[-300:])
        return 1
    bad = 0
    for ex, setup, runs, after in STEPS:
        e = next(x for x in m3["exercise"] if x["id"] == ex)
        script = ["set -u", f"cd {D} 2>/dev/null || cd /home/lab"]
        if setup == "BREAK":
            rc, out = ll.run_on("server", ll.fill(e["break"]["server"]), cfg, timeout=120)
            print(f"  [{ex}] break: rc={rc}")
        elif setup:
            script.append(f"runuser -u lab -- bash -c 'cd /home/lab; mkdir -p vim-lab; cd vim-lab; {setup}'")
        for i, (cmd, keys) in enumerate(runs):
            if cmd.startswith("SUDO_EDITOR "):
                cmd = "SUDO_EDITOR=vim " + cmd.split(" ", 1)[1]
            script += tmux_lines(cmd, keys, ex)
        if after:
            script.append(f"runuser -u lab -- bash -c '{after}'")
        rc, out = ll.run_on("server", "\n".join(script) + "\n", cfg, timeout=180)
        print(out.rstrip())
        for c in e["check"]:
            rc, _o = ll.run_on(c["vm"], ll.fill(c["run"]), cfg, timeout=40)
            bad += rc != 0
            print(f"  [{ex}] {'✔' if rc == 0 else '✘'} {c['says']}")
    print("all checks pass with the lesson's own keys" if not bad else f"{bad} check(s) failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
