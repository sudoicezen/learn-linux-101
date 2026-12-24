"""The app's screens, with fake VMs: every page opens, every button can be pressed, and a whole module can be
worked through in the lesson page."""
import asyncio
import json

import pytest
from conftest import LL, ROOT

PAGES = list(LL.PAGES)


def fake_vm(vm, state="running"):
    return {"vm": vm, "name": f"ll-{vm}", "exists": True, "state": state, "mem_mb": 1536, "vcpus": 2,
            "ip": LL.ip_of(vm), "snapshots": ["before-test"], "disks": [f"/x/ll-{vm}.qcow2"]}


@pytest.fixture
def app_env(ll, tmp_path, monkeypatch):
    """A built lab with fake VMs whose checks pass, and nothing run for real."""
    lab = tmp_path / "lab"
    cfg = ll.load_cfg()
    cfg.update(dir=str(lab), store_kind="dir", store=str(tmp_path / "vms"), ram=1536, image="ubuntu-24.04")
    ll.save_cfg(cfg)
    ll.write_lab(cfg)
    (lab / "id_lab").write_text("x")
    calls = []
    monkeypatch.setattr(ll, "run_on", lambda vm, s, cfg=None, timeout=60: (calls.append((vm, s)), (0, ""))[1])
    monkeypatch.setattr(ll, "lab_vms", lambda cfg=None: [fake_vm(v) for v in ll.VMS])
    monkeypatch.setattr(ll, "network_state", lambda cfg=None: "active")
    monkeypatch.setattr(ll, "preflight", lambda cfg=None: [])
    monkeypatch.setattr(ll, "virsh", lambda *a, timeout=30: (0, "ok"))
    monkeypatch.setattr(ll, "open_terminal", lambda cmd, title="": True)
    monkeypatch.setattr(ll, "open_screen", lambda vm: True)
    monkeypatch.setattr(ll.LearnLinuxApp, "run_in_terminal", lambda self, cmds, intro, cwd=None:
                        (calls.append(("terminal", cmds)), True)[1])
    cat = json.loads((ROOT / "modules" / "index.json").read_text())
    for e in cat["modules"]:
        assert ll.install_module(e)[0]
    ll._write_json(ll.CATALOG_CACHE, cat)
    return calls


def run(coro):
    return asyncio.run(coro)


async def settle(app, pilot):
    await pilot.pause()
    await app.workers.wait_for_complete()
    await pilot.pause()


async def close_modals(app, pilot):
    for _ in range(4):
        if len(app.screen_stack) <= 1:
            return
        await pilot.press("escape")
        await pilot.pause()


def test_every_page_and_button(app_env):
    async def go():
        app = LL.LearnLinuxApp()
        async with app.run_test(size=(170, 50)) as pilot:
            await settle(app, pilot)
            for view in PAGES:
                app.go(view)
                await settle(app, pilot)
                assert app.query_one("#pages").current == view
                buttons = [b for b in app.query_one(f"#{view}").query("Button") if b.display and not b.disabled]
                assert buttons or view == "view-home"
                for b in buttons:
                    if b.id in ("upd-restart",):
                        continue
                    app.go(view)
                    await pilot.pause()
                    b.press()
                    await settle(app, pilot)
                    await close_modals(app, pilot)
                    await settle(app, pilot)
            for key in ("m",):           # the menu opens and closes
                await pilot.press(key)
                await pilot.pause()
                assert len(app.screen_stack) == 2
                await pilot.press("escape")
    run(go())


def test_work_through_module_1(app_env):
    """The lesson opens at module 1, ticks every exercise off as its checks pass (and waits for ▶ Next), breaks
    and fixes the break-fix,
    and remembers where you are."""
    calls = app_env

    async def go():
        app = LL.LearnLinuxApp()
        async with app.run_test(size=(170, 50)) as pilot:
            await settle(app, pilot)
            app.continue_learning()
            await settle(app, pilot)
            await close_modals(app, pilot)
            m = app.lesson_mod
            assert m and m["number"] == 1 and app.view == "view-lesson"
            for _ in range(len(m["exercise"]) + 2):
                e = app.lesson_ex()
                if e.get("kind") == "breakfix" and LL.ex_key(m, e) not in app.prog["broken"]:
                    app.lesson_run_fault(m, e, "break")
                    await settle(app, pilot)
                idx = app.lesson_idx
                app.lesson_tick(force=True)
                await settle(app, pilot)
                if m["id"] in app.prog["modules"]:
                    break
                assert LL.ex_key(m, e) in app.prog["done"] and app.lesson_idx == idx, \
                    "ticked off, but it waits for the learner (the checks can pass before the last steps)"
                await close_modals(app, pilot)
                app.do_lesson_next()
                await settle(app, pilot)
            assert m["id"] in LL.load_progress()["modules"], "module 1 is done"
            assert any(s == m["exercise"][-1]["break"]["server"] for _vm, s in calls), "it really broke something"
            await close_modals(app, pilot)
            # a new start carries on with module 2
            app.lesson_mod = None
            app.continue_learning()
            await settle(app, pilot)
            await close_modals(app, pilot)
            assert app.lesson_mod["number"] == 2
            app.go("view-progress")
            await settle(app, pilot)
            assert app.query_one("#prog-table").row_count == len(LL.load_modules())
    run(go())


def test_removing_a_module_keeps_progress(app_env):
    async def go():
        app = LL.LearnLinuxApp()
        async with app.run_test(size=(170, 50)) as pilot:
            await settle(app, pilot)
            m = app.mods[0]
            LL.mark_done(app.prog, m, m["exercise"][0])
            LL.save_progress(app.prog)
            app.go("view-modules")
            await settle(app, pilot)
            app.do_mod_remove()
            await pilot.pause()
            assert app.screen.query_one("#agree-ok").disabled          # deleting needs a typed "I agree"
            app.screen.query_one("#agree-input").value = "I agree"
            await pilot.pause()
            app.screen.query_one("#agree-ok").press()
            await settle(app, pilot)
            assert m["id"] not in [x["id"] for x in LL.load_modules()]
            assert LL.load_progress()["done"]
            row = next(r for r in app.mod_items if r["id"] == m["id"])
            assert row["state"] == "available"
    run(go())


def test_lesson_says_how_to_get_back_in_when_ssh_is_locked_out(app_env, monkeypatch):
    """The VMs run but SSH doesn't answer (ufw switched on before allowing SSH): the lesson shows the exercise's own
    `unreachable` text, not "start the VMs"."""
    monkeypatch.setattr(LL, "run_on", lambda vm, s, cfg=None, timeout=60: (255, "Connection timed out"))
    monkeypatch.setattr(LL, "virsh", lambda *a, timeout=30: (0, "running\n"))
    m1 = LL.load_modules()[0]
    m1["exercise"][0]["unreachable"] = "Locked out: use the VM's screen."
    monkeypatch.setattr(LL, "load_modules", lambda *a, **k: [m1])

    async def go():
        app = LL.LearnLinuxApp()
        async with app.run_test(size=(170, 50)) as pilot:
            await settle(app, pilot)
            app.continue_learning()
            await settle(app, pilot)
            await close_modals(app, pilot)
            app.lesson_tick(force=True)
            await settle(app, pilot)
            assert app.lesson_down == "The VMs are running, but SSH doesn't answer. Locked out: use the VM's screen."
            assert "Locked out" in str(app.query_one("#lesson-msg").render())
    run(go())


def test_lesson_shows_watcher_hints_and_drops_them_when_done(app_env, monkeypatch):
    """👀 While an exercise is open, what the watchers see shows under its checks: a typed command that needed
    sudo, from the command log. Once the checks pass, no hints. (The rules themselves: test_watch.py.)"""
    state = {"done": False, "log": []}
    m1 = LL.load_modules()[0]
    checks = {c["run"] for e in m1["exercise"] for c in e.get("check", [])}

    def run_on(vm, s, cfg=None, timeout=60):
        if s in checks:
            return (0 if state["done"] else 1), ""
        if s.startswith("awk -v o="):
            off = int(s.split("-v o=")[1].split()[0])
            return 0, "\n".join([f"C\t{x}" for x in state["log"][off:]] + [f"L {len(state['log'])}"])
        return 0, ""
    monkeypatch.setattr(LL, "run_on", run_on)

    async def go():
        app = LL.LearnLinuxApp()
        async with app.run_test(size=(170, 50)) as pilot:
            await settle(app, pilot)
            app.continue_learning()
            await settle(app, pilot)
            await close_modals(app, pilot)
            app.lesson_tick(force=True)                 # first look: learns where the log is
            await settle(app, pilot)
            assert app.lesson_hints == []
            state["log"].append("1\tlab\t/home/lab\t1\tmkdir /srv/team")
            app.lesson_tick(force=True)
            await settle(app, pilot)
            assert any("sudo mkdir /srv/team" in h for h in app.lesson_hints)
            assert "💡" in str(app.query_one("#lesson-checks").render())
            state["done"] = True
            app.lesson_tick(force=True)
            await settle(app, pilot)
            assert app.lesson_hints == []
    run(go())


def test_lesson_warns_when_the_lab_runs_another_system(app_env):
    """The lab was built with Rocky Linux 9; the modules are tested on Ubuntu and Debian: the lesson says so (and still works)."""
    cfg = LL.load_cfg()
    cfg["image"] = "rocky-9"
    LL.save_cfg(cfg)

    async def go():
        app = LL.LearnLinuxApp()
        async with app.run_test(size=(170, 50)) as pilot:
            await settle(app, pilot)
            app.continue_learning()
            await settle(app, pilot)
            await close_modals(app, pilot)
            body = str(app.query_one("#lesson-body").render())
            assert "your lab runs Rocky Linux 9" in body
            cfg["image"] = "ubuntu-26.04"
            app.cfg = cfg
            app.render_lesson()
            await settle(app, pilot)
            assert "your lab runs" not in str(app.query_one("#lesson-body").render())
    run(go())


LEAVE = ("form-cancel", "agree-cancel", "text-close")


def _modal_buttons(screen):
    """The enabled buttons of the window on top: id, or label for menu items (they have no id)."""
    out = []
    for b in screen.query("Button"):
        if not b.display or (b.disabled and b.id != "agree-ok") or getattr(b, "value", None) == "quit":
            continue
        out.append(b.id or "label:" + str(b.label))
    return sorted(set(out), key=lambda k: k in LEAVE)            # leave-buttons last


async def _press_in_window(app, pilot, key):
    s = app.screen
    if key == "agree-ok":
        s.query_one("#agree-input").value = "I agree"
        await pilot.pause()
    if key.startswith("label:"):
        b = next(b for b in s.query("Button") if "label:" + str(b.label) == key)
    else:
        b = s.query_one(f"#{key}")
    b.press()
    await settle(app, pilot)


def test_every_button_inside_every_window(app_env):
    """The walk (docs/LESSONS-FROM-BACKUPMANAGER.md): every page button, then every button in the window it opens,
    and in the window THAT opens — each from a fresh start, the way a person would, with "I agree" typed where it's
    asked. Nothing may crash. (The page buttons alone: test_every_page_and_button.)"""
    skip = {"upd-restart"}
    pressed = []

    async def go():
        app = LL.LearnLinuxApp()
        async with app.run_test(size=(170, 50)) as pilot:
            await settle(app, pilot)

            async def replay(view, bid, path):
                await close_modals(app, pilot)
                app.go(view)
                await settle(app, pilot)
                b = app.query_one(f"#{bid}")
                if not b.display or b.disabled:
                    return False
                b.press()
                await settle(app, pilot)
                for key in path:
                    if len(app.screen_stack) <= 1 or key not in _modal_buttons(app.screen):
                        return False
                    await _press_in_window(app, pilot, key)
                return True

            async def explore(view, bid, path, depth):
                if not await replay(view, bid, path):
                    return
                assert app._exception is None, f"crash after {view} › {bid} › {path}"
                assert app.is_running, f"the app stopped after {view} › {bid} › {path}"
                pressed.append((view, bid, *path))
                if depth == 0 or len(app.screen_stack) <= 1:
                    return
                for key in _modal_buttons(app.screen):
                    await explore(view, bid, [*path, key], depth - 1)

            pages = app.query_one("#pages")
            top = [b.id for b in app.query("Button") if pages not in b.ancestors]     # the top bar: menu, theme…
            assert "top-theme" in top and "nav-menu" in top
            for bid in top:
                await explore("view-home", bid, [], 2)
            for view in PAGES:
                app.go(view)
                await settle(app, pilot)
                ids = [b.id for b in app.query_one(f"#{view}").query("Button")
                       if b.id and b.display and not b.disabled and b.id not in skip]
                for bid in ids:
                    await explore(view, bid, [], 2)
            await close_modals(app, pilot)
            assert app._exception is None
    run(go())
    inside = [p for p in pressed if len(p) > 2]
    print(f"{len(pressed)} presses, {len(inside)} inside windows")
    assert len(inside) > 20, "the walk got into the windows"


def test_a_vm_only_exercise_is_a_note_in_the_container_lab(app_env):
    """Container lab, Module 6 (disks): the lesson says it needs the VM lab, runs no check, hides 💥, and ⏭ Skip
    moves on without asking."""
    cfg = LL.load_cfg()
    cfg["kind"] = "container"
    LL.save_cfg(cfg)
    calls = app_env

    async def go():
        app = LL.LearnLinuxApp()
        async with app.run_test(size=(170, 50)) as pilot:
            await settle(app, pilot)
            m6 = next(m for m in app.mods if m["number"] == 6)
            app.open_module(m6, 0)
            await settle(app, pilot)
            await close_modals(app, pilot)
            assert "needs the VM lab" in str(app.query_one("#lesson-body").render())
            assert "Not checked in the container lab" in str(app.query_one("#lesson-checks").render())
            calls.clear()
            app.lesson_tick(force=True)
            await settle(app, pilot)
            assert not [c for c in calls if c[0] != "terminal"]            # no check ran in a container
            app.do_lesson_skip()
            await settle(app, pilot)
            assert LL.ex_key(m6, m6["exercise"][0]) in LL.load_progress()["done"]
            assert not app.screen_stack[1:]                               # no "Skip this exercise?" window
    run(go())


def test_module_12_works_on_the_rocky_machine(app_env):
    """Module 12's exercises are on rocky: the lesson's first terminal button logs in there (its label says so),
    break and undo run on rocky, and an exercise on server goes back to the server terminal."""
    async def go():
        app = LL.LearnLinuxApp()
        async with app.run_test(size=(170, 50)) as pilot:
            await settle(app, pilot)
            await close_modals(app, pilot)
            m = next(x for x in app.mods if x["id"] == "12-red-hat-family")
            app.lesson_mod, app.lesson_idx = m, 1           # dnf: on rocky
            app.go("view-lesson")
            app.render_lesson()
            await settle(app, pilot)
            assert "Rocky terminal" in str(app.query_one("#lesson-term-server").label)
            app_env.clear()
            app.do_lesson_term_server()
            await settle(app, pilot)
            app.lesson_idx = len(m["exercise"]) - 1          # the break-fix: break and undo on rocky
            app.render_lesson()
            app.lesson_fault_worker(m, m["exercise"][-1], "break")
            await settle(app, pilot)
            assert [vm for vm, s in app_env if vm != "terminal"][-1:] == ["rocky"]
            m1 = app.mods[0]
            app.lesson_mod, app.lesson_idx = m1, 0
            app.render_lesson()
            await settle(app, pilot)
            assert "Server terminal" in str(app.query_one("#lesson-term-server").label)
    opened = []
    orig = LL.open_terminal
    LL.open_terminal = lambda cmd, title="": (opened.append(cmd), True)[1]
    try:
        run(go())
    finally:
        LL.open_terminal = orig
    assert opened and opened[0][-1] == "rocky", opened
