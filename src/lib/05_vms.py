# =========================================================================================
# --- 🖥 THE LAB'S VMs: state, start/stop, save points, memory & CPUs, logging in, running checks ---
# =========================================================================================
# Only the lab's own VMs (ll-server, ll-client) are ever touched — never other VMs on this computer.
VIRSH = ["virsh", "-c", "qemu:///system"]


def dom(vm: str) -> str:
    return f"ll-{vm}"


def virsh(*args: str, timeout: int = 30) -> tuple[int, str]:
    if not shutil.which("virsh"):
        return 127, "virsh isn't installed"
    try:
        r = subprocess.run(VIRSH + list(args), capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "virsh didn't answer in time"
    except OSError as e:
        return 127, str(e)


def vm_info(vm: str, cfg: dict | None = None) -> dict:
    """{vm, name, exists, state, mem_mb, vcpus, ip, snapshots: [names], disks: [paths]}."""
    cfg = cfg if cfg is not None else load_cfg()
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
    return [vm_info(vm, cfg) for vm in VMS]


def network_state() -> str:
    rc, out = virsh("net-info", NET_NAME, timeout=15)
    if rc != 0:
        return "missing"
    return "active" if re.search(r"^Active:\s+yes", out, re.MULTILINE) else "inactive"


VM_ACTIONS = {"start": ("start",), "shutdown": ("shutdown",), "force-off": ("destroy",), "reboot": ("reboot",)}


def vm_action(vm: str, action: str) -> tuple[bool, str]:
    rc, out = virsh(*VM_ACTIONS[action], dom(vm))
    if action == "start" and rc != 0 and "already active" in out:
        return True, f"{dom(vm)} is already running."
    return rc == 0, out or "done"


def set_resources(vm: str, mem_mb: int, vcpus: int) -> tuple[bool, str]:
    """Memory and CPUs, for the next start (the VM must be switched off)."""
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


def _zvols(vm: str, cfg: dict) -> list[str]:
    extra = [2, 3, 4] if vm == "server" else []      # the server's extra disks for the storage module
    return [f"{cfg['store']}/{dom(vm)}"] + [f"{cfg['store']}/{dom(vm)}-data{i}" for i in [1] + extra]


def save_points(vm: str, cfg: dict) -> list[str]:
    if cfg.get("store_kind") == "zvol":
        if not shutil.which("zfs"):
            return []
        r = subprocess.run(["zfs", "list", "-H", "-t", "snapshot", "-o", "name", "-s", "creation",
                            _zvols(vm, cfg)[0]], capture_output=True, text=True)
        return [x.split("@", 1)[1] for x in r.stdout.split() if "@" in x] if r.returncode == 0 else []
    rc, out = virsh("snapshot-list", dom(vm), "--name", timeout=15)
    return [x for x in out.split() if x] if rc == 0 else []


def save_point_cmds(vm: str, name: str, cfg: dict, what: str) -> list[list[str]]:
    """The commands for a ZFS-stored lab (they need sudo, so they run in the terminal). what: create|revert|delete."""
    zv = _zvols(vm, cfg)
    if what == "create":
        return [["sudo", "zfs", "snapshot", *[f"{z}@{name}" for z in zv]]]
    if what == "revert":
        return _virsh_off(vm) + [["sudo", "zfs", "rollback", "-r", f"{z}@{name}"] for z in zv] + \
            [VIRSH + ["start", dom(vm)]]
    return [["sudo", "zfs", "destroy", f"{z}@{name}"] for z in zv]


def _virsh_off(vm: str) -> list[list[str]]:
    return [["bash", "-c", f"virsh -c qemu:///system destroy {dom(vm)} >/dev/null 2>&1 || true"]]


def save_point(vm: str, name: str, cfg: dict, what: str) -> tuple[bool, str]:
    """libvirt snapshots (qcow2 disks): create keeps a running VM's memory too, so going back resumes it."""
    if what == "create":
        rc, out = virsh("snapshot-create-as", dom(vm), name, "--description", "learn-linux-101 save point",
                        "--atomic", timeout=300)
    elif what == "revert":
        rc, out = virsh("snapshot-revert", dom(vm), name, timeout=300)
        if rc == 0 and vm_info(vm, cfg)["state"] != "running":
            virsh("start", dom(vm))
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
REMOTE_RUNNER = "sudo bash -c " + shlex.quote('t=$(mktemp) && cat > "$t" && bash "$t" < /dev/null; r=$?; rm -f "$t"; exit $r')


def run_on(vm: str, script: str, cfg: dict | None = None, timeout: int = 60) -> tuple[int, str]:
    """Run a bash script as root on a VM (the lab user has sudo). → (exit code, output)."""
    try:
        r = subprocess.run(ssh_base(cfg) + [f"lab@{ip_of(vm)}", REMOTE_RUNNER], input=fill(script),
                           capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "timed out"
    except OSError as e:
        return 127, str(e)


def reachable(vm: str, cfg: dict | None = None) -> bool:
    return run_on(vm, "true", cfg, timeout=20)[0] == 0


def check_exercise(e: dict, cfg: dict | None = None) -> list[tuple[bool, str]]:
    return [(run_on(c["vm"], c["run"], cfg, timeout=40)[0] == 0, fill(c["says"])) for c in e.get("check", [])]


def catch_up(mods: list[dict], cfg: dict, say=print) -> tuple[bool, str]:
    """Run modules' catch-up scripts in order: the VMs then look as if those modules were done."""
    for m in mods:
        cu = m.get("catchup") or {}
        for vm in cu.get("order") or list(VMS):      # "order": a module whose catch-up must do the client first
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


