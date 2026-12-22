    # ----- 🧩 modules: install, update and remove them one by one -----
    MOD_STATE = {"installed": "✅ installed", "update": "⬆ update", "available": "📦 available",
                 "local": "✏️ local"}

    def refresh_modules(self) -> None:
        self.reload()
        t = self.query_one("#mod-table", DataTable)
        self.mod_items = module_rows(self.mods, self.catalog, self.prog)
        t.clear()
        for r in self.mod_items:
            done = sum(k.startswith(r["id"] + "/") for k in self.prog["done"])
            total = len(r["mod"]["exercise"]) if r["mod"] else (r["entry"] or {}).get("exercises", 0)
            prog = "✅ done" if r["id"] in self.prog["modules"] else (f"{done}/{total}" if done else "—")
            t.add_row(str(r["number"]), esc(short(r["title"], 64)), r["time"], self.MOD_STATE[r["state"]], prog)
        n = {k: sum(r["state"] == k for r in self.mod_items) for k in self.MOD_STATE}
        at = self.catalog.get("_at")
        src = f"list from GitHub, {when(at)}" if at else "list that came with this copy (GitHub not asked yet)"
        self.query_one("#mod-summary", Static).update(
            f"[b]{n['installed'] + n['update'] + n['local']} installed[/b] · {n['available']} more available"
            + (f" · [yellow]{n['update']} update(s)[/yellow]" if n["update"] else "") + f"   [dim]({src})[/dim]\n"
            "[dim]Enter on a module for what you can do with it. Removing one keeps your progress.[/dim]")

    def mod_selected(self) -> dict | None:
        return self.table_row("mod-table", getattr(self, "mod_items", []))

    def menu_mod_table(self) -> None:
        r = self.mod_selected()
        if not r:
            return
        acts = []
        if r["state"] == "available":
            acts.append(("➕ Install", "install"))
        if r["state"] == "update":
            acts.append(("⬆ Update to the newer version", "update"))
        if r["mod"]:
            acts += [("▶ Start / continue it", "go"), ("🗑 Remove…", "remove")]
        acts.append(("📖 Details", "details"))
        fns = {"install": self.do_mod_install, "update": self.do_mod_update, "remove": self.do_mod_remove,
               "details": self.do_mod_details, "go": lambda: self.open_module(r["mod"])}
        self.push_screen(MenuModal(acts, f"Module {r['number']}: {r['title']}"), lambda v: v and fns[v]())

    def do_mod_install(self) -> None:
        r = self.mod_selected()
        if not r:
            return
        if r["state"] != "available":
            self.notify("It's installed already." + (" ⬆ Update gets the newer version." if r["state"] == "update"
                                                    else ""), timeout=5)
            return
        self.mod_install_worker([r["entry"]])

    def do_mod_update(self) -> None:
        r = self.mod_selected()
        if not r:
            return
        if r["state"] != "update":
            self.notify("No newer version of this one." if r["mod"] else "Install it first.", timeout=5)
            return
        self.mod_install_worker([r["entry"]])

    def do_mod_install_all(self) -> None:
        todo = [r["entry"] for r in getattr(self, "mod_items", []) if r["state"] in ("available", "update")]
        if not todo:
            self.notify("Every module is installed and up to date.", timeout=5)
            return
        self.mod_install_worker(todo)

    @work(thread=True, exclusive=True, group="modules", exit_on_error=False)
    def mod_install_worker(self, entries: list[dict]) -> None:
        self.call_from_thread(self.notify, f"Installing {len(entries)} module(s)…", timeout=4)
        msgs, all_ok = [], True
        for e in entries:
            try:
                ok, msg = install_module(e)
            except Exception as ex:               # one bad entry mustn't take the app down
                ok, msg = False, f"{e.get('file', '?')}: {ex}"
            all_ok = all_ok and ok
            msgs.append(("✔ " if ok else "✘ ") + msg)
        self.call_from_thread(self._mod_installed, all_ok, msgs)

    def _mod_installed(self, ok: bool, msgs: list[str]) -> None:
        self.refresh_modules()
        if ok and len(msgs) == 1:
            self.notify(msgs[0], timeout=6)
        else:
            self.result("🧩 Modules", ok, "\n".join(msgs))

    def do_mod_remove(self) -> None:
        r = self.mod_selected()
        if not r or not r["mod"]:
            self.notify("That module isn't installed.", timeout=4)
            return
        m = r["mod"]

        def go() -> None:
            ok, msg = remove_module(m)
            if ok and self.lesson_mod and self.lesson_mod["id"] == m["id"]:
                self.lesson_mod = None
            self.refresh_modules()
            self.notify(msg, severity="information" if ok else "error", timeout=8)
        local = r["state"] == "local"
        self.ask_agree("🗑 Remove the module?", f"Module {m['number']}: {m['title']}\n\nIts file is deleted:\n  {m['_file']}"
                 "\n\nYour progress in it is kept (install it again to carry on). The VMs aren't changed."
                 + ("\n\n⚠ This one isn't in the catalog (a module you're writing?) — it can't be installed again "
                    "from here. Keep a copy if you need it." if local else ""), "🗑 Remove", go)

    def do_mod_details(self) -> None:
        r = self.mod_selected()
        if not r:
            return
        e, m = r["entry"] or {}, r["mod"]
        lines = [f"Module {r['number']}: {r['title']}", f"Time: {r['time'] or '?'}   ·   "
                 f"{self.MOD_STATE[r['state']]}", ""]
        if m:
            lines += [fill(m["intro"]).strip(), "", "Exercises:"]
            lines += [f"  {i + 1}. {x['title']}" + ("  (break-fix)" if x.get("kind") == "breakfix" else "")
                      for i, x in enumerate(m["exercise"])]
            lines += ["", f"File: {m['_file']}"]
        else:
            lines += [e.get("about", ""), "", f"{e.get('exercises', '?')} exercises. Install it to see them."]
        systems = module_systems(m) if m else (e.get("systems") or DEFAULT_SYSTEMS)
        lines.append("Written for: " + ", ".join(IMAGES.get(s, {}).get("name", s) for s in systems))
        if e.get("requires"):
            lines.append(f"Needs learn-linux-101 {e['requires']} or newer.")
        self.show_text("📖 Module details", "\n".join(lines))

    def do_mod_refresh(self) -> None:
        self.query_one("#mod-summary", Static).update("[dim]Asking GitHub for the list of modules…[/dim]")
        self.mod_refresh_worker()

    @work(thread=True, exclusive=True, group="catalog")
    def mod_refresh_worker(self) -> None:
        cat, where = fetch_catalog()
        self.call_from_thread(self._mod_refreshed, cat, where)

    def _mod_refreshed(self, cat: dict | None, where: str) -> None:
        if cat:
            self.catalog = cat
        self.refresh_modules()
        if where != "GitHub":
            self.notify(where, severity="warning", timeout=10)

