    # ----- 🏗 lab setup: where the VMs go, what they run; build, remove -----
    def refresh_setup(self) -> None:
        self.reload()
        self.query_one("#setup-status", Static).update(self.setup_text(None, None))
        self.setup_worker()

    @work(thread=True, exclusive=True, group="setup")
    def setup_worker(self) -> None:
        problems = preflight()
        vms = lab_vms(self.cfg) if shutil.which("virsh") else []
        self.call_from_thread(lambda: self.view == "view-setup" and
                              self.query_one("#setup-status", Static).update(self.setup_text(problems, vms)))

    def setup_text(self, problems: list[str] | None, vms: list[dict] | None) -> str:
        c = self.cfg
        lines = ["[b]The lab[/b]", ""]
        if not c.get("store"):
            lines += ["Not set up yet. [b]🏗 Set up the lab…[/b] asks where the VMs go and what they run, and writes "
                      "the lab's scripts.", ""]
        else:
            img = IMAGES.get(c.get("image", DEFAULT_IMAGE), {})
            kind = {"zvol": "ZFS zvols in", "btrfs": "a Btrfs subvolume:", "dir": "the folder"}.get(c["store_kind"], "")
            lines += [f"Lab folder:   {esc(str(lab_dir(c)))}   [dim](the scripts and the SSH key)[/dim]",
                      f"System:       {img.get('name', '?')}" + ("" if image_path(c.get('image', DEFAULT_IMAGE), c)
                                                                 .is_file() else "  [dim](not in the image cache "
                                                                                 "yet — building downloads it)[/dim]"),
                      f"VM disks:     {kind} {esc(c['store'])}",
                      f"Memory:       {c.get('ram', 1536)} MB per VM", ""]
        if vms is None:
            lines.append("[dim]Looking at this computer…[/dim]")
        else:
            lines.append("[b]The VMs[/b]   " + ("  ".join(f"{v['name']}: {self.state_icon(v['state'])} {v['state']}"
                                                         for v in vms) or "—"))
            lines += ["", "[b]This computer[/b]"]
            lines += [f"[yellow]⚠ {esc(p)}[/yellow]" for p in problems or []] or \
                ["✔ libvirt/KVM, virt-install, qemu-img, curl and ssh are all there, and you may use libvirt."]
        return "\n".join(lines)

    def do_setup_refresh(self) -> None:
        self.refresh_setup()

    def do_setup_form(self) -> None:
        c = self.cfg
        opts = storage_options()
        self.setup_opts = opts
        cur = next((str(i) for i, o in enumerate(opts) if o["where"] and o["where"] == c.get("store")), None)
        if cur is None and c.get("store"):
            cur = str(len(opts) - 1)        # their own folder
        custom = c.get("store", "") if cur == str(len(opts) - 1) else ""
        img_opts = [(f"{v['name']} — {v['note']}" + (" (in the cache)" if image_path(k, c).is_file() else ""), k)
                    for k, v in IMAGES.items()]
        fields = [
            {"kind": "note", "value": "Two small VMs, [b]server[/b] and [b]client[/b], on a private network only "
                                      "this computer can reach. About 6 GB of disk is used (up to 34 GB if they "
                                      "fill up)."},
            {"kind": "input", "id": "dir", "label": "Lab folder (its scripts and SSH key):",
             "value": str(lab_dir(c))},
            {"kind": "select", "id": "image", "label": "System in the VMs:", "value": c.get("image", DEFAULT_IMAGE),
             "options": img_opts},
            {"kind": "select", "id": "store", "label": "Where the VMs' disks go (there's no default — pick one):",
             "value": cur or "", "options": [("— pick one —", "")] + [(o["label"], str(i)) for i, o in enumerate(opts)]},
            {"kind": "input", "id": "custom", "label": "…if you picked 'Another folder': which one",
             "value": custom, "placeholder": "/srv/ll101-vms"},
            {"kind": "select", "id": "ram", "label": "Memory per VM:", "value": str(c.get("ram", 1536)),
             "options": [("1.5 GB (enough for every module)", "1536"), ("2 GB", "2048"), ("3 GB", "3072")]},
        ]

        def where_of(v: dict) -> tuple[str, str]:
            o = opts[int(v["store"])]
            return o["kind"], (o["where"] or os.path.expanduser(v["custom"]).rstrip("/"))

        def check(v: dict) -> str | None:
            if not v["store"]:
                return "Pick where the VMs' disks go."
            if not os.path.expanduser(v["dir"]).startswith("/"):
                return "The lab folder: a full path, please."
            kind, where = where_of(v)
            if not where.startswith("/") and kind != "zvol":
                return "Type the folder for the disks (a full path)."
            if v["image"] != DEFAULT_IMAGE and not self.cfg.get("_warned_image"):
                self.cfg["_warned_image"] = True
                return (f"Note: the modules are written for {IMAGES[DEFAULT_IMAGE]['name']}; with "
                        f"{IMAGES[v['image']]['name']} some steps and checks won't work. Press the button again to "
                        "use it anyway.")
            return None

        def go(v: dict | None) -> None:
            self.cfg.pop("_warned_image", None)
            if not v:
                return
            kind, where = where_of(v)
            free = opts[int(v["store"])]["free"] if opts[int(v["store"])]["where"] else _free(where)
            built = any(r["exists"] for r in lab_vms(self.cfg)) if shutil.which("virsh") else False

            def write() -> None:
                new = dict(self.cfg, dir=os.path.expanduser(v["dir"]).rstrip("/"), store_kind=kind, store=where,
                           ram=int(v["ram"]), image=v["image"])
                try:                     # the scripts first: the settings are saved only when that worked
                    d = write_lab(new)
                except OSError as e:
                    self.result("🏗 Lab setup", False, f"Couldn't write the lab's scripts in {new['dir']}: "
                                f"{e.strerror or e}.\n\nPick a folder you can write to (in your home folder, say).")
                    return
                self.cfg = new
                save_cfg(self.cfg)
                self.refresh_setup()
                if built:
                    self.result("🏗 Lab setup", True, f"The scripts in {d} are updated. The VMs you have keep running "
                                "as they are; a new system or memory size is used when a VM is (re)built.")
                else:
                    self.ask("🏗 The lab is set up", f"Its scripts are in {d} — plain bash you can read and run "
                             "without this app.\n\nBuild the VMs now? It asks for your sudo password, downloads the "
                             "system image once (if it isn't in the cache) and takes 10–20 minutes the first time.",
                             "▶ Build it now", self.do_setup_up, "success")
            warn = []
            if free is not None and free < 10 * 1024 ** 3:
                warn.append(f"Only {human(free)} is free there — the lab wants at least 10 GB.")
            new_dir = os.path.expanduser(v["dir"]).rstrip("/")
            if built and self.cfg.get("dir") and new_dir != str(lab_dir(self.cfg)):
                warn.append(f"Your VMs were built from {lab_dir(self.cfg)}, where their SSH key is. A new folder has "
                            "no key, so the app can't log in to them any more — 🧹 Remove the lab first, then set it "
                            "up again.")
            if built and self.cfg.get("store") and (kind, where) != (self.cfg.get("store_kind"), self.cfg.get("store")):
                warn.append(f"Your VMs' disks are in {self.cfg['store']}. With new scripts, removing the lab won't "
                            "find them any more — 🧹 Remove the lab first, then set it up again.")
            if warn:
                self.ask("⚠ Are you sure?", "\n\n".join(warn), "Use it anyway", write, "warning")
            else:
                write()
        self.push_screen(FormModal("🏗 Set up the lab", fields, "Write the scripts", "success", check), go)

    def do_setup_up(self) -> None:
        d = lab_dir(self.cfg)
        if not (d / "lab-up.sh").exists():
            self.do_setup_form()
            return
        problems = preflight()
        if problems:
            self.result("🏗 Not yet", False, "This computer needs something first:\n\n" + "\n\n".join(problems))
            return
        self.cfg = load_cfg()
        try:
            write_lab(self.cfg)      # the scripts of this version (and the image cache folder in use)
        except OSError as e:
            self.result("🏗 Not yet", False, f"Couldn't write the lab's scripts in {d}: {e.strerror or e}")
            return
        ok = self.run_in_terminal([["bash", "lab-up.sh"]], "🏗 Building / starting the lab (lab-up.sh). It asks for "
                                  "your sudo password; the first build takes 10–20 minutes.", str(d))
        self.refresh_setup()
        if ok:
            self.notify("The lab is up. ▶ Continue learning!", timeout=8)

    def do_setup_down(self) -> None:
        d = lab_dir(self.cfg)
        if not (d / "lab-down.sh").exists():
            self.notify("There's no lab to remove.", timeout=4)
            return

        def go() -> None:
            self.run_in_terminal([["bash", "lab-down.sh"]], "🧹 Removing the lab's VMs, their disks and their "
                                 "network:", str(d))
            self.refresh_setup()
        self.ask_agree("Remove the lab?", "ll-server and ll-client are deleted, with their disks, save points and "
                       "everything you did on them, and the lab network.\n\nKept: your progress, the lab's "
                       "scripts and the image cache. ▶ Build / Start the lab makes fresh VMs.", "🧹 Remove", go)

    def do_setup_scripts(self) -> None:
        d = lab_dir(self.cfg)
        f = d / "lab-up.sh"
        if not f.exists():
            self.notify("Not set up yet — 🏗 Set up the lab…", timeout=4)
            return
        self.show_text("📜 The lab's scripts", f"They're in {d}:\n\n  ./lab-up.sh          build the VMs, or start "
                       "them\n  ./lab-down.sh        remove them (./lab-down.sh client: just that one)\n  "
                       "./lab-ssh.sh server  log in\n\n──── lab-up.sh ────\n\n" + f.read_text())

