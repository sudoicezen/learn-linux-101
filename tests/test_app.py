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
    monkeypatch.setattr(ll, "network_state", lambda: "active")
    monkeypatch.setattr(ll, "preflight", lambda: [])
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
    """The lab was built with Debian 13; the modules are tested on Ubuntu: the lesson says so (and still works)."""
    cfg = LL.load_cfg()
    cfg["image"] = "debian-13"
    LL.save_cfg(cfg)

    async def go():
        app = LL.LearnLinuxApp()
        async with app.run_test(size=(170, 50)) as pilot:
            await settle(app, pilot)
            app.continue_learning()
            await settle(app, pilot)
            await close_modals(app, pilot)
            body = str(app.query_one("#lesson-body").render())
            assert "your lab runs Debian 13" in body
            cfg["image"] = "ubuntu-26.04"
            app.cfg = cfg
            app.render_lesson()
            await settle(app, pilot)
            assert "your lab runs" not in str(app.query_one("#lesson-body").render())
    run(go())
