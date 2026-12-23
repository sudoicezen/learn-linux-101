# =========================================================================================
# --- 💿 OS IMAGES: the cloud images the VMs are made from, downloaded once into a cache and checked ---
# =========================================================================================
# The cache must be a folder libvirt can read; lab-up.sh copies the image from there (so refreshing the cache
# never breaks VMs that were made from an older copy).
IMAGE_CACHE_DEFAULT = "/var/lib/libvirt/images/ll101-images"
DEFAULT_IMAGE = "ubuntu-24.04"
IMAGES: dict[str, dict] = {
    "ubuntu-24.04": {"name": "Ubuntu 24.04 LTS", "osinfo": "ubuntu24.04", "file": "ubuntu-24.04.img",
                     "url": "https://cloud-images.ubuntu.com/noble/current/noble-server-cloudimg-amd64.img",
                     "sums": "https://cloud-images.ubuntu.com/noble/current/SHA256SUMS",
                     "note": "what the modules are written for (and tested on)",
                     "container": "docker.io/library/ubuntu:24.04"},
    "ubuntu-26.04": {"name": "Ubuntu 26.04 LTS", "osinfo": "ubuntu26.04", "file": "ubuntu-26.04.img",
                     "url": "https://cloud-images.ubuntu.com/resolute/current/resolute-server-cloudimg-amd64.img",
                     "sums": "https://cloud-images.ubuntu.com/resolute/current/SHA256SUMS",
                     "note": "the newest LTS; every module is tested there too",
                     "container": "docker.io/library/ubuntu:26.04"},
    "debian-13": {"name": "Debian 13", "osinfo": "debian13", "file": "debian-13.qcow2",
                  "url": "https://cloud.debian.org/images/cloud/trixie/latest/debian-13-genericcloud-amd64.qcow2",
                  "sums": "https://cloud.debian.org/images/cloud/trixie/latest/SHA512SUMS",
                  "note": "Ubuntu's parent: apt and netplan too; every module is tested here (the lessons add the tools it leaves out)",
                  "container": "docker.io/library/debian:13"},
    "rocky-9": {"name": "Rocky Linux 9", "osinfo": "rocky9", "file": "rocky-9.qcow2",
                "url": "https://dl.rockylinux.org/pub/rocky/9/images/x86_64/Rocky-9-GenericCloud-Base.latest.x86_64.qcow2",
                "sums": "https://dl.rockylinux.org/pub/rocky/9/images/x86_64/Rocky-9-GenericCloud-Base.latest.x86_64.qcow2.CHECKSUM",
                "note": "Red Hat family: dnf, firewalld, SELinux"},
    "alma-9": {"name": "AlmaLinux 9", "osinfo": "almalinux9", "file": "alma-9.qcow2",
               "url": "https://repo.almalinux.org/almalinux/9/cloud/x86_64/images/AlmaLinux-9-GenericCloud-latest.x86_64.qcow2",
               "sums": "https://repo.almalinux.org/almalinux/9/cloud/x86_64/images/CHECKSUM",
               "note": "Red Hat family: dnf, firewalld, SELinux"},
}


def image_cache(cfg: dict | None = None) -> Path:
    return Path((cfg if cfg is not None else load_cfg()).get("image_cache") or IMAGE_CACHE_DEFAULT)


def image_path(iid: str, cfg: dict | None = None) -> Path:
    return image_cache(cfg) / IMAGES[iid]["file"]


def _meta_path(iid: str, cfg: dict | None = None) -> Path:
    return image_cache(cfg) / (IMAGES[iid]["file"] + ".json")


def image_meta(iid: str, cfg: dict | None = None) -> dict:
    return _read_json(_meta_path(iid, cfg)) or {}


def cache_writable(cfg: dict | None = None) -> bool:
    d = image_cache(cfg)
    return d.is_dir() and os.access(d, os.W_OK | os.X_OK)


def cache_setup_cmds(cfg: dict | None = None) -> list[list[str]]:
    """Make the cache folder once, owned by you, so images download without sudo. 755: libvirt must read it."""
    import grp
    import pwd
    user = pwd.getpwuid(os.getuid()).pw_name
    group = grp.getgrgid(os.getgid()).gr_name
    return [["sudo", "install", "-d", "-o", user, "-g", group, "-m", "0755", str(image_cache(cfg))]]


def image_status(iid: str, cfg: dict | None = None) -> dict:
    """{cached, size, at (downloaded), verified (time), partial (bytes), sha, newer (a newer one exists upstream)}."""
    p, meta = image_path(iid, cfg), image_meta(iid, cfg)
    st = {"cached": p.is_file(), "size": None, "at": meta.get("at"), "verified": meta.get("verified"),
          "partial": 0, "sha": meta.get("hash", ""), "newer": bool(meta.get("newer"))}
    try:
        st["size"] = p.stat().st_size if st["cached"] else None
    except OSError:
        st["cached"] = False
    part = p.with_name(p.name + ".part")
    try:
        st["partial"] = part.stat().st_size if part.is_file() else 0
    except OSError:
        pass
    return st


def parse_sums(text: str, filename: str) -> tuple[str, str] | None:
    """(algorithm, hex) for filename from a checksum list: 'HASH *file', 'HASH  file' or 'SHA256 (file) = HASH'."""
    for line in text.splitlines():
        if line.startswith("#") or filename not in line:
            continue
        m = re.search(r"\(([^)]+)\)\s*=\s*([0-9a-fA-F]{64,128})\b", line)
        if m and os.path.basename(m.group(1)) == filename:
            h = m.group(2).lower()
        else:
            m = re.match(r"\s*([0-9a-fA-F]{64,128})\s+\*?(\S+)\s*$", line)
            if not m or os.path.basename(m.group(2)) != filename:
                continue
            h = m.group(1).lower()
        algo = {64: "sha256", 128: "sha512"}.get(len(h))
        if algo:
            return algo, h
    return None


def expected_hash(iid: str) -> tuple[str, str] | None:
    """The checksum the publisher lists for the image right now (None: couldn't get it)."""
    info = IMAGES[iid]
    try:
        text = _http_get(info["sums"], timeout=20).decode("utf-8", "replace")
    except Exception:
        return None
    return parse_sums(text, info["url"].rsplit("/", 1)[1])


def file_hash(p: Path, algo: str, progress=None, stop: threading.Event | None = None) -> str | None:
    h = hashlib.new(algo)
    total, done = p.stat().st_size, 0
    with p.open("rb") as f:
        while chunk := f.read(4 << 20):
            if stop is not None and stop.is_set():
                return None
            h.update(chunk)
            done += len(chunk)
            if progress:
                progress(done, total, "checking")
    return h.hexdigest()


def download_image(iid: str, cfg: dict, progress=None, stop: threading.Event | None = None) -> tuple[bool, str]:
    """Download (resuming a .part left by an earlier try), check it against the publisher's checksum, and put it in
    the cache. progress(done_bytes, total_bytes, phase) is called as it goes; stop cancels (the .part is kept)."""
    info = IMAGES[iid]
    if not cache_writable(cfg):
        return False, f"The image cache {image_cache(cfg)} isn't there or isn't writable by you."
    want = expected_hash(iid)
    if want is None:
        return False, (f"Couldn't read the checksum list for {info['name']} ({info['sums']}) — without it the "
                       "download can't be checked, so it wasn't started.")
    dest = image_path(iid, cfg)
    part = dest.with_name(dest.name + ".part")
    have = part.stat().st_size if part.is_file() else 0
    headers = {"User-Agent": f"learn-linux-101/{APP_VERSION}"}
    if have:
        headers["Range"] = f"bytes={have}-"
    try:
        with urllib.request.urlopen(urllib.request.Request(info["url"], headers=headers), timeout=60) as r:
            if have and r.status != 206:         # the server ignored the resume request: start again
                have = 0
            total = have + int(r.headers.get("Content-Length") or 0)
            with part.open("ab" if have else "wb") as f:
                done = have
                while True:
                    if stop is not None and stop.is_set():
                        return False, f"Stopped. {human(done)} kept — ⬇ Download carries on from there."
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total, "downloading")
    except urllib.error.HTTPError as e:
        if not (e.code == 416 and have):         # 416 on a resume: the .part is already complete — check it
            return False, f"The download stopped: {e.reason or e}. ⬇ Download again carries on."
    except Exception as e:
        return False, f"The download stopped: {getattr(e, 'reason', None) or e}. ⬇ Download again carries on."
    got = file_hash(part, want[0], progress, stop)
    if got is None:
        return False, "Stopped while checking the download."
    if got != want[1]:
        part.unlink(missing_ok=True)
        return False, (f"The download doesn't match the publisher's {want[0]} checksum, so it was thrown away. "
                       "Try again (a mirror may have been updating).")
    os.replace(part, dest)
    _write_json(_meta_path(iid, cfg), {"hash": got, "algo": want[0], "url": info["url"], "at": time.time(),
                                       "verified": time.time(), "newer": False})
    return True, f"{info['name']} downloaded and checked ({human(dest.stat().st_size)})."


def verify_image(iid: str, cfg: dict, progress=None, stop: threading.Event | None = None) -> tuple[bool, str]:
    """Is the cached file still exactly what was downloaded (no disk errors, not changed)? And is there a newer one?"""
    p, meta = image_path(iid, cfg), image_meta(iid, cfg)
    if not p.is_file():
        return False, "It isn't in the cache."
    want = expected_hash(iid)
    # an image lab-up.sh downloaded has no notes yet: hash it the way the publisher does (Debian: sha512)
    algo = meta.get("algo") or (want[0] if want else "sha256")
    got = file_hash(p, algo, progress, stop)
    if got is None:
        return False, "Stopped."
    if meta.get("hash") and got != meta["hash"]:
        return False, "⚠ The cached file has changed since it was downloaded — delete it and download it again."
    newer = bool(want and want[0] == algo and want[1] != got)
    meta.update(hash=got, algo=algo, verified=time.time(), newer=newer)
    _write_json(_meta_path(iid, cfg), meta)
    return True, ("✔ The cached file is intact." + (" A newer version is available upstream — ⬇ Download gets it."
                                                    if newer else " It's the newest version."
                                                    if want else " (Couldn't ask upstream for a newer one.)"))


def check_newer(iid: str, cfg: dict) -> bool | None:
    """Without reading the whole file: is the publisher's checksum different from the cached one's?"""
    meta = image_meta(iid, cfg)
    if not meta.get("hash"):
        return None
    want = expected_hash(iid)
    if want is None or meta.get("algo", "sha256") != want[0]:
        return None                              # hashed another way: only a full ✔ Verify can tell
    meta["newer"] = want[1] != meta["hash"]
    _write_json(_meta_path(iid, cfg), meta)
    return meta["newer"]


def delete_image(iid: str, cfg: dict) -> tuple[bool, str]:
    p = image_path(iid, cfg)
    try:
        for x in (p, p.with_name(p.name + ".part"), _meta_path(iid, cfg)):
            x.unlink(missing_ok=True)
    except OSError as e:
        return False, f"Couldn't delete it: {e.strerror or e}"
    return True, f"{IMAGES[iid]['name']} removed from the cache. (VMs already made from it keep working.)"


