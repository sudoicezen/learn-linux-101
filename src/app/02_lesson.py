    # ----- ▶ lesson: the exercise you're on, checked every few seconds -----
    def continue_learning(self) -> None:
        """Open the lesson where the learner left off (or the next module)."""
        self.reload()
        if not self.mods:
            self.notify("Install a module first (start with module 1).", timeout=6)
            self.go("view-modules")
            return
        p = self.prog
        cur = next((m for m in self.mods if m["id"] == p["current"].get("module")), None)
        m = cur if cur and cur["id"] not in p["modules"] else next_module(self.mods, p)
        if m is None:
            self.notify("🎉 You've finished every installed module. Pick one to do again, or install more.", timeout=8)
            self.go("view-progress")
            return
        self.open_module(m)

    def open_module(self, m: dict, idx: int | None = None) -> None:
        p = self.prog
        if idx is None:
            s = module_stats(m, p)
            idx = next((i for i, e in enumerate(m["exercise"]) if e["id"] == s["left_off_id"]), None)
            if idx is None:
                idx = first_open(m, p) or 0
        self.lesson_mod, self.lesson_idx, self.lesson_results = m, idx, []
        self.lesson_hints = []
        t = p["touched"].get(m["id"], {})
        set_position(p, m, m["exercise"][idx])
        behind = self.modules_before(m)
        first_time = not t.get("asked_catchup")
        p["touched"][m["id"]]["asked_catchup"] = True
        save_progress(p)
        self.go("view-lesson")
        if behind and first_time and lab_built(self.cfg):
            names = ", ".join(str(e["number"]) for e in behind)
            self.ask("🔧 Catch up first?",
                     f"Module {m['number']} builds on module(s) {names}, which you haven't finished.\n\nA catch-up "
                     "sets the VMs up as if you had (it runs those modules' catch-up steps on the VMs — a few "
                     "minutes). Without it, some steps may not work.\n\n(Already did them some other way? Cancel. "
                     "🔧 Catch up… on this page does it later.)", "🔧 Catch up now", lambda: self.lesson_catchup(m))

    def modules_before(self, m: dict) -> list[dict]:
        """Catalog entries / installed modules before m that aren't finished."""
        seen = {x["id"]: {"id": x["id"], "number": x["number"]} for x in self.catalog.get("modules", [])}
        seen.update({x["id"]: {"id": x["id"], "number": x["number"]} for x in self.mods})
        return sorted((e for e in seen.values() if e["number"] < m["number"] and e["id"] not in self.prog["modules"]),
                      key=lambda e: e["number"])

    def lesson_ex(self) -> dict | None:
        m = self.lesson_mod
        return m["exercise"][self.lesson_idx] if m and 0 <= self.lesson_idx < len(m["exercise"]) else None

    def refresh_lesson(self) -> None:
        if self.lesson_mod is None:
            p = self.prog
            cur = next((m for m in self.mods if m["id"] == p["current"].get("module")), None)
            m = cur or next_module(self.mods, p)
            if m is not None:
                s = module_stats(m, p)
                self.lesson_mod = m
                self.lesson_idx = next((i for i, e in enumerate(m["exercise"]) if e["id"] == s["left_off_id"]),
                                       first_open(m, p) or 0)
        else:   # the module may have been updated or removed meanwhile
            m = next((x for x in self.mods if x["id"] == self.lesson_mod["id"]), None)
            self.lesson_mod = m
            if m:
                self.lesson_idx = min(self.lesson_idx, len(m["exercise"]) - 1)
        self.render_lesson()
        if self.lesson_mod and not self.lesson_results:
            self.lesson_tick(force=True)

    def render_lesson(self) -> None:
        m, e = self.lesson_mod, self.lesson_ex()
        head, body = self.query_one("#lesson-head", Static), self.query_one("#lesson-body", Static)
        for bid in ("lesson-prev", "lesson-next", "lesson-check", "lesson-hint", "lesson-solution", "lesson-skip",
                    "lesson-break", "lesson-undo", "lesson-catchup"):
            self.query_one(f"#{bid}", Button).disabled = e is None
        if m is None or e is None:
            head.update("[b]No lesson open[/b]")
            body.update(Text("No module is installed yet — 🧩 Modules (m › Modules) installs one.\n\n"
                             "Or, if they're all done: 📚 Module… picks one to do again."
                             if not self.mods else "Pick a module: 📚 Module…"))
            self.query_one("#lesson-checks", Static).update("")
            self.query_one("#lesson-msg", Static).update("")
            return
        p, key = self.prog, ex_key(m, e)
        done, broken = key in p["done"], key in p["broken"]
        s = module_stats(m, p)
        tag = "💥 Break-fix" if e.get("kind") == "breakfix" else f"Exercise {self.lesson_idx + 1}/{len(m['exercise'])}"
        head.update(f"[b]Module {m['number']}: {esc(m['title'])}[/b]   {bar(s['done'], s['total'], 16)} "
                    f"{s['done']}/{s['total']}" + ("   [green]✅ module done[/green]" if m["id"] in p["modules"] else ""))
        t = Text()
        t.append(f"{tag}: {e['title']}", style="bold")
        t.append("   ✅ done" if done else "", style="green")
        t.append(f"\n🖥 Do this on: {e.get('where', 'server')}", style="bold yellow")
        self.query_one("#lesson-term-server", Button).label = \
            f"🖥 {(extra_machine(e) or 'server').capitalize()} terminal"
        warn = system_warning(m, self.cfg)
        if warn:
            t.append(f"\n⚠ {warn}", style="yellow")
        note = vm_only_note(m, e, self.cfg)
        if note:
            t.append(f"\n📦 {note}", style="yellow")
        t.append("\n\n")
        if self.lesson_idx == 0 and not done:
            t.append(reflow(fill(m["intro"])) + "\n\n", style="italic")
        if e.get("intro"):
            t.append(reflow(fill(e["intro"])) + "\n\n")
        t.append(fill(e["steps"]).rstrip() + "\n")
        if done and e.get("done"):
            t.append("\n✔ " + reflow(fill(e["done"])) + "\n", style="green")
        if done and self.lesson_idx < len(m["exercise"]) - 1:
            t.append("\n✔ The checks pass. Finish any steps that are left, then ▶ Next.\n", style="bold green")
        body.update(t)
        if self.lesson_shown != (m["id"], self.lesson_idx):     # a new exercise: start at the top
            self.lesson_shown = (m["id"], self.lesson_idx)
            self.query_one("#lesson-text", VerticalScroll).scroll_home(animate=False)
        bf = e.get("kind") == "breakfix"
        self.query_one("#lesson-break", Button).display = bf and not broken and not done and not note
        self.query_one("#lesson-undo", Button).display = bf and broken
        self.query_one("#lesson-prev", Button).disabled = self.lesson_idx == 0
        self.query_one("#lesson-next", Button).disabled = self.lesson_idx >= len(m["exercise"]) - 1
        self.query_one("#lesson-skip", Button).disabled = done
        self.render_checks()

    def render_checks(self) -> None:
        m, e = self.lesson_mod, self.lesson_ex()
        if m is None or e is None:
            return
        key = ex_key(m, e)
        done, broken = key in self.prog["done"], key in self.prog["broken"]
        lines = ["[b]Checks[/b]"]
        if vm_only_note(m, e, self.cfg) and not done:
            lines.append("[dim]Not checked in the container lab — ⏭ Skip when you've read it.[/dim]")
        elif not e.get("check"):
            lines.append("[dim]No automatic check here — ⏭ Skip when you're done.[/dim]")
        elif e.get("kind") == "breakfix" and not broken and not done:
            lines.append("[dim]Press 💥 Break it! when you're ready: something on the VMs breaks, and these checks "
                         "tell you when it's fixed.[/dim]")
        else:
            res = {s: ok for ok, s in self.lesson_results}
            for c in e["check"]:
                says = fill(c["says"])
                ok = done or res.get(says)
                lines.append(("[green]✔[/green] " if ok else "[dim]·[/dim] ") + esc(says))
            if not done and self.lesson_watch is not None and self.lesson_watch.key == key:   # this exercise's
                for h in self.lesson_hints:
                    lines.append(f"[yellow]💡 {esc(h)}[/yellow]")
        self.query_one("#lesson-checks", Static).update("\n".join(lines))
        msg = []
        if self.lesson_busy:
            msg.append(f"[b]⏳ {self.lesson_busy.capitalize()} running on the VMs…[/b] "
                       f"{esc(getattr(self, 'lesson_busy_note', ''))}")
        elif not lab_built(self.cfg):
            msg.append("[yellow]The lab isn't built yet — 🏗 Lab Setup › ▶ Build / Start the lab.[/yellow]")
        elif self.lesson_reachable is False:
            msg.append(f"[yellow]{esc(self.lesson_down or START_VMS)}[/yellow]")
        elif self.lesson_checking:
            msg.append("[dim]Checking…[/dim]")
        elif self.lesson_last_check and e.get("check") and not done:
            msg.append(f"[dim]Checked {time.strftime('%H:%M:%S', time.localtime(self.lesson_last_check))} — again "
                       "every few seconds.[/dim]")
        if broken:
            msg.append("[red]💥 Broken — find out what's wrong and fix it.[/red] (↩ Put it back gives up.)")
        msg.append("\nWork in a terminal logged in to the VM: 🖥 Server terminal / 🖥 Client terminal.")
        self.query_one("#lesson-msg", Static).update("\n".join(msg))

    def lesson_tick(self, force: bool = False) -> None:
        """Every few seconds while the lesson is showing: check the exercise on the VMs."""
        m, e = self.lesson_mod, self.lesson_ex()
        if self.view != "view-lesson" or m is None or e is None or self.lesson_checking or not e.get("check") \
                or self.lesson_busy:
            return
        key = ex_key(m, e)
        if key in self.prog["done"] or not lab_built(self.cfg) or vm_only_note(m, e, self.cfg):
            return
        if e.get("kind") == "breakfix" and key not in self.prog["broken"]:
            return       # before it's broken, the checks pass anyway
        if not force and time.time() - self.lesson_last_check < 5:
            return
        self.lesson_checking = True
        self.lesson_check_worker(m, self.lesson_idx, e)

    @work(thread=True, exclusive=True, group="lesson-check")
    def lesson_check_worker(self, m: dict, idx: int, e: dict) -> None:
        results, unreachable = [], False
        for c in e["check"]:
            rc, _out = run_on(c["vm"], c["run"], self.cfg, timeout=40)
            unreachable = unreachable or rc in (124, 255)
            results.append((rc == 0, fill(c["says"])))
        hints, down = [], ""
        if unreachable:       # off, or running but locked out (a firewall, sshd): say which
            try:
                down = not_answering(e, START_VMS_HOW)
            except Exception:
                down = ""
        elif not all(ok for ok, _s in results):      # 👀 hints only while it's still open
            watch = self.lesson_watch
            if watch is None or watch.key != ex_key(m, e):
                watch = self.lesson_watch = LessonWatch(ex_key(m, e))
            try:
                watch.poll(e, lambda vm, s, t: run_on(vm, s, self.cfg, timeout=t))
                hints = watch.hints(e, results)
            except Exception:     # a hint is never worth breaking the lesson for
                hints = []
        self.call_from_thread(self.lesson_checked, m, idx, results, unreachable, hints, down)

    def lesson_checked(self, m: dict, idx: int, results: list, unreachable: bool, hints: list | None = None,
                       down: str = "") -> None:
        self.lesson_checking = False
        self.lesson_down = down
        self.lesson_hints = hints or []
        self.lesson_last_check = time.time()
        self.lesson_reachable = not unreachable
        if self.lesson_mod is None or self.lesson_mod["id"] != m["id"] or self.lesson_idx != idx:
            return
        e = m["exercise"][idx]
        if self.lesson_busy or (e.get("kind") == "breakfix" and ex_key(m, e) not in self.prog["broken"]):
            return       # a break/undo ran meanwhile: these results are about a state that's gone
        self.lesson_results = results
        if results and all(ok for ok, _s in results) and ex_key(m, e) not in self.prog["done"]:
            self.exercise_done(m, idx)
            return
        self.render_checks()

    def exercise_done(self, m: dict, idx: int, advance: bool = False) -> None:
        """Tick it off. The lesson stays on it (the checks can pass before the last steps are done) unless
        advance (⏭ Skip): the learner moves on with ▶ Next when they've finished."""
        e = m["exercise"][idx]
        finished = mark_done(self.prog, m, e)
        save_progress(self.prog)
        self.notify(f"⏭ {e['title']} — skipped." if advance else
                    f"✔ {e['title']} — the checks pass!\nFinish any steps that are left, then ▶ Next.", timeout=10)
        if finished:
            self.render_lesson()
            self.module_finished(m)
            return
        nxt = first_open(m, self.prog) if advance else None
        if nxt is not None:
            self.lesson_idx, self.lesson_results = nxt, []
            set_position(self.prog, m, m["exercise"][nxt])
            save_progress(self.prog)
        self.render_lesson()

    def module_finished(self, m: dict) -> None:
        nxt = next_module(self.mods, self.prog)
        later = [e for e in self.catalog.get("modules", []) if e["number"] > m["number"]
                 and not any(x["id"] == e["id"] for x in self.mods)]
        text = f"Module {m['number']}: {m['title']} — done! 🎉\n\n" + fill(m.get("summary", "")).strip()
        if nxt:
            self.ask("🎉 Module done", text, f"▶ Module {nxt['number']}", lambda: self.open_module(nxt), "success")
        elif later:
            self.ask("🎉 Module done", text + f"\n\nModule {later[0]['number']} isn't installed yet.",
                     "🧩 Install the next module", lambda: self.go("view-modules"), "success")
        else:
            self.show_text("🎉 Module done", text)

    # ----- the buttons -----
    def _lesson_move(self, step: int) -> None:
        m = self.lesson_mod
        if m is None:
            return
        self.lesson_idx = max(0, min(len(m["exercise"]) - 1, self.lesson_idx + step))
        self.lesson_results = []
        set_position(self.prog, m, m["exercise"][self.lesson_idx])
        save_progress(self.prog)
        self.render_lesson()
        self.lesson_tick(force=True)

    def do_lesson_prev(self) -> None:
        self._lesson_move(-1)

    def do_lesson_next(self) -> None:
        self._lesson_move(1)

    def do_lesson_check(self) -> None:
        e = self.lesson_ex()
        if e is None:
            return
        if not e.get("check"):
            self.notify("This exercise has no automatic check — ⏭ Skip marks it done.", timeout=6)
        elif e.get("kind") == "breakfix" and ex_key(self.lesson_mod, e) not in self.prog["broken"]:
            self.notify("Press 💥 Break it! first.", timeout=5)
        elif not lab_built(self.cfg):
            self.notify("The lab isn't built yet — 🏗 Lab Setup.", severity="warning", timeout=6)
        elif self.lesson_checking:
            self.notify("Already checking…", timeout=3)
        else:
            self.lesson_tick(force=True)
            self.render_checks()

    def do_lesson_hint(self) -> None:
        e = self.lesson_ex()
        if e:
            self.show_text("💡 Hint", fill(e.get("hint") or "No hint for this one — read the steps again, slowly."))

    def do_lesson_solution(self) -> None:
        e = self.lesson_ex()
        if e:
            self.ask("🔑 Show a solution?", "Try it yourself first — it sticks much better than reading the answer.",
                     "Show it", lambda: self.show_text("🔑 Solution", fill(e.get("solution") or
                                                                         "(No solution written for this one.)")))

    def lesson_is_busy(self) -> bool:
        if self.lesson_busy:
            self.notify(f"Wait — the {self.lesson_busy} is still running on the VMs.", severity="warning", timeout=5)
        return bool(self.lesson_busy)

    def do_lesson_skip(self) -> None:
        m, e = self.lesson_mod, self.lesson_ex()
        if m is None or e is None or self.lesson_is_busy():
            return
        if ex_key(m, e) in self.prog["broken"]:
            self.notify("It's 💥 broken on the VMs right now: fix it, or ↩ Put it back first — skipping would leave "
                        "the VMs broken.", severity="warning", timeout=8)
            return
        if e.get("check") and not vm_only_note(m, e, self.cfg):
            self.ask("⏭ Skip this exercise?", "It's marked done without being checked. Later exercises may "
                     "depend on what it sets up (🔧 Catch up… can do that for you).", "⏭ Skip it",
                     lambda: self.exercise_done(m, self.lesson_idx, advance=True), "warning")
        else:
            self.exercise_done(m, self.lesson_idx, advance=True)

    def do_lesson_break(self) -> None:
        m, e = self.lesson_mod, self.lesson_ex()
        if m is None or e is None or not e.get("break") or self.lesson_is_busy() or vm_only_note(m, e, self.cfg):
            return
        if not lab_built(self.cfg):
            self.notify("The lab isn't built yet — 🏗 Lab Setup.", severity="warning")
            return
        self.ask("💥 Ready?", f"{fill(e.get('intro', '')).strip()}\n\nSomething on the VMs will be broken on purpose. "
                 "Then find out what's wrong and fix it; the checks tell you when it's fixed.", "💥 Break it!",
                 lambda: self.lesson_run_fault(m, e, "break"), "error")

    def do_lesson_undo(self) -> None:
        m, e = self.lesson_mod, self.lesson_ex()
        if m and e and e.get("undo") and not self.lesson_is_busy():
            self.ask("↩ Put it back?", "Undoes the damage without you fixing it. The exercise isn't marked done "
                     "— try it again some time.", "↩ Put it back", lambda: self.lesson_run_fault(m, e, "undo"))

    def lesson_run_fault(self, m: dict, e: dict, what: str) -> None:
        if self.lesson_is_busy():
            return
        self.lesson_busy, self.lesson_busy_note, self.lesson_results = what, "", []
        self.render_checks()
        self.lesson_fault_worker(m, e, what)

    @work(thread=True, exclusive=True, group="lesson-fault", exit_on_error=False)
    def lesson_fault_worker(self, m: dict, e: dict, what: str) -> None:
        errors, done_on = [], []
        try:
            for vm in module_vms(m):
                if (e.get(what) or {}).get(vm):
                    rc, out = run_on(vm, e[what][vm], self.cfg, timeout=120)
                    if rc != 0:
                        errors.append(f"{vm}: {out[-400:] or rc}")
                        break
                    done_on.append(vm)
            if what == "break" and errors and done_on:      # half broken: put back what did break
                for vm in done_on:
                    run_on(vm, (e.get("undo") or {}).get(vm, "true"), self.cfg, timeout=120)
        except Exception as ex:                             # never leave the lesson stuck as "busy"
            errors.append(str(ex))
        self.call_from_thread(self.lesson_fault_done, m, e, what, errors)

    def lesson_fault_done(self, m: dict, e: dict, what: str, errors: list[str]) -> None:
        key = ex_key(m, e)
        self.lesson_busy = ""
        if errors:
            self.render_checks()
            self.result("💥" if what == "break" else "↩", False, "That didn't work on the VMs (are they running?):\n\n"
                        + "\n".join(errors))
            return
        if what == "break":
            self.prog["broken"][key] = time.time()
            self.notify("💥 Done. Now find out what's wrong and fix it.", timeout=8)
        else:
            self.prog["broken"].pop(key, None)
            self.notify("↩ Put back as it was.", timeout=6)
        save_progress(self.prog)
        self.lesson_results = []
        self.render_lesson()

    def do_lesson_term_server(self) -> None:
        self.ssh_into(extra_machine(self.lesson_ex()) or "server")   # Module 12: the rocky machine instead

    def do_lesson_term_client(self) -> None:
        self.ssh_into("client")

    def do_lesson_pick(self) -> None:
        self.reload()
        items: list[tuple[str, str | None]] = []
        for m in self.mods:
            s = module_stats(m, self.prog)
            mark = {"done": "✅", "active": "▶", "new": "⬜"}[s["status"]]
            items.append((f"{mark} {m['number']}. {m['title']}  ({s['done']}/{s['total']})", m["id"]))
        items += [("", None), ("🧩 Install more modules…", "@modules")]

        def picked(v: str | None) -> None:
            if v == "@modules":
                self.go("view-modules")
            elif v:
                m = next(x for x in self.mods if x["id"] == v)
                self.open_module(m)
        self.push_screen(MenuModal(items, "📚 Which module?", focus=(self.lesson_mod or {}).get("id")), picked)

    def do_lesson_catchup(self) -> None:
        m = self.lesson_mod
        if m is None:
            return
        if not lab_built(self.cfg):
            self.notify("The lab isn't built yet — 🏗 Lab Setup.", severity="warning")
            return
        if self.lesson_is_busy():
            return
        before_ids = {e["id"] for e in self.catalog.get("modules", []) if e["number"] < m["number"]} | \
            {x["id"] for x in self.mods if x["number"] < m["number"]}
        if not before_ids:
            self.notify(f"Module {m['number']} doesn't build on earlier modules — nothing to catch up.", timeout=6)
            return
        self.ask("🔧 Catch up the VMs?", f"Sets the VMs up as if you'd done every module before {m['number']} (it "
                 "runs their catch-up steps — safe to run again, a few minutes). What you've done in those "
                 "modules on the VMs is kept or redone; your ticks aren't changed.", "🔧 Catch up",
                 lambda: self.lesson_catchup(m))

    def lesson_catchup(self, m: dict) -> None:
        if self.lesson_is_busy():
            return
        self.lesson_busy, self.lesson_busy_note = "catch-up", ""
        self.render_checks()
        self.lesson_catchup_worker(m)

    @work(thread=True, exclusive=True, group="lesson-catchup", exit_on_error=False)
    def lesson_catchup_worker(self, m: dict) -> None:
        def say(text: str) -> None:
            def show() -> None:
                self.lesson_busy_note = text
                self.render_checks()
            self.call_from_thread(show)
        try:
            need, missing = modules_for_catchup(m, self.mods, self.catalog)
            if missing:
                ok, msg = False, ("Couldn't read " + ", ".join(missing) +
                                  " (no internet?). Install those modules first, then try again.")
            else:
                ok, msg = catch_up(need, self.cfg, say)
        except Exception as ex:                             # never leave the lesson stuck as "busy"
            ok, msg = False, f"The catch-up stopped: {ex}"
        self.call_from_thread(self.lesson_catchup_done, ok, msg)

    def lesson_catchup_done(self, ok: bool, msg: str) -> None:
        self.lesson_busy = ""
        self.result("🔧 Catch-up", ok, "The VMs are caught up." if ok else msg)
        self.render_checks()

