# =========================================================================================
# --- ⌨ PLAIN TERMINAL: start, modules — the lesson without the app (no Textual needed) ---
# =========================================================================================
# The same lesson as the app's ▶ Lesson page, as lines of text: for a bare server, SSH, tmux, or when Textual
# won't install. Same modules, same checks, same progress file — switch between this and the app freely.
_TTY = sys.stdout.isatty()
B, D, G, Y, R, C, X = (("\033[1m", "\033[2m", "\033[32m", "\033[33m", "\033[31m", "\033[36m", "\033[0m") if _TTY
                       else ("",) * 7)
LINE_KEYS = "h hint · s solution · c check now · t terminal · n skip · q quit (progress is kept)"


def _yes(prompt: str, default: bool = False) -> bool:
    try:
        a = input(f"{prompt} [{'Y/n' if default else 'y/N'}] ").strip().lower()
    except EOFError:
        return False
    return default if not a else a in ("y", "yes")


def _wait_key(seconds: float) -> str | None:
    """A line typed within `seconds` (just Enter = ''), or None when the time ran out. End of input = 'q'."""
    try:
        r, _w, _x = select.select([sys.stdin], [], [], seconds)
    except (ValueError, OSError):
        r = [sys.stdin]          # not a real terminal (a pipe in a test): just read
    if not r:
        return None
    line = sys.stdin.readline()
    return line.strip().lower() if line else "q"


def cli_modules() -> int:
    mods, prog, cat = load_modules(), load_progress(), cached_catalog()
    print(f"{B}learn-linux-101 — modules{X}   {D}(each builds on the one before; ✅ done, ▶ next){X}\n")
    nxt = next_module(mods, prog)
    for m in mods:
        s = module_stats(m, prog)
        mark = "✅" if s["status"] == "done" else ("▶ " if nxt and m["id"] == nxt["id"] else "  ")
        where = f" · left off at: {s['left_off']}" if s["status"] == "active" and s["left_off"] else ""
        print(f" {mark} {m['number']:>2}. {m['title']}  {D}({m.get('time', '')} · {s['done']}/{s['total']} "
              f"exercises{where}){X}")
    have = {m["id"] for m in mods}
    more = [e for e in cat.get("modules", []) if e.get("id") not in have]
    if more:
        print(f"\n{D}Not installed yet (./learn-linux-101.py start N installs one):{X}")
        for e in sorted(more, key=lambda e: e.get("number", 0)):
            print(f"    {e.get('number', '?'):>2}. {e.get('title', e['id'])}  {D}({e.get('time', '')}){X}")
    if not mods and not more:
        print(f"{Y}No modules installed, and no catalog to install from (no internet?).{X}")
    return 0


def _cli_pick(want: str | None, mods: list[dict], prog: dict) -> dict | None:
    """The module asked for (number or id; installed from the catalog if needed), or where they left off."""
    if want is None:
        cur = next((m for m in mods if m["id"] == prog["current"].get("module")), None)
        return cur if cur and cur["id"] not in prog["modules"] else next_module(mods, prog)
    m = next((x for x in mods if str(x["number"]) == want or x["id"] == want), None)
    if m is not None:
        return m
    entry = next((e for e in cached_catalog().get("modules", []) if str(e.get("number")) == want
                  or e.get("id") == want), None)
    if entry is None:
        print(f"{Y}There's no module {want}.{X}  ./learn-linux-101.py modules lists them.")
        return None
    if not _yes(f"Module {entry['number']} ({entry.get('title', '')}) isn't installed. Install it?", True):
        return None
    ok, msg = install_module(entry)
    print(msg)
    return next((x for x in load_modules() if x["id"] == entry["id"]), None) if ok else None


def _cli_terminal(vm: str, cfg: dict) -> None:
    cmd = ["bash", str(lab_dir(cfg) / "lab-ssh.sh"), vm]
    if open_terminal(cmd, f"lab: {vm}"):
        print(f"{D}(Opened a terminal logged in to {vm}.){X}")
    else:
        print(f"{D}Log in from another terminal:  {shlex.join(cmd)}{X}")


def _cli_fault(e: dict, what: str, cfg: dict) -> bool:
    done_on = []
    for vm in ALL_VMS:
        if (e.get(what) or {}).get(vm):
            rc, out = run_on(vm, e[what][vm], cfg, timeout=120)
            if rc != 0:
                print(f"{R}That didn't work on {vm}:{X} {out[-400:] or rc}")
                if what == "break":          # half broken: put back what did break, so nothing is left broken
                    for v in done_on:
                        run_on(v, (e.get("undo") or {}).get(v, "true"), cfg, timeout=120)
                return False
            done_on.append(vm)
    return True


def _cli_exercise(m: dict, i: int, cfg: dict, prog: dict) -> str:
    """One exercise, checked every few seconds. → 'done', 'done-quit' (done, then they quit), 'next' (put back /
    move on) or 'quit'."""
    e = m["exercise"][i]
    key = ex_key(m, e)
    set_position(prog, m, e)
    save_progress(prog)
    tag = "💥 Break-fix" if e.get("kind") == "breakfix" else f"Exercise {i + 1}/{len(m['exercise'])}"
    print("\n" + "─" * 78)
    print(f"{B}{C}{tag}: {e['title']}{X}")
    print(f"{B}{Y}🖥 Do this on: {e.get('where', 'server')}{X}\n")
    if e.get("intro"):
        print(reflow(fill(e["intro"])) + "\n")
    print(fill(e["steps"]).rstrip() + "\n")
    note = vm_only_note(m, e, cfg)
    if note:
        print(f"{Y}📦 {reflow(note)}{X}")
        try:
            a = input("Enter when you've read it — it's skipped (q: quit). ")
        except EOFError:
            a = "q"
        return "quit" if a.strip().lower() in ("q", "quit") else "done"
    if e.get("kind") == "breakfix":
        if key in prog["broken"]:
            print(f"{Y}💥 Still broken from last time — find out what's wrong and fix it.{X}")
        else:
            try:
                a = input(f"{Y}Press Enter when you're ready — something on the VMs will break (q: not now).{X} ")
            except EOFError:
                a = "q"
            if a.strip().lower() in ("q", "quit"):
                return "quit"
            if not _cli_fault(e, "break", cfg):
                return "quit"
            prog["broken"][key] = time.time()
            save_progress(prog)
            print(f"{Y}💥 Done. Now find out what's wrong and fix it.{X}  {D}(u: give up and put it back){X}")
    print(f"{D}{LINE_KEYS} — then Enter{X}")
    last, last_line = 0.0, ""
    watch = LessonWatch(key)          # 👀 hints when they go off track (src/lib/05w_watch.py)
    while True:
        res, down = [], False
        for c in e.get("check", []):
            rc, _o = run_on(c["vm"], c["run"], cfg, timeout=40)
            down = down or rc in (124, 255)
            res.append((rc == 0, fill(c["says"])))
        hints = []
        if res and not down and not all(ok for ok, _s in res):
            try:
                watch.poll(e, lambda vm, s, t: run_on(vm, s, cfg, timeout=t))
                hints = watch.hints(e, res)
            except Exception:     # a hint is never worth breaking the lesson for
                hints = []
        if res and all(ok for ok, _s in res):
            print(f"{G}✔ " + "\n✔ ".join(s for _o, s in res) + f"{X}")
            if e.get("done"):
                print(f"\n{reflow(fill(e['done']))}")
            if i == len(m["exercise"]) - 1:
                return "done"
            try:      # the checks can pass before the last steps are done: the learner says when to move on
                a = input(f"\n{G}The checks pass.{X} Finish any steps that are left, then press Enter for the next "
                          "exercise (q: quit). ")
            except EOFError:
                a = "q"
            return "done-quit" if a.strip().lower() in ("q", "quit") else "done"
        if down:
            try:
                why = not_answering(e, "Start the lab's VMs: ./learn-linux-101.py up")
            except Exception:
                why = "The VMs aren't answering. Start the lab's VMs: ./learn-linux-101.py up"
            line = f"{Y}{reflow(why)}{X}"
        elif res:
            line = "\n".join(("✔ " if ok else "· ") + s for ok, s in res) + \
                "".join(f"\n{Y}💡 {reflow(h)}{X}{D}" for h in hints)
        else:
            line = "(no automatic check — c + Enter when you're done)"
        if line != last_line or time.time() - last > 120:
            print(f"{D}{line}{X}")
            last, last_line = time.time(), line
        k = _wait_key(6)
        if k is None:
            continue
        if k in ("q", "quit"):
            return "quit"
        if k == "h":
            print(f"{C}💡 Hint:{X} {reflow(fill(e.get('hint') or 'No hint for this one — read the steps again.'))}")
        elif k == "s":
            if _yes("Show a solution? (Try it yourself first — it sticks much better.)"):
                print(f"{C}{fill(e.get('solution') or '(No solution written for this one.)').rstrip()}{X}")
        elif k == "t":
            _cli_terminal(e.get("where", "server") if e.get("where") in ALL_VMS else "server", cfg)
        elif k == "c" and not e.get("check"):
            return "done"
        elif k == "n":
            if not e.get("check") or _yes("Skip it? It's marked done without being checked."):
                return "done"      # (skipping moves on straight away)
        elif k == "u" and key in prog["broken"]:
            if _yes("Put it back as it was? (It isn't marked done — try it again some time.)"):
                if _cli_fault(e, "undo", cfg):
                    prog["broken"].pop(key, None)
                    save_progress(prog)
                    print("↩ Put back as it was.")
                    return "next"
        elif k in ("", "c"):
            last_line = ""          # check again now and show the result
        else:
            print(f"{D}{LINE_KEYS}{X}")


def cli_start(want: str | None = None) -> int:
    try:
        return _cli_start(want)
    except KeyboardInterrupt:                 # Ctrl+C anywhere (checking the VMs, a catch-up…): no traceback
        print(f"\nStopped. Your progress is saved — {B}./learn-linux-101.py start{X} carries on.")
        return 130


def _cli_start(want: str | None = None) -> int:
    cfg, prog, mods = load_cfg(), load_progress(), load_modules()
    m = _cli_pick(want, mods, prog)
    m = for_lab(m, cfg) if m is not None else None
    if m is None:
        if want is None:
            print(f"{G}You've finished every installed module. 🎉{X}  ./learn-linux-101.py modules lists them all; "
                  "start N does one (again).")
        return 0 if want is None else 1
    if not lab_built(cfg):
        print(f"{Y}The lab isn't built yet.{X} Build it in the app (🏗 Lab Setup), or run lab-up.sh if you've "
              "set it up before: ./learn-linux-101.py up")
        return 1
    print("Checking the VMs…", end=" ", flush=True)
    if not all(reachable(vm, cfg) for vm in VMS):
        print(f"{Y}not answering.{X} Start them: ./learn-linux-101.py up")
        return 1
    for vm in module_vms(m)[len(VMS):]:          # Module 12's rocky machine: built only for it
        if not reachable(vm, cfg):
            print(f"{Y}the {vm} machine isn't answering.{X} {EXTRA_HOW(vm)}")
            return 1
    print(f"{G}ok{X}")
    t = prog["touched"].get(m["id"], {})
    behind_ids = {x["id"] for x in mods if x["number"] < m["number"] and x["id"] not in prog["modules"]} | {e["id"] for e in cached_catalog().get("modules", [])
                                              if e.get("number", 0) < m["number"] and e["id"] not in prog["modules"]}
    if behind_ids and not t.get("asked_catchup"):
        set_position(prog, m, None)
        prog["touched"][m["id"]]["asked_catchup"] = True
        save_progress(prog)
        print(f"\n{Y}Module {m['number']} builds on earlier modules you haven't finished.{X} A catch-up sets the "
              "VMs up as if you had (a few minutes; safe to run again).")
        if _yes("Catch up now?", True):
            need, missing = modules_for_catchup(m, mods, cached_catalog())
            if missing:
                print(f"{R}Couldn't read {', '.join(missing)} (no internet?).{X}")
                return 1
            ok, msg = catch_up(need, cfg, lambda s: print(f"  🔧 {s}", flush=True))
            print(f"{G}The VMs are caught up.{X}" if ok else f"{R}{msg}{X}")
            if not ok:
                return 1
    s = module_stats(m, prog)
    start = next((i for i, e in enumerate(m["exercise"]) if e["id"] == s["left_off_id"]), None)
    start = start if start is not None else (first_open(m, prog) or 0)
    if m["id"] in prog["modules"]:           # doing a finished module again: from the start, not the break-fix
        start = 0
    print("\n" + "═" * 78)
    print(f"{B}Module {m['number']}: {m['title']}{X}   {D}({m.get('time', '')} · {s['done']}/{s['total']} done){X}\n")
    if system_warning(m, cfg):
        print(f"{Y}⚠ {system_warning(m, cfg)}{X}\n")
    if s["done"] == 0:
        print(reflow(fill(m["intro"])) + "\n")
    print(f"{D}Work in a second terminal logged in to the VM; this one checks your work every few seconds and "
          f"moves on by itself.{X}")
    _cli_terminal(m["exercise"][start].get("where", "server") if m["exercise"][start].get("where") in ALL_VMS
                  else "server", cfg)
    order = list(range(start, len(m["exercise"]))) + list(range(0, start))
    try:
        for i in order:
            e = m["exercise"][i]
            if ex_key(m, e) in prog["done"] and m["id"] not in prog["modules"]:
                continue
            what = _cli_exercise(m, i, cfg, prog)
            finished = what.startswith("done") and mark_done(prog, m, e)
            save_progress(prog)
            if what.endswith("quit"):
                print(f"\nProgress saved — {B}./learn-linux-101.py start{X} carries on here.")
                return 0
            if finished:
                break
    except KeyboardInterrupt:
        save_progress(prog)
        print(f"\nProgress saved — {B}./learn-linux-101.py start{X} carries on here.")
        return 130
    if m["id"] in prog["modules"]:
        print("\n" + "═" * 78 + f"\n{G}{B}Module {m['number']}: {m['title']} — done! 🎉{X}\n")
        if m.get("summary"):
            print(reflow(fill(m["summary"])) + "\n")
        nm = next_module(load_modules(), prog)
        if nm:
            print(f"Next: module {nm['number']} — {nm['title']}   ./learn-linux-101.py start")
    else:
        print("\nSome exercises are still open — ./learn-linux-101.py start carries on with them.")
    return 0
