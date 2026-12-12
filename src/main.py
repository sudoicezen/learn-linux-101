# =========================================================================================
# --- START ---
# =========================================================================================
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="learn-linux-101", description="Learn Linux by doing, on practice VMs. "
                                "Without a command: the app.")
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("start", help="do a module in this terminal, without the app (default: where you left off)")
    s.add_argument("module", nargs="?", help="its number (or id)")
    sub.add_parser("modules", help="the modules and your progress, without the app")
    s = sub.add_parser("ssh", help="log in to a VM (server or client)")
    s.add_argument("vm", nargs="?", default="server", choices=list(VMS))
    sub.add_parser("up", help="build the VMs (first time) or start them — runs lab-up.sh")
    s = sub.add_parser("down", help="remove the VMs and their disks — runs lab-down.sh")
    s.add_argument("--all", action="store_true", help="also the copy of the system image next to them")
    a = p.parse_args(argv)
    if a.cmd == "start":
        return cli_start(a.module)
    if a.cmd == "modules":
        return cli_modules()
    d = lab_dir()
    if a.cmd:
        script = {"ssh": "lab-ssh.sh", "up": "lab-up.sh", "down": "lab-down.sh"}[a.cmd]
        if not (d / script).exists():
            print("The lab isn't set up yet: start the app (./learn-linux-101.py) › 🏗 Lab Setup.")
            return 1
        args = [a.vm] if a.cmd == "ssh" else (["--all"] if a.cmd == "down" and a.all else [])
        if a.cmd == "down":
            print("This removes the lab's VMs (ll-server, ll-client) and their disks, with everything on them"
                  + (", and the lab's copy of the system image" if a.all else "") + ". Your progress is kept.")
            try:
                if re.sub(r"\s+", " ", input("Type  I agree  to continue: ").strip().lower()) != "i agree":
                    print("Nothing was removed.")
                    return 1
            except (EOFError, KeyboardInterrupt):
                print("\nNothing was removed.")
                return 1
        try:
            return subprocess.run(["bash", script, *args], cwd=str(d)).returncode
        except KeyboardInterrupt:
            return 130
    if not HAVE_TEXTUAL:      # can't happen when started normally (the bootstrap installs it); just in case
        print("The app needs Textual. Without it: ./learn-linux-101.py start   (or: modules, ssh, up, down)")
        return 1
    app = LearnLinuxApp()
    app.run()
    if app.return_code == 75:          # ⬆ Updates › Restart
        os.execv(sys.executable, [sys.executable, str(SCRIPT)])
    return app.return_code or 0


if __name__ == "__main__":
    sys.exit(main())
