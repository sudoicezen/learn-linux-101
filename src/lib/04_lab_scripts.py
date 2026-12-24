# =========================================================================================
# --- 🏗 THE LAB'S SCRIPTS: plain bash (lab-up.sh, lab-down.sh, lab-ssh.sh) you can read and run without the app ---
# =========================================================================================
# where the VMs' disks go: a folder, a ZFS pool (one zvol per disk) or a Btrfs subvolume
STORE_FUNCS = r'''# sudo only where it's needed: not for a disk folder you can already write to. (SUDO= ./lab-up.sh: never.)
if [ -z "${SUDO+x}" ]; then
    SUDO=sudo
    if [ "$STORE_KIND" = dir ]; then p=$STORE; while [ ! -e "$p" ]; do p=$(dirname "$p"); done; [ -w "$p" ] && SUDO=; fi
fi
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
store_destroy() {   # removes the lab's OWN files only — the folder may be shared with other VMs or files
    local n i
    for n in $ALLVMS; do disk_rm "ll-$n"; for i in 1 2 3 4; do disk_rm "ll-$n-data$i"; done; done
    $SUDO rm -f "$IMGDIR"/base-*.img "$IMGDIR"/base-*.img.part
    $SUDO rmdir "$IMGDIR" 2>/dev/null
    case "$STORE_KIND" in
        zvol)  $SUDO zfs destroy "$STORE" 2>/dev/null ;;                     # no -r: only if nothing else is in it
        btrfs) [ -z "$($SUDO ls -A "$STORE" 2>/dev/null)" ] && $SUDO btrfs subvolume delete "$STORE" >/dev/null 2>&1 ;;
        *)     $SUDO rmdir "$STORE" 2>/dev/null ;;                            # only if empty
    esac
    return 0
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


def storage_options() -> list[dict]:
    out = []
    if shutil.which("zfs"):
        try:
            r = subprocess.run(["zfs", "list", "-H", "-p", "-o", "name,avail", "-d", "0"], capture_output=True,
                               text=True, timeout=20)
        except (subprocess.TimeoutExpired, OSError):
            r = None
        for line in r.stdout.splitlines() if r and r.returncode == 0 else []:
            p = line.split("\t")
            if len(p) == 2 and p[1].isdigit():
                out.append({"kind": "zvol", "where": f"{p[0]}/{NET_NAME}", "free": int(p[1]),
                            "label": f"ZFS pool {p[0]} — a zvol per disk ({human(int(p[1]))} free)"})
    seen = set()
    try:
        # /proc/mounts writes a space in a path as \040 (and tab, newline, backslash as octal too)
        unoct = lambda s: re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), s)
        mounts = [[unoct(x) for x in ln.split()] for ln in Path("/proc/mounts").read_text().splitlines()]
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
    out.append({"kind": "dir", "where": "", "free": None, "label": "Another folder (type it below)"})
    return out


def user_data(vm: str) -> str:
    hosts = "\n".join(f"      {ip_of(n)} {n}" for n in ALL_VMS)
    return "\n".join([
        # prefer_fqdn_over_hostname: on Rocky/Alma cloud-init otherwise wants a full domain name, finds none for
        # "server" and names the VM "localhost" (seen on the test bed, Rocky 9.9, 2026-12-21)
        "#cloud-config", f"hostname: {vm}", "prefer_fqdn_over_hostname: false", "manage_etc_hosts: false",
        "users:", "  - name: lab",
        "    sudo: ALL=(ALL) NOPASSWD:ALL", "    shell: /bin/bash", "    lock_passwd: false",
        "    ssh_authorized_keys:", "      - %%PUBKEY%%", "ssh_pwauth: true", "chpasswd:", "  expire: false",
        "  users:", "    - {name: lab, password: '%%PW%%', type: text}",
        # nothing to install: the cloud image has what module 1 needs, so the VMs are ready in a minute or two
        "package_update: false", "write_files:", "  - path: /etc/hosts.lab", "    content: |", hosts,
        "  - path: /etc/learn-linux-101", "    content: |", f"      {vm}  # a learn-linux-101 practice VM",
        "runcmd:", "  - cat /etc/hosts.lab >> /etc/hosts", "  - rm -f /etc/hosts.lab", ""])


def network_xml() -> str:
    hosts = "".join(f"      <host mac='52:54:00:c1:01:{n:02x}' name='{vm}' ip='{NET}.{n}'/>\n"
                    for vm, n in ALL_VMS.items())
    return (f"<network>\n  <name>{NET_NAME}</name>\n  <forward mode='nat'/>\n  <bridge name='virbr-{NET_NAME}' stp='on'/>\n"
            f"  <ip address='{NET}.1' netmask='255.255.255.0'>\n    <dhcp>\n      <range start='{NET}.100' "
            f"end='{NET}.200'/>\n{hosts}    </dhcp>\n  </ip>\n</network>\n")


def lab_files(store_kind: str, store: str, ram_mb: int = 1536, image: str = DEFAULT_IMAGE,
              cache: str = IMAGE_CACHE_DEFAULT) -> dict[str, str]:
    q = shlex.quote
    if store_kind not in ("dir", "zvol", "btrfs"):
        raise ValueError(f"unknown disk location kind: {store_kind!r}")
    image = image if image in IMAGES else DEFAULT_IMAGE
    imgdir = f"/var/lib/libvirt/images/{NET_NAME}-base" if store_kind == "zvol" else store
    ipcase = " ".join(f"{vm}) echo {ip_of(vm)} ;;" for vm in ALL_VMS)
    # each machine: its MAC address byte and its system (the extra machines always have their own)
    vmcase = " ".join(f"{vm}) MAC={n:02x}; IMAGE={EXTRA_IMAGE.get(vm, image)} ;;" for vm, n in ALL_VMS.items())
    imgcase = "\n".join(
        f"        {k}) NAME={q(IMAGES[k]['name'])}; URL={q(IMAGES[k]['url'])}; FILE={q(IMAGES[k]['file'])}; "
        f"SUMS={q(IMAGES[k]['sums'])}; OSINFO={q(IMAGES[k]['osinfo'])} ;;"
        for k in dict.fromkeys([image, *EXTRA_IMAGE.values()]))
    common = (f'set -euo pipefail\ncd "$(dirname "$(readlink -f "$0")")"\nVIRSH="virsh -c qemu:///system"\n'
              f'VMS="{" ".join(VMS)}"; EXTRA="{" ".join(EXTRA_VMS)}"; ALLVMS="$VMS $EXTRA"\n'
              f'ip_of() {{ case "$1" in {ipcase} esac; }}\nvm_of() {{ case "$1" in {vmcase} esac; }}\n'
              f"STORE_KIND={store_kind}; STORE={q(store)}; IMGDIR={q(imgdir)}\n" + STORE_FUNCS)
    up = ("#!/usr/bin/env bash\n# learn-linux-101: build the two practice VMs (or start them if they exist).\n"
          "#   ./lab-up.sh            server and client (and starts rocky, if it was built)\n"
          "#   ./lab-up.sh rocky      Module 12's Rocky Linux machine (built from its own system image)\n"
          "#   ./lab-up.sh client     just that one\n") + common + r'''
ONLY=""
for a in "$@"; do
    case " $ALLVMS " in *" $a "*) ONLY="$ONLY $a" ;; *) echo "usage: ./lab-up.sh [server] [client] [rocky]"; exit 1 ;; esac
done
WANT=$ONLY
if [ -z "$WANT" ]; then      # the usual two, and an extra machine only if it was built before
    WANT=$VMS; for n in $EXTRA; do $VIRSH dominfo "ll-$n" >/dev/null 2>&1 && WANT="$WANT $n"; done
fi
for t in virsh virt-install qemu-img curl ssh-keygen ssh; do
    command -v "$t" >/dev/null || { echo "Missing: $t. Install: sudo apt install qemu-kvm libvirt-daemon-system virtinst qemu-utils curl"; exit 1; }
done
$VIRSH list >/dev/null 2>&1 || { echo "Can't talk to libvirt. Add yourself to the libvirt group:"
    echo "  sudo usermod -aG libvirt $USER   — then log out and back in."; exit 1; }
[ -f id_lab ] || ssh-keygen -q -t ed25519 -N "" -C "learn-linux-101" -f id_lab
PUB=$(cat id_lab.pub); PW='@@PW@@'
store_prep || { echo "Couldn't prepare $STORE for the VMs' disks."; exit 1; }
# The system image: from the image cache (the app's 💿 OS Images page fills it), downloaded into it if it isn't
# there yet, then copied next to the disks — so refreshing the cache never touches VMs made from it.
CACHE=@@CACHE@@
MAIN_IMAGE=@@IMAGE@@
img_info() {   # an image's name, address, file, checksum list and virt-install system name
    case "$1" in
@@IMGCASE@@
    esac
    UPFILE=${URL##*/}
}
fetch() {   # URL FILE (resumes; retries over IPv4 when IPv6 stalls)
    local s=""; [ -w "$(dirname "$2")" ] || s=sudo
    for ipv in "" -4 -4; do
        if $s curl -fL $ipv -C - --retry 3 --retry-delay 5 --connect-timeout 20 \
                --speed-limit 51200 --speed-time 60 -o "$2.part" "$1"; then $s mv "$2.part" "$2"; return 0; fi
        echo "    slow or interrupted — trying again${ipv:+ (IPv4)}…"; sleep 3
    done
    return 1
}
verify() {   # FILE: does it match the publisher's checksum list? (a damaged or changed download is deleted)
    local sums file re want got
    file=$UPFILE; re=$(printf '%s' "$file" | sed 's/[.]/\\./g')
    sums=$(curl -fsSL --retry 3 --connect-timeout 20 "$SUMS") || { echo "Couldn't read the checksum list $SUMS — without it the download can't be checked."; return 1; }
    want=$(printf '%s\n' "$sums" | grep -E "(^|[ *(/])$re([ )]|$)" | grep -oE '[0-9a-f]{128}|[0-9a-f]{64}' | head -n 1)
    case ${#want} in
        128) got=$(sha512sum < "$1" | cut -d' ' -f1) ;;
        64)  got=$(sha256sum < "$1" | cut -d' ' -f1) ;;
        *)   echo "The checksum list doesn't mention $file."; return 1 ;;
    esac
    if [ "$got" != "$want" ]; then
        rm -f "$1"; echo "The download doesn't match the publisher's checksum, so it was deleted. Run this again."; return 1
    fi
    echo "    checked: it matches the publisher's checksum."
}
ensure_base() {   # IMAGE → BASE, the copy of that system's image next to the disks
    local cached
    img_info "$1"; BASE="$IMGDIR/base-$1.img"; cached="$CACHE/$FILE"
    $SUDO test -f "$BASE" && return 0
    if [ -n "${LAB_IMAGE:-}" ] && [ "$1" = "$MAIN_IMAGE" ]; then
        $SUDO cp "$LAB_IMAGE" "$BASE.part" && $SUDO mv "$BASE.part" "$BASE"; return
    fi
    if [ ! -f "$cached" ]; then
        [ -d "$CACHE" ] || sudo install -d -o "$(id -un)" -g "$(id -gn)" -m 0755 "$CACHE"
        echo ">>> Downloading $NAME into the image cache (once). Ctrl+C is safe: running this again resumes."
        # a finished download that wasn't checked yet (the check failed to run) is checked, not fetched again
        [ -f "$cached.unverified" ] || fetch "$URL" "$cached.unverified" || { echo "The download keeps stalling. Get it yourself: $URL"
                                    echo "and put it in the image cache as $cached"; exit 1; }
        verify "$cached.unverified" || exit 1
        mv "$cached.unverified" "$cached"
    fi
    echo ">>> Copying $NAME from the image cache"
    $SUDO cp "$cached" "$BASE.part" && $SUDO mv "$BASE.part" "$BASE"
}
$VIRSH net-info @@NET@@ >/dev/null 2>&1 || { $VIRSH net-define network.xml && $VIRSH net-autostart @@NET@@; }
$VIRSH net-start @@NET@@ >/dev/null 2>&1 || true
build_vm() {   # name
    local n=$1 OSI
    vm_of "$n"
    if $VIRSH dominfo "ll-$n" >/dev/null 2>&1; then
        [ "$($VIRSH domstate "ll-$n")" = running ] && echo "ll-$n is running" || { $VIRSH start "ll-$n" >/dev/null && echo "ll-$n started"; }
        return
    fi
    ensure_base "$IMAGE"
    OSI=$OSINFO     # older virt-install doesn't know the newest systems: use a generic recent Linux then
    virt-install --osinfo list 2>/dev/null | grep -qw "$OSI" || OSI=linux2022
    # a lab network made before this machine existed has no fixed address for it: add one
    $VIRSH net-dumpxml @@NET@@ 2>/dev/null | grep -q "ip='$(ip_of "$n")'" || \
        $VIRSH net-update @@NET@@ add ip-dhcp-host "<host mac='52:54:00:c1:01:$MAC' name='$n' ip='$(ip_of "$n")'/>" \
            --live --config >/dev/null || { echo "Couldn't give $n its address in the lab network."; exit 1; }
    echo ">>> ll-$n"
    [ -f known_hosts ] && ssh-keygen -q -f known_hosts -R "$(ip_of "$n")" >/dev/null 2>&1 || true   # a new VM, a new host key
    disk_rm "ll-$n"; for i in 1 2 3 4; do disk_rm "ll-$n-data$i"; done
    disk_root "ll-$n" 15 "$BASE" || { echo "Couldn't make ll-$n's disk in $STORE."; exit 1; }
    disk_data "ll-$n-data1" 2 || { echo "Couldn't make ll-$n's spare disk."; exit 1; }
    # the server gets three more small disks for the storage module (a ZFS mirror, and a disk to replace)
    local extra=()
    if [ "$n" = server ]; then
        for i in 2 3 4; do
            disk_data "ll-$n-data$i" 1 || { echo "Couldn't make ll-$n's spare disk $i."; exit 1; }
            extra+=(--disk "path=$(disk_path "ll-$n-data$i"),bus=virtio,serial=spare$i,$(disk_opts)")
        done
    fi
    local ud; ud=$(mktemp)                     # private (0600), unpredictable name
    sed -e "s|%%PUBKEY%%|$PUB|" -e "s|%%PW%%|$PW|g" "user-data-$n.yaml" > "$ud"
    virt-install --connect qemu:///system --name "ll-$n" --memory @@RAM@@ --vcpus 2 --import \
        --disk "path=$(disk_path "ll-$n"),bus=virtio,$(disk_opts)" \
        --disk "path=$(disk_path "ll-$n-data1"),bus=virtio,serial=spare,$(disk_opts)" "${extra[@]}" \
        --network "network=@@NET@@,mac=52:54:00:c1:01:$MAC" --osinfo "$OSI" \
        --cloud-init "user-data=$ud" --graphics vnc,listen=127.0.0.1 --video virtio --noautoconsole || { rm -f "$ud"; exit 1; }
    rm -f "$ud"
}
for n in $WANT; do build_vm "$n"; done
# virt-install's first-boot disc (cloud-init settings) is deleted once the VM is set up, but the running VM still
# names it: a save point taken then couldn't be restored ("Cannot access storage file …cloudinit.iso"). Eject it.
eject_seed() {
    local t
    for t in $($VIRSH domblklist "ll-$1" --details 2>/dev/null | awk '$2 == "cdrom" && $4 != "-" {print $3}'); do
        $VIRSH change-media "ll-$1" "$t" --eject --live >/dev/null 2>&1 || true
    done
}
echo ">>> Waiting for the first boot (a minute or two; progress below)..."
SSHL=(ssh -i id_lab -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=known_hosts -o ConnectTimeout=5 -o LogLevel=ERROR)
for n in $WANT; do
    ip=$(ip_of "$n"); t0=$SECONDS; last=0; up=""
    while :; do
        el=$(( SECONDS - t0 )); mm=$(printf '%dm%02ds' $((el / 60)) $((el % 60)))
        # as root when sudo works already: on Rocky, cloud-init status as a normal user fails once the VM has been
        # up a while (/run/cloud-init isn't readable; test bed, 2026-12-24) — and a second run waited 25 minutes
        if st=$("${SSHL[@]}" "lab@$ip" "{ sudo -n cloud-init status 2>/dev/null || cloud-init status 2>/dev/null; } | sed -n 's/^status: //p'" 2>/dev/null); then
            [ -z "$up" ] && { up=1; echo "    $n is up ($mm), finishing its first-boot setup…"; }
            case "$st" in
                done) echo "    $n ready at $ip ($mm)"; eject_seed "$n"; break ;;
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
# VMs made before an extra machine existed don't know its name: add it to their /etc/hosts (once)
for x in $EXTRA; do
    case " $WANT " in *" $x "*) ;; *) continue ;; esac
    for n in $VMS; do
        "${SSHL[@]}" "lab@$(ip_of "$n")" "grep -q ' $x\$' /etc/hosts || echo '$(ip_of "$x") $x' | sudo tee -a /etc/hosts >/dev/null" 2>/dev/null \
            || echo "    (couldn't add $x to $n's /etc/hosts — is $n running?)"
    done
done
echo
echo "The lab is up.  Log in:  ./lab-ssh.sh server   (or client$(case " $WANT " in *" rocky "*) echo ", rocky" ;; esac))    Password for everything: @@PW@@"
'''
    up = (up.replace("@@IMGCASE@@", imgcase).replace("@@IMAGE@@", image)
          .replace("@@CACHE@@", q(cache)).replace("@@NET@@", NET_NAME).replace("@@RAM@@", str(int(ram_mb)))
          .replace("@@PW@@", PASSWORD))
    down = ("#!/usr/bin/env bash\n# learn-linux-101: remove the practice VMs, their disks and their network. Nothing else.\n"
            "#   ./lab-down.sh              every lab VM and the lab network (the images stay, for next time)\n"
            "#   ./lab-down.sh client       just that VM (./lab-up.sh then builds a fresh one)\n"
            "#   ./lab-down.sh --all        also the copy of the system image next to the disks\n"
            "# The image cache is never touched: the app's 💿 OS Images page manages it.\n") + common + r'''
ALL=0; ONLY=""
for a in "$@"; do
    case "$a" in
        --all) ALL=1 ;;
        server|client|rocky) ONLY="$ONLY $a" ;;
        *) echo "usage: ./lab-down.sh [--all] [server] [client] [rocky]"; exit 1 ;;
    esac
done
for n in ${ONLY:-$ALLVMS}; do
    [ -z "$ONLY" ] && ! $VIRSH dominfo "ll-$n" >/dev/null 2>&1 && [ "$n" = rocky ] && continue
    $VIRSH destroy "ll-$n" >/dev/null 2>&1 || true
    $VIRSH undefine "ll-$n" --snapshots-metadata --nvram >/dev/null 2>&1 || $VIRSH undefine "ll-$n" >/dev/null 2>&1 || true
    disk_rm "ll-$n"; for i in 1 2 3 4; do disk_rm "ll-$n-data$i"; done
    [ -f known_hosts ] && ssh-keygen -q -f known_hosts -R "$(ip_of "$n")" >/dev/null 2>&1 || true
    echo "removed ll-$n"
done
if [ -z "$ONLY" ]; then
    $VIRSH net-destroy @@NET@@ >/dev/null 2>&1 || true
    $VIRSH net-undefine @@NET@@ >/dev/null 2>&1 || true
    [ "$ALL" = 1 ] && store_destroy
    rm -f known_hosts
    echo "The VMs are gone.$([ "$ALL" = 1 ] || echo ' (The system image next to them is kept — ./lab-down.sh --all removes it too.)')"
fi
'''.replace("@@NET@@", NET_NAME)
    ssh = ("#!/usr/bin/env bash\n# log in to a practice VM:  ./lab-ssh.sh server|client|rocky [command]\n"
           'cd "$(dirname "$(readlink -f "$0")")"\n'
           f'ip=$(case "${{1:-server}}" in {ipcase} *) echo "" ;; esac)\n'
           '[ -n "$ip" ] || { echo "usage: ./lab-ssh.sh server|client|rocky [command]"; exit 1; }\n'
           'shift || true\n'
           'exec ssh -i id_lab -o UserKnownHostsFile=known_hosts -o StrictHostKeyChecking=accept-new -o LogLevel=ERROR '
           '-t "lab@$ip" "$@"\n')
    files = {"lab-up.sh": up, "lab-down.sh": down, "lab-ssh.sh": ssh, "network.xml": network_xml()}
    for vm in ALL_VMS:
        files[f"user-data-{vm}.yaml"] = user_data(vm)
    return files


def write_lab(cfg: dict) -> Path:
    """Write the lab's scripts into its folder, from the settings."""
    d = lab_dir(cfg)
    d.mkdir(parents=True, exist_ok=True)
    files = ct_lab_files(cfg.get("image", DEFAULT_IMAGE), str(ct_store(cfg))) if lab_kind(cfg) == "container" else \
        lab_files(cfg["store_kind"], cfg["store"], int(cfg.get("ram", 1536)), cfg.get("image", DEFAULT_IMAGE),
                  str(image_cache(cfg)))
    for name, text in files.items():
        # a new file renamed into place: a lab-up.sh running in another window keeps reading the old one
        tmp = d / f".{name}.new"
        tmp.write_text(text)
        tmp.chmod(0o755 if name.endswith(".sh") else 0o644)
        os.replace(tmp, d / name)
    return d


def preflight(cfg: dict | None = None) -> list[str]:
    """What's missing on this computer for the lab (empty: all good)."""
    if lab_kind(cfg) == "container":
        return ct_preflight(cfg)
    out = []
    missing = [t for t in ("virsh", "virt-install", "qemu-img", "curl", "ssh") if not shutil.which(t)]
    if missing:
        out.append(f"Missing: {', '.join(missing)}. Install:  sudo apt install qemu-kvm libvirt-daemon-system "
                   "virtinst qemu-utils curl openssh-client")
    if not os.path.exists("/dev/kvm"):
        out.append("/dev/kvm is missing: virtualization is switched off in the BIOS/UEFI (VT-x / AMD-V), so the VMs "
                   "would be very slow.")
    if shutil.which("virsh") and virsh("list", timeout=20)[0] != 0:
        out.append("You can't talk to libvirt yet. Add yourself to the libvirt group:  sudo usermod -aG libvirt "
                   "$USER  — then log out and back in.")
    return out


