# =========================================================================================
# --- PATHS, SETTINGS & PROGRESS ---
# =========================================================================================
HOME = Path.home()
SCRIPT = Path(__file__).resolve()                 # resolved: an update replaces the real file, not a symlink to it
HERE = SCRIPT.parent
CONFIG = CONFIG_DIR / "config.json"
PROGRESS = CONFIG_DIR / "progress.json"
DATA_DIR = Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local" / "share") / "learn-linux-101"
MODULES_DIR = DATA_DIR / "modules"            # the installed lab modules (one .toml each; removable)
LAB_DIR_DEFAULT = HOME / "learn-linux-101-lab"
NET_NAME, NET = "ll101", "192.168.124"
VMS = {"server": 10, "client": 20}             # name → last part of its address
# Machines only a module that names them (`machines`) needs, built only then (./lab-up.sh rocky), always from
# their own system: Module 12's Rocky Linux, to try the Red Hat family for real.
EXTRA_VMS = {"rocky": 30}
EXTRA_IMAGE = {"rocky": "rocky-9"}
ALL_VMS = {**VMS, **EXTRA_VMS}
PASSWORD = "learnlinux"                        # one simple password for the whole lab (reachable only from here)
UPDATE_REPO, UPDATE_BRANCH, SCRIPT_NAME = "sudoicezen/learn-linux-101", "main", "learn-linux-101.py"
UPDATE_CHECK_INTERVAL = 20 * 3600             # automatic update checks at most about once a day
OFFLINE = os.environ.get("LL101_OFFLINE") == "1"   # tests: never touch the network


def ip_of(vm: str) -> str:
    return f"{NET}.{ALL_VMS[vm]}"


def _read_json(p: Path) -> dict | None:
    try:
        v = json.loads(p.read_text())
        return v if isinstance(v, dict) else None
    except (OSError, ValueError):
        return None


def _write_json(p: Path, data: dict) -> None:
    """Atomically: a unique temp file next to it, flushed to disk, then renamed over the old one."""
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=f".{p.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(data, indent=2))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def load_cfg() -> dict:
    return _read_json(CONFIG) or {}


def save_cfg(cfg: dict) -> None:
    _write_json(CONFIG, cfg)


def lab_dir(cfg: dict | None = None) -> Path:
    return Path(os.path.expanduser((cfg if cfg is not None else load_cfg()).get("dir") or str(LAB_DIR_DEFAULT)))


def lab_built(cfg: dict | None = None) -> bool:
    return (lab_dir(cfg) / "id_lab").exists()


def human(n: float | None) -> str:
    if n is None:
        return "?"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return "?"


def when(ts: float | None) -> str:
    """'just now', '5 min ago', 'yesterday', '3 days ago', or a date."""
    if not ts:
        return "—"
    s = time.time() - ts
    if s < 90:
        return "just now"
    if s < 3600:
        return f"{int(s // 60)} min ago"
    if s < 86400:
        return f"{int(s // 3600)} h ago"
    if s < 2 * 86400:
        return "yesterday"
    if s < 30 * 86400:
        return f"{int(s // 86400)} days ago"
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


# ----- progress: what the learner has done, and where they left off -----
# done:     ["module-id/exercise-id", …]      exercises finished
# modules:  ["module-id", …]                  modules finished
# touched:  {module-id: {"started", "last", "exercise"}}   when they worked on it, and the exercise they were on
# current:  {"module": id, "exercise": id}    where "▶ Continue" takes them
# broken:   {"module-id/exercise-id": time}   break-fixes that have been broken and not fixed or put back yet
def load_progress() -> dict:
    p = _read_json(PROGRESS)
    if p is None and PROGRESS.exists():
        # unreadable (cut off by a power cut, or edited by hand): keep it aside rather than overwrite it
        try:
            PROGRESS.rename(PROGRESS.with_name(f"progress.json.bad-{time.strftime('%Y%m%d-%H%M%S')}"))
        except OSError:
            pass
    if p is None:     # before version 2026.12.07.4 progress lived in the lab folder
        p = _read_json(lab_dir() / "progress.json") or {}
    p.setdefault("done", [])
    p.setdefault("modules", [])
    p.setdefault("touched", {})
    p.setdefault("current", {})
    p.setdefault("broken", {})
    return p


def save_progress(p: dict) -> None:
    _write_json(PROGRESS, p)


def ex_key(m: dict, e: dict) -> str:
    return f"{m['id']}/{e['id']}"


def set_position(p: dict, m: dict, e: dict | None) -> None:
    t = p["touched"].setdefault(m["id"], {"started": time.time()})
    t["last"] = time.time()
    if e is not None:
        t["exercise"] = e["id"]
    p["current"] = {"module": m["id"], "exercise": e["id"] if e else ""}


def mark_done(p: dict, m: dict, e: dict) -> bool:
    """Tick an exercise off. True when that finished the module."""
    k = ex_key(m, e)
    if k not in p["done"]:
        p["done"].append(k)
    p["broken"].pop(k, None)
    set_position(p, m, e)
    if all(ex_key(m, x) in p["done"] for x in m["exercise"]) and m["id"] not in p["modules"]:
        p["modules"].append(m["id"])
        return True
    return False


def reset_module(p: dict, mid: str) -> None:
    p["done"] = [k for k in p["done"] if not k.startswith(mid + "/")]
    p["modules"] = [x for x in p["modules"] if x != mid]
    p["touched"].pop(mid, None)
    p["broken"] = {k: v for k, v in p["broken"].items() if not k.startswith(mid + "/")}
    if p["current"].get("module") == mid:
        p["current"] = {}


def first_open(m: dict, p: dict) -> int | None:
    """The first exercise of a module that isn't done (None: all done)."""
    return next((i for i, e in enumerate(m["exercise"]) if ex_key(m, e) not in p["done"]), None)


def module_stats(m: dict, p: dict) -> dict:
    """{done, total, status (done|active|new), left_off (exercise title), last (time)}."""
    total = len(m["exercise"])
    done = sum(ex_key(m, e) in p["done"] for e in m["exercise"])
    t = p["touched"].get(m["id"], {})
    ex = next((e for e in m["exercise"] if e["id"] == t.get("exercise")), None)
    i = first_open(m, p)
    if ex is not None and ex_key(m, ex) in p["done"] and i is not None:
        ex = m["exercise"][i]        # they finished the one they were on: they'll carry on with the next open one
    status = "done" if m["id"] in p["modules"] else ("active" if done or t else "new")
    return {"done": done, "total": total, "status": status, "left_off": ex["title"] if ex else "",
            "left_off_id": ex["id"] if ex else "", "last": t.get("last")}


def next_module(mods: list[dict], p: dict) -> dict | None:
    return next((m for m in mods if m["id"] not in p["modules"]), None)


def reflow(text: str) -> str:
    """Prose written with hard line breaks, as flowing paragraphs (so it wraps to the window). Lines that start
    with spaces, a bullet or a number are kept as they are."""
    out = []
    for para in re.split(r"\n\s*\n", text.strip()):
        lines, cur = para.splitlines(), []
        for ln in lines:
            if cur and not re.match(r"\s|[-•*]\s|\d+[.)]\s", ln):
                cur[-1] += " " + ln.strip()
            else:
                cur.append(ln.rstrip())
        out.append("\n".join(cur))
    return "\n\n".join(out)


def short(s: str, n: int = 60) -> str:
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def bar(done: int, total: int, width: int = 10) -> str:
    n = round(width * done / total) if total else 0
    return "█" * n + "░" * (width - n)


