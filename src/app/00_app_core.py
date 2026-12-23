class LearnLinuxApp(App):
    """The app: a top bar with the ☰ menu, and one page at a time (ContentSwitcher). Each page's methods are in
    its own piece in src/app/. Buttons call do_<button id with _ for ->, tables' Enter calls menu_<table id>,
    showing a page calls refresh_<page>."""

    TITLE = "learn-linux-101"
    SUB_TITLE = f"v{APP_VERSION} · learn Linux by doing"
    CSS = """
    Input, Select > SelectCurrent { border: round $primary 60%; }
    Input:focus, Select:focus > SelectCurrent { border: round $accent; }
    Button { border: round $primary 45%; min-width: 6; padding: 0 1; height: 3; }
    Button:hover, Button:focus { border: round $accent; text-style: bold; }
    #top-bar { height: 3; background: $panel; }
    #top-bar Button { margin-right: 1; }
    #nav-location { padding: 1 2; width: 1fr; text-style: bold; color: $accent; }
    .hidden { display: none; }
    #pages { height: 1fr; }
    .view-pane { height: 1fr; padding: 0 1; }
    .toolbar { height: auto; min-height: 3; }
    .toolbar Button { margin-right: 1; }
    .summary { padding: 1 1 0 1; height: auto; }
    DataTable { height: 1fr; min-height: 6; margin: 1 0; }
    #home-cols { height: 1fr; }
    #home-left { width: 58%; padding: 1 1; }
    #home-right { width: 1fr; padding: 0 1; border-left: tall $panel; }
    #home-status { height: auto; margin-bottom: 1; }
    #home-buttons { height: auto; layout: grid; grid-size: 2; grid-gutter: 0 1; }
    #home-buttons Button { width: 100%; }
    #lesson-head { height: auto; padding: 1 1 0 1; }
    #lesson-cols { height: 1fr; }
    #lesson-text { width: 1fr; padding: 0 1; border: round $primary 40%; }
    #lesson-side { width: 44; padding: 0 1; }
    #lesson-checks { height: auto; border: round $primary 40%; padding: 0 1; margin-bottom: 1; }
    #lesson-msg { height: auto; padding: 0 1; }
    #img-progress { height: auto; margin: 0 1; }
    #img-bar { width: 60; }
    #setup-scroll, #upd-scroll { height: 1fr; padding: 1 1; }
    ModalScreen { align: center middle; }
    #modal-box { width: 92; max-width: 96%; height: auto; max-height: 90%; border: thick $accent;
                 background: $surface; padding: 1 2; }
    #modal-box Label { margin-top: 1; }
    #modal-box .form-note { margin-top: 1; }
    .modal-title { text-style: bold; color: $accent; margin-bottom: 1; }
    .modal-buttons { height: auto; margin-top: 1; }
    .modal-buttons Button { margin-right: 2; }
    #agree-box { width: 84; max-width: 96%; height: auto; max-height: 90%; border: heavy $error;
                 background: $surface; padding: 1 2; }
    #agree-head { color: $error; text-style: bold; margin-bottom: 1; }
    #agree-body { height: auto; max-height: 20; margin-bottom: 1; }
    #text-box { width: 100; max-width: 96%; height: 90%; border: thick $accent; background: $surface; padding: 1 2; }
    #text-scroll { height: 1fr; }
    MenuModal { align: center middle; }
    #menu-box { height: auto; max-height: 90%; border: round $accent; background: $panel; padding: 0 1; }
    .menu-title { color: $accent; text-style: bold; padding: 1 1; }
    .menu-heading { color: $text-muted; text-style: bold; padding: 1 1 0 1; }
    .menu-item { width: 100%; height: 1; border: none; background: $panel; content-align: left middle;
                 text-align: left; padding: 0 2; }
    .menu-item:hover, .menu-item:focus { background: $accent; color: auto 90%; border: none; tint: transparent; }
    """
    BINDINGS = [
        Binding("m", "menu", "Menu"),
        Binding("h", "go('view-home')", "Home"),
        Binding("l", "go('view-lesson')", "Lesson"),
        Binding("p", "go('view-progress')", "Progress"),
        Binding("v", "go('view-vms')", "Lab VMs"),
        Binding("f1", "help", "Help"),
        Binding("question_mark", "help", "Help", show=False),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self):
        super().__init__()
        self.cfg: dict = load_cfg()
        self.prog: dict = load_progress()
        self.mod_problems: list[str] = []
        self.mods: list[dict] = load_modules(problems=self.mod_problems)
        self.catalog: dict = cached_catalog()
        self.view = "view-home"
        self.update_info: dict = {}
        self.lesson_mod: dict | None = None
        self.lesson_idx = 0
        self.lesson_results: list[tuple[bool, str]] = []
        self.lesson_hints: list[str] = []            # 👀 what the watchers saw (src/lib/05w_watch.py)
        self.lesson_watch = None                     # LessonWatch of the exercise on screen
        self.lesson_checking = False
        self.lesson_busy_note = ""
        self.lesson_busy = ""          # "break", "undo" or "catch-up" while that runs on the VMs (no checks then)
        self.lesson_shown: tuple = ()  # which exercise the lesson text shows (scroll to the top only on a new one)
        self.lesson_last_check = 0.0
        self.lesson_reachable: bool | None = None
        self.lesson_down = ""          # why the VMs don't answer (not_answering), when they don't
        self.vm_rows: list[dict] = []
        self.img_stop = threading.Event()
        self.img_busy = ""

    # ----- layout -----
    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="top-bar"):
            yield Button("☰ Menu", variant="primary", id="nav-menu")
            yield Label(PAGES["view-home"], id="nav-location")
            yield Button("▶ Continue", variant="success", id="top-continue")
            yield Button("⬆ Update", variant="warning", id="top-update", classes="hidden")
            yield Button("🎨", id="top-theme")
            yield Button("❓ Help", id="top-help")
        with ContentSwitcher(initial="view-home", id="pages"):
            with Horizontal(id="view-home", classes="view-pane"):
                with Horizontal(id="home-cols"):
                    with VerticalScroll(id="home-left"):
                        yield Static("", id="home-status")
                        with Container(id="home-buttons"):
                            yield Button("▶ Continue learning", variant="success", id="home-continue")
                            yield Button("📈 Progress", id="home-progress")
                            yield Button("🧩 Modules", id="home-modules")
                            yield Button("🖥 Lab VMs", id="home-vms")
                            yield Button("🏗 Lab Setup", id="home-setup")
                            yield Button("💿 OS Images", id="home-images")
                    with VerticalScroll(id="home-right"):
                        yield Markdown(HELP["view-home"], id="home-md")
            with Vertical(id="view-lesson", classes="view-pane"):
                yield Static("", id="lesson-head")
                with Horizontal(id="lesson-cols"):
                    with VerticalScroll(id="lesson-text"):
                        yield Static("", id="lesson-body")
                    with VerticalScroll(id="lesson-side"):
                        yield Static("", id="lesson-checks")
                        yield Static("", id="lesson-msg")
                with Horizontal(classes="toolbar"):
                    yield Button("◀", id="lesson-prev")
                    yield Button("▶", id="lesson-next")
                    yield Button("✔ Check now", variant="primary", id="lesson-check")
                    yield Button("💡 Hint", id="lesson-hint")
                    yield Button("🔑 Solution", id="lesson-solution")
                    yield Button("⏭ Skip", id="lesson-skip")
                    yield Button("💥 Break it!", variant="error", id="lesson-break")
                    yield Button("↩ Put it back", variant="warning", id="lesson-undo")
                with Horizontal(classes="toolbar"):
                    yield Button("🖥 Server terminal", variant="success", id="lesson-term-server")
                    yield Button("🖥 Client terminal", variant="success", id="lesson-term-client")
                    yield Button("📚 Module…", id="lesson-pick")
                    yield Button("🔧 Catch up…", id="lesson-catchup")
            with Vertical(id="view-progress", classes="view-pane"):
                yield Static("", id="prog-summary", classes="summary")
                yield DataTable(id="prog-table", cursor_type="row", zebra_stripes=True)
                with Horizontal(classes="toolbar"):
                    yield Button("▶ Continue there", variant="success", id="prog-continue")
                    yield Button("📖 Exercises", id="prog-exercises")
                    yield Button("↺ Start over…", variant="warning", id="prog-reset")
                    yield Button("🔄 Refresh", id="prog-refresh")
            with Vertical(id="view-modules", classes="view-pane"):
                yield Static("", id="mod-summary", classes="summary")
                yield DataTable(id="mod-table", cursor_type="row", zebra_stripes=True)
                with Horizontal(classes="toolbar"):
                    yield Button("➕ Install", variant="success", id="mod-install")
                    yield Button("⬆ Update", variant="primary", id="mod-update")
                    yield Button("🗑 Remove…", variant="error", id="mod-remove")
                    yield Button("📥 Install all", id="mod-install-all")
                    yield Button("📖 Details", id="mod-details")
                    yield Button("🔄 Refresh list", id="mod-refresh")
            with Vertical(id="view-vms", classes="view-pane"):
                yield Static("", id="vm-summary", classes="summary")
                yield DataTable(id="vm-table", cursor_type="row", zebra_stripes=True)
                with Horizontal(classes="toolbar"):
                    yield Button("▶ Start", variant="success", id="vm-start")
                    yield Button("⏹ Shut down", id="vm-shutdown")
                    yield Button("⚡ Force off", variant="error", id="vm-force-off")
                    yield Button("🔄 Reboot", id="vm-reboot")
                    yield Button("🖥 Log in", variant="primary", id="vm-login")
                    yield Button("📺 Screen", id="vm-screen")
                    yield Button("▶▶ Start both", id="vm-start-all")
                with Horizontal(classes="toolbar"):
                    yield Button("📸 Save point…", variant="primary", id="vm-snap")
                    yield Button("↩ Go back…", variant="warning", id="vm-revert")
                    yield Button("🗑 Delete save point…", id="vm-snap-delete")
                    yield Button("⚙ Memory & CPUs…", id="vm-resources")
                    yield Button("🧱 Rebuild…", variant="error", id="vm-rebuild")
                    yield Button("🔍 Details", id="vm-details")
                    yield Button("🔄 Refresh", id="vm-refresh")
            with Vertical(id="view-images", classes="view-pane"):
                yield Static("", id="img-summary", classes="summary")
                yield DataTable(id="img-table", cursor_type="row", zebra_stripes=True)
                with Horizontal(id="img-progress"):
                    yield ProgressBar(total=100, show_eta=False, id="img-bar")
                    yield Label("", id="img-msg")
                with Horizontal(classes="toolbar"):
                    yield Button("⬇ Download", variant="success", id="img-download")
                    yield Button("✔ Verify", variant="primary", id="img-verify")
                    yield Button("🔍 Newer ones?", id="img-newer")
                    yield Button("⏹ Stop", variant="warning", id="img-stop")
                    yield Button("🗑 Delete…", variant="error", id="img-delete")
                    yield Button("📁 Cache folder…", id="img-folder")
            with Vertical(id="view-setup", classes="view-pane"):
                with VerticalScroll(id="setup-scroll"):
                    yield Static("", id="setup-status")
                with Horizontal(classes="toolbar"):
                    yield Button("🏗 Set up the lab…", variant="primary", id="setup-form")
                    yield Button("▶ Build / Start the lab", variant="success", id="setup-up")
                    yield Button("🧹 Remove the lab…", variant="error", id="setup-down")
                    yield Button("📜 The lab's scripts", id="setup-scripts")
                    yield Button("🔄 Refresh", id="setup-refresh")
            with Vertical(id="view-updates", classes="view-pane"):
                with VerticalScroll(id="upd-scroll"):
                    yield Static("", id="upd-status")
                with Horizontal(classes="toolbar"):
                    yield Button("🔍 Check now", variant="primary", id="upd-check")
                    yield Button("⬆ Install the update", variant="success", id="upd-install")
                    yield Button("🔁 Restart the app", id="upd-restart")
        yield Footer()

    def on_mount(self) -> None:
        if self.cfg.get("theme") in self.available_themes:
            self.theme = self.cfg["theme"]
        for tid, cols in (("prog-table", ("#", "Module", "Status", "Exercises", "Left off at", "Last worked on")),
                          ("mod-table", ("#", "Module", "Time", "Status", "Your progress")),
                          ("vm-table", ("VM", "State", "Address", "Memory", "CPUs", "Save points")),
                          ("img-table", ("System", "In the cache", "Size", "Downloaded", "Checked", "Lab uses"))):
            self.query_one(f"#{tid}", DataTable).add_columns(*cols)
        self.query_one("#img-progress").display = False
        self.go("view-home")
        self.set_interval(6, self.lesson_tick)
        if not OFFLINE:
            self.bg_catalog()
            if time.time() - float(self.cfg.get("update_checked") or 0) > UPDATE_CHECK_INTERVAL:
                self.bg_update_check()
        if self.mod_problems:
            self.notify("Some module files couldn't be used:\n" + "\n".join(self.mod_problems), severity="warning",
                        timeout=15)

    # ----- navigation -----
    def go(self, view: str) -> None:
        self.view = view
        self.query_one("#pages", ContentSwitcher).current = view
        self.query_one("#nav-location", Label).update(PAGES.get(view, ""))
        fn = getattr(self, "refresh_" + view.removeprefix("view-"), None)
        if fn:
            fn()

    def action_go(self, view: str) -> None:
        self.go(view)

    def action_menu(self) -> None:
        items: list[tuple[str, str | None]] = []
        for head, views in MENU:
            items.append((head, None))
            items += [(PAGES[v], v) for v in views]
        items += [("", None), ("🚪 Quit", "quit")]

        def picked(v: str | None) -> None:
            if v == "quit":
                self.action_quit()
            elif v:
                self.go(v)
        self.push_screen(MenuModal(items, focus=self.view), picked)

    def action_help(self) -> None:
        self.push_screen(TextModal(f"❓ {PAGES.get(self.view, '')}", HELP.get(self.view, ""), markdown=True))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        fn = getattr(self, "do_" + bid.replace("-", "_"), None)
        if fn:
            fn()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        fn = getattr(self, "menu_" + (event.data_table.id or "").replace("-", "_"), None)
        if fn:
            fn()

    def do_nav_menu(self) -> None:
        self.action_menu()

    def do_top_help(self) -> None:
        self.action_help()

    def do_top_continue(self) -> None:
        self.continue_learning()

    def do_top_update(self) -> None:
        self.go("view-updates")

    def do_top_theme(self) -> None:
        names = sorted(self.available_themes)

        def picked(v: str | None) -> None:
            if v:
                self.theme = v
                self.cfg["theme"] = v
                save_cfg(self.cfg)
        self.push_screen(MenuModal([(n, n) for n in names], "🎨 Colours", focus=self.theme), picked)

    # ----- shared helpers -----
    def reload(self) -> None:
        self.cfg, self.prog = load_cfg(), load_progress()
        self.mod_problems = []
        self.mods = [for_lab(m, self.cfg) for m in load_modules(problems=self.mod_problems)]

    def result(self, title: str, ok: bool, text: str) -> None:
        self.push_screen(TextModal(("✅ " if ok else "⚠️ ") + title, text))

    def show_text(self, title: str, text: str, markdown: bool = False) -> None:
        self.push_screen(TextModal(title, text, markdown))

    def ask(self, title: str, text: str, ok: str, then, variant: str = "primary") -> None:
        """A yes/no question: then() runs on OK."""
        self.push_screen(TextModal(title, text, ok=ok, variant=variant), lambda yes: yes and then())

    def action_quit(self) -> None:
        self.leave()

    def leave(self, code: int = 0) -> None:
        """Quit (or restart, code 75). Work on the VMs can't be interrupted: say so before waiting for it."""
        self.img_stop.set()            # a download stops at once (its .part is kept)
        if self.lesson_busy:
            self.ask("Still running", f"The {self.lesson_busy} is still running on the VMs; it can't be stopped "
                     "halfway. The app closes as soon as it has finished.", "Close when done",
                     lambda: self.exit(return_code=code), "warning")
            return
        self.exit(return_code=code)

    def ask_agree(self, title: str, text: str, ok: str, then) -> None:
        """For anything that deletes something: 'I agree' must be typed."""
        self.push_screen(AgreeModal(title, text, ok), lambda yes: yes and then())

    def table_row(self, tid: str, items: list):
        t = self.query_one(f"#{tid}", DataTable)
        i = t.cursor_row
        return items[i] if t.row_count and 0 <= i < len(items) else None

    def run_in_terminal(self, cmds: list[list[str]], intro: str, cwd: str | None = None) -> bool:
        """Leave the app for a moment and run commands in this terminal (they may ask for the sudo password).
        True when all of them worked."""
        ok = True
        try:
            with self.suspend():
                print(f"\n\033[1m{intro}\033[0m\n")
                try:
                    for cmd in cmds:
                        print(f"$ {shlex.join(cmd)}", flush=True)
                        if subprocess.run(cmd, cwd=cwd).returncode != 0:
                            ok = False
                            print("\n\033[31mThat didn't work (see above).\033[0m")
                            break
                except KeyboardInterrupt:      # Ctrl+C in the terminal stops the command, not the app
                    ok = False
                    print("\n\033[31mStopped.\033[0m")
                try:
                    input("\nPress Enter to go back to learn-linux-101… ")
                except (EOFError, KeyboardInterrupt):
                    pass
        except Exception as e:  # no real terminal (e.g. the tests)
            self.result("Run it yourself", False, f"This couldn't be run here ({e}). In a terminal:\n\n" +
                        "\n".join(("cd " + shlex.quote(cwd) + "\n" if cwd else "") + shlex.join(c) for c in cmds))
            return False
        self.refresh()
        return ok

    def ssh_into(self, vm: str) -> None:
        """A terminal logged in to a VM: a new window when there's a desktop, else this terminal for a while."""
        d = lab_dir(self.cfg)
        if not (d / "id_lab").exists():
            self.result("Log in", False, "The lab isn't built yet: 🏗 Lab Setup › ▶ Build / Start the lab.")
            return
        cmd = ["bash", str(d / "lab-ssh.sh"), vm]
        if open_terminal(cmd, f"lab: {vm}"):
            self.notify(f"Opened a terminal logged in to {vm}. (Leave it with: exit)", timeout=6)
        else:
            self.run_in_terminal([cmd], f"Logging in to {vm} — type exit to come back to the app.", str(d))

    # ----- background: module catalog and app updates -----
    @work(thread=True, exclusive=True, group="catalog")
    def bg_catalog(self) -> None:
        cat, _where = fetch_catalog()
        if cat:
            self.call_from_thread(self._catalog_loaded, cat)

    def _catalog_loaded(self, cat: dict) -> None:
        self.catalog = cat
        if self.view in ("view-modules", "view-progress", "view-home"):
            self.go(self.view)

    @work(thread=True, exclusive=True, group="update")
    def bg_update_check(self) -> None:
        info = check_for_update()
        self.call_from_thread(self._update_checked, info)

    def _update_checked(self, info: dict) -> None:
        self.update_info = info
        if not info.get("error"):
            self.cfg["update_checked"] = time.time()
            save_cfg(self.cfg)
        self.query_one("#top-update", Button).set_class(not info.get("newer"), "hidden")
        if self.view == "view-updates":
            self.refresh_updates()

