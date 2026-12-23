    # ----- 🖥 lab VMs: only ll-server and ll-client -----
    def refresh_vms(self) -> None:
        self.reload()
        self.query_one("#vm-summary", Static).update("[dim]Asking libvirt…[/dim]")
        self.vm_worker()

    @work(thread=True, exclusive=True, group="vms")
    def vm_worker(self) -> None:
        rows, net = lab_vms(self.cfg), network_state(self.cfg)
        self.call_from_thread(self._vm_show, rows, net)

    def _vm_show(self, rows: list[dict], net: str) -> None:
        self.vm_rows = rows
        t = self.query_one("#vm-table", DataTable)
        t.clear()
        for r in rows:
            t.add_row(r["name"], f"{self.state_icon(r['state'])} {r['state']}", r["ip"] if r["exists"] else "—",
                      f"{r['mem_mb']} MB" if r["mem_mb"] else "—", str(r["vcpus"] or "—"),
                      ", ".join(r["snapshots"]) or "—")
        ct = lab_kind(self.cfg) == "container"
        if not shutil.which("podman" if ct else "virsh"):
            msg = (f"[yellow]{'podman' if ct else 'libvirt'} isn't installed here.[/yellow] 🏗 Lab Setup says what "
                   "to install.")
        elif not any(r["exists"] for r in rows):
            msg = f"The lab's {'containers' if ct else 'VMs'} aren't built yet — 🏗 Lab Setup › ▶ Build / Start the lab."
        elif ct:
            msg = (f"Lab network {NET_NAME}: {net} · system: {IMAGES.get(self.cfg.get('image', DEFAULT_IMAGE), {}).get('name', '?')} "
                   "· two containers (rootless podman)\n"
                   "[dim]Only the lab's own containers are shown and changed. Enter on one for everything you can "
                   "do.[/dim]")
        else:
            kind = {"zvol": "ZFS zvols", "btrfs": "a Btrfs subvolume", "dir": "a folder"}.get(
                self.cfg.get("store_kind", ""), "?")
            msg = (f"Lab network {NET_NAME}: {net} · system: {IMAGES.get(self.cfg.get('image', DEFAULT_IMAGE), {}).get('name', '?')} "
                   f"· disks in {kind} ({esc(self.cfg.get('store', '?'))})\n"
                   "[dim]Only the lab's own VMs are shown and changed. Enter on a VM for everything you can do.[/dim]")
        self.query_one("#vm-summary", Static).update(msg)

    def vm_selected(self, need_built: bool = True) -> dict | None:
        r = self.table_row("vm-table", self.vm_rows)
        if r is None:
            self.notify("Pick a VM in the list first.", timeout=4)
        elif need_built and not r["exists"]:
            self.notify(f"{r['name']} isn't built yet — 🏗 Lab Setup.", timeout=5)
            return None
        return r

    def menu_vm_table(self) -> None:
        r = self.vm_selected(need_built=False)    # a VM that isn't built still needs 🧱 Rebuild and 🔍 Details
        if not r:
            return
        items = [("▶ Start", "vm-start"), ("⏹ Shut down", "vm-shutdown"), ("⚡ Force off", "vm-force-off"),
                 ("🔄 Reboot", "vm-reboot"), ("🖥 Log in", "vm-login"), ("📺 Screen", "vm-screen"),
                 ("📸 Make a save point…", "vm-snap"), ("↩ Go back to a save point…", "vm-revert"),
                 ("🗑 Delete a save point…", "vm-snap-delete"), ("⚙ Memory & CPUs…", "vm-resources"),
                 ("🧱 Rebuild…", "vm-rebuild"), ("🔍 Details", "vm-details")]
        self.push_screen(MenuModal(items, f"🖥 {r['name']} ({r['state']})"),
                         lambda v: v and getattr(self, "do_" + v.replace("-", "_"))())

    def _vm_act(self, action: str) -> None:
        r = self.vm_selected()
        if r:
            self.vm_action_worker(r["vm"], action)

    @work(thread=True, group="vm-action")
    def vm_action_worker(self, vm: str, action: str) -> None:
        ok, msg = vm_action(vm, action, self.cfg)
        self.call_from_thread(self.notify, f"{dom(vm)}: {msg}" if not ok else
                              f"{dom(vm)}: " + {"start": "starting", "shutdown": "shutting down",
                                                "force-off": "switched off", "reboot": "rebooting"}[action],
                              severity="information" if ok else "error", timeout=6)
        time.sleep(2)
        self.call_from_thread(self.refresh_vms)

    def do_vm_start(self) -> None:
        self._vm_act("start")

    def do_vm_shutdown(self) -> None:
        self._vm_act("shutdown")

    def do_vm_force_off(self) -> None:
        r = self.vm_selected()
        if r:
            self.ask("⚡ Force off?", f"Like pulling the plug of {r['name']}: anything not saved in it is lost. Use "
                     "⏹ Shut down unless it hangs.", "⚡ Force off", lambda: self.vm_action_worker(r["vm"], "force-off"),
                     "error")

    def do_vm_reboot(self) -> None:
        self._vm_act("reboot")

    def do_vm_start_all(self) -> None:
        if not lab_built(self.cfg):
            self.notify("The lab isn't built yet — 🏗 Lab Setup.", timeout=5)
            return
        self.vm_start_all_worker()

    @work(thread=True, group="vm-action")
    def vm_start_all_worker(self) -> None:
        virsh("net-start", NET_NAME)
        out = [f"{dom(vm)}: {vm_action(vm, 'start', self.cfg)[1]}" for vm in VMS]
        self.call_from_thread(self.notify, "\n".join(out), timeout=6)
        time.sleep(2)
        self.call_from_thread(self.refresh_vms)

    def do_vm_login(self) -> None:
        r = self.vm_selected()
        if r:
            self.ssh_into(r["vm"])

    def do_vm_screen(self) -> None:
        r = self.vm_selected()
        if r and lab_kind(self.cfg) == "container":
            self.result("📺 Screen", False, "A container has no screen. When SSH doesn't let you in (a firewall rule, "
                        f"sshd stopped), this gets you a root shell inside it anyway (lab-podman.sh is podman with the "
                        f"lab's own storage):\n\n  {lab_dir(self.cfg)}/lab-podman.sh exec -it {r['name']} bash\n\n"
                        "(Leave it with exit.)")
        elif r and not open_screen(r["vm"]):
            self.result("📺 Screen", False, "virt-viewer isn't installed, or there's no desktop here. Other ways to "
                        f"see its screen:\n\n  virt-manager  (double-click {r['name']})\n  virsh -c qemu:///system "
                        f"console {r['name']}   (a text console; leave it with Ctrl+])\n\nInstall virt-viewer:  sudo "
                        "apt install virt-viewer")

    # ----- save points -----
    def do_vm_snap(self) -> None:
        r = self.vm_selected()
        if not r:
            return
        default = datetime.now().strftime("before-%m%d-%H%M")
        zfs = self.cfg.get("store_kind") == "zvol"

        def go(v: dict | None) -> None:
            if not v:
                return
            vms = [x["vm"] for x in self.vm_rows if x["exists"]] if v["which"] == "both" else [r["vm"]]
            if zfs:
                cmds = [c for vm in vms for c in save_point_cmds(vm, v["name"], self.cfg, "create")]
                self.run_in_terminal(cmds, "📸 Making the save point (ZFS snapshots — needs sudo):")
                self.refresh_vms()
            else:
                self.vm_snap_worker(vms, v["name"], "create")
        self.push_screen(FormModal("📸 Make a save point", [
            {"kind": "note", "value": "A save point is a snapshot: everything on the VM right now, to come back to "
                                      "with ↩ Go back. Make one before something risky."
                                      + ("\n[dim]This lab's disks are ZFS zvols: these are ZFS snapshots (they need "
                                         "sudo).[/dim]" if zfs else "\n[dim]A running VM's memory is saved too: "
                                                                    "going back resumes it as it was.[/dim]")},
            {"kind": "input", "id": "name", "label": "Name (letters, digits, - _ .):", "value": default},
            {"kind": "select", "id": "which", "label": "Of:", "value": "both",
             "options": [("Both VMs (the whole lab)", "both"), (f"Only {r['name']}", "one")]},
        ], "📸 Make it", "success", lambda v: None if SP_RE.match(v["name"]) else "Use letters, digits, - _ . (no "
                                                                                   "spaces), at most 40."), go)

    def _pick_save_point(self, title: str, then) -> None:
        r = self.vm_selected()
        if not r:
            return
        if not r["snapshots"]:
            self.notify(f"{r['name']} has no save points.", timeout=5)
            return
        self.push_screen(MenuModal([(s, s) for s in r["snapshots"]], f"{title} — {r['name']}"),
                         lambda name: name and then(r, name))

    def do_vm_revert(self) -> None:
        def go(r: dict, name: str) -> None:
            both = all(name in v["snapshots"] for v in self.vm_rows if v["exists"])
            vms = [v["vm"] for v in self.vm_rows if v["exists"]] if both else [r["vm"]]

            def run() -> None:
                if self.cfg.get("store_kind") == "zvol":
                    cmds = [c for vm in vms for c in save_point_cmds(vm, name, self.cfg, "revert")]
                    self.run_in_terminal(cmds, f"↩ Going back to {name} (ZFS rollback — needs sudo):")
                    self.refresh_vms()
                else:
                    self.vm_snap_worker(vms, name, "revert")
            self.ask_agree("Go back to a save point?", f"{', '.join(dom(v) for v in vms)} go back to how they were at "
                           f"'{name}'. Everything changed on them since is lost"
                           + (" (on a ZFS lab, later save points too)" if self.cfg.get("store_kind") == "zvol" else "")
                           + ".\n\nYour ticks in the lessons aren't changed.", "↩ Go back", run)
        self._pick_save_point("↩ Go back to", go)

    def do_vm_snap_delete(self) -> None:
        def go(r: dict, name: str) -> None:
            def run() -> None:
                if self.cfg.get("store_kind") == "zvol":
                    self.run_in_terminal(save_point_cmds(r["vm"], name, self.cfg, "delete"),
                                         f"🗑 Deleting the save point {name}:")
                    self.refresh_vms()
                else:
                    self.vm_snap_worker([r["vm"]], name, "delete")
            self.ask_agree("🗑 Delete the save point?", f"'{name}' of {r['name']} is deleted (the VM itself isn't "
                     "changed).", "🗑 Delete", run)
        self._pick_save_point("🗑 Delete", go)

    @work(thread=True, group="vm-snap")
    def vm_snap_worker(self, vms: list[str], name: str, what: str) -> None:
        self.call_from_thread(self.notify, {"create": "📸 Saving…", "revert": "↩ Going back…",
                                            "delete": "🗑 Deleting…"}[what], timeout=4)
        out, ok = [], True
        for vm in vms:
            good, msg = save_point(vm, name, self.cfg, what)
            ok = ok and good
            out.append(f"{dom(vm)}: {msg}")
        self.call_from_thread(self.result, "📸 Save points", ok, "\n".join(out))
        self.call_from_thread(self.refresh_vms)

    def do_vm_resources(self) -> None:
        r = self.vm_selected()
        if not r:
            return
        if r["state"] != "shut off":
            self.notify(f"Shut {r['name']} down first (⏹ Shut down).", timeout=6)
            return

        def check(v: dict) -> str | None:
            if not (v["mem"].isdigit() and 512 <= int(v["mem"]) <= 16384):
                return "Memory: a number of MB between 512 and 16384."
            if not (v["cpus"].isdigit() and 1 <= int(v["cpus"]) <= 8):
                return "CPUs: 1 to 8."
            return None

        def go(v: dict | None) -> None:
            if v:
                ok, msg = set_resources(r["vm"], int(v["mem"]), int(v["cpus"]), self.cfg)
                self.notify(msg, severity="information" if ok else "error", timeout=8)
                self.refresh_vms()
        self.push_screen(FormModal(f"⚙ {r['name']}: memory & CPUs", [
            {"kind": "note", "value": "Used from its next start. 1536 MB and 2 CPUs are enough for every module."},
            {"kind": "input", "id": "mem", "label": "Memory (MB):", "value": str(r["mem_mb"] or 1536)},
            {"kind": "input", "id": "cpus", "label": "CPUs:", "value": str(r["vcpus"] or 2)},
        ], "Save", "primary", check), go)

    def do_vm_rebuild(self) -> None:
        r = self.vm_selected(need_built=False)
        if not r:
            return
        d = lab_dir(self.cfg)
        if not (d / "lab-down.sh").exists():
            self.notify("The lab isn't set up yet — 🏗 Lab Setup.", timeout=5)
            return

        def run() -> None:
            ok = self.run_in_terminal([["bash", "lab-down.sh", r["vm"]], ["bash", "lab-up.sh"]],
                                      f"🧱 Rebuilding {r['name']}: removing it, then building a fresh one.", str(d))
            self.refresh_vms()
            if ok and self.prog["modules"]:
                self.ask("🔧 Catch it up?", f"The new {r['name']} is like the first day. To carry on where you are, "
                         "the lesson's 🔧 Catch up… sets the VMs up as if you'd done the modules before it.",
                         "▶ Open the lesson", lambda: self.go("view-lesson"))
        self.ask_agree(f"Rebuild {r['name']}?", f"{r['name']} and its disks are deleted, with its save points, and a "
                       "fresh one is built from the system image (a few minutes; asks for sudo).\n\nYour progress in "
                       "the lessons is kept.", "🧱 Rebuild", run)

    def do_vm_details(self) -> None:
        r = self.vm_selected(need_built=False)
        if not r:
            return
        lines = [f"{r['name']}   {r['state']}", f"Address: {r['ip']}   (log in: ./lab-ssh.sh {r['vm']}, user lab, "
                 f"password {PASSWORD})", f"Memory: {r['mem_mb'] or '?'} MB   CPUs: {r['vcpus'] or '?'}", "",
                 "Disks:"] + [f"  • {x}" for x in r["disks"] or ["(none)"]] + ["", "Save points:"] + \
            [f"  • {s}" for s in r["snapshots"] or ["(none)"]]
        self.show_text(f"🔍 {r['name']}", "\n".join(lines))

    def do_vm_refresh(self) -> None:
        self.refresh_vms()

