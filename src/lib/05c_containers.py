# =========================================================================================
# --- 📦 THE CONTAINER LAB: two rootless podman containers instead of VMs (no KVM, no sudo) ---
# =========================================================================================
# Same names, users and addresses as the VMs (the podman network lives in the learner's own network namespace), so
# every module reads the same. But podman won't CREATE it while the computer uses the range — the VM lab's libvirt
# network, found on the test bed 2026-12-23: lab-up.sh says so. What a container can't do — disks,
# netplan — is marked VM-only in the modules (`labs`, see modules/README.md). Rootless: the containers run as the
# learner's own user; their capabilities (NET_ADMIN for ufw, NET_RAW for ping, SYS_ADMIN for systemd's sandboxing)
# reach no further than the learner's own user namespace. Only the lab's own containers are ever touched.
LAB_KINDS = {"vm": "Two VMs (libvirt/KVM) — every module",
             "container": "Two containers (podman) — no KVM, no sudo; the disk and netplan exercises need the VMs"}
CT_PORTS = {"server": 2210, "client": 2220}      # ssh into them on 127.0.0.1 only
CT_CAPS = "NET_ADMIN,NET_RAW,SYS_ADMIN"


def lab_kind(cfg: dict | None = None) -> str:
    cfg = cfg if cfg is not None else load_cfg()
    return "container" if cfg.get("kind") == "container" else "vm"


STORE_MARK = ".learn-linux-101-storage"           # lab-down.sh --all empties a storage folder only with this in it


def ct_store(cfg: dict | None = None) -> Path:
    """The lab's OWN podman storage (podman --root): never the learner's own images. Default: in the lab folder.
    Not on an encrypted home (eCryptfs) or a network disk: podman falls back to fuse-overlayfs there, where a
    folder's setgid bit is ignored (Module 1's shared folder; found on the test bed, 2026-12-23)."""
    cfg = cfg if cfg is not None else load_cfg()
    s = (cfg.get("ct_store") or "").strip()
    return Path(os.path.expanduser(s)) if s else lab_dir(cfg) / "podman"


def ct_runroot(cfg: dict | None = None) -> str:
    """podman's --runroot: its running state, in the user's runtime folder (memory; empty after a reboot). One per
    storage folder: podman remembers there whether its own overlay works ("overlay-false"), and a runroot shared
    with an earlier storage on an encrypted home made the next one use fuse-overlayfs too (test bed, 2026-12-23)."""
    tag = hashlib.sha1(str(ct_store(cfg)).encode()).hexdigest()[:8]
    return f"{os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}'}/ll101-podman-{tag}"


def ct_podman_cmd(cfg: dict | None = None) -> list[str]:
    st = ct_store(cfg)
    try:                     # a new or empty folder becomes the lab's (as lab-up.sh does), before podman fills it
        if not st.exists() or not any(st.iterdir()):
            st.mkdir(parents=True, exist_ok=True)
            (st / STORE_MARK).touch()
    except OSError:
        pass
    return ["podman", "--root", str(ct_store(cfg) / "root"), "--runroot", ct_runroot(cfg)]


def container_images() -> dict[str, dict]:
    """The systems a container lab can run (those with a container base image)."""
    return {k: v for k, v in IMAGES.items() if v.get("container")}


def ct_image(image: str) -> str:
    return f"localhost/{NET_NAME}-{image}"


def ct_save_image(vm: str) -> str:
    return f"localhost/{NET_NAME}-save-{vm}"


def runs_here(x: dict | None, cfg: dict | None = None) -> bool:
    """Can this module / exercise run in the lab that's set up? (`labs`, default both kinds.)"""
    return lab_kind(cfg) in ((x or {}).get("labs") or ("vm", "container"))


def for_lab(m: dict, cfg: dict | None = None) -> dict:
    """The module as this lab sees it: in the container lab, checks and hints marked VM-only (`labs` on a check or
    a watcher — Module 11's disk faults) are left out. The exercises themselves all stay (VM-only ones are notes)."""
    if lab_kind(cfg) == "vm":
        return m
    exs = []
    for e in m.get("exercise", []):
        e2 = dict(e)
        for k in ("check", "watch"):
            if k in e:
                e2[k] = [x for x in e[k] if runs_here(x, cfg)]
        exs.append(e2)
    return dict(m, exercise=exs)


def vm_only_note(m: dict, e: dict | None, cfg: dict | None = None) -> str:
    """'' when it runs in this lab; else what the lesson says instead of checking it."""
    if lab_kind(cfg) == "vm" or (runs_here(m, cfg) and runs_here(e, cfg)):
        return ""
    why = (e or {}).get("vm_only") or m.get("vm_only") or "it needs something a container doesn't have"
    return (f"This exercise needs the VM lab: {why}. Read it — it's how a real server does it — then ⏭ Skip. "
            "Nothing here is checked in the container lab.")


def container_file(image: str) -> str:
    """The lab's image: the system's official container image, made to behave like its cloud image in a VM."""
    img = IMAGES.get(image) or IMAGES[DEFAULT_IMAGE]
    ubuntu = image.startswith("ubuntu")
    pkgs = ("systemd systemd-sysv dbus openssh-server sudo vim nano less man-db manpages iproute2 iputils-ping "
            "netcat-openbsd bind9-dnsutils curl wget ca-certificates cron rsyslog logrotate tmux lsof "
            "python3 openssl file psmisc procps bash-completion locales tzdata kmod apt-utils gnupg git")
    if ubuntu:     # what Ubuntu's cloud image has and Debian's doesn't (the "On Debian" notes add those)
        pkgs += " ufw iputils-tracepath rsync"
    return "\n".join([
        f"# learn-linux-101: the image both practice containers are made from ({img['name']}).",
        "# Made once by lab-up.sh (podman build). Plain text: read it, change it, build it yourself.",
        f"FROM {img['container']}",
        "ENV DEBIAN_FRONTEND=noninteractive",
        "# A container image is cut down (no manual pages) and stops packages from starting their services:",
        "# undo both, so it behaves like the system in a VM.",
        "RUN rm -f /usr/sbin/policy-rc.d /etc/dpkg/dpkg.cfg.d/excludes \\",
        " && apt-get update -qq \\",
        (" && apt-get install -y -qq unminimize >/dev/null && (yes | unminimize >/dev/null 2>&1 || true) \\" if ubuntu
         else " && true \\"),
        f" && apt-get install -y -qq {pkgs} >/dev/null \\",
        "# Ubuntu's image has a user 'ubuntu' with uid 1000 — on the VMs that's lab",
        " && (userdel -r ubuntu 2>/dev/null || true) \\",
        " && useradd -m -s /bin/bash -G sudo lab \\",
        f" && echo 'lab:{PASSWORD}' | chpasswd \\",
        "# as cloud-init leaves it on the VMs (Module 5's hardening file must sort before this one)",
        " && echo 'PasswordAuthentication yes' > /etc/ssh/sshd_config.d/50-cloud-init.conf \\",
        " && printf 'lab ALL=(ALL) NOPASSWD:ALL\\n' > /etc/sudoers.d/90-cloud-init-users \\",
        " && chmod 440 /etc/sudoers.d/90-cloud-init-users \\",
        " && systemctl enable ssh \\",
        "# podman runs DNS for the containers: the resolver would only fight it",
        " && systemctl mask systemd-resolved 2>/dev/null; \\",
        "    rm -f /etc/machine-id && touch /etc/machine-id",
        "STOPSIGNAL SIGRTMIN+3",
        'CMD ["/sbin/init"]',
        ""])


def ct_lab_files(image: str = DEFAULT_IMAGE, store: str = "") -> dict[str, str]:
    """lab-up.sh, lab-down.sh, lab-ssh.sh and Containerfile for the container lab: plain files, no app needed."""
    image = image if image in container_images() else DEFAULT_IMAGE
    q = shlex.quote
    ipcase = " ".join(f"{vm}) echo {ip_of(vm)} ;;" for vm in VMS)
    portcase = " ".join(f"{vm}) echo {CT_PORTS[vm]} ;;" for vm in VMS)
    hosts = "127.0.0.1 localhost\\n::1 localhost ip6-localhost ip6-loopback\\n" + \
        "".join(f"{ip_of(vm)} {vm}\\n" for vm in VMS)
    common = (f'set -euo pipefail\ncd "$(dirname "$(readlink -f "$0")")"\nVMS="{" ".join(VMS)}"\n'
              f'ip_of() {{ case "$1" in {ipcase} esac; }}\nport_of() {{ case "$1" in {portcase} esac; }}\n'
              f"IMG={q(ct_image(image))}\nNETNAME={NET_NAME}\n"
              "# the lab's OWN podman storage (not your own images): set in the app's Lab Setup\n"
              f'LAB_STORE=${{LAB_STORE:-{q(store) if store else '"$PWD/podman"'}}}\n'
              'LAB_RUN="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/ll101-podman-$(printf %s "$LAB_STORE" | sha1sum | cut -c1-8)"\n'
              'podman() { command podman --root "$LAB_STORE/root" --runroot "$LAB_RUN" "$@"; }\n')
    up = ("#!/usr/bin/env bash\n"
          "# learn-linux-101: build the two practice containers (or start them if they exist). Rootless podman:\n"
          "# no sudo, nothing outside your own user changes.\n"
          "#   ./lab-up.sh                      both\n"
          "#   ./lab-up.sh client               just that one\n"
          "#   LAB_FROM=IMAGE ./lab-up.sh server make it again from IMAGE (going back to a save point does this)\n"
          ) + common + r'''type -P podman >/dev/null || { echo "Missing: podman. Install: sudo apt install podman"; exit 1; }
if [ -d "$LAB_STORE" ] && [ ! -f "$LAB_STORE/@@MARK@@" ] && [ -n "$(ls -A "$LAB_STORE")" ]; then
    echo "$LAB_STORE isn't empty and isn't the lab's storage: pick a new or empty folder for it (Lab Setup)."; exit 1
fi
mkdir -p "$LAB_STORE"; touch "$LAB_STORE/@@MARK@@"
podman info >/dev/null 2>&1 || { echo "podman doesn't work for your user yet:"; podman info 2>&1 | tail -n 3; exit 1; }
ONLY=""
for a in "$@"; do
    case "$a" in server|client) ONLY="$ONLY $a" ;; *) echo "usage: ./lab-up.sh [server] [client]"; exit 1 ;; esac
done
[ -f id_lab ] || ssh-keygen -q -t ed25519 -N "" -C "learn-linux-101" -f id_lab
if ! podman image exists "$IMG"; then
    echo ">>> Making the lab's image (once: a few minutes — it downloads about 300 MB)"
    podman build --pull=missing -t "$IMG" -f Containerfile . || { echo "Couldn't make the image (see above)."; exit 1; }
fi
if ! podman network exists "$NETNAME"; then
    # podman refuses a range the computer already uses — often the VM lab's own libvirt network (same addresses)
    if ! err=$(podman network create --subnet @@NET@@.0/24 --gateway @@NET@@.1 "$NETNAME" 2>&1 >/dev/null); then
        echo "$err"
        case "$err" in *"already used"*)
            echo
            echo "Your computer already uses @@NET@@.0/24, the lab's addresses. Usually that's the VM lab's own network"
            echo "(virsh -c qemu:///system net-list shows ll101). Remove the VM lab first (./lab-down.sh --all in its"
            echo "folder), or stop its network while you use containers: virsh -c qemu:///system net-destroy ll101"
            echo "(the VMs then lose their network; net-start ll101 brings it back). If it's your home network,"
            echo "the container lab can't run here: the lessons use these addresses." ;;
        esac
        exit 1
    fi
fi
build_ct() {   # name
    local n=$1 ip port from
    ip=$(ip_of "$n"); port=$(port_of "$n"); from=${LAB_FROM:-$IMG}
    if [ -z "${LAB_FROM:-}" ] && podman container exists "ll-$n"; then
        if [ "$(podman inspect -f '{{.State.Running}}' "ll-$n")" = true ]; then echo "ll-$n is running"
        else podman start "ll-$n" >/dev/null && echo "ll-$n started"; fi
        return
    fi
    echo ">>> ll-$n"
    podman rm -f "ll-$n" >/dev/null 2>&1 || true
    [ -f known_hosts ] && ssh-keygen -q -f known_hosts -R "[127.0.0.1]:$port" >/dev/null 2>&1 || true
    # --systemd=always: systemd runs inside, as on a VM. --no-hosts: its own /etc/hosts, a plain file.
    podman run -d --name "ll-$n" --hostname "$n" --label "learn-linux-101=$n" \
        --network "$NETNAME" --ip "$ip" -p "127.0.0.1:$port:22" \
        --cap-add @@CAPS@@ --systemd=always --no-hosts "$from" >/dev/null
}
for n in ${ONLY:-$VMS}; do build_ct "$n"; done
# The first time: the lab's hosts file, the lab's key for lab (the app logs in with it), the marker file.
for n in ${ONLY:-$VMS}; do
    podman exec -i "ll-$n" bash -c 'set -e
        grep -q " server$" /etc/hosts 2>/dev/null || printf "@@HOSTS@@" > /etc/hosts
        chmod 644 /etc/hosts     # podman build leaves an empty 700 one where the image has none (Debian): lab must read it
        install -d -m 700 -o lab -g lab /home/lab/.ssh
        k=$(cat); grep -qxF "$k" /home/lab/.ssh/authorized_keys 2>/dev/null || echo "$k" >> /home/lab/.ssh/authorized_keys
        chown lab:lab /home/lab/.ssh/authorized_keys; chmod 600 /home/lab/.ssh/authorized_keys
        [ -e /etc/learn-linux-101 ] || echo "$(hostname)  # a learn-linux-101 practice container" > /etc/learn-linux-101
        # module 6 (VM-only) makes disks mounted on /data and /srv/lvweb; later modules use them: plain folders here
        if [ "$(hostname)" = server ] && [ ! -d /data ]; then mkdir -p /data /srv/lvweb; chown lab:lab /data; fi' < id_lab.pub
done
# A folder's setgid bit (Module 1's shared folder) must work on the containers' own disk. podman falls back to
# fuse-overlayfs on an encrypted home or a network disk, and that ignores it.
if podman container exists ll-server && ! podman exec ll-server bash -c 'd=$(mktemp -d /srv/.sgtest.XXXXXX)
        chgrp users "$d"; chmod 2777 "$d"; su -s /bin/sh lab -c "touch $d/f"; g=$(stat -c %G "$d/f"); rm -rf "$d"
        [ "$g" = users ]'; then
    echo
    echo "⚠ WARNING: on this storage a folder's setgid bit doesn't work inside the containers, so Module 1's shared"
    echo "  folder won't behave as the lesson says. The lab's storage is in $LAB_STORE — on an encrypted home or a"
    echo "  network disk podman has to use fuse-overlayfs. Pick a folder on another disk in Lab Setup (\"Containers'"
    echo "  storage\"), say /var/tmp/ll101-$(id -un), then ./lab-down.sh --all and ./lab-up.sh again."
fi
SSHL=(ssh -i id_lab -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=known_hosts -o ConnectTimeout=5 -o LogLevel=ERROR)
for n in ${ONLY:-$VMS}; do
    for _ in $(seq 1 60); do "${SSHL[@]}" -p "$(port_of "$n")" lab@127.0.0.1 true 2>/dev/null && break; sleep 1; done
    "${SSHL[@]}" -p "$(port_of "$n")" lab@127.0.0.1 true 2>/dev/null && echo "    $n ready ($(ip_of "$n") inside the lab)" \
        || echo "    $n doesn't answer over SSH yet: podman logs ll-$n"
done
echo
echo "The lab is up.  Log in:  ./lab-ssh.sh server   (or client)    Password for everything: @@PW@@"
'''
    up = (up.replace("@@NET@@", NET).replace("@@CAPS@@", CT_CAPS).replace("@@HOSTS@@", hosts)
          .replace("@@PW@@", PASSWORD).replace("@@MARK@@", STORE_MARK))
    down = ("#!/usr/bin/env bash\n"
            "# learn-linux-101: remove the practice containers and their network. Nothing else.\n"
            "#   ./lab-down.sh              both containers, their save points and the lab network (the image stays)\n"
            "#   ./lab-down.sh client       just that one (./lab-up.sh then makes a fresh one)\n"
            "#   ./lab-down.sh --all        also the lab's image\n") + common + r'''ALL=0; ONLY=""
for a in "$@"; do
    case "$a" in --all) ALL=1 ;; server|client) ONLY="$ONLY $a" ;; *) echo "usage: ./lab-down.sh [--all] [server] [client]"; exit 1 ;; esac
done
type -P podman >/dev/null || { echo "podman isn't installed: there's nothing to remove."; exit 0; }
for n in ${ONLY:-$VMS}; do
    podman rm -f -t 5 "ll-$n" >/dev/null 2>&1 || true
    for t in $(podman images --format '{{.Repository}}:{{.Tag}}' --filter "reference=@@SAVE@@$n" 2>/dev/null); do
        podman rmi "$t" >/dev/null 2>&1 || true
    done
    [ -f known_hosts ] && ssh-keygen -q -f known_hosts -R "[127.0.0.1]:$(port_of "$n")" >/dev/null 2>&1 || true
    echo "removed ll-$n"
done
if [ -z "$ONLY" ]; then
    podman network rm "$NETNAME" >/dev/null 2>&1 || true
    if [ "$ALL" = 1 ]; then              # the lab's own storage: everything in it (only with the lab's mark in it)
        if [ -f "$LAB_STORE/@@MARK@@" ]; then podman system reset --force >/dev/null 2>&1 || true
            # only podman's own folder in it (its files belong to the containers' users: podman unshare)
            podman unshare rm -rf "$LAB_STORE/root" 2>/dev/null || rm -rf "$LAB_STORE/root" 2>/dev/null || true
            rm -f "$LAB_STORE/@@MARK@@"; rmdir "$LAB_STORE" 2>/dev/null || true
        else podman rmi "$IMG" >/dev/null 2>&1 || true; fi
    fi
    rm -f known_hosts
    echo "The containers are gone.$([ "$ALL" = 1 ] || echo ' (The lab image is kept — ./lab-down.sh --all removes it too.)')"
fi
'''.replace("@@SAVE@@", f"localhost/{NET_NAME}-save-").replace("@@MARK@@", STORE_MARK)
    ssh = ("#!/usr/bin/env bash\n# log in to a practice container:  ./lab-ssh.sh server|client [command]\n"
           'cd "$(dirname "$(readlink -f "$0")")"\n'
           f'port=$(case "${{1:-server}}" in {portcase} *) echo "" ;; esac)\n'
           '[ -n "$port" ] || { echo "usage: ./lab-ssh.sh server|client [command]"; exit 1; }\n'
           'shift || true\n'
           'exec ssh -i id_lab -p "$port" -o UserKnownHostsFile=known_hosts -o StrictHostKeyChecking=accept-new '
           '-o LogLevel=ERROR -t lab@127.0.0.1 "$@"\n')
    pm = ("#!/usr/bin/env bash\n# podman with the lab's own storage:  ./lab-podman.sh ps -a    "
          "./lab-podman.sh exec -it ll-server bash\n"
          + common.split("\n", 2)[2].replace('"$PWD/podman"', '"$(dirname "$(readlink -f "$0")")/podman"')
          + 'podman "$@"\n')
    return {"lab-up.sh": up, "lab-down.sh": down, "lab-ssh.sh": ssh, "lab-podman.sh": pm,
            "Containerfile": container_file(image)}


# ----- the running containers -----
def podman(*args: str, timeout: int = 30, cfg: dict | None = None) -> tuple[int, str]:
    """podman with the lab's own storage."""
    if not shutil.which("podman"):
        return 127, "podman isn't installed"
    try:
        r = subprocess.run([*ct_podman_cmd(cfg), *args], capture_output=True, text=True, timeout=timeout,
                           env={**os.environ, "LC_ALL": "C"})
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "podman didn't answer in time"
    except OSError as e:
        return 127, str(e)


CT_STATES = {"running": "running", "exited": "shut off", "created": "shut off", "stopped": "shut off",
             "paused": "paused", "configured": "shut off"}


def ct_info(vm: str, cfg: dict | None = None) -> dict:
    """Like vm_info, for a container: {vm, name, exists, state, mem_mb, vcpus, ip, snapshots, disks}."""
    info = {"vm": vm, "name": dom(vm), "exists": False, "state": "not built", "mem_mb": None, "vcpus": None,
            "ip": ip_of(vm), "snapshots": [], "disks": []}
    rc, out = podman("inspect", "--type", "container", "-f", "{{.State.Status}}", dom(vm), timeout=15, cfg=cfg)
    if rc != 0:
        return info
    info["exists"] = True
    info["state"] = CT_STATES.get(out.strip(), out.strip() or "?")
    info["snapshots"] = ct_save_points(vm, cfg)
    return info


def ct_network_state(cfg: dict | None = None) -> str:
    return "active" if podman("network", "exists", NET_NAME, timeout=15, cfg=cfg)[0] == 0 else "missing"


def ct_action(vm: str, action: str, cfg: dict | None = None) -> tuple[bool, str]:
    args = {"start": ("start",), "shutdown": ("stop", "-t", "20"), "force-off": ("kill",),
            "reboot": ("restart", "-t", "20")}[action]
    rc, out = podman(*args, dom(vm), timeout=60, cfg=cfg)
    return rc == 0, out or "done"


def ct_save_points(vm: str, cfg: dict | None = None) -> list[str]:
    rc, out = podman("images", "--format", "{{.Tag}}", "--sort", "created", "--filter",
                     f"reference={ct_save_image(vm)}", timeout=15, cfg=cfg)
    return [t for t in reversed(out.split()) if t and t != "<none>"] if rc == 0 else []


def ct_save_point(vm: str, name: str, cfg: dict, what: str) -> tuple[bool, str]:
    """A save point is a copy of the container as an image (podman commit); going back makes the container again
    from it, through lab-up.sh (LAB_FROM=…), so it's made exactly as lab-up.sh makes it."""
    img = f"{ct_save_image(vm)}:{name}"
    if what == "create":
        rc, out = podman("commit", "-q", dom(vm), img, timeout=600, cfg=cfg)
        return rc == 0, "saved" if rc == 0 else out
    if what == "delete":
        rc, out = podman("rmi", img, timeout=120, cfg=cfg)
        return rc == 0, out or "done"
    d = lab_dir(cfg)
    try:
        r = subprocess.run(["bash", str(d / "lab-up.sh"), vm], cwd=d,
                           env={**os.environ, "LAB_FROM": img, "LAB_STORE": str(ct_store(cfg))},
                           capture_output=True, text=True, timeout=600)
    except (subprocess.TimeoutExpired, OSError) as e:
        return False, f"lab-up.sh didn't finish: {e}"
    return r.returncode == 0, (r.stdout + r.stderr).strip()[-1500:] or "done"


# The script goes in over stdin, into a temporary file, and runs from there with stdin closed (as REMOTE_RUNNER).
CT_RUNNER = ('t=$(mktemp) && cat > "$t" && bash "$t" < /dev/null; r=$?; rm -f "$t"; '
             'case $r in 124|255) r=1 ;; esac; exit $r')


def ct_run_on(vm: str, script: str, cfg: dict | None = None, timeout: int = 60) -> tuple[int, str]:
    """Run a bash script as root in a container. → (exit code, output); 255 = it isn't there or isn't running."""
    try:
        r = subprocess.run([*ct_podman_cmd(cfg), "exec", "-i", dom(vm), "bash", "-c", CT_RUNNER], input=fill(script),
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124, "timed out"
    except OSError as e:
        return 255, f"couldn't run podman: {e}"
    if r.returncode in (125, 126, 127) and ("no such container" in r.stderr.lower() or "not running" in
                                            r.stderr.lower() or "can only" in r.stderr.lower()):
        return 255, r.stderr.strip()          # podman's own error, not the script's: the container isn't up
    return r.returncode, (r.stdout + r.stderr).strip()


FUSE_ONLY_FS = ("ecryptfs", "nfs", "nfs4", "cifs", "smb3", "fuse")


def ct_preflight(cfg: dict | None = None) -> list[str]:
    out = []
    if not shutil.which("podman"):
        return ["Missing: podman. Install:  sudo apt install podman"]
    rc, msg = podman("info", "--format", "{{.Host.Security.Rootless}}", timeout=60, cfg=cfg)
    if rc != 0:
        out.append(f"podman doesn't work for your user yet: {msg.splitlines()[-1] if msg else rc}")
    elif msg.strip() != "true":
        out.append("podman runs as root here — the lab is meant for rootless podman (your own user, no sudo).")
    try:
        user = getpass.getuser()
        if not any(ln.split(":")[0] == user for ln in Path("/etc/subuid").read_text().splitlines()):
            out.append(f"{user} has no range of user ids in /etc/subuid, which rootless podman needs:  sudo "
                       f"usermod --add-subuids 100000-165535 --add-subgids 100000-165535 {user}")
    except OSError:
        pass
    if not shutil.which("ssh"):
        out.append("Missing: ssh. Install:  sudo apt install openssh-client")
    store = ct_store(cfg)
    probe = next((p for p in (store, *store.parents) if p.exists()), Path("/"))
    try:
        fs = subprocess.run(["findmnt", "-n", "-o", "FSTYPE", "-T", str(probe)], capture_output=True, text=True,
                            timeout=10, env={**os.environ, "LC_ALL": "C"}).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        fs = ""
    if fs.startswith(FUSE_ONLY_FS):
        out.append(f"The containers' storage ({store}) is on {fs}: podman has to use fuse-overlayfs there, and a "
                   "folder's setgid bit doesn't work inside the containers (Module 1's shared folder). Pick a folder "
                   f"on another disk for it, say /var/tmp/ll101-{getpass.getuser()}.")
    return out
