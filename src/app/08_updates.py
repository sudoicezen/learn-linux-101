    # ----- ⬆ updates -----
    def refresh_updates(self) -> None:
        i = self.update_info
        lines = [f"[b]This version:[/b] {APP_VERSION}   [dim]({esc(str(SCRIPT))})[/dim]",
                 "[dim]This copy is a git clone: updating runs git pull.[/dim]" if git_checkout() else "", ""]
        if not i:
            lines.append("Not checked yet — 🔍 Check now.")
        elif i.get("error"):
            lines.append(f"[yellow]Couldn't check: {esc(i['error'])}[/yellow]")
        elif i.get("newer"):
            lines += [f"[b green]⬆ Version {i['latest']} is out.[/b green]  ⬆ Install the update.", "",
                      "[b]What's new[/b]", "", esc(i.get("changelog") or "(no notes)")]
        else:
            lines.append(f"✔ You have the newest version (checked {when(i.get('at'))}).")
        n_upd = sum(r["state"] == "update" for r in module_rows(self.mods, self.catalog, self.prog))
        if n_upd:
            lines += ["", f"🧩 {n_upd} installed module(s) have a newer version — 🧩 Modules › ⬆ Update."]
        self.query_one("#upd-status", Static).update("\n".join(lines))
        self.query_one("#upd-install", Button).disabled = not i.get("newer")

    def do_upd_check(self) -> None:
        self.query_one("#upd-status", Static).update("[dim]Asking GitHub…[/dim]")
        self.bg_update_check()

    def do_upd_install(self) -> None:
        i = self.update_info
        if not i.get("newer"):
            return
        self.ask("⬆ Install the update?", f"learn-linux-101 {APP_VERSION} → {i['latest']}. "
                 + ("This copy is a git clone, so it runs git pull." if git_checkout() else
                    f"The current version is kept as {SCRIPT.name}.bak-{APP_VERSION}.")
                 + " Then restart the app to use it.", "⬆ Install", self.upd_install_worker, "success")

    @work(thread=True, exclusive=True, group="update")
    def upd_install_worker(self) -> None:
        ok, msg = install_update(self.update_info.get("latest", ""))
        self.call_from_thread(self._upd_installed, ok, msg)

    def _upd_installed(self, ok: bool, msg: str) -> None:
        if ok:
            self.update_info = {}
            self.query_one("#top-update", Button).set_class(True, "hidden")
            self.ask("⬆ Updated", msg + "\n\nRestart now to use the new version?", "🔁 Restart", self.do_upd_restart,
                     "success")
        else:
            self.result("⬆ Update", False, msg)
        self.refresh_updates()

    def do_upd_restart(self) -> None:
        self.exit(return_code=75)      # main() starts the script again


