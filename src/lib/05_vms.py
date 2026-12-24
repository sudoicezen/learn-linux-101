# =========================================================================================
# --- 🖥 THE LAB'S VMs: state, start/stop, save points, memory & CPUs, logging in, running checks ---
# =========================================================================================
# Only the lab's own VMs (ll-server, ll-client) are ever touched — never other VMs on this computer.
VIRSH = ["virsh", "-c", "qemu:///system"]
C_LOCALE = {**os.environ, "LC_ALL": "C"}      # virsh translates "State:", "running"… — we parse the English


def dom(vm: str) -> str:
    return f"ll-{vm}"


def virsh(*args: str, timeout: int = 30) -> tuple[int, str]:
    if not shutil.which("virsh"):
        return 127, "virsh isn't installed"
    try:
        r = subprocess.run(VIRSH + list(args), capture_output=True, text=True, timeout=timeout, env=C_LOCALE)
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "virsh didn't answer in time"
    except OSError as e:
        return 127, str(e)


def vm_info(vm: str, cfg: dict | None = None) -> dict:
    """{vm, name, exists, state, mem_mb, vcpus, ip, snapshots: [names], disks: [paths]}."""
    cfg = cfg if cfg is not None else load_cfg()
    if lab_kind(cfg) == "container":
        return ct_info(vm, cfg)
    info = {"vm": vm, "name": dom(vm), "exists": False, "state": "not built", "mem_mb": None, "vcpus": None,
            "ip": ip_of(vm), "snapshots": [], "disks": []}
    rc, out = virsh("dominfo", dom(vm), timeout=15)
    if rc != 0:
        return info
    info["exists"] = True
    for line in out.splitlines():
        k, _, v = line.partition(":")
        k, v = k.strip(), v.strip()
        if k == "State":
            info["state"] = v
        elif k == "Max memory" and v.split()[0].isdigit():
            info["mem_mb"] = int(v.split()[0]) // 1024
        elif k == "CPU(s)" and v.isdigit():
            info["vcpus"] = int(v)
    info["snapshots"] = save_points(vm, cfg)
    rc, out = virsh("domblklist", dom(vm), "--details", timeout=15)
    for line in out.splitlines()[2:] if rc == 0 else []:
        f = line.split()
        if len(f) >= 4 and f[1] == "disk":
            info["disks"].append(f[3])
    return info


def lab_vms(cfg: dict | None = None) -> list[dict]:
    """server and client, and an extra machine (rocky) once it's built."""
    return [vm_info(vm, cfg) for vm in VMS] + [i for i in (vm_info(vm, cfg) for vm in EXTRA_VMS) if i["exists"]]


def network_state(cfg: dict | None = None) -> str:
    if lab_kind(cfg) == "container":
        return ct_network_state(cfg)
    rc, out = virsh("net-info", NET_NAME, timeout=15)
    if rc != 0:
        return "missing"
    return "active" if re.search(r"^Active:\s+yes", out, re.MULTILINE) else "inactive"


VM_ACTIONS = {"start": ("start",), "shutdown": ("shutdown",), "force-off": ("destroy",), "reboot": ("reboot",)}


def vm_action(vm: str, action: str, cfg: dict | None = None) -> tuple[bool, str]:
    if lab_kind(cfg) == "container":
        return ct_action(vm, action, cfg)
    rc, out = virsh(*VM_ACTIONS[action], dom(vm))
    if action == "start" and rc != 0 and "already active" in out:
        return True, f"{dom(vm)} is already running."
    return rc == 0, out or "done"


def set_resources(vm: str, mem_mb: int, vcpus: int, cfg: dict | None = None) -> tuple[bool, str]:
    """Memory and CPUs, for the next start (the VM must be switched off)."""
    if lab_kind(cfg) == "container":
        return False, "Containers share this computer's memory and CPUs: there's nothing to set."
    kib = str(mem_mb * 1024)
    for args in (("setmaxmem", dom(vm), kib, "--config"), ("setmem", dom(vm), kib, "--config"),
                 ("setvcpus", dom(vm), str(vcpus), "--config", "--maximum"),
                 ("setvcpus", dom(vm), str(vcpus), "--config")):
        rc, out = virsh(*args)
        if rc != 0:
            return False, out
    return True, f"{dom(vm)}: {mem_mb} MB, {vcpus} CPU(s) from its next start."


# ----- save points: snapshots of a VM to go back to (libvirt's own for qcow2 disks, ZFS snapshots for zvols) -----
SP_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,40}$")


def _zfs_names(*args: str) -> list[str] | None:
    """Names from `zfs list -H -o name …` (no sudo needed to list), or None when zfs can't answer."""
    if not shutil.which("zfs"):
        return None
    try:
        r = subprocess.run(["zfs", "list", "-H", "-o", "name", *args], capture_output=True, text=True, timeout=15)
    except (subprocess.TimeoutExpired, OSError):
        return None
    return r.stdout.split() if r.returncode == 0 else None


def _zvols(vm: str, cfg: dict) -> list[str]:
    """The VM's zvols that exist: labs built before 2026.12.12.3 have no ll-server-data2…4."""
    extra = [2, 3, 4] if vm == "server" else []      # the server's extra disks for the storage module
    want = [f"{cfg['store']}/{dom(vm)}"] + [f"{cfg['store']}/{dom(vm)}-data{i}" for i in [1] + extra]
    have = _zfs_names("-t", "volume", "-r", cfg["store"])
    return want if have is None else [z for z in want if z in have] or want[:1]


def save_points(vm: str, cfg: dict) -> list[str]:
    if lab_kind(cfg) == "container":
        return ct_save_points(vm, cfg)
    if cfg.get("store_kind") == "zvol":
        names = _zfs_names("-t", "snapshot", "-s", "creation", f"{cfg['store']}/{dom(vm)}") or []
        return [x.split("@", 1)[1] for x in names if "@" in x]
    rc, out = virsh("snapshot-list", dom(vm), "--name", timeout=15)
    return [x for x in out.split() if x] if rc == 0 else []


def save_point_cmds(vm: str, name: str, cfg: dict, what: str) -> list[list[str]]:
    """The commands for a ZFS-stored lab (they need sudo, so they run in the terminal). what: create|revert|delete."""
    zv = _zvols(vm, cfg)
    if what == "create":
        return [["sudo", "zfs", "snapshot", *[f"{z}@{name}" for z in zv]]]
    # going back / deleting: only the disks that have this save point (an older one may not cover the newer disks)
    snaps = set(_zfs_names("-t", "snapshot", "-r", cfg["store"]) or [])
    have = [z for z in zv if f"{z}@{name}" in snaps] or zv[:1]
    if what == "revert":
        return _virsh_off(vm) + [["sudo", "zfs", "rollback", "-r", f"{z}@{name}"] for z in have] + \
            [VIRSH + ["start", dom(vm)]]
    return [["sudo", "zfs", "destroy", f"{z}@{name}"] for z in have]


def _virsh_off(vm: str) -> list[list[str]]:
    return [["bash", "-c", f"virsh -c qemu:///system destroy {dom(vm)} >/dev/null 2>&1 || true"]]


def eject_discs(vm: str) -> None:
    """Take any disc out of a running VM's drive (the lab uses none). virt-install's first-boot disc is deleted
    after setup, and a save point that still names it can't be restored."""
    rc, out = virsh("domblklist", dom(vm), "--details", timeout=15)
    for line in out.splitlines() if rc == 0 else []:
        p = line.split()
        if len(p) >= 4 and p[1] == "cdrom" and p[3] != "-":
            virsh("change-media", dom(vm), p[2], "--eject", "--live", timeout=30)


CLOCK_BEHIND = ("Its clock may be behind for a few minutes (it went back with the save point): apt may say "
                "\"not valid yet\" until it catches up. sudo systemctl restart systemd-timesyncd hurries it along.")


def set_clock(vm: str, cfg: dict, wait: int = 90) -> bool:
    """A save point keeps the running VM's memory, clock included: going back resumes it hours or days behind, and
    apt refuses the package lists ("Release file … is not valid yet") until the time service catches up, minutes
    later (found on the test bed, 2026-12-21: Module 1's catch-up failed right after going back). Set the clock
    from this computer's, then let the VM's time service fine-tune it. Best effort → True when it was set."""
    end = time.monotonic() + wait
    while True:
        rc, _ = run_on(vm, f"date -u -s @{int(time.time())} >/dev/null || exit 1\n"
                           "systemctl restart systemd-timesyncd 2>/dev/null || systemctl restart chronyd 2>/dev/null"
                           "\ntrue\n", cfg, timeout=20)
        if rc != 255 or time.monotonic() > end:   # 255: SSH doesn't answer yet (it's just been resumed)
            return rc == 0
        time.sleep(3)


def save_point(vm: str, name: str, cfg: dict, what: str) -> tuple[bool, str]:
    """libvirt snapshots (qcow2 disks): create keeps a running VM's memory too, so going back resumes it."""
    if lab_kind(cfg) == "container":
        return ct_save_point(vm, name, cfg, what)
    if what == "create":
        eject_discs(vm)
        rc, out = virsh("snapshot-create-as", dom(vm), name, "--description", "learn-linux-101 save point",
                        "--atomic", timeout=300)
    elif what == "revert":
        was = vm_info(vm, cfg)["state"]
        rc, out = virsh("snapshot-revert", dom(vm), name, timeout=300)
        if rc == 0 and vm_info(vm, cfg)["state"] != "running":
            virsh("start", dom(vm))              # a save point of a VM that was off: it boots, its clock is right
        elif rc == 0 and not set_clock(vm, cfg):
            out = (out.strip() + "\n" if out.strip() else "") + CLOCK_BEHIND
        elif rc != 0:
            if was == "running" and vm_info(vm, cfg)["state"] != "running":
                virsh("start", dom(vm))          # a failed revert can leave it off: put it back as it was
            if "Cannot access storage file" in out:
                out += ("\n\nThis save point names a file that no longer exists (often the first-boot disc of a "
                        "lab built before 2026.12.20.3), so it can't be restored. Delete it and make a new one.")
    else:
        rc, out = virsh("snapshot-delete", dom(vm), name, timeout=300)
    return rc == 0, out or "done"


# ----- running commands in the VMs (as root, over SSH with the lab's key) -----
def ssh_base(cfg: dict | None = None, batch: bool = True) -> list[str]:
    d = lab_dir(cfg)
    return ["ssh", "-i", str(d / "id_lab"), "-o", f"UserKnownHostsFile={d / 'known_hosts'}",
            "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=5", "-o", "LogLevel=ERROR"] + \
        (["-o", "BatchMode=yes"] if batch else [])


# The script goes over stdin into a temporary file, and runs from there with stdin closed: a command in it that
# reads stdin (ssh, a prompt, vim -es) can't swallow the rest of the script.
# A script's own 255 or 124 (a check that runs ssh or timeout) becomes 1, so on this side 255 always means "ssh
# couldn't connect" and 124 "timed out" — never "the VMs aren't answering" for a check that simply failed.
REMOTE_RUNNER = "sudo bash -c " + shlex.quote('t=$(mktemp) && cat > "$t" && bash "$t" < /dev/null; r=$?; rm -f "$t"; '
                                              'case $r in 124|255) r=1 ;; esac; exit $r')


def run_on(vm: str, script: str, cfg: dict | None = None, timeout: int = 60) -> tuple[int, str]:
    """Run a bash script as root on a VM (the lab user has sudo). → (exit code, output)."""
    if lab_kind(cfg) == "container":
        return ct_run_on(vm, script, cfg, timeout)
    try:
        r = subprocess.run(ssh_base(cfg) + [f"lab@{ip_of(vm)}", REMOTE_RUNNER], input=fill(script),
                           capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "timed out"
    except OSError as e:
        return 255, f"couldn't run ssh: {e}"          # 255, like ssh itself when it can't connect


def reachable(vm: str, cfg: dict | None = None) -> bool:
    return run_on(vm, "true", cfg, timeout=20)[0] == 0


def catch_up(mods: list[dict], cfg: dict, say=print) -> tuple[bool, str]:
    """Run modules' catch-up scripts in order: the VMs then look as if those modules were done."""
    for m in mods:
        if not runs_here(m, cfg):         # a VM-only module (disks) in the container lab: nothing to catch up
            say(f"Module {m['number']} — needs the VM lab, skipped")
            continue
        cu = m.get("catchup") or {}
        for vm in dict.fromkeys([*(cu.get("order") or []), *module_vms(m)]):   # "order" first (e.g. the client), then the rest
            if cu.get(vm):
                say(f"Module {m['number']} — {vm}…")
                rc, out = run_on(vm, cu[vm], cfg, timeout=900)
                if rc != 0:
                    return False, f"Module {m['number']}'s catch-up failed on {vm}:\n{out[-1500:]}"
    return True, "done"


# ----- windows -----
def graphical() -> bool:
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def open_terminal(cmd: list[str], title: str = "learn-linux-101") -> bool:
    """A new terminal window running cmd, if this desktop has a terminal program we know."""
    if not graphical():
        return False
    line = shlex.join(cmd)
    for t, args in (("gnome-terminal", ["--title", title, "--", "bash", "-c", line]),
                    ("konsole", ["-p", f"tabtitle={title}", "-e", "bash", "-c", line]),
                    ("xfce4-terminal", ["-T", title, "-x", "bash", "-c", line]),
                    ("mate-terminal", ["-t", title, "-x", "bash", "-c", line]),
                    ("tilix", ["-t", title, "-e", f"bash -c {shlex.quote(line)}"]),
                    ("x-terminal-emulator", ["-e", line]), ("xterm", ["-T", title, "-e", line])):
        if shutil.which(t):
            try:
                subprocess.Popen([t, *args], start_new_session=True, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
                return True
            except OSError:
                continue
    return False


def open_screen(vm: str) -> bool:
    """The VM's screen in virt-viewer (for when SSH doesn't work: a firewall locked you out, it won't boot…)."""
    if not graphical() or not shutil.which("virt-viewer"):
        return False
    try:
        subprocess.Popen(["virt-viewer", "-c", "qemu:///system", dom(vm)], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


