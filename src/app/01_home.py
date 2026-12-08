    # ----- 🏠 home -----
    def refresh_home(self) -> None:
        self.reload()
        self.query_one("#home-status", Static).update(self.home_text())
        self.home_vms()

    def home_text(self, vms: list[dict] | None = None) -> str:
        p, mods = self.prog, self.mods
        lines = [f"[b]learn-linux-101[/b]  [dim]v{APP_VERSION}[/dim]", ""]
        cur = next((m for m in mods if m["id"] == p["current"].get("module")), None)
        target = cur if cur and cur["id"] not in p["modules"] else next_module(mods, p)
        if not mods:
            lines += ["[b]👋 Welcome![/b] No lab modules are installed yet.",
                      "Start with [b]🧩 Modules[/b] › install module 1.", ""]
        elif target:
            s = module_stats(target, p)
            lines += [f"[b]▶ Next up:[/b] module {target['number']} — {esc(target['title'])}",
                      f"   {bar(s['done'], s['total'])} {s['done']}/{s['total']} exercises"
                      + (f" · left off at [i]{esc(s['left_off'])}[/i]" if s["status"] == "active" and s["left_off"]
                         else ""), ""]
        else:
            lines += ["[b]🎉 You've finished every installed module.[/b] More in 🧩 Modules.", ""]
        n_done = sum(m["id"] in p["modules"] for m in mods)
        total = max(len(self.catalog.get("modules", [])), len(mods))
        lines.append(f"📈 {n_done} of {len(mods)} installed module(s) done · {total} in the course")
        if not lab_built(self.cfg):
            lines.append("🏗 The lab isn't built yet — [b]🏗 Lab Setup[/b].")
        elif vms is None:
            lines.append("🖥 Lab VMs: [dim]checking…[/dim]")
        else:
            lines.append("🖥 Lab VMs: " + " · ".join(f"{v['vm']} {self.state_icon(v['state'])} {v['state']}"
                                                   for v in vms))
        cached = [IMAGES[i]["name"] for i in IMAGES if image_path(i, self.cfg).is_file()]
        lines.append("💿 Images in the cache: " + (", ".join(cached) if cached else "none yet"))
        if self.update_info.get("newer"):
            lines.append(f"⬆ [b]Version {self.update_info['latest']} is out[/b] — ⬆ Updates.")
        return "\n".join(lines)

    @staticmethod
    def state_icon(state: str) -> str:
        return {"running": "🟢", "shut off": "⚫", "paused": "⏸", "not built": "⬜"}.get(state, "🟡")

    @work(thread=True, exclusive=True, group="home-vms")
    def home_vms(self) -> None:
        if not lab_built(self.cfg):
            return
        vms = lab_vms(self.cfg)
        self.call_from_thread(lambda: self.view == "view-home" and
                              self.query_one("#home-status", Static).update(self.home_text(vms)))

    def do_home_continue(self) -> None:
        self.continue_learning()

    def do_home_progress(self) -> None:
        self.go("view-progress")

    def do_home_modules(self) -> None:
        self.go("view-modules")

    def do_home_vms(self) -> None:
        self.go("view-vms")

    def do_home_setup(self) -> None:
        self.go("view-setup")

    def do_home_images(self) -> None:
        self.go("view-images")

