    # ----- 💿 OS images: the cache of system images -----
    def refresh_images(self) -> None:
        self.reload()
        self.img_items = list(IMAGES)
        t = self.query_one("#img-table", DataTable)
        t.clear()
        uses = self.cfg.get("image", DEFAULT_IMAGE) if self.cfg.get("store") else ""
        for iid in self.img_items:
            st = image_status(iid, self.cfg)
            if self.img_busy == iid:
                state = "⏳ working…"
            elif st["cached"]:
                state = "⬆ newer one out" if st["newer"] else "✅ yes"
            elif st["partial"]:
                state = f"⏸ {human(st['partial'])} so far"
            else:
                state = "—"
            t.add_row(IMAGES[iid]["name"], state, human(st["size"]) if st["size"] else "—", when(st["at"]),
                      when(st["verified"]) if st["cached"] else "—", "★ the lab" if iid == uses else "")
        d = image_cache(self.cfg)
        ok = cache_writable(self.cfg)
        self.query_one("#img-summary", Static).update(
            f"Image cache: [b]{esc(str(d))}[/b] · {human(_free(str(d)))} free"
            + ("" if ok else "  [yellow](not made yet — the first ⬇ Download makes it, with sudo)[/yellow]")
            + "\n[dim]Images are downloaded once and checked against the publisher's checksum. The modules are "
              "written for Ubuntu 24.04.[/dim]")

    def img_selected(self) -> str | None:
        iid = self.table_row("img-table", getattr(self, "img_items", []))
        if iid is None:
            self.notify("Pick a system in the list first.", timeout=4)
        return iid

    def menu_img_table(self) -> None:
        iid = self.img_selected()
        if not iid:
            return
        info = IMAGES[iid]
        self.push_screen(MenuModal([("⬇ Download", "img-download"), ("✔ Verify", "img-verify"),
                                    ("🗑 Delete…", "img-delete")],
                                   f"💿 {info['name']}\n[dim]{esc(info['note'])}[/dim]"),
                         lambda v: v and getattr(self, "do_" + v.replace("-", "_"))())

    def _img_ready(self) -> bool:
        """The cache folder exists and is yours; if not, make it (once, with sudo)."""
        if cache_writable(self.cfg):
            return True
        d = image_cache(self.cfg)
        if d.is_dir():
            c = cache_setup_cmds(self.cfg)[0]
            self.result("💿 Image cache", False, f"{d} is there but isn't writable by you. Make it yours:\n\n  "
                        f"sudo chown {c[4]}:{c[6]} {shlex.quote(str(d))}\n\n(or pick another folder: 📁 Cache "
                        "folder…)")
            return False
        self.run_in_terminal(cache_setup_cmds(self.cfg), f"💿 Making the image cache folder {d}, owned by you (once; "
                             "libvirt must be able to read it, so it's outside your home folder):")
        return cache_writable(self.cfg)

    def do_img_download(self) -> None:
        iid = self.img_selected()
        if not iid:
            return
        if self.img_busy:
            self.notify("Already busy with one — ⏹ Stop it first.", timeout=5)
            return
        if not self._img_ready():
            return
        self.img_start(iid, "download")

    def do_img_verify(self) -> None:
        iid = self.img_selected()
        if not iid:
            return
        if self.img_busy:
            self.notify("Already busy with one — ⏹ Stop it first.", timeout=5)
            return
        if not image_path(iid, self.cfg).is_file():
            self.notify("It isn't in the cache — ⬇ Download it.", timeout=5)
            return
        self.img_start(iid, "verify")

    def img_start(self, iid: str, what: str) -> None:
        self.img_busy = iid
        self.img_stop.clear()
        self.query_one("#img-progress").display = True
        self.query_one("#img-bar", ProgressBar).update(total=100, progress=0)
        self.query_one("#img-msg", Label).update(f"{IMAGES[iid]['name']}: starting…")
        self.refresh_images()
        self.img_worker(iid, what)

    @work(thread=True, exclusive=True, group="images", exit_on_error=False)
    def img_worker(self, iid: str, what: str) -> None:
        last = [0.0]

        def progress(done: int, total: int, phase: str) -> None:
            if time.time() - last[0] < 0.3:
                return
            last[0] = time.time()
            self.call_from_thread(self._img_progress, iid, done, total, phase)
        fn = download_image if what == "download" else verify_image
        try:
            ok, msg = fn(iid, self.cfg, progress, self.img_stop)
        except Exception as e:                    # never leave the page stuck as busy
            ok, msg = False, f"it stopped: {e}"
        self.call_from_thread(self._img_done, iid, ok, msg)

    def _img_progress(self, iid: str, done: int, total: int, phase: str) -> None:
        self.query_one("#img-bar", ProgressBar).update(total=total or None, progress=done)
        word = "Downloading" if phase == "downloading" else "Checking"
        self.query_one("#img-msg", Label).update(f"  {word} {IMAGES[iid]['name']}: {human(done)}"
                                                 + (f" of {human(total)}" if total else ""))

    def _img_done(self, iid: str, ok: bool, msg: str) -> None:
        self.img_busy = ""
        self.query_one("#img-progress").display = False
        if self.view == "view-images":
            self.refresh_images()
        self.notify(f"{IMAGES[iid]['name']}: {msg}", severity="information" if ok else "warning", timeout=10)

    def do_img_stop(self) -> None:
        if not self.img_busy:
            self.notify("Nothing is running.", timeout=3)
            return
        self.img_stop.set()

    def do_img_newer(self) -> None:
        cached = [i for i in IMAGES if image_path(i, self.cfg).is_file()]
        if not cached:
            self.notify("No images in the cache yet.", timeout=4)
            return
        self.notify("Asking the publishers…", timeout=3)
        self.img_newer_worker(cached)

    @work(thread=True, exclusive=True, group="images-newer")
    def img_newer_worker(self, ids: list[str]) -> None:
        res = {i: check_newer(i, self.cfg) for i in ids}
        lines = [f"{IMAGES[i]['name']}: " + {True: "⬆ a newer one is out — ⬇ Download gets it",
                                             False: "✔ the newest", None: "couldn't ask"}[v] for i, v in res.items()]
        self.call_from_thread(self.result, "🔍 Newer images", True, "\n".join(lines))
        self.call_from_thread(self.refresh_images)

    def do_img_delete(self) -> None:
        iid = self.img_selected()
        if not iid:
            return
        st = image_status(iid, self.cfg)
        if not st["cached"] and not st["partial"]:
            self.notify("It isn't in the cache.", timeout=4)
            return
        if self.img_busy == iid:
            self.notify("Stop it first (⏹ Stop).", timeout=4)
            return

        def go() -> None:
            ok, msg = delete_image(iid, self.cfg)
            self.notify(msg, severity="information" if ok else "error", timeout=8)
            self.refresh_images()
        self.ask_agree("🗑 Delete from the cache?", f"{IMAGES[iid]['name']} ({human(st['size'] or st['partial'])}) is "
                 "deleted from the image cache. VMs already made from it keep working; building the lab with it "
                 "again downloads it again.", "🗑 Delete", go)

    def do_img_folder(self) -> None:
        if self.img_busy:
            self.notify("Wait until the download or check has finished (or ⏹ Stop it).", severity="warning")
            return
        cur = str(image_cache(self.cfg))

        def check(v: dict) -> str | None:
            p = os.path.expanduser(v["dir"])
            if not p.startswith("/"):
                return "Type a full path (starting with /)."
            if p.startswith(str(HOME) + "/"):
                return ("A folder in your home folder can't be read by libvirt (it runs the VMs as another user). "
                        "Pick one outside it, e.g. /var/lib/libvirt/images/ll101-images or /srv/ll101-images.")
            return None

        def go(v: dict | None) -> None:
            if not v:
                return
            self.cfg["image_cache"] = os.path.expanduser(v["dir"]).rstrip("/")
            save_cfg(self.cfg)
            if self.cfg.get("store"):
                write_lab(self.cfg)       # lab-up.sh reads the cache from its own settings
            self.refresh_images()
            self.notify("Image cache folder changed. Images in the old one stay there (delete them yourself if "
                        "you don't need them).", timeout=10)
        self.push_screen(FormModal("📁 Image cache folder", [
            {"kind": "note", "value": "Where the system images are kept. libvirt must be able to read it, so not in "
                                      "your home folder. It's made (owned by you) the first time you download."},
            {"kind": "input", "id": "dir", "label": "Folder:", "value": cur},
        ], "Save", "primary", check), go)

