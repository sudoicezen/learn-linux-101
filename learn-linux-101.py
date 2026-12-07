#!/usr/bin/env python3
"""learn-linux-101 — learn Linux by doing, on throw-away virtual machines.

Two small VMs (server and client) are built on your computer with libvirt/KVM. Each module walks you through
real tasks; every step checks itself by looking at the VMs, and each module ends with a machine that's been
broken on purpose for you to fix. Nothing touches your own system except the VMs, their disks and their network.

    ./learn-linux-101.py              the menu (start here)
    ./learn-linux-101.py setup        where the VMs go, how big — writes the lab's scripts
    ./learn-linux-101.py up           build the VMs (first time) or start them
    ./learn-linux-101.py start [N]    work through module N (default: the next one)
    ./learn-linux-101.py modules      the modules and how far you are
    ./learn-linux-101.py ssh server   log in to a VM (or: client)
    ./learn-linux-101.py down         remove the VMs and their disks

Only Python 3.11+ is needed (no extra packages). The lab's own scripts are plain bash you can read and run
without this program.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import select
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    sys.exit("learn-linux-101 needs Python 3.11 or newer (for its module files).")

VERSION = "2026.12.07.1"
HERE = Path(__file__).resolve().parent
MODULE_DIRS = [HERE / "modules", Path.home() / ".local/share/learn-linux-101/modules"]
CONFIG = Path.home() / ".config/learn-linux-101/config.json"
LAB_DIR_DEFAULT = Path.home() / "learn-linux-101-lab"
NET_NAME, NET = "ll101", "192.168.124"
VMS = {"server": 10, "client": 20}           # name → last part of its address
PASSWORD = "learnlinux"                      # one simple password for the whole lab (reachable only from here)
IMAGE = ("Ubuntu 24.04 LTS", "https://cloud-images.ubuntu.com/noble/current/noble-server-cloudimg-amd64.img",
         "ubuntu24.04")

B, D, G, Y, R, C, X = "\033[1m", "\033[2m", "\033[32m", "\033[33m", "\033[31m", "\033[36m", "\033[0m"
if not sys.stdout.isatty() or os.environ.get("NO_COLOR"):
    B = D = G = Y = R = C = X = ""


def ip_of(vm: str) -> str:
    return f"{NET}.{VMS[vm]}"


# ---------------------------------------------------------------------------------------------------------------
# settings and progress
# ---------------------------------------------------------------------------------------------------------------
def load_cfg() -> dict:
    try:
        return json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        return {}


def save_cfg(cfg: dict) -> None:
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg, indent=2))


def lab_dir(cfg: dict | None = None) -> Path:
    return Path((cfg or load_cfg()).get("dir") or LAB_DIR_DEFAULT)


def progress_file(cfg: dict | None = None) -> Path:
    return lab_dir(cfg) / "progress.json"


def load_progress(cfg: dict | None = None) -> dict:
    try:
        return json.loads(progress_file(cfg).read_text())
    except (OSError, ValueError):
        return {"done": [], "modules": []}


def save_progress(p: dict, cfg: dict | None = None) -> None:
    f = progress_file(cfg)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(p, indent=2))


# ---------------------------------------------------------------------------------------------------------------
# modules: plain TOML files in modules/ — see modules/README.md for the format
# ---------------------------------------------------------------------------------------------------------------
REQUIRED = {"id", "number", "title", "time", "intro", "exercise"}


def load_modules() -> list[dict]:
    seen: dict[str, dict] = {}
    for d in MODULE_DIRS:
        for f in sorted(d.glob("*.toml")) if d.is_dir() else []:
            try:
                m = tomllib.loads(f.read_text())
            except (OSError, tomllib.TOMLDecodeError) as e:
                print(f"{Y}Skipping {f.name}: {e}{X}")
                continue
            problems = module_problems(m)
            if problems:
                print(f"{Y}Skipping {f.name}: {'; '.join(problems)}{X}")
                continue
            m["_file"] = str(f)
            seen.setdefault(m["id"], m)
    return sorted(seen.values(), key=lambda m: m["number"])


def module_problems(m: dict) -> list[str]:
    out = [f"missing '{k}'" for k in sorted(REQUIRED - set(m))]
    ids = set()
    for i, e in enumerate(m.get("exercise", [])):
        for k in ("id", "title", "steps"):
            if k not in e:
                out.append(f"exercise {i + 1} has no '{k}'")
        if e.get("id") in ids:
            out.append(f"exercise id '{e.get('id')}' is used twice")
        ids.add(e.get("id"))
        for c in e.get("check", []):
            if c.get("vm") not in VMS or not c.get("run") or not c.get("says"):
                out.append(f"exercise '{e.get('id')}': a check needs vm (server/client), run and says")
        if e.get("kind") == "breakfix" and not (e.get("break") and e.get("undo")):
            out.append(f"exercise '{e.get('id')}': a break-fix needs 'break' and 'undo'")
    return out


def fill(text: str) -> str:
    """Placeholders a module can use in its text and commands."""
    for vm in VMS:
        text = text.replace(f"{{{vm}_ip}}", ip_of(vm))
    return text.replace("{password}", PASSWORD).replace("{net}", NET)


# ---------------------------------------------------------------------------------------------------------------
# the VMs: running commands in them
# ---------------------------------------------------------------------------------------------------------------
def ssh_base(cfg: dict | None = None, batch: bool = True) -> list[str]:
    d = lab_dir(cfg)
    return ["ssh", "-i", str(d / "id_lab"), "-o", f"UserKnownHostsFile={d / 'known_hosts'}",
            "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=5", "-o", "LogLevel=ERROR"] + \
        (["-o", "BatchMode=yes"] if batch else [])


def run_on(vm: str, script: str, cfg: dict | None = None, timeout: int = 60) -> tuple[int, str]:
    """Run a bash script as root on a VM (the lab user has sudo). → (exit code, output)."""
    try:
        r = subprocess.run(ssh_base(cfg) + [f"lab@{ip_of(vm)}", "sudo", "bash", "-s"], input=fill(script),
                           capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "timed out"
    except OSError as e:
        return 127, str(e)


def reachable(vm: str, cfg: dict | None = None) -> bool:
    return run_on(vm, "true", cfg, timeout=20)[0] == 0


# ---------------------------------------------------------------------------------------------------------------
# where the VMs' disks go: a folder, a ZFS pool (one zvol per disk) or a Btrfs subvolume
# ---------------------------------------------------------------------------------------------------------------
STORE_FUNCS = r'''SUDO=${SUDO:-sudo}
store_prep() {
    case "$STORE_KIND" in
        zvol)  $SUDO zfs list -H -o name "$STORE" >/dev/null 2>&1 || $SUDO zfs create -p -o canmount=off "$STORE" || return 1 ;;
        btrfs) if ! $SUDO test -d "$STORE"; then
                   $SUDO btrfs subvolume create "$STORE" >/dev/null || return 1
                   $SUDO chattr +C "$STORE"       # no copy-on-write for VM disks
               fi ;;
        *)     $SUDO mkdir -p "$STORE" || return 1 ;;
    esac
    $SUDO mkdir -p "$IMGDIR"
}
disk_path() { if [ "$STORE_KIND" = zvol ]; then echo "/dev/zvol/$STORE/$1"; else echo "$STORE/$1.qcow2"; fi; }
disk_opts() { if [ "$STORE_KIND" = zvol ]; then echo "driver.type=raw,cache=none,io=native,discard=unmap"; else echo "driver.type=qcow2,discard=unmap"; fi; }
disk_root() {   # NAME SIZE_GB BASE-IMAGE
    if [ "$STORE_KIND" = zvol ]; then
        $SUDO zfs create -s -V "$2G" -o volblocksize=16K -o compression=lz4 -o volmode=dev -o primarycache=metadata "$STORE/$1" || return 1
        for _ in $(seq 1 30); do [ -e "/dev/zvol/$STORE/$1" ] && break; $SUDO udevadm settle 2>/dev/null; sleep 1; done
        local tz=(); qemu-img convert --help 2>&1 | grep -q target-is-zero && tz=(--target-is-zero)
        $SUDO qemu-img convert -n "${tz[@]}" -O raw "$3" "$(disk_path "$1")"
    else
        $SUDO qemu-img create -q -f qcow2 -F qcow2 -b "$3" "$(disk_path "$1")" "$2G"
    fi
}
disk_data() {   # NAME SIZE_GB: a blank extra disk
    if [ "$STORE_KIND" = zvol ]; then $SUDO zfs create -s -V "$2G" -o volmode=dev "$STORE/$1"
    else $SUDO qemu-img create -q -f qcow2 "$(disk_path "$1")" "$2G"; fi
}
disk_rm() { if [ "$STORE_KIND" = zvol ]; then $SUDO zfs destroy -r "$STORE/$1" 2>/dev/null; else $SUDO rm -f "$STORE/$1.qcow2"; fi; return 0; }
store_destroy() {
    case "$STORE_KIND" in
        zvol)  $SUDO zfs destroy -r "$STORE" 2>/dev/null ;;
        btrfs) $SUDO find "$STORE" -mindepth 1 -delete 2>/dev/null; $SUDO btrfs subvolume delete "$STORE" >/dev/null 2>&1 ;;
        *)     $SUDO rm -rf "$STORE" ;;
    esac
    $SUDO rm -rf "$IMGDIR"
}
'''


def _free(path: str) -> int | None:
    p = path
    while p and not os.path.exists(p):
        p = os.path.dirname(p.rstrip("/")) or "/"
    try:
        st = os.statvfs(p or "/")
        return st.f_bavail * st.f_frsize
    except OSError:
        return None


def human(n: int | None) -> str:
    if n is None:
        return "?"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return "?"


def storage_options() -> list[dict]:
    out = []
    if shutil.which("zfs"):
        r = subprocess.run(["zfs", "list", "-H", "-p", "-o", "name,avail", "-d", "0"], capture_output=True, text=True)
        for line in r.stdout.splitlines() if r.returncode == 0 else []:
            p = line.split("\t")
            if len(p) == 2 and p[1].isdigit():
                out.append({"kind": "zvol", "where": f"{p[0]}/{NET_NAME}", "free": int(p[1]),
                            "label": f"ZFS pool {p[0]} — a zvol per disk ({human(int(p[1]))} free)"})
    seen = set()
    try:
        mounts = [ln.split() for ln in Path("/proc/mounts").read_text().splitlines()]
    except OSError:
        mounts = []
    for f in mounts:
        if len(f) > 2 and f[2] == "btrfs" and f[0] not in seen and not f[1].startswith(("/boot", "/snap", "/run")) \
                and "/." not in f[1]:
            seen.add(f[0])
            out.append({"kind": "btrfs", "where": f[1].rstrip("/") + f"/{NET_NAME}-vms", "free": _free(f[1]),
                        "label": f"Btrfs at {f[1]} — a subvolume of its own ({human(_free(f[1]))} free)"})
    d = f"/var/lib/libvirt/images/{NET_NAME}"
    out.append({"kind": "dir", "where": d, "free": _free(d), "label": f"libvirt's usual folder {d} ({human(_free(d))} free)"})
    out.append({"kind": "dir", "where": "", "free": None, "label": "Another folder (you type it)"})
    return out


# ---------------------------------------------------------------------------------------------------------------
# the lab's files: plain scripts
# ---------------------------------------------------------------------------------------------------------------
def user_data(vm: str) -> str:
    hosts = "\n".join(f"      {ip_of(n)} {n}" for n in VMS)
    pk = ["curl", "ca-certificates", "nano", "less", "man-db"]
    return "\n".join([
        "#cloud-config", f"hostname: {vm}", "manage_etc_hosts: false", "users:", "  - name: lab",
        "    sudo: ALL=(ALL) NOPASSWD:ALL", "    shell: /bin/bash", "    lock_passwd: false",
        "    ssh_authorized_keys:", "      - %%PUBKEY%%", "ssh_pwauth: true", "chpasswd:", "  expire: false",
        "  users:", "    - {name: lab, password: '%%PW%%', type: text}", "package_update: true", "packages:",
        *[f"  - {p}" for p in pk], "write_files:", "  - path: /etc/hosts.lab", "    content: |", hosts,
        "  - path: /etc/learn-linux-101", "    content: |", f"      {vm}  # a learn-linux-101 practice VM",
        "runcmd:", "  - cat /etc/hosts.lab >> /etc/hosts", "  - rm -f /etc/hosts.lab", ""])


def network_xml() -> str:
    hosts = "".join(f"      <host mac='52:54:00:c1:01:{n:02x}' name='{vm}' ip='{NET}.{n}'/>\n"
                    for vm, n in VMS.items())
    return (f"<network>\n  <name>{NET_NAME}</name>\n  <forward mode='nat'/>\n  <bridge name='virbr-{NET_NAME}' stp='on'/>\n"
            f"  <ip address='{NET}.1' netmask='255.255.255.0'>\n    <dhcp>\n      <range start='{NET}.100' "
            f"end='{NET}.200'/>\n{hosts}    </dhcp>\n  </ip>\n</network>\n")


def lab_files(store_kind: str, store: str, ram_mb: int = 1536) -> dict[str, str]:
    q = shlex.quote
    imgdir = f"/var/lib/libvirt/images/{NET_NAME}-base" if store_kind == "zvol" else store
    ipcase = " ".join(f"{vm}) echo {ip_of(vm)} ;;" for vm in VMS)
    common = (f'set -euo pipefail\ncd "$(dirname "$(readlink -f "$0")")"\nVIRSH="virsh -c qemu:///system"\n'
              f'VMS="{" ".join(VMS)}"\nip_of() {{ case "$1" in {ipcase} esac; }}\n'
              f"STORE_KIND={store_kind}; STORE={q(store)}; IMGDIR={q(imgdir)}\n" + STORE_FUNCS)
    builds = "\n".join(f"build_vm {vm} {n:02x}" for vm, n in VMS.items())
    up = "#!/usr/bin/env bash\n# learn-linux-101: build the two practice VMs (or start them if they exist).\n" + common + r'''
for t in virsh virt-install qemu-img curl ssh-keygen ssh; do
    command -v "$t" >/dev/null || { echo "Missing: $t. Install: sudo apt install qemu-kvm libvirt-daemon-system virtinst qemu-utils curl"; exit 1; }
done
$VIRSH list >/dev/null 2>&1 || { echo "Can't talk to libvirt. Add yourself to the libvirt group:"
    echo "  sudo usermod -aG libvirt $USER   — then log out and back in."; exit 1; }
[ -f id_lab ] || ssh-keygen -q -t ed25519 -N "" -C "learn-linux-101" -f id_lab
PUB=$(cat id_lab.pub); PW='@@PW@@'
store_prep || { echo "Couldn't prepare $STORE for the VMs' disks."; exit 1; }
BASE="$IMGDIR/base.img"
if ! sudo test -f "$BASE"; then
    if [ -n "${LAB_IMAGE:-}" ]; then
        sudo cp "$LAB_IMAGE" "$BASE"
    else
        echo ">>> Downloading @@NAME@@ (once, about 600 MB). Ctrl+C is safe: running this again resumes."
        got=""
        for ipv in "" -4 -4; do
            if sudo curl -fL $ipv -C - --retry 3 --retry-delay 5 --connect-timeout 20 \
                    --speed-limit 51200 --speed-time 60 -o "$BASE.part" "@@URL@@"; then got=1; break; fi
            echo "    slow or interrupted — trying again${ipv:+ (IPv4)}…"; sleep 3
        done
        [ -n "$got" ] || { echo "The download keeps stalling. Get it yourself: @@URL@@"
                           echo "then: LAB_IMAGE=/path/to/file ./lab-up.sh"; exit 1; }
        sudo mv "$BASE.part" "$BASE"
    fi
fi
$VIRSH net-info @@NET@@ >/dev/null 2>&1 || { $VIRSH net-define network.xml && $VIRSH net-autostart @@NET@@; }
$VIRSH net-start @@NET@@ >/dev/null 2>&1 || true
build_vm() {   # name, mac byte
    local n=$1 mac=$2
    if $VIRSH dominfo "ll-$n" >/dev/null 2>&1; then
        [ "$($VIRSH domstate "ll-$n")" = running ] && echo "ll-$n is running" || { $VIRSH start "ll-$n" >/dev/null && echo "ll-$n started"; }
        return
    fi
    echo ">>> ll-$n"
    disk_root "ll-$n" 15 "$BASE" || { echo "Couldn't make ll-$n's disk in $STORE."; exit 1; }
    disk_data "ll-$n-data1" 2 || { echo "Couldn't make ll-$n's spare disk."; exit 1; }
    sed -e "s|%%PUBKEY%%|$PUB|" -e "s|%%PW%%|$PW|g" "user-data-$n.yaml" > "/tmp/ll101-$n.yaml"
    virt-install --connect qemu:///system --name "ll-$n" --memory @@RAM@@ --vcpus 2 --import \
        --disk "path=$(disk_path "ll-$n"),bus=virtio,$(disk_opts)" \
        --disk "path=$(disk_path "ll-$n-data1"),bus=virtio,serial=spare,$(disk_opts)" \
        --network "network=@@NET@@,mac=52:54:00:c1:01:$mac" --osinfo @@OSINFO@@ \
        --cloud-init "user-data=/tmp/ll101-$n.yaml" --graphics vnc,listen=127.0.0.1 --video virtio --noautoconsole
    rm -f "/tmp/ll101-$n.yaml"
}
''' + builds + r'''
echo ">>> Waiting for the first boot: each VM installs a few packages (5-10 minutes; progress below)..."
SSHL=(ssh -i id_lab -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=known_hosts -o ConnectTimeout=5 -o LogLevel=ERROR)
for n in $VMS; do
    ip=$(ip_of "$n"); t0=$SECONDS; last=0; up=""
    while :; do
        el=$(( SECONDS - t0 )); mm=$(printf '%dm%02ds' $((el / 60)) $((el % 60)))
        if st=$("${SSHL[@]}" "lab@$ip" "cloud-init status 2>/dev/null | sed -n 's/^status: //p'" 2>/dev/null); then
            [ -z "$up" ] && { up=1; echo "    $n is up ($mm), installing its packages…"; }
            case "$st" in
                done) echo "    $n ready at $ip ($mm)"; break ;;
                error|degraded*) echo "    $n finished with problems — see: ./lab-ssh.sh $n sudo tail -30 /var/log/cloud-init-output.log"; break ;;
            esac
            if [ $(( el - last )) -ge 30 ]; then last=$el
                echo "      $mm: $("${SSHL[@]}" "lab@$ip" "sudo tail -n 1 /var/log/cloud-init-output.log | cut -c1-90" 2>/dev/null)"; fi
        elif [ $(( el - last )) -ge 30 ]; then last=$el
            echo "      $mm: $n is booting — to watch it: virt-manager, or virsh -c qemu:///system console ll-$n (leave: Ctrl+])"
        fi
        [ "$el" -gt 1500 ] && { echo "    $n isn't ready after 25 minutes — look at its screen in virt-manager. Run ./lab-up.sh again later."; break; }
        sleep 5
    done
done
echo
echo "The lab is up.  Log in:  ./lab-ssh.sh server   (or client)    Password for everything: @@PW@@"
'''
    up = (up.replace("@@NAME@@", IMAGE[0]).replace("@@URL@@", IMAGE[1]).replace("@@OSINFO@@", IMAGE[2])
          .replace("@@NET@@", NET_NAME).replace("@@RAM@@", str(int(ram_mb))).replace("@@PW@@", PASSWORD))
    down = "#!/usr/bin/env bash\n# learn-linux-101: remove the practice VMs, their disks and their network. Nothing else.\n" \
        + common + r'''
for n in $VMS; do
    $VIRSH destroy "ll-$n" >/dev/null 2>&1 || true
    $VIRSH undefine "ll-$n" --snapshots-metadata --nvram >/dev/null 2>&1 || $VIRSH undefine "ll-$n" >/dev/null 2>&1 || true
    disk_rm "ll-$n"; disk_rm "ll-$n-data1"
    echo "removed ll-$n"
done
$VIRSH net-destroy @@NET@@ >/dev/null 2>&1 || true
$VIRSH net-undefine @@NET@@ >/dev/null 2>&1 || true
[ "${1:-}" = "--all" ] && store_destroy
rm -f known_hosts
echo "The VMs are gone.$([ "${1:-}" = "--all" ] || echo ' (The downloaded image is kept — ./lab-down.sh --all removes it too.)')"
'''.replace("@@NET@@", NET_NAME)
    ssh = ("#!/usr/bin/env bash\n# log in to a practice VM:  ./lab-ssh.sh server|client [command]\n"
           'cd "$(dirname "$(readlink -f "$0")")"\n'
           f'ip=$(case "${{1:-server}}" in {ipcase} *) echo "" ;; esac)\n'
           '[ -n "$ip" ] || { echo "usage: ./lab-ssh.sh server|client [command]"; exit 1; }\n'
           'shift || true\n'
           'exec ssh -i id_lab -o UserKnownHostsFile=known_hosts -o StrictHostKeyChecking=accept-new -o LogLevel=ERROR '
           '-t "lab@$ip" "$@"\n')
    files = {"lab-up.sh": up, "lab-down.sh": down, "lab-ssh.sh": ssh, "network.xml": network_xml()}
    for vm in VMS:
        files[f"user-data-{vm}.yaml"] = user_data(vm)
    return files


# ---------------------------------------------------------------------------------------------------------------
# asking things in the terminal
# ---------------------------------------------------------------------------------------------------------------
def ask(prompt: str, default: str = "") -> str:
    try:
        a = input(f"{prompt}{f' [{default}]' if default else ''}: ").strip()
    except EOFError:
        raise SystemExit("\n(No more input — stopped.)")
    return a or default


def choose(prompt: str, options: list[str], default: int | None = None) -> int:
    """Numbered choice; default=None means there is no default — the person must pick."""
    print(f"\n{B}{prompt}{X}")
    for i, o in enumerate(options, 1):
        print(f"  {i}) {o}")
    while True:
        a = ask("Your choice", str(default + 1) if default is not None else "")
        if a.isdigit() and 1 <= int(a) <= len(options):
            return int(a) - 1
        print("  Type one of the numbers.")


def yes(prompt: str, default: bool = False) -> bool:
    a = ask(f"{prompt} (y/n)", "y" if default else "n").lower()
    return a.startswith("y")


def run_script(path: Path, *args: str) -> int:
    print(f"{D}>>> {path.name} {' '.join(args)}{X}")
    return subprocess.run(["bash", str(path), *args], cwd=str(path.parent)).returncode


# ---------------------------------------------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------------------------------------------
def cmd_setup(_a=None) -> int:
    cfg = load_cfg()
    print(f"{B}Setting up the practice lab{X}\nTwo small Ubuntu VMs (server and client, 1.5 GB of memory each) on a "
          f"private network only this computer can reach.\n")
    d = Path(os.path.expanduser(ask("Folder for the lab's scripts", str(lab_dir(cfg)))))
    opts = storage_options()
    if cfg.get("store"):
        print(f"{D}(Last time the VMs' disks went to {cfg['store']}.){X}")
    i = choose("Where should the VMs' disks go? (about 6 GB used, up to 34 GB if they fill up)",
               [o["label"] for o in opts])
    kind, where = opts[i]["kind"], opts[i]["where"]
    if not where:
        where = os.path.expanduser(ask("Folder for the VMs' disks", "/srv/ll101-vms")).rstrip("/")
    free = opts[i]["free"] if opts[i]["where"] else _free(where)
    if free is not None and free < 10 * 1024 ** 3:
        print(f"{Y}Only {human(free)} free there — the lab wants at least 10 GB.{X}")
        if not yes("Use it anyway?"):
            return 1
    built = subprocess.run(["virsh", "-c", "qemu:///system", "dominfo", "ll-server"], capture_output=True).returncode == 0 \
        if shutil.which("virsh") else False
    if built and cfg.get("store") and cfg["store"] != where:
        print(f"{Y}The lab you built has its disks in {cfg['store']}. With new scripts, ./lab-down.sh won't find "
              f"them any more — remove the lab first (./learn-linux-101.py down).{X}")
        if not yes("Write the new scripts anyway?"):
            return 1
    ram = [1536, 2048][choose("Memory for each VM", ["1.5 GB (enough for every module)", "2 GB"], 0)]
    d.mkdir(parents=True, exist_ok=True)
    for name, text in lab_files(kind, where, ram).items():
        (d / name).write_text(text)
        (d / name).chmod(0o755 if name.endswith(".sh") else 0o644)
    cfg.update(dir=str(d), store_kind=kind, store=where, ram=ram)
    save_cfg(cfg)
    print(f"\n{G}The lab's scripts are in {d}.{X} They're plain bash: read them, or run them without this program.")
    if yes("Build the lab now? (asks for sudo, downloads ~600 MB once, 10-20 minutes)", True):
        return cmd_up()
    return 0


def preflight() -> bool:
    missing = [t for t in ("virsh", "virt-install", "qemu-img", "curl", "ssh") if not shutil.which(t)]
    if missing:
        print(f"{Y}Missing: {', '.join(missing)}.{X} Install the virtualization tools:\n"
              "  sudo apt install qemu-kvm libvirt-daemon-system virtinst qemu-utils curl openssh-client\n"
              "  sudo usermod -aG libvirt $USER      (then log out and back in)")
        return False
    if not os.path.exists("/dev/kvm"):
        print(f"{Y}/dev/kvm is missing: virtualization is off in the BIOS/UEFI (VT-x / AMD-V). The VMs would be very "
              f"slow.{X}")
        if not yes("Carry on anyway?"):
            return False
    return True


def cmd_up(_a=None) -> int:
    d = lab_dir()
    if not (d / "lab-up.sh").exists():
        print("No lab yet — setting it up first.")
        return cmd_setup()
    if not preflight():
        return 1
    return run_script(d / "lab-up.sh")


def cmd_down(a=None) -> int:
    d = lab_dir()
    if not (d / "lab-down.sh").exists():
        print("There's no lab to remove.")
        return 0
    print(f"{Y}This removes the practice VMs (ll-server, ll-client), their disks and their network. Your progress "
          f"is kept.{X}")
    if ask("Type 'remove' to go ahead") != "remove":
        print("Nothing removed.")
        return 0
    return run_script(d / "lab-down.sh", *(["--all"] if a is not None and getattr(a, "all", False) else []))


def cmd_ssh(a) -> int:
    d = lab_dir()
    vm = getattr(a, "vm", "server") or "server"
    if vm not in VMS:
        print("Which VM: server or client?")
        return 1
    return subprocess.run(["bash", str(d / "lab-ssh.sh"), vm], cwd=str(d)).returncode


def cmd_modules(_a=None) -> int:
    mods, prog = load_modules(), load_progress()
    print(f"{B}learn-linux-101 — modules{X}   (each builds on the one before; ✅ done, ▶ next)\n")
    nxt = next_module(mods, prog)
    for m in mods:
        done = [e["id"] for e in m["exercise"] if f"{m['id']}/{e['id']}" in prog["done"]]
        mark = "✅" if m["id"] in prog.get("modules", []) else ("▶ " if nxt and m["id"] == nxt["id"] else "  ")
        print(f" {mark} {m['number']:>2}. {m['title']}  {D}({m['time']} · {len(done)}/{len(m['exercise'])} exercises){X}")
    if not mods:
        print(f"{Y}No modules found in {MODULE_DIRS[0]}.{X}")
    return 0


def next_module(mods: list[dict], prog: dict) -> dict | None:
    return next((m for m in mods if m["id"] not in prog.get("modules", [])), None)


def catch_up(mods: list[dict], upto: dict, cfg: dict) -> bool:
    """Set the VMs up as if every earlier module was done (for skipping ahead, or after breaking things)."""
    for m in [m for m in mods if m["number"] < upto["number"]]:
        cu = m.get("catchup") or {}
        for vm in VMS:
            if cu.get(vm):
                print(f"  {m['number']}. {m['title']} — {vm}…", end=" ", flush=True)
                rc, out = run_on(vm, cu[vm], cfg, timeout=900)
                print(f"{G}done{X}" if rc == 0 else f"{R}failed{X}\n{out[-800:]}")
                if rc != 0:
                    return False
    return True


def check_exercise(e: dict, cfg: dict) -> list[tuple[bool, str]]:
    out = []
    for c in e.get("check", []):
        rc, _o = run_on(c["vm"], c["run"], cfg, timeout=40)
        out.append((rc == 0, fill(c["says"])))
    return out


def _wait_key(seconds: float) -> str | None:
    """A line typed within `seconds` (just Enter = ''), or None when the time ran out."""
    try:
        r, _w, _x = select.select([sys.stdin], [], [], seconds)
    except (ValueError, OSError):
        time.sleep(seconds)
        return None
    if not r:
        return None
    line = sys.stdin.readline()
    return line.strip().lower() if line else "q"


def show_exercise(m: dict, i: int, e: dict) -> None:
    print("\n" + "─" * 78)
    tag = "💥 Break-fix" if e.get("kind") == "breakfix" else f"Exercise {i + 1}/{len(m['exercise'])}"
    print(f"{B}{C}{tag}: {e['title']}{X}   {D}(on: {e.get('where', 'server')}){X}\n")
    if e.get("intro"):
        print(f"{fill(e['intro']).strip()}\n")
    print(fill(e["steps"]).rstrip() + "\n")


def open_terminal(vm: str, d: Path) -> bool:
    """A second window logged in to the VM, if this desktop has a terminal program we know."""
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        return False
    cmd = f"bash {shlex.quote(str(d / 'lab-ssh.sh'))} {vm}"
    for t, args in (("gnome-terminal", ["--", "bash", "-c", cmd]), ("x-terminal-emulator", ["-e", cmd]),
                    ("konsole", ["-e", "bash", "-c", cmd]), ("xfce4-terminal", ["-x", "bash", "-c", cmd]),
                    ("mate-terminal", ["-x", "bash", "-c", cmd]), ("xterm", ["-e", cmd])):
        if shutil.which(t):
            try:
                subprocess.Popen([t, *args], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except OSError:
                continue
    return False


def cmd_start(a=None) -> int:
    cfg, mods, prog = load_cfg(), load_modules(), load_progress()
    d = lab_dir(cfg)
    if not mods:
        print("No modules found.")
        return 1
    want = getattr(a, "module", None) if a is not None else None
    m = next((x for x in mods if str(x["number"]) == str(want) or x["id"] == want), None) if want else \
        next_module(mods, prog)
    if m is None:
        print(f"{G}You've finished every module. 🎉{X}  (./learn-linux-101.py start N to do one again.)")
        return 0
    if not (d / "id_lab").exists():
        print("The lab isn't built yet: ./learn-linux-101.py up")
        return 1
    print(f"Checking the VMs…", end=" ", flush=True)
    if not all(reachable(vm, cfg) for vm in VMS):
        print(f"{Y}not answering.{X} Start them: ./learn-linux-101.py up")
        return 1
    print(f"{G}ok{X}")
    behind = [x for x in mods if x["number"] < m["number"] and x["id"] not in prog.get("modules", [])]
    if behind:
        print(f"\n{Y}Module {m['number']} builds on {', '.join(str(x['number']) for x in behind)}, which you haven't "
              f"finished.{X}")
        if yes("Set the VMs up as if you had (catch-up)?", True):
            if not catch_up(mods, m, cfg):
                return 1
    print("\n" + "═" * 78)
    print(f"{B}Module {m['number']}: {m['title']}{X}   {D}({m['time']}){X}\n\n{fill(m['intro']).strip()}\n")
    print(f"{D}You work in a second terminal logged in to the VM: ./lab-ssh.sh server  (or client).\n"
          f"This window checks your work every few seconds and moves on by itself.\n"
          f"Type + Enter:  h hint · s show a solution · c check now · n skip · q quit (progress is kept){X}")
    if open_terminal("server", d):
        print(f"{D}(Opened a terminal logged in to server.){X}")
    for i, e in enumerate(m["exercise"]):
        key = f"{m['id']}/{e['id']}"
        if key in prog["done"]:
            continue
        show_exercise(m, i, e)
        broken = False
        if e.get("kind") == "breakfix":
            input(f"{Y}Press Enter when you're ready — something on the VMs will break.{X} ")
            for vm in VMS:
                if e["break"].get(vm):
                    run_on(vm, e["break"][vm], cfg)
            broken = True
            print(f"{Y}💥 Done. Now find out what's wrong and fix it.{X}  (u + Enter: give up and put it back)\n")
        last, last_line = 0.0, ""
        while True:
            res = check_exercise(e, cfg) if e.get("check") else []
            if res and all(ok for ok, _s in res):
                print(f"{G}✔ " + "\n✔ ".join(s for _o, s in res) + f"{X}")
                if e.get("done"):
                    print(f"\n{fill(e['done']).strip()}")
                prog["done"].append(key)
                save_progress(prog, cfg)
                break
            line = "  ".join(("✔ " if ok else "· ") + s for ok, s in res)
            if line != last_line or time.time() - last > 120:
                print(f"{D}{line}{X}" if res else f"{D}(no automatic check — c + Enter when you're done){X}")
                last, last_line = time.time(), line
            k = _wait_key(6)
            if k is None:
                continue
            if k in ("q", "quit"):
                print("Progress saved — ./learn-linux-101.py start carries on here.")
                return 0
            if k == "h":
                print(f"{C}Hint:{X} {fill(e.get('hint', 'No hint for this one — read the steps again.')).strip()}")
            elif k == "s":
                if yes("Show a solution? (try first — it sticks better)"):
                    print(f"{C}{fill(e.get('solution', '(no solution written)')).rstrip()}{X}")
            elif k == "n" or (k == "c" and not e.get("check")):
                if k == "n" and not yes("Skip this exercise?"):
                    continue
                prog["done"].append(key)
                save_progress(prog, cfg)
                break
            elif k == "u" and broken:
                for vm in VMS:
                    if e["undo"].get(vm):
                        run_on(vm, e["undo"][vm], cfg)
                print("Put back as it was. (It's not marked done — try it again some time.)")
                break
            last_line = ""
    if all(f"{m['id']}/{e['id']}" in prog["done"] for e in m["exercise"]):
        if m["id"] not in prog["modules"]:
            prog["modules"].append(m["id"])
        save_progress(prog, cfg)
        print("\n" + "═" * 78 + f"\n{G}{B}Module {m['number']} done! 🎉{X}\n")
        if m.get("summary"):
            print(fill(m["summary"]).strip() + "\n")
        nm = next_module(mods, prog)
        if nm:
            print(f"Next: module {nm['number']} — {nm['title']}  (./learn-linux-101.py start)")
    return 0


def cmd_menu(_a=None) -> int:
    while True:
        cfg, prog, mods = load_cfg(), load_progress(), load_modules()
        built = (lab_dir(cfg) / "id_lab").exists()
        nm = next_module(mods, prog)
        print(f"\n{B}learn-linux-101{X}  {D}v{VERSION}{X}")
        opts = [("▶ Continue: module " + f"{nm['number']} — {nm['title']}" if nm else "▶ Pick a module to do again",
                 cmd_start),
                ("📚 The modules and your progress", cmd_modules),
                ("🖥 Log in to the server VM", lambda: cmd_ssh(argparse.Namespace(vm="server"))),
                ("🏗 Build / start the lab" if built else "🏗 Set up and build the lab", cmd_up),
                ("🔧 Set up the lab again (where it goes, memory)", cmd_setup),
                ("🧹 Remove the lab", cmd_down), ("Quit", None)]
        i = choose("What next?", [o[0] for o in opts], 0 if built else 3)
        fn = opts[i][1]
        if fn is None:
            return 0
        if fn is cmd_start and not nm:
            n = ask("Which module number")
            cmd_start(argparse.Namespace(module=n))
        else:
            fn()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="learn-linux-101", description="Learn Linux by doing, on practice VMs.")
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("setup", help="where the VMs go and how big; writes the lab's scripts")
    sub.add_parser("up", help="build the VMs (first time) or start them")
    s = sub.add_parser("start", help="work through a module (default: the next one)")
    s.add_argument("module", nargs="?")
    sub.add_parser("modules", help="the modules and your progress")
    s = sub.add_parser("ssh", help="log in to a VM")
    s.add_argument("vm", nargs="?", default="server")
    s = sub.add_parser("down", help="remove the VMs and their disks")
    s.add_argument("--all", action="store_true", help="also the downloaded image")
    a = p.parse_args(argv)
    fn = {"setup": cmd_setup, "up": cmd_up, "start": cmd_start, "modules": cmd_modules, "ssh": cmd_ssh,
          "down": cmd_down}.get(a.cmd, cmd_menu)
    try:
        return fn(a) or 0
    except KeyboardInterrupt:
        print("\nStopped. Progress is kept.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
