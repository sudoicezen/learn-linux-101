    # ----- 📈 progress: every module, how far, where you left off -----
    def progress_rows(self) -> list[dict]:
        installed = {m["id"]: m for m in self.mods}
        rows = []
        for e in self.catalog.get("modules", []):
            if e["id"] not in installed:
                rows.append({"number": e["number"], "title": e["title"], "mod": None, "entry": e,
                             "total": e.get("exercises", 0)})
        rows += [{"number": m["number"], "title": m["title"], "mod": m, "entry": None, "total": len(m["exercise"])}
                 for m in self.mods]
        return sorted(rows, key=lambda r: r["number"])

    def refresh_progress(self) -> None:
        self.reload()
        p, t = self.prog, self.query_one("#prog-table", DataTable)
        self.prog_items = self.progress_rows()
        t.clear()
        ex_done = ex_total = 0
        for r in self.prog_items:
            m = r["mod"]
            if m is None:
                done = sum(k.startswith(r["entry"]["id"] + "/") for k in p["done"])
                status = "✅ done (not installed)" if r["entry"]["id"] in p["modules"] else "📦 not installed"
                left, last = "", p["touched"].get(r["entry"]["id"], {}).get("last")
            else:
                s = module_stats(m, p)
                done, left, last = s["done"], s["left_off"] if s["status"] == "active" else "", s["last"]
                status = {"done": "✅ done", "active": "▶ in progress", "new": "⬜ not started"}[s["status"]]
                if any(k.startswith(m["id"] + "/") for k in p["broken"]):
                    status += " 💥"
            ex_done += done
            ex_total += r["total"]
            t.add_row(str(r["number"]), esc(short(r["title"], 50)), status,
                      f"{bar(done, r['total'])} {done}/{r['total']}" if r["total"] else "—", esc(short(left, 40)), when(last))
        n = len(self.prog_items)
        finished = sum(1 for r in self.prog_items if (r["mod"] or r["entry"])["id"] in p["modules"])
        pct = round(100 * ex_done / ex_total) if ex_total else 0
        cur = next((m for m in self.mods if m["id"] == p["current"].get("module")), None)
        where = ""
        if cur:
            s = module_stats(cur, p)
            where = (f"\nYou left off in module {cur['number']} — {esc(cur['title'])}"
                     + (f", at [i]{esc(s['left_off'])}[/i]" if s["left_off"] else "") + f" ({when(s['last'])}).")
        self.query_one("#prog-summary", Static).update(
            f"[b]{finished} of {n} module(s) done[/b] · {ex_done}/{ex_total} exercises ({pct}%)   "
            f"{bar(ex_done, ex_total, 24)}{where}\n[dim]Enter on a module for what you can do with it.[/dim]")

    def prog_selected(self) -> dict | None:
        return self.table_row("prog-table", getattr(self, "prog_items", []))

    def menu_prog_table(self) -> None:
        r = self.prog_selected()
        if not r:
            return
        if r["mod"] is None:
            self.push_screen(MenuModal([("🧩 Install it (🧩 Modules)", "install")],
                                       f"Module {r['number']}: {r['title']}"),
                             lambda v: v and self.go("view-modules"))
            return
        acts = {"go": self.do_prog_continue, "list": self.do_prog_exercises, "reset": self.do_prog_reset,
                "done": lambda: self.prog_mark_done(r["mod"])}
        self.push_screen(MenuModal([("▶ Continue there", "go"), ("📖 Its exercises", "list"),
                                    ("↺ Start it over…", "reset"), ("✅ Mark it all done…", "done")],
                                   f"Module {r['number']}: {r['title']}"), lambda v: v and acts[v]())

    def do_prog_continue(self) -> None:
        r = self.prog_selected()
        if not r:
            return
        if r["mod"] is None:
            self.notify("Install it first (🧩 Modules).", timeout=5)
            return
        self.open_module(r["mod"])

    def do_prog_exercises(self) -> None:
        r = self.prog_selected()
        if not r or r["mod"] is None:
            return
        m, p = r["mod"], self.prog
        s = module_stats(m, p)
        lines = [f"Module {m['number']}: {m['title']}   ({s['done']}/{s['total']} done)", ""]
        for i, e in enumerate(m["exercise"]):
            k = ex_key(m, e)
            mark = "✅" if k in p["done"] else ("👉" if e["id"] == s["left_off_id"] else "⬜")
            lines.append(f" {mark} {i + 1}. {e['title']}" + ("   💥 broken right now" if k in p["broken"] else ""))
        self.show_text("📖 Exercises", "\n".join(lines))

    def do_prog_reset(self) -> None:
        r = self.prog_selected()
        if not r:
            return
        mid = (r["mod"] or r["entry"])["id"]

        def go() -> None:
            reset_module(self.prog, mid)
            save_progress(self.prog)
            if self.lesson_mod and self.lesson_mod["id"] == mid:
                self.lesson_mod = None
            self.refresh_progress()
            self.notify(f"Module {r['number']} starts over.", timeout=5)
        self.ask("↺ Start it over?", f"Forgets which exercises of module {r['number']} you've done, so it starts "
                 "from the beginning. The VMs aren't changed.", "↺ Start over", go, "warning")

    def prog_mark_done(self, m: dict) -> None:
        def go() -> None:
            for e in m["exercise"]:
                mark_done(self.prog, m, e)
            save_progress(self.prog)
            self.refresh_progress()
        self.ask("✅ Mark it all done?", f"Every exercise of module {m['number']} is ticked off (e.g. you know this "
                 "already). Before the next module, 🔧 Catch up… sets the VMs up as if you'd done it.", "✅ Mark done",
                 go)

    def do_prog_refresh(self) -> None:
        self.refresh_progress()

