#!/usr/bin/env python3
"""learn-linux-101 — learn Linux by doing, on throw-away virtual machines.

Two small VMs (server and client) run on your computer with libvirt/KVM. Each lab module walks you through real
tasks; every step checks itself by looking at the VMs, and each module ends with a machine that's been broken on
purpose for you to fix. Nothing touches your own system except the VMs, their disks, their network and the image
cache.

    ./learn-linux-101.py              the app (start here)
    ./learn-linux-101.py start [N]    do a module in this terminal, no app (no Textual needed)
    ./learn-linux-101.py modules      the modules and your progress, no app
    ./learn-linux-101.py ssh server   log in to a VM (or: client) without the app
    ./learn-linux-101.py up | down    build/start the VMs, or remove them, without the app

This file is BUILT from the pieces in src/ by tools/build.py: edit those (or this file, then run
python3 tools/build.py --split).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

APP_VERSION = "2026.12.23.6"  # shown in the title bar and by --version; bump on every release
if "--version" in sys.argv[1:]:
    print(f"learn-linux-101 {APP_VERSION}")
    sys.exit(0)

MIN_PYTHON = (3, 11)       # tomllib (the module files)
if sys.version_info < MIN_PYTHON:
    print(f"ERROR: learn-linux-101 needs Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+ "
          f"(found {sys.version_info.major}.{sys.version_info.minor}).", file=sys.stderr)
    sys.exit(1)

# --- STARTUP: make sure Textual (the library the app's screens are built with) can be loaded ---
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "learn-linux-101"
VENV_DIR = CONFIG_DIR / "venv"
VENV_PYTHON = VENV_DIR / "bin" / "python3"


def _confirm(prompt: str) -> bool:
    if not sys.stdin.isatty():
        return False
    try:
        return input(f"{prompt} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def _has_modern_textual(python_bin: str) -> bool:
    return subprocess.run([python_bin, "-c", "from textual import work; from textual.widgets import Select, TextArea"],
                          capture_output=True).returncode == 0


def _try_build_venv() -> bool:
    shutil.rmtree(VENV_DIR, ignore_errors=True)
    VENV_DIR.parent.mkdir(parents=True, exist_ok=True)
    if subprocess.run([sys.executable, "-m", "venv", str(VENV_DIR)], capture_output=True).returncode != 0:
        shutil.rmtree(VENV_DIR, ignore_errors=True)
        return False
    pip = subprocess.run([str(VENV_PYTHON), "-m", "pip", "install", "--quiet", "--upgrade", "textual"])
    if pip.returncode != 0 or not _has_modern_textual(str(VENV_PYTHON)):
        shutil.rmtree(VENV_DIR, ignore_errors=True)
        return False
    return True


def _restart_in_venv() -> None:
    os.execv(str(VENV_PYTHON), [str(VENV_PYTHON), os.path.abspath(sys.argv[0]), "--bootstrapped", *sys.argv[1:]])


def _bootstrap_textual() -> None:
    try:
        from textual import work  # noqa: F401
        from textual.widgets import Select, TextArea  # noqa: F401
        return
    except Exception:
        pass
    if "--bootstrapped" in sys.argv:
        print("ERROR: Could not load 'textual' after the automatic setup.\n"
              "Install Python's venv and pip (Ubuntu/Debian: sudo apt install python3-venv python3-pip), then:\n"
              f"  rm -rf {VENV_DIR}", file=sys.stderr)
        sys.exit(1)
    if VENV_PYTHON.exists() and _has_modern_textual(str(VENV_PYTHON)):
        _restart_in_venv()
    print("First start: installing Textual (the library this app's screens are built with) into\n"
          f"{VENV_DIR} — just for this app, nothing system-wide...", flush=True)
    if _try_build_venv():
        _restart_in_venv()
    steps: list[list[str]] = []
    if shutil.which("apt-get"):
        ver = f"python{sys.version_info.major}.{sys.version_info.minor}-venv"
        steps = [["sudo", "apt-get", "update"], ["sudo", "apt-get", "install", "-y", ver, "python3-venv"]]
    elif shutil.which("dnf"):
        steps = [["sudo", "dnf", "install", "-y", "python3-pip"]]
    elif shutil.which("pacman"):
        steps = [["sudo", "pacman", "-S", "--needed", "--noconfirm", "python-pip"]]
    elif shutil.which("zypper"):
        steps = [["sudo", "zypper", "install", "-y", "python3-virtualenv"]]
    if steps:
        print("Python's venv module is missing. This would install it:")
        for cmd in steps:
            print("  " + " ".join(cmd))
        if _confirm("Install it now?"):
            for cmd in steps:
                subprocess.run(cmd, check=False)
            if _try_build_venv():
                _restart_in_venv()
    print("Couldn't set up Textual automatically. Install python3-venv (or python3-pip) and start again.",
          file=sys.stderr)
    sys.exit(1)


# The plain-terminal commands work without Textual (on a bare server, or when it won't install).
CLI_COMMANDS = ("start", "modules", "ssh", "up", "down")
_ARGS = [a for a in sys.argv[1:] if not a.startswith("-")]
if not (_ARGS and _ARGS[0] in CLI_COMMANDS):
    _bootstrap_textual()
sys.argv = [a for a in sys.argv if a != "--bootstrapped"]

import argparse
import base64
import getpass
import hashlib
import json
import re
import select
import shlex
import tempfile
import threading
import time
import tomllib
import urllib.request
from datetime import datetime

try:
    from rich.text import Text
    from textual import events, work
    from textual.app import App, ComposeResult
    from textual.binding import Binding
    from textual.containers import Container, Horizontal, Vertical, VerticalScroll
    from textual.markup import escape as esc
    from textual.screen import ModalScreen
    from textual.widgets import (Button, Checkbox, ContentSwitcher, DataTable, Footer, Header, Input, Label,
                                 Markdown, ProgressBar, Select, Static)
    HAVE_TEXTUAL = True
except ImportError:    # only a plain-terminal command gets here: stand-ins so the app's classes can be defined
    HAVE_TEXTUAL = False

    class _NoTextual:
        def __init__(self, *_a, **_k) -> None:
            pass

        def __class_getitem__(cls, _item):
            return cls

    Text = App = Binding = Container = Horizontal = Vertical = VerticalScroll = ModalScreen = _NoTextual
    Button = Checkbox = ContentSwitcher = DataTable = Footer = Header = Input = Label = _NoTextual
    Markdown = ProgressBar = Select = Static = _NoTextual
    events = ComposeResult = None

    def work(*_a, **_k):
        return lambda f: f

    def esc(s: str) -> str:
        return s


# Debian/Ubuntu give non-root users a PATH without the sbin folders, where zfs lives.
for _sbin in ("/usr/local/sbin", "/usr/sbin", "/sbin"):
    if _sbin not in os.environ.get("PATH", "").split(":") and Path(_sbin).is_dir():
        os.environ["PATH"] = os.environ.get("PATH", "") + ":" + _sbin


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


# =========================================================================================
# --- LAB MODULES: one TOML file each (format: modules/README.md); installed and removed one by one ---
# =========================================================================================
REQUIRED = {"id", "number", "title", "time", "intro", "exercise"}
CATALOG_CACHE = CONFIG_DIR / "catalog.json"       # the last catalog read from GitHub (for offline use)


def module_problems(m: dict) -> list[str]:
    out = [f"missing '{k}'" for k in sorted(REQUIRED - set(m))]
    # the right KINDS of value too: one wrong type in a hand-edited file mustn't crash the app
    if "number" in m and (not isinstance(m["number"], int) or isinstance(m["number"], bool)):
        out.append("'number' must be a whole number")
    for k in ("id", "title", "time", "intro"):
        if k in m and not isinstance(m[k], str):
            out.append(f"'{k}' must be text")
    if not isinstance(m.get("exercise", []), list) or not all(isinstance(e, dict) for e in m.get("exercise", [])):
        return out + ["'exercise' must be a list of [[exercise]] tables"]
    if "exercise" in m and not m["exercise"]:
        out.append("a module needs at least one exercise")
    if not isinstance(m.get("catchup", {}), dict):
        out.append("'catchup' must be a [catchup] table")
    ids = set()
    for i, e in enumerate(m.get("exercise", [])):
        if not isinstance(e.get("check", []), list) or not all(isinstance(c, dict) for c in e.get("check", [])):
            out.append(f"exercise {i + 1}: 'check' must be a list of [[exercise.check]] tables")
            continue
        for k in ("break", "undo"):
            if k in e and not isinstance(e[k], dict):
                out.append(f"exercise {i + 1}: '{k}' must be a table (server = …, client = …)")
        for k in ("id", "title", "steps"):
            if k not in e:
                out.append(f"exercise {i + 1} has no '{k}'")
        if e.get("id") in ids:
            out.append(f"exercise id '{e.get('id')}' is used twice")
        ids.add(e.get("id"))
        for c in e.get("check", []):
            if c.get("vm") not in module_vms(m) or not c.get("run") or not c.get("says"):
                out.append(f"exercise '{e.get('id')}': a check needs vm (server/client, or a machine the module "
                           "lists in 'machines'), run and says")
        if e.get("kind") == "breakfix" and not (e.get("break") and e.get("undo")):
            out.append(f"exercise '{e.get('id')}': a break-fix needs 'break' and 'undo'")
    if not isinstance(m.get("machines", []), list) or any(v not in EXTRA_VMS for v in m.get("machines", [])):
        out.append(f"'machines' lists the extra machines a module needs: {', '.join(EXTRA_VMS)}")
    order = (m.get("catchup") or {}).get("order") if isinstance(m.get("catchup"), dict) else None
    if order is not None and (not isinstance(order, list) or any(v not in module_vms(m) for v in order)
                              or len(set(order)) != len(order)):
        out.append("catchup.order must list VMs (server, client), each once")
    return out


def module_vms(m: dict | None) -> list[str]:
    """The machines a module uses: server and client, plus the extra ones it lists in `machines` (rocky)."""
    extra = (m or {}).get("machines", [])
    return [*VMS, *(v for v in extra if v in EXTRA_VMS)] if isinstance(extra, list) else list(VMS)


def parse_module(data: bytes, name: str = "") -> tuple[dict | None, str]:
    """(module, "") or (None, what's wrong)."""
    try:
        m = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        return None, f"{name}: {e}"
    bad = module_problems(m)
    if bad:
        return None, f"{name}: " + "; ".join(bad)
    m["_sha"] = hashlib.sha256(data).hexdigest()
    return m, ""


def load_modules(dirs: list[Path] | None = None, problems: list[str] | None = None) -> list[dict]:
    """The installed modules, sorted by number. LL101_MODULES=folder uses that folder instead (for writing one)."""
    if dirs is None:
        dirs = [Path(os.environ["LL101_MODULES"])] if os.environ.get("LL101_MODULES") else [MODULES_DIR]
    seen: dict[str, dict] = {}
    for d in dirs:
        for f in sorted(d.glob("*.toml")) if d.is_dir() else []:
            try:
                m, err = parse_module(f.read_bytes(), f.name)
            except Exception as e:                # a broken file is reported, never fatal
                m, err = None, f"{f.name}: {e}"
            if m is None:
                if problems is not None:
                    problems.append(err)
                continue
            m["_file"] = str(f)
            seen.setdefault(m["id"], m)
    return sorted(seen.values(), key=lambda m: m["number"])


DEFAULT_SYSTEMS = ["ubuntu-24.04"]


def module_systems(m: dict | None) -> list[str]:
    """The systems a module is written and tested for (its `systems`, else Ubuntu 24.04)."""
    return list((m or {}).get("systems") or DEFAULT_SYSTEMS)


def system_warning(m: dict, cfg: dict) -> str:
    """A warning when the lab runs a system the module isn't tested on ('' when it is). Warns, never blocks."""
    img, systems = cfg.get("image") or "", module_systems(m)
    if not img or img in systems:
        return ""
    names = [IMAGES.get(s, {}).get("name", s) for s in systems]
    names = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
    return (f"Module {m['number']} is written and tested for {names}; your lab runs "
            f"{IMAGES.get(img, {}).get('name', img)}. Some steps and checks may not work there (other tools, other "
            f"package names). To follow it as written, rebuild the lab with "
            f"{IMAGES.get(systems[0], {}).get('name', systems[0])} (🏗 Lab Setup in the app).")


def fill(text: str) -> str:
    """Placeholders a module can use in its text and commands."""
    for vm in ALL_VMS:
        text = text.replace(f"{{{vm}_ip}}", ip_of(vm))
    if "{lab_dir}" in text:                       # where lab-up.sh is, on the learner's own computer
        text = text.replace("{lab_dir}", str(lab_dir()).replace(str(HOME), "~", 1)
                            if str(lab_dir()).startswith(str(HOME) + "/") else str(lab_dir()))
    return text.replace("{password}", PASSWORD).replace("{net}", NET)


# ----- talking to GitHub -----
_REF: dict = {"sha": "", "at": 0.0}


def _http_get(url: str, timeout: float = 15, max_bytes: int | None = None) -> bytes:
    if OFFLINE:
        raise OSError("offline (LL101_OFFLINE=1)")
    headers = {"User-Agent": f"learn-linux-101/{APP_VERSION}", "Cache-Control": "no-cache"}
    if max_bytes:
        headers["Range"] = f"bytes=0-{max_bytes - 1}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
        return r.read(max_bytes) if max_bytes else r.read()


def _repo_ref() -> str:
    """The branch's newest commit id: raw.githubusercontent.com caches a branch name for ~5 minutes, a commit id
    is never stale. Falls back to the branch name."""
    if time.time() - _REF["at"] < 60 and _REF["sha"]:
        return _REF["sha"]
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{UPDATE_REPO}/commits/{UPDATE_BRANCH}",
                                     headers={"Accept": "application/vnd.github.sha",
                                              "User-Agent": f"learn-linux-101/{APP_VERSION}"})
        if OFFLINE:
            raise OSError("offline")
        with urllib.request.urlopen(req, timeout=10) as r:
            sha = r.read(100).decode().strip()
        if re.fullmatch(r"[0-9a-f]{40}", sha):
            _REF.update(sha=sha, at=time.time())
            return sha
    except Exception:
        pass
    return UPDATE_BRANCH


def repo_url(path: str) -> str:
    return f"https://raw.githubusercontent.com/{UPDATE_REPO}/{_repo_ref()}/{path}"


# ----- the catalog: every module there is (modules/index.json, written by tools/build.py) -----
def local_catalog() -> dict | None:
    """The catalog next to this script, when it runs from a copy of the repository."""
    return _read_json(HERE / "modules" / "index.json")


def fetch_catalog() -> tuple[dict | None, str]:
    """(catalog, where it came from or what went wrong). GitHub first; the last copy read, or the one next to this
    script, when that can't be reached."""
    try:
        cat = json.loads(_http_get(repo_url("modules/index.json"), timeout=15))
        if isinstance(cat, dict) and isinstance(cat.get("modules"), list):
            cat["_at"] = time.time()
            _write_json(CATALOG_CACHE, cat)
            return cat, "GitHub"
        err = "GitHub sent something that isn't a module catalog"
    except Exception as e:
        err = f"GitHub can't be reached ({getattr(e, 'reason', None) or e})"
    cached = _read_json(CATALOG_CACHE)
    if cached and cached.get("modules"):
        return cached, f"{err} — showing the list from {when(cached.get('_at'))}"
    local = local_catalog()
    if local and local.get("modules"):
        return local, f"{err} — showing the modules that came with this copy"
    return None, err


def cached_catalog() -> dict:
    return _read_json(CATALOG_CACHE) or local_catalog() or {"modules": []}


def version_tuple(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def install_module(entry: dict) -> tuple[bool, str]:
    """Install one catalog entry: from the copy next to this script if it's exactly the listed file, else from
    GitHub. Installed only when its SHA-256 matches the catalog."""
    if entry.get("requires") and version_tuple(entry["requires"]) > version_tuple(APP_VERSION):
        return False, (f"Module {entry['number']} needs learn-linux-101 {entry['requires']} or newer (this is "
                       f"{APP_VERSION}). Update the app first: ⬆ Updates.")
    name = entry["file"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+\.toml", name):
        return False, f"The catalog names a strange file ({name!r}); not installed."
    data = None
    local = HERE / "modules" / name
    try:
        if local.is_file() and hashlib.sha256(local.read_bytes()).hexdigest() == entry["sha256"]:
            data = local.read_bytes()
    except OSError:
        data = None
    if data is None:
        try:
            data = _http_get(repo_url(f"modules/{name}"), timeout=30)
        except Exception as e:
            return False, f"Couldn't download {name}: {getattr(e, 'reason', None) or e}"
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        return False, f"{name} isn't the file the catalog lists (its fingerprint differs); not installed."
    m, err = parse_module(data, name)
    if m is None:
        return False, f"{name} can't be used: {err}"
    MODULES_DIR.mkdir(parents=True, exist_ok=True)
    tmp = MODULES_DIR / f".{name}.tmp"
    try:                                         # the new file first; only then remove older copies
        tmp.write_bytes(data)
        os.replace(tmp, MODULES_DIR / name)
    except OSError as e:
        tmp.unlink(missing_ok=True)
        return False, f"Couldn't save {name}: {e.strerror or e}"
    for old in MODULES_DIR.glob("*.toml"):      # an older copy of the same module under another file name
        try:
            if old.name != name and tomllib.loads(old.read_text()).get("id") == m["id"]:
                old.unlink()
        except (OSError, ValueError):            # ValueError covers TOMLDecodeError and UnicodeDecodeError
            pass
    return True, f"Module {m['number']}: {m['title']} — installed."


def remove_module(m: dict) -> tuple[bool, str]:
    try:
        Path(m["_file"]).unlink()
    except OSError as e:
        return False, f"Couldn't remove {m['_file']}: {e.strerror or e}"
    return True, f"Module {m['number']} removed. Your progress in it is kept — install it again to carry on."


def module_rows(installed: list[dict], cat: dict, prog: dict) -> list[dict]:
    """Every module there is (catalog + installed): {number, id, title, time, about, entry, mod, state}.
    state: installed | update (a newer version is in the catalog) | available | local (installed, not in the
    catalog — one you're writing)."""
    by_id = {e["id"]: e for e in cat.get("modules", []) if isinstance(e, dict) and e.get("id")}
    rows = []
    for m in installed:
        e = by_id.pop(m["id"], None)
        st = "local" if e is None else ("installed" if e.get("sha256") == m["_sha"] else "update")
        rows.append({"number": m["number"], "id": m["id"], "title": m["title"], "time": m.get("time", ""),
                     "about": (e or {}).get("about", ""), "entry": e, "mod": m, "state": st})
    for e in by_id.values():
        rows.append({"number": e.get("number", 0), "id": e["id"], "title": e.get("title", e["id"]),
                     "time": e.get("time", ""), "about": e.get("about", ""), "entry": e, "mod": None,
                     "state": "available"})
    return sorted(rows, key=lambda r: r["number"])


def module_text_for(entry: dict) -> dict | None:
    """A module that isn't installed, read without installing it (for a catch-up of earlier modules)."""
    ok, data = False, b""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+\.toml", str(entry.get("file", ""))):
        return None
    local = HERE / "modules" / entry["file"]
    try:
        if local.is_file():
            data = local.read_bytes()
            ok = hashlib.sha256(data).hexdigest() == entry["sha256"]
        if not ok:
            data = _http_get(repo_url(f"modules/{entry['file']}"), timeout=30)
            ok = hashlib.sha256(data).hexdigest() == entry["sha256"]
    except Exception:
        return None
    return parse_module(data, entry["file"])[0] if ok else None




def modules_for_catchup(m: dict, installed: list[dict], cat: dict) -> tuple[list[dict], list[str]]:
    """Every module before m, in order — installed, or read from the catalog (not installed) — for a catch-up.
    → (modules, the ones that couldn't be read)."""
    by_id = {x["id"]: x for x in installed}
    need, missing = [], []
    entries = sorted({e["id"]: e for e in cat.get("modules", [])}.values(), key=lambda e: e["number"])
    known = {e["id"] for e in entries}
    for e in entries:
        if e["number"] >= m["number"]:
            continue
        mod = by_id.get(e["id"]) or module_text_for(e)
        (need.append(mod) if mod else missing.append(f"module {e['number']}"))
    need += [x for x in installed if x["number"] < m["number"] and x["id"] not in known]
    return sorted(need, key=lambda x: x["number"]), missing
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
CT_PORTS = {"server": 2210, "client": 2220, "rocky": 2230}      # ssh into them on 127.0.0.1 only
# Module 12's machine: Rocky Linux's own container image (no SELinux in a container: the host's kernel decides)
EXTRA_CONTAINER = {"rocky-9": "docker.io/rockylinux/rockylinux:9"}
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


def rocky_container_file(image: str = "rocky-9") -> str:
    """The rocky machine's image: Rocky Linux's container image, made to behave like its cloud image in a VM."""
    return "\n".join([
        f"# learn-linux-101: the image Module 12's machine is made from ({IMAGES[image]['name']}).",
        "# Made by lab-up.sh rocky (podman build). Plain text: read it, change it, build it yourself.",
        f"FROM {EXTRA_CONTAINER[image]}",
        "# A container image leaves out manual pages (tsflags=nodocs) and most tools: put back what the cloud image has",
        "# (--allowerasing: its curl-minimal makes way for the full curl, as on the VM).",
        "RUN sed -i '/^tsflags=nodocs/d' /etc/dnf/dnf.conf \\",
        " && dnf -y -q install --allowerasing systemd openssh-server sudo passwd procps-ng iproute iputils hostname less \\",
        "        vim-minimal man-db man-pages curl tar findutils which file >/dev/null \\",
        " && dnf -q clean all \\",
        " && useradd -m -s /bin/bash lab \\",
        f" && echo 'lab:{PASSWORD}' | chpasswd \\",
        "# as cloud-init leaves it on a Rocky VM",
        " && echo 'PasswordAuthentication yes' > /etc/ssh/sshd_config.d/50-cloud-init.conf \\",
        " && printf 'lab ALL=(ALL) NOPASSWD:ALL\\n' > /etc/sudoers.d/90-cloud-init-users \\",
        " && chmod 440 /etc/sudoers.d/90-cloud-init-users \\",
        " && systemctl enable sshd \\",
        "# Rocky's /etc/shadow is mode 0000; in a rootless container the setuid helper unix_chkpwd can't read that,",
        "# and every SSH login is refused (\"could not obtain user info\"). 0400: still root's alone.",
        " && chmod 0400 /etc/shadow \\",
        "# Every process in a rootless container has the same audit session id (1), and Rocky's systemd 252 names each",
        "# login's logind session after it: a login right after or beside another collides (\"Couldn't move process",
        "# … to session-1.scope\") and hangs. No logind sessions here (pam_systemd): logins work, side by side.",
        " && sed -i '/pam_systemd.so/d' /etc/pam.d/system-auth /etc/pam.d/password-auth /etc/pam.d/runuser-l \\",
        "        /etc/pam.d/smartcard-auth /etc/pam.d/fingerprint-auth \\",
        " && rm -f /etc/machine-id && touch /etc/machine-id",
        "STOPSIGNAL SIGRTMIN+3",
        'CMD ["/sbin/init"]',
        ""])


def ct_lab_files(image: str = DEFAULT_IMAGE, store: str = "") -> dict[str, str]:
    """lab-up.sh, lab-down.sh, lab-ssh.sh and Containerfile for the container lab: plain files, no app needed."""
    image = image if image in container_images() else DEFAULT_IMAGE
    q = shlex.quote
    ipcase = " ".join(f"{vm}) echo {ip_of(vm)} ;;" for vm in ALL_VMS)
    portcase = " ".join(f"{vm}) echo {CT_PORTS[vm]} ;;" for vm in ALL_VMS)
    # each machine's image and the file it's made from (the extra machines have their own system)
    imgcase = " ".join(f"{vm}) echo {q(ct_image(EXTRA_IMAGE[vm]))} Containerfile.{vm} ;;" for vm in EXTRA_VMS)
    hosts = "127.0.0.1 localhost\\n::1 localhost ip6-localhost ip6-loopback\\n" + \
        "".join(f"{ip_of(vm)} {vm}\\n" for vm in ALL_VMS)
    common = (f'set -euo pipefail\ncd "$(dirname "$(readlink -f "$0")")"\n'
              f'VMS="{" ".join(VMS)}"; EXTRA="{" ".join(EXTRA_VMS)}"; ALLVMS="$VMS $EXTRA"\n'
              f'ip_of() {{ case "$1" in {ipcase} esac; }}\nport_of() {{ case "$1" in {portcase} esac; }}\n'
              f'img_of() {{ case "$1" in {imgcase} *) echo "$IMG" Containerfile ;; esac; }}\n'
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
          "#   ./lab-up.sh rocky                Module 12's Rocky Linux machine (its own image)\n"
          "#   LAB_FROM=IMAGE ./lab-up.sh server make it again from IMAGE (going back to a save point does this)\n"
          ) + common + r'''type -P podman >/dev/null || { echo "Missing: podman. Install: sudo apt install podman"; exit 1; }
if [ -d "$LAB_STORE" ] && [ ! -f "$LAB_STORE/@@MARK@@" ] && [ -n "$(ls -A "$LAB_STORE")" ]; then
    echo "$LAB_STORE isn't empty and isn't the lab's storage: pick a new or empty folder for it (Lab Setup)."; exit 1
fi
mkdir -p "$LAB_STORE"; touch "$LAB_STORE/@@MARK@@"
podman info >/dev/null 2>&1 || { echo "podman doesn't work for your user yet:"; podman info 2>&1 | tail -n 3; exit 1; }
ONLY=""
for a in "$@"; do
    case " $ALLVMS " in *" $a "*) ONLY="$ONLY $a" ;; *) echo "usage: ./lab-up.sh [server] [client] [rocky]"; exit 1 ;; esac
done
WANT=$ONLY
if [ -z "$WANT" ]; then      # the usual two, and an extra machine only if it was made before
    WANT=$VMS; for n in $EXTRA; do podman container exists "ll-$n" && WANT="$WANT $n"; done
fi
[ -f id_lab ] || ssh-keygen -q -t ed25519 -N "" -C "learn-linux-101" -f id_lab
for n in $WANT; do
    read -r img cf < <(img_of "$n")
    [ -n "${LAB_FROM:-}" ] || podman image exists "$img" && continue
    echo ">>> Making the image for $n (once: a few minutes — it downloads about 300 MB)"
    podman build --pull=missing -t "$img" -f "$cf" . || { echo "Couldn't make the image (see above)."; exit 1; }
done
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
    ip=$(ip_of "$n"); port=$(port_of "$n"); read -r from _ < <(img_of "$n"); from=${LAB_FROM:-$from}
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
for n in $WANT; do build_ct "$n"; done
# The first time: the lab's hosts file, the lab's key for lab (the app logs in with it), the marker file.
for n in $WANT; do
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
for n in $WANT; do
    for _ in $(seq 1 60); do "${SSHL[@]}" -p "$(port_of "$n")" lab@127.0.0.1 true 2>/dev/null && break; sleep 1; done
    "${SSHL[@]}" -p "$(port_of "$n")" lab@127.0.0.1 true 2>/dev/null && echo "    $n ready ($(ip_of "$n") inside the lab)" \
        || echo "    $n doesn't answer over SSH yet: podman logs ll-$n"
done
# containers made before an extra machine existed don't know its name: add it to their /etc/hosts (once)
for x in $EXTRA; do
    case " $WANT " in *" $x "*) ;; *) continue ;; esac
    for n in $VMS; do
        podman exec "ll-$n" sh -c "grep -q ' $x\$' /etc/hosts || echo '$(ip_of "$x") $x' >> /etc/hosts" 2>/dev/null \
            || echo "    (couldn't add $x to $n's /etc/hosts — is ll-$n running?)"
    done
done
echo
echo "The lab is up.  Log in:  ./lab-ssh.sh server   (or client$(case " $WANT " in *" rocky "*) echo ", rocky" ;; esac))    Password for everything: @@PW@@"
'''
    up = (up.replace("@@NET@@", NET).replace("@@CAPS@@", CT_CAPS).replace("@@HOSTS@@", hosts)
          .replace("@@PW@@", PASSWORD).replace("@@MARK@@", STORE_MARK))
    down = ("#!/usr/bin/env bash\n"
            "# learn-linux-101: remove the practice containers and their network. Nothing else.\n"
            "#   ./lab-down.sh              both containers, their save points and the lab network (the image stays)\n"
            "#   ./lab-down.sh client       just that one (./lab-up.sh then makes a fresh one)\n"
            "#   ./lab-down.sh --all        also the lab's image\n") + common + r'''ALL=0; ONLY=""
for a in "$@"; do
    case "$a" in --all) ALL=1 ;; server|client|rocky) ONLY="$ONLY $a" ;; *) echo "usage: ./lab-down.sh [--all] [server] [client] [rocky]"; exit 1 ;; esac
done
type -P podman >/dev/null || { echo "podman isn't installed: there's nothing to remove."; exit 0; }
for n in ${ONLY:-$ALLVMS}; do
    [ -z "$ONLY" ] && [ "$n" = rocky ] && ! podman container exists "ll-$n" && continue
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
        else for n in $ALLVMS; do read -r img _ < <(img_of "$n"); podman rmi "$img" >/dev/null 2>&1 || true; done; fi
    fi
    rm -f known_hosts
    echo "The containers are gone.$([ "$ALL" = 1 ] || echo ' (The lab image is kept — ./lab-down.sh --all removes it too.)')"
fi
'''.replace("@@SAVE@@", f"localhost/{NET_NAME}-save-").replace("@@MARK@@", STORE_MARK)
    ssh = ("#!/usr/bin/env bash\n# log in to a practice container:  ./lab-ssh.sh server|client|rocky [command]\n"
           'cd "$(dirname "$(readlink -f "$0")")"\n'
           f'port=$(case "${{1:-server}}" in {portcase} *) echo "" ;; esac)\n'
           '[ -n "$port" ] || { echo "usage: ./lab-ssh.sh server|client|rocky [command]"; exit 1; }\n'
           'shift || true\n'
           'exec ssh -i id_lab -p "$port" -o UserKnownHostsFile=known_hosts -o StrictHostKeyChecking=accept-new '
           '-o LogLevel=ERROR -t lab@127.0.0.1 "$@"\n')
    pm = ("#!/usr/bin/env bash\n# podman with the lab's own storage:  ./lab-podman.sh ps -a    "
          "./lab-podman.sh exec -it ll-server bash\n"
          + common.split("\n", 2)[2].replace('"$PWD/podman"', '"$(dirname "$(readlink -f "$0")")/podman"')
          + 'podman "$@"\n')
    return {"lab-up.sh": up, "lab-down.sh": down, "lab-ssh.sh": ssh, "lab-podman.sh": pm,
            "Containerfile": container_file(image),
            **{f"Containerfile.{vm}": rocky_container_file(EXTRA_IMAGE[vm]) for vm in EXTRA_VMS}}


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
# --- 👀 WATCHING THE LESSON: hints when the learner goes off track (the app and the plain terminal share this) ---
# Three senses, all hints only: none ticks anything off, blocks anything or changes the VMs' state.
#   1. Mistake watchers  ([[exercise.watch]] with run = …): a small check on the VM for a known wrong turn
#      (exit 0 = the mistake is there); its hint shows while it's there.
#   2. The command log   (/etc/profile.d/ll101-watch.sh on each VM): each command typed in an interactive shell
#      is noted (time, user, folder, exit code, command). General rules (command not found, needs sudo, wrong VM)
#      and the module's own ([[exercise.watch]] with typed = 'regex') turn it into hints.
#   3. Step hints        (hint = … on an [[exercise.check]]): shown for the first check still failing, once the
#      learner has been on the exercise a while or the checks before it pass.

WATCH_LOG = "/var/log/ll101/commands.log"
WATCH_HOOK_PATH = "/etc/profile.d/ll101-watch.sh"
# Bash only, interactive shells only. history 1 gives the command just run; its number tells a new command from a
# plain Enter. The first prompt of a shell notes nothing (history 1 is then the last command of an earlier session).
WATCH_HOOK = r'''# learn-linux-101: notes each command you type (time, user, folder, exit code, the command) in
# /var/log/ll101/commands.log, so the lesson can spot a wrong turn and give a hint. Only root can read that log.
# To stop it: delete this file and the line that mentions it at the end of /etc/bash.bashrc.
[ -n "${BASH_VERSION:-}" ] || return 0
case $- in *i*) ;; *) return 0 ;; esac
__ll101_user=$(id -un 2>/dev/null)
__ll101_note() {
    local rc=$? n line
    line=$(HISTTIMEFORMAT= builtin history 1 2>/dev/null)
    line=${line#"${line%%[![:space:]]*}"}
    n=${line%%[!0-9]*}
    line=${line#"$n"}; line=${line#"${line%%[![:space:]]*}"}
    if [ -n "$n" ] && [ "$n" != "${__ll101_last:-}" ]; then
        line=${line//$'\t'/ }; line=${line//$'\n'/ }
        [ -n "${__ll101_last:-}" ] && printf '%s\t%s\t%s\t%s\t%s\n' "${EPOCHSECONDS:-0}" "$__ll101_user" "$PWD" "$rc" \
            "$line" >> /var/log/ll101/commands.log 2>/dev/null
        __ll101_last=$n
    fi
    [ -n "${__ll101_last:-}" ] || __ll101_last=0
    return $rc
}
case ";${PROMPT_COMMAND:-};" in
    *";__ll101_note;"*) ;;
    *) PROMPT_COMMAND="__ll101_note${PROMPT_COMMAND:+;$PROMPT_COMMAND}" ;;
esac
'''
# Run as root on each VM when a lesson starts (safe to run again). /etc/bash.bashrc covers shells that aren't
# login shells (su without -); on Rocky/Alma /etc/bashrc already reads /etc/profile.d for those.
WATCH_INSTALL = ("install -d -m 0755 /var/log/ll101\n"
                 f"[ -e {WATCH_LOG} ] || install -m 0622 /dev/null {WATCH_LOG}\n"
                 f"cat > {WATCH_HOOK_PATH}.new <<'LL101_WATCH_EOF'\n{WATCH_HOOK}LL101_WATCH_EOF\n"
                 f"chmod 0644 {WATCH_HOOK_PATH}.new && mv -f {WATCH_HOOK_PATH}.new {WATCH_HOOK_PATH}\n"
                 "if [ -f /etc/bash.bashrc ] && ! grep -q ll101-watch /etc/bash.bashrc; then\n"
                 f"    echo '[ -r {WATCH_HOOK_PATH} ] && . {WATCH_HOOK_PATH}   # learn-linux-101' >> /etc/bash.bashrc\n"
                 "fi\n")

# Commands that change the system: run by a normal user without sudo, a failure most likely means "needs root".
ROOT_CMDS = {"useradd", "adduser", "usermod", "userdel", "deluser", "groupadd", "groupdel", "groupmod", "gpasswd",
             "chpasswd", "chage", "visudo", "mount", "umount", "ufw", "firewall-cmd", "fdisk", "parted", "mkswap",
             "swapon", "swapoff", "pvcreate", "vgcreate", "lvcreate", "lvextend", "zpool", "zfs", "netplan",
             "hostnamectl", "reboot", "shutdown", "dnf", "yum"}
ROOT_SUBCMDS = {"apt": {"install", "remove", "purge", "update", "upgrade", "full-upgrade", "autoremove"},
                "apt-get": {"install", "remove", "purge", "update", "upgrade", "dist-upgrade", "autoremove"},
                "systemctl": {"start", "stop", "restart", "reload", "enable", "disable", "mask", "unmask",
                              "daemon-reload", "edit"},
                "apt-mark": {"hold", "unhold"}, "dpkg": {"-i", "--install", "-r", "--remove", "-P", "--purge"}}
SYSTEM_PATHS = ("/etc/", "/srv/", "/usr/", "/opt/", "/var/", "/root/", "/boot/")
WRITE_CMDS = {"nano", "vim", "vi", "tee", "cp", "mv", "rm", "mkdir", "rmdir", "touch", "chmod", "chown", "chgrp", "ln"}
# Commands that start a session: their exit code is the last command's INSIDE that session (su returns what
# maria's last command returned), so it says nothing about the command itself.
SESSION_CMDS = {"su", "bash", "sh", "zsh", "dash", "ssh", "tmux", "screen", "exec", "newgrp", "sg", "login"}
# Which hints win when there are more than fit: the module's own first, typos last.
P_MODULE, P_WRONG_VM, P_ROOT, P_RUN, P_TYPO = 0, 1, 2, 3, 4
MAX_HINTS = 3
HINT_SECONDS = 180                 # a hint from the command log shows this long after its command
STEP_HINT_AFTER = 90               # a step hint shows after this many seconds on the exercise (sooner if a check passes)


def parse_cmdlog(text: str) -> list[dict]:
    """Lines of the command log → [{t, user, cwd, rc, cmd}] (a damaged line is skipped)."""
    out = []
    for line in text.splitlines():
        p = line.split("\t", 4)
        if len(p) == 5 and p[3].lstrip("-").isdigit() and p[4].strip():
            out.append({"t": int(p[0]) if p[0].isdigit() else 0, "user": p[1], "cwd": p[2], "rc": int(p[3]),
                        "cmd": p[4].strip()})
    return out


def _words(cmd: str) -> list[str]:
    try:
        w = shlex.split(cmd, comments=True)
    except ValueError:              # an unfinished quote: good enough for a hint
        w = cmd.split()
    while w and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w[0]):      # VAR=value before the command
        w = w[1:]
    return w


def general_hints(entry: dict, vm: str, e: dict) -> list[str]:
    """The rules every module gets, for one noted command on one VM."""
    return [h for _p, h in general_hints_ranked(entry, vm, e)]


def general_hints_ranked(entry: dict, vm: str, e: dict) -> list[tuple[int, str]]:
    w = _words(entry["cmd"])
    if not w:
        return []
    out, rc, cmd = [], entry["rc"], w[0]
    where = e.get("where", "")
    if where in ALL_VMS and vm != where:
        out.append((P_WRONG_VM, f"You typed “{short(entry['cmd'], 40)}” on the {vm}, but this exercise is on the {where}. "
                   f"Use a terminal on the {where} (its prompt says @{where})."))
    if cmd in SESSION_CMDS or (cmd == "sudo" and len(w) > 1 and (w[1] in ("-i", "-s", "su") or w[1] in SESSION_CMDS)):
        return out                        # its exit code is the session's last command's
    if rc == 127:
        out.append((P_TYPO, f"“{short(cmd, 30)}: command not found”: check the spelling. Linux cares about capitals, "
                   "so ls and LS are different. (Or the program isn't installed yet.)"))
    elif rc == 126:
        out.append((P_RUN, f"“{short(cmd, 30)}” was found but can't be run. A script needs the x permission first "
                   "(chmod +x), and ./ in front to run it from this folder."))
    elif rc != 0 and entry["user"] != "root" and cmd != "sudo":
        sub = next((a for a in w[1:] if not a.startswith("-") or cmd == "dpkg"), "")
        needs_root = cmd in ROOT_CMDS or sub in ROOT_SUBCMDS.get(cmd, ()) or \
            (cmd in WRITE_CMDS and any(a.startswith(SYSTEM_PATHS) for a in w[1:]))
        if needs_root:
            out.append((P_ROOT, f"“{short(entry['cmd'], 40)}” failed: changing the system needs root. "
                       f"Run it again with sudo in front:  sudo {short(entry['cmd'], 50)}"))
        elif cmd in WRITE_CMDS and entry["user"] != "root" and not _own_place(entry["cwd"], entry["user"]) and \
                any(not a.startswith(("-", "/", "~")) for a in w[1:]):
            out.append((P_ROOT, f"“{short(entry['cmd'], 40)}” failed: you're in {entry['cwd']}, which isn't yours. "
                       "Check the prompt; cd on its own takes you home."))
    return out


def _own_place(cwd: str, user: str) -> bool:
    """A folder a normal user can usually write in: their home or /tmp."""
    home = "/root" if user == "root" else f"/home/{user}"
    return cwd == home or cwd.startswith((home + "/", "/tmp", "/var/tmp"))


def typed_hints(entry: dict, vm: str, e: dict) -> list[str]:
    """The module's own rules for this exercise: [[exercise.watch]] with typed = 'regex'. Optional: vm, user (a
    regex the user name must match), failed = true (only when the command failed)."""
    out = []
    for w in e.get("watch", []):
        if w.get("typed") and w.get("vm", vm) == vm and (not w.get("failed") or entry["rc"] != 0):
            try:
                if (not w.get("user") or re.fullmatch(w["user"], entry["user"])) and re.search(w["typed"], entry["cmd"]):
                    out.append(fill(w["says"]))
            except re.error:
                pass
    return out


def watch_script(e: dict, vm: str, offset: int | None) -> str:
    """One script per VM and tick: the new lines of the command log, then each mistake watcher's exit code.
    Each watcher runs from its own file, with no input and a time limit, so one can't spoil the others."""
    lines = [f"awk -v o={int(offset or 0)} 'NR>o {{print \"C\\t\" $0}} END {{print \"L \" NR}}' {WATCH_LOG} "
             "2>/dev/null || echo 'L 0'"]
    for i, w in enumerate(e.get("watch", [])):
        if w.get("run") and w.get("vm", "server") == vm:
            b64 = base64.b64encode(fill(w["run"]).encode()).decode()
            lines.append(f"t=$(mktemp); echo {b64} | base64 -d > \"$t\"; timeout 15 bash \"$t\" </dev/null "
                         f">/dev/null 2>&1; echo \"W {i} $?\"; rm -f \"$t\"")
    return "\n".join(lines) + "\n"


def parse_watch_output(out: str) -> tuple[int | None, list[dict], dict[int, int]]:
    """→ (lines in the log now, new log entries, {watcher index: exit code})."""
    count, entries, rcs = None, [], {}
    for line in out.splitlines():
        if line.startswith("L ") and line[2:].strip().isdigit():
            count = int(line[2:])
        elif line.startswith("W "):
            p = line.split()
            if len(p) == 3 and p[1].isdigit() and p[2].lstrip("-").isdigit():
                rcs[int(p[1])] = int(p[2])
        elif line.startswith("C\t"):
            entries += parse_cmdlog(line[2:])
    return count, entries, rcs


class LessonWatch:
    """What the lesson has seen on one exercise: where it is in each VM's log, and the hints still showing."""

    def __init__(self, key: str = ""):
        self.key = key
        self.opened = time.time()
        self.offsets: dict[str, int | None] = {}
        self.recent: dict[str, tuple[int, float]] = {}   # hint → (priority, when its command was seen)
        self.mistakes: list[str] = []            # hints of the mistake watchers that fire right now
        self.mistakes_on: dict[str, list[str]] = {}   # …per VM: a VM that doesn't answer keeps its last ones
        self.installed: set[str] = set()

    def vms(self, e: dict) -> list[str]:
        named = [v for v in ALL_VMS if v in e.get("where", "")] or ["server"]   # rocky only when named
        return list(dict.fromkeys(named + [w.get("vm", "server") for w in e.get("watch", []) if w.get("run")]
                                  + list(VMS)))   # every VM's log: a command on the wrong one is worth a hint

    def poll(self, e: dict, run) -> None:
        """One tick (in a worker thread). run(vm, script, timeout) → (exit code, output), like run_on."""
        for vm in self.vms(e):
            if vm not in self.installed:
                if run(vm, WATCH_INSTALL, 30)[0] == 0:
                    self.installed.add(vm)
            rc, out = run(vm, watch_script(e, vm, self.offsets.get(vm)), 60)
            if rc in (124, 255):
                continue                          # couldn't look: nothing is concluded, nothing cleared
            count, entries, rcs = parse_watch_output(out)
            first = self.offsets.get(vm) is None
            if count is not None:                 # emptied (a rebuilt VM): read it from the top next time
                self.offsets[vm] = 0 if count < (self.offsets.get(vm) or 0) else count
            if not first:                         # only commands typed since the exercise was opened
                for entry in entries:
                    for prio, h in general_hints_ranked(entry, vm, e) + [(P_MODULE, h) for h in typed_hints(entry, vm, e)]:
                        self.recent[h] = (prio, time.time())
            self.mistakes_on[vm] = [fill(e["watch"][i]["says"]) for i, r in sorted(rcs.items()) if r == 0]
        self.mistakes = list(dict.fromkeys(h for v in self.vms(e) for h in self.mistakes_on.get(v, [])))

    def hints(self, e: dict, results: list[tuple[bool, str]], now: float | None = None) -> list[str]:
        """What to show under the checks: mistakes first, then the most useful of the recent command hints (the
        module's own, wrong VM, needs sudo, then typos; newest first within each), then a step hint."""
        now = now or time.time()
        self.recent = {h: pt for h, pt in self.recent.items() if now - pt[1] < HINT_SECONDS}
        typed = [h for h, _pt in sorted(self.recent.items(), key=lambda x: (x[1][0], -x[1][1]))][:MAX_HINTS]
        out = self.mistakes + [h for h in typed if h not in self.mistakes]
        step = step_hint(e, results, now - self.opened)
        if step and step not in out:
            out.append(step)
        return out


def step_hint(e: dict, results: list[tuple[bool, str]], seconds_open: float) -> str | None:
    """The hint of the first check still failing — once a check before it passes, or after a while."""
    if not results or all(ok for ok, _s in results):
        return None
    ok_by_says = {s: ok for ok, s in results}
    any_ok = any(ok for ok, _s in results)
    for c in e.get("check", []):
        if not ok_by_says.get(fill(c["says"]), False):
            if c.get("hint") and (any_ok or seconds_open >= STEP_HINT_AFTER):
                return fill(c["hint"])
            return None
    return None


START_VMS_HOW = "Start the lab's VMs: 🖥 Lab VMs › ▶▶ Start both."
START_VMS = "The VMs aren't answering. " + START_VMS_HOW


def extra_machine(e: dict | None) -> str:
    """The extra machine an exercise is done on (Module 12's rocky), or ''."""
    return next((v for v in EXTRA_VMS if v in (e or {}).get("where", "")), "")


def EXTRA_HOW(vm: str) -> str:
    return (f"Module 12 has a machine of its own. Build it (or start it) in a terminal on your own computer:  "
            f"cd {fill('{lab_dir}')} && ./lab-up.sh {vm}")


def not_answering(e: dict, start: str) -> str:
    """What to say when the checks can't reach a VM. Off → how to start it (start: the app's or the CLI's way).
    Running but silent → the learner may have locked SSH out (a firewall, sshd's settings): the exercise's own
    `unreachable` text says how to get back in. libvirt not answering → the old advice."""
    x = extra_machine(e)
    if x and vm_info(x)["state"] != "running":     # Module 12's machine isn't built or is off
        return f"The {x} machine isn't {'running' if vm_info(x)['exists'] else 'built yet'}. {EXTRA_HOW(x)}"
    if lab_kind() == "container":    # checks use podman exec, not SSH: silent means a container isn't running
        off = [vm for vm in VMS if ct_info(vm)["state"] != "running"]
        return (f"The {' and '.join(off) or 'lab'} container{'s' if len(off) != 1 else ''} "
                f"{'are' if len(off) != 1 else 'is'}n't running. {start}")
    states = {}
    for vm in VMS:
        rc, out = virsh("domstate", dom(vm), timeout=15)
        if rc != 0:
            return f"The VMs aren't answering. {start}"
        states[vm] = out.strip().splitlines()[0] if out.strip() else ""
    off = [vm for vm, s in states.items() if s != "running"]
    if off:
        return f"The {' and '.join(off)} VM{'s' if len(off) > 1 else ''} isn't running. {start}".replace(
            "VMs isn't", "VMs aren't")
    return "The VMs are running, but SSH doesn't answer. " + (fill(e["unreachable"]) if e.get("unreachable") else
                                                              "If one is restarting, give it a minute.")
# =========================================================================================
# --- ⬆ UPDATES: a newer learn-linux-101 from GitHub (and newer versions of installed modules) ---
# =========================================================================================
def _version_in(text: str) -> str:
    m = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', text, re.MULTILINE)
    return m.group(1) if m else ""


def changelog_since(readme: str, current: str) -> str:
    """The README's changelog entries for versions newer than `current`."""
    m = re.search(r"^## Changelog\s*$(.*?)(?=^## |\Z)", readme, re.MULTILINE | re.DOTALL)
    if not m:
        return ""
    cur, out = version_tuple(current), []
    for block in re.split(r"(?=^### )", m.group(1), flags=re.MULTILINE):
        head = block.strip().splitlines()[0] if block.strip() else ""
        versions = [version_tuple(v) for v in re.findall(r"\d{4}\.\d{2}\.\d{2}\.\d+", head)]
        if head.startswith("### ") and versions and max(versions) > cur:
            out.append(block.strip())
    return "\n\n".join(out)


def git_checkout() -> bool:
    """Is this copy a git clone? Then updating means git pull (replacing the file would leave it 'modified')."""
    return (HERE / ".git").exists() and bool(shutil.which("git"))


def check_for_update() -> dict:
    """{latest, newer, changelog, error} — never raises."""
    res = {"latest": "", "newer": False, "changelog": "", "error": "", "at": time.time()}
    try:
        head = _http_get(repo_url(SCRIPT_NAME), timeout=10, max_bytes=16384).decode("utf-8", "replace")
        res["latest"] = _version_in(head)
        if not res["latest"]:
            res["error"] = "GitHub's copy has no version number this app can read"
        res["newer"] = bool(res["latest"]) and version_tuple(res["latest"]) > version_tuple(APP_VERSION)
        if res["newer"]:
            try:
                res["changelog"] = changelog_since(_http_get(repo_url("README.md")).decode("utf-8", "replace"),
                                                   APP_VERSION)
            except Exception:
                pass
    except Exception as e:
        res["error"] = str(getattr(e, "reason", None) or e)
    return res


def install_update(expected: str) -> tuple[bool, str]:
    """Download the newest learn-linux-101.py and swap it in; the old one is kept as <name>.bak-<old version>.
    The download must carry the expected version and compile before anything on disk changes."""
    if git_checkout():
        # never let git wait for a password or a host-key question behind the app's screen
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_SSH_COMMAND="ssh -o BatchMode=yes")
        try:
            r = subprocess.run(["git", "-C", str(HERE), "pull", "--ff-only"], capture_output=True, text=True,
                               timeout=120, env=env)
        except (subprocess.TimeoutExpired, OSError) as e:
            return False, f"git pull didn't finish (this copy is a git clone): {e}"
        out = (r.stdout + r.stderr).strip()
        if r.returncode != 0:
            return False, f"git pull didn't work (this copy is a git clone):\n{out}"
        return True, f"Updated with git pull:\n{out}"
    try:
        data = _http_get(repo_url(SCRIPT_NAME), timeout=60)
    except Exception as e:
        return False, f"The download failed: {getattr(e, 'reason', None) or e}"
    try:
        text = data.decode("utf-8")               # strict: the bytes checked here are the bytes written
    except UnicodeDecodeError:
        return False, "The downloaded file isn't valid text (cut off or damaged?). Nothing was changed."
    got = _version_in(text)
    if not got or (expected and got != expected) or version_tuple(got) <= version_tuple(APP_VERSION):
        return False, (f"The downloaded file says it's version '{got or '?'}', not a newer one"
                       + (f" ({expected})" if expected else "") + ". Nothing was changed.")
    if not text.rstrip().endswith("sys.exit(main())"):
        return False, "The downloaded file is incomplete (it doesn't end the way the app does). Nothing was changed."
    try:
        compile(text, str(SCRIPT), "exec")
    except SyntaxError as e:
        return False, f"The downloaded file isn't valid Python (line {e.lineno}). Nothing was changed."
    if not os.access(SCRIPT, os.W_OK) or not os.access(SCRIPT.parent, os.W_OK):
        return False, f"{SCRIPT} isn't writable by you, so it can't be replaced. Nothing was changed."
    backup = SCRIPT.with_name(f"{SCRIPT.name}.bak-{APP_VERSION}")
    tmp = SCRIPT.with_name(f".{SCRIPT.name}.update-tmp")
    try:
        shutil.copy2(SCRIPT, backup)
        tmp.write_bytes(data)
        tmp.chmod(SCRIPT.stat().st_mode & 0o777 or 0o755)
        os.replace(tmp, SCRIPT)
    except OSError as e:
        tmp.unlink(missing_ok=True)
        return False, f"Couldn't replace {SCRIPT}: {e.strerror or e}"
    return True, f"Updated to {got}. The old version is kept as {backup.name}."


# =========================================================================================
# --- DIALOGS: forms, menus, confirmations, text ---
# =========================================================================================
class FormModal(ModalScreen[dict | None]):
    """fields: dicts with kind input (id, label, value, placeholder) | select (id, label, options [(label, value)],
    value) | checkbox (id, label, value) | note (value: markup). validate(values) → error text or None."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, title: str, fields: list[dict], ok: str = "OK", variant: str = "primary", validate=None):
        super().__init__()
        self.title_text, self.fields, self.ok, self.variant, self.validate = title, fields, ok, variant, validate

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="modal-box"):
            yield Label(self.title_text, classes="modal-title")
            for f in self.fields:
                k = f["kind"]
                if k == "note":
                    yield Static(f["value"], classes="form-note")
                elif k == "input":
                    yield Label(f["label"])
                    yield Input(value=str(f.get("value", "")), placeholder=f.get("placeholder", ""), id=f"f-{f['id']}")
                elif k == "select":
                    yield Label(f["label"])
                    vals = [v for _l, v in f["options"]]
                    yield Select(f["options"], value=f.get("value") if f.get("value") in vals else vals[0],
                                 allow_blank=False, id=f"f-{f['id']}")
                elif k == "checkbox":
                    yield Checkbox(f["label"], value=bool(f.get("value")), id=f"f-{f['id']}")
            with Horizontal(classes="modal-buttons"):
                yield Button(self.ok, variant=self.variant, id="form-ok")
                yield Button("Cancel", id="form-cancel")

    def collect(self) -> dict:
        out = {}
        for f in self.fields:
            if f["kind"] in ("input", "select", "checkbox"):
                w = self.query_one(f"#f-{f['id']}")
                out[f["id"]] = (w.value.strip() if isinstance(w, Input) else bool(w.value) if isinstance(w, Checkbox)
                                else str(w.value))
        return out

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id != "form-ok":
            self.dismiss(None)
            return
        v = self.collect()
        err = self.validate(v) if self.validate else None
        if err:
            self.app.notify(err, severity="error", timeout=8)
            return
        self.dismiss(v)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.query_one("#form-ok", Button).press()

    def action_cancel(self) -> None:
        self.dismiss(None)


class AgreeModal(ModalScreen[bool]):
    """Before anything that deletes something: what happens, and a box where 'I agree' must be typed."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, title: str, body: str, ok: str = "Continue"):
        super().__init__()
        self.title_text, self.body, self.ok = title, body, ok

    def compose(self) -> ComposeResult:
        with Vertical(id="agree-box"):
            yield Label(f"⚠️  {self.title_text}", id="agree-head")
            with VerticalScroll(id="agree-body"):
                yield Static(Text(self.body))
            yield Label("Type [bold]I agree[/bold] to continue:")
            yield Input(placeholder="I agree", id="agree-input")
            with Horizontal(classes="modal-buttons"):
                yield Button(self.ok, variant="error", id="agree-ok", disabled=True)
                yield Button("Cancel", variant="primary", id="agree-cancel")

    def on_mount(self) -> None:
        self.query_one("#agree-input", Input).focus()

    @staticmethod
    def agreed(text: str) -> bool:
        return re.sub(r"\s+", " ", (text or "").strip().strip('"').lower()) == "i agree"

    def on_input_changed(self, event: Input.Changed) -> None:
        self.query_one("#agree-ok", Button).disabled = not self.agreed(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        if self.agreed(event.value):
            self.dismiss(True)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.dismiss(event.button.id == "agree-ok" and self.agreed(self.query_one("#agree-input", Input).value))

    def action_cancel(self) -> None:
        self.dismiss(False)


class MenuModal(ModalScreen[str | None]):
    """A list of choices. items: (label, value); a value of None makes the label a heading."""

    BINDINGS = [Binding("escape", "close", "Close"),
                Binding("down", "app.focus_next", "Next", show=False),
                Binding("up", "app.focus_previous", "Previous", show=False)]

    def __init__(self, items: list[tuple[str, str | None]], title: str = "", focus: str | None = None):
        super().__init__()
        self.items, self.title_text, self.focus_value = items, title, focus

    def compose(self) -> ComposeResult:
        longest = max([len(lbl) for lbl, _v in self.items] + [len(x) for x in self.title_text.splitlines()] + [24])
        with VerticalScroll(id="menu-box") as box:
            box.styles.width = min(longest + 8, 110)
            if self.title_text:
                yield Static(self.title_text, classes="menu-title")
            for lbl, val in self.items:
                if val is None:
                    yield Label(lbl, classes="menu-heading")
                else:
                    b = Button(lbl, classes="menu-item")
                    b.value = val  # type: ignore[attr-defined]
                    yield b

    def on_mount(self) -> None:
        btns = list(self.query(".menu-item"))
        pick = next((b for b in btns if getattr(b, "value", None) == self.focus_value), btns[0] if btns else None)
        if pick is not None:
            pick.focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.dismiss(getattr(event.button, "value", None))

    def on_click(self, event: events.Click) -> None:
        try:
            widget, _ = self.get_widget_at(event.screen_x, event.screen_y)
        except Exception:
            return
        if widget is self:
            self.dismiss(None)

    def action_close(self) -> None:
        self.dismiss(None)


class TextModal(ModalScreen[bool]):
    """Text to read (markdown=True: rendered as Markdown), with Close — or OK/Cancel when ok is given."""

    BINDINGS = [Binding("escape", "close", "Close")]

    def __init__(self, title: str, text: str, markdown: bool = False, ok: str = "", variant: str = "primary"):
        super().__init__()
        self.title_text, self.text, self.markdown, self.ok, self.variant = title, text, markdown, ok, variant

    def compose(self) -> ComposeResult:
        with Vertical(id="text-box"):
            yield Label(self.title_text, classes="modal-title")
            with VerticalScroll(id="text-scroll"):
                yield Markdown(self.text) if self.markdown else Static(Text(self.text))
            with Horizontal(classes="modal-buttons"):
                if self.ok:
                    yield Button(self.ok, variant=self.variant, id="text-ok")
                    yield Button("Cancel", id="text-close")
                else:
                    yield Button("Close", variant="primary", id="text-close")

    def on_mount(self) -> None:
        self.query_one("#text-ok" if self.ok else "#text-close", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.dismiss(event.button.id == "text-ok")

    def action_close(self) -> None:
        self.dismiss(False)


# =========================================================================================
# --- ❓ HELP: one text per page (❓ Help or F1) ---
# =========================================================================================
PAGES: dict[str, str] = {           # view id → title (the menu and the top bar)
    "view-home": "🏠 Home",
    "view-lesson": "▶ Lesson",
    "view-progress": "📈 Progress",
    "view-modules": "🧩 Modules",
    "view-vms": "🖥 Lab VMs",
    "view-images": "💿 OS Images",
    "view-setup": "🏗 Lab Setup",
    "view-updates": "⬆ Updates",
}
MENU: list[tuple[str, list[str]]] = [
    ("Learn", ["view-home", "view-lesson", "view-progress", "view-modules"]),
    ("Lab", ["view-vms", "view-setup", "view-images"]),
    ("App", ["view-updates"]),
]

HELP: dict[str, str] = {
    "view-home": """
# learn-linux-101

Learn Linux by doing. Two small practice machines (VMs) run on your computer: **server** and **client**. Each lab
module walks you through real tasks on them, **checks your work by itself**, and ends with a machine that's been
**broken on purpose** for you to fix.

**Getting started**

1. **🧩 Modules** — install the modules you want to do (start with module 1). Remove them again whenever you like:
   your progress is kept.
2. **🏗 Lab Setup** — choose where the VMs go and which system they run, then build them (10–20 minutes the first
   time). **💿 OS Images** keeps the system images, so they're downloaded only once.
3. **▶ Continue learning** — the lesson opens where you left off. Do the steps in a terminal logged in to a VM;
   the lesson ticks them off as you go.

Keys: **m** menu · **h** home · **l** lesson · **p** progress · **v** lab VMs · **F1** help · **q** quit
""",
    "view-lesson": """
# ▶ Lesson

The exercise you're on. Do the steps in a terminal **logged in to the VM** (🖥 Server terminal / 🖥 Client
terminal opens one). This page checks the VMs every few seconds and ticks each part off by itself; when every
check passes, the exercise is done and the next one opens.

- **💡 Hint** — a nudge. **🔑 Solution** — the commands (try first: it sticks better).
- **✔ Check now** — don't wait for the next automatic check.
- **⏭ Skip** — mark it done without doing it (for an exercise without checks, this is how you finish it).
- **💥 Break it!** — the last exercise of every module: something on the VMs gets broken, you find out what and
  fix it. **↩ Put it back** gives up and undoes the damage.
- **📚 Module…** — do another module. If it builds on modules you haven't finished, a **catch-up** can set the VMs
  up as if you had.

Your progress is saved as you go: closing the app and coming back carries on at the same exercise.
""",
    "view-progress": """
# 📈 Progress

How far you are in every module: exercises done, where you left off, and when you last worked on it. Modules
that aren't installed are listed too (📦), so you can see the whole course.

Enter on a module: **▶ Continue there**, see its exercises, **↺ Start it over** (forgets the ticks; the VMs are
not changed), or mark it done.
""",
    "view-modules": """
# 🧩 Modules

Every lab module is a single file you install and remove on its own. The list comes from the project on GitHub,
so new modules show up here as they're written — no app update needed (unless a module says it needs a newer app).

- **✅ installed** · **⬆ update** a newer version is out · **📦 available** not installed · **✏️ local** installed
  but not in the catalog (one you're writing yourself)
- Every download is checked against the catalog's fingerprint (SHA-256) before it's installed.
- **Removing** a module deletes only its file. Your progress in it is kept for when you install it again.

Modules build on each other, but you don't need the earlier ones installed: when you start a later module, its
catch-up reads what it needs from the catalog.

Writing a module? The format is in `modules/README.md`. Point the app at your folder with
`LL101_MODULES=/path/to/folder ./learn-linux-101.py`.
""",
    "view-vms": """
# 🖥 Lab VMs

The lab's two VMs — **ll-server** and **ll-client** — and their network. Nothing else on this computer is touched.

- **▶ Start / ⏹ Shut down / ⚡ Force off / 🔄 Reboot** — Shut down asks the VM nicely; Force off is pulling the
  plug (use it when it hangs).
- **🖥 Log in** — a terminal logged in to the VM over SSH. **📺 Screen** — the VM's own screen (virt-viewer), for
  when SSH doesn't work: a firewall locked you out, or it doesn't boot.
- **📸 Save point** — a snapshot of the VM to come back to: make one before something risky, then **↩ Go back** if
  it goes wrong. On a folder or Btrfs lab, a running VM's memory is saved too. On a ZFS lab they're ZFS snapshots
  (they need sudo, and going back restarts the VM).
- **⚙ Memory & CPUs** — for the next start (shut it down first).
- **🧱 Rebuild** — throw the VM away and build a fresh one. Afterwards the lesson can catch it up to where you are.
""",
    "view-images": """
# 💿 OS Images

The system images the VMs are made from (official cloud images). They're downloaded **once** into the image cache
and checked against the publisher's checksum, so building or rebuilding the lab doesn't download them again.

- **⬇ Download** — get one (an interrupted download carries on where it stopped). Download it again when a newer
  one is out.
- **✔ Verify** — reads the cached file and checks it's intact, and asks the publisher whether there's a newer one.
- **🗑 Delete** — frees the space. VMs already made from it keep working (the lab keeps its own copy).

The cache folder must be one libvirt can read, so it's outside your home folder
(`/var/lib/libvirt/images/ll101-images` unless you change it). It's made once with sudo, owned by you, so
downloads don't need sudo after that.

The modules are written for **Ubuntu 24.04** and tested on it, **Ubuntu 26.04** and **Debian 13** (Debian leaves
some tools out — parted, ufw, cron, rsync, ZFS — and the lessons say how to add them there). Rocky and Alma are
there to look around: the lessons have "On Rocky/Alma" notes, but a lesson warns that its checks aren't tested there.
""",
    "view-setup": """
# 🏗 Lab Setup

Two kinds of lab:

- **Two VMs** (libvirt/KVM) — every module. Needs KVM and asks for sudo to build.
- **Two containers** (rootless podman) — no KVM and no sudo; about 1 GB. The same names, users and addresses, so
  the lessons read the same. A container has no disks and no netplan: module 6, the ZFS parts of 9 and 11 and the
  DNS exercise of 7 say "needs the VM lab", aren't checked there, and ⏭ Skip moves on. The containers run as your
  own user: even their firewall rules (ufw) stay inside them. They keep their own podman storage (not your own
  images); `lab-podman.sh` in the lab folder is podman with it. Not on an encrypted home or a network disk: podman
  then uses fuse-overlayfs, where a folder's setgid bit (module 1) doesn't work — pick a folder on another disk.

For the VMs, where they go and what they run:

- **The lab folder** holds the lab's plain bash scripts (`lab-up.sh`, `lab-down.sh`, `lab-ssh.sh`) and its SSH key.
  You can read and run the scripts without this app.
- **The system** the VMs run (from 💿 OS Images).
- **Where the disks go** — a folder, a ZFS pool (a zvol per disk) or a Btrfs subvolume. It's asked every time:
  nothing is picked for you. About 6 GB is used, up to about 40 GB if the VMs fill their disks.

**▶ Build / Start** runs `lab-up.sh` in this terminal (it asks for your sudo password). **🧹 Remove the lab**
deletes the VMs and their disks — your progress and the image cache are kept.
""",
    "view-updates": """
# ⬆ Updates

Checks GitHub for a newer learn-linux-101 and installs it. The old version is kept next to the new one
(`learn-linux-101.py.bak-<version>`). If this copy is a git clone, updating runs `git pull` instead.

The app checks by itself at most once a day; **⬆ Update** appears at the top when there's one. Newer versions of
installed **modules** are on 🧩 Modules (⬆ update).
""",
}


# =========================================================================================
# --- ⌨ PLAIN TERMINAL: start, modules — the lesson without the app (no Textual needed) ---
# =========================================================================================
# The same lesson as the app's ▶ Lesson page, as lines of text: for a bare server, SSH, tmux, or when Textual
# won't install. Same modules, same checks, same progress file — switch between this and the app freely.
_TTY = sys.stdout.isatty()
B, D, G, Y, R, C, X = (("\033[1m", "\033[2m", "\033[32m", "\033[33m", "\033[31m", "\033[36m", "\033[0m") if _TTY
                       else ("",) * 7)
LINE_KEYS = "h hint · s solution · c check now · t terminal · n skip · q quit (progress is kept)"


def _yes(prompt: str, default: bool = False) -> bool:
    try:
        a = input(f"{prompt} [{'Y/n' if default else 'y/N'}] ").strip().lower()
    except EOFError:
        return False
    return default if not a else a in ("y", "yes")


def _wait_key(seconds: float) -> str | None:
    """A line typed within `seconds` (just Enter = ''), or None when the time ran out. End of input = 'q'."""
    try:
        r, _w, _x = select.select([sys.stdin], [], [], seconds)
    except (ValueError, OSError):
        r = [sys.stdin]          # not a real terminal (a pipe in a test): just read
    if not r:
        return None
    line = sys.stdin.readline()
    return line.strip().lower() if line else "q"


def cli_modules() -> int:
    mods, prog, cat = load_modules(), load_progress(), cached_catalog()
    print(f"{B}learn-linux-101 — modules{X}   {D}(each builds on the one before; ✅ done, ▶ next){X}\n")
    nxt = next_module(mods, prog)
    for m in mods:
        s = module_stats(m, prog)
        mark = "✅" if s["status"] == "done" else ("▶ " if nxt and m["id"] == nxt["id"] else "  ")
        where = f" · left off at: {s['left_off']}" if s["status"] == "active" and s["left_off"] else ""
        print(f" {mark} {m['number']:>2}. {m['title']}  {D}({m.get('time', '')} · {s['done']}/{s['total']} "
              f"exercises{where}){X}")
    have = {m["id"] for m in mods}
    more = [e for e in cat.get("modules", []) if e.get("id") not in have]
    if more:
        print(f"\n{D}Not installed yet (./learn-linux-101.py start N installs one):{X}")
        for e in sorted(more, key=lambda e: e.get("number", 0)):
            print(f"    {e.get('number', '?'):>2}. {e.get('title', e['id'])}  {D}({e.get('time', '')}){X}")
    if not mods and not more:
        print(f"{Y}No modules installed, and no catalog to install from (no internet?).{X}")
    return 0


def _cli_pick(want: str | None, mods: list[dict], prog: dict) -> dict | None:
    """The module asked for (number or id; installed from the catalog if needed), or where they left off."""
    if want is None:
        cur = next((m for m in mods if m["id"] == prog["current"].get("module")), None)
        return cur if cur and cur["id"] not in prog["modules"] else next_module(mods, prog)
    m = next((x for x in mods if str(x["number"]) == want or x["id"] == want), None)
    if m is not None:
        return m
    entry = next((e for e in cached_catalog().get("modules", []) if str(e.get("number")) == want
                  or e.get("id") == want), None)
    if entry is None:
        print(f"{Y}There's no module {want}.{X}  ./learn-linux-101.py modules lists them.")
        return None
    if not _yes(f"Module {entry['number']} ({entry.get('title', '')}) isn't installed. Install it?", True):
        return None
    ok, msg = install_module(entry)
    print(msg)
    return next((x for x in load_modules() if x["id"] == entry["id"]), None) if ok else None


def _cli_terminal(vm: str, cfg: dict) -> None:
    cmd = ["bash", str(lab_dir(cfg) / "lab-ssh.sh"), vm]
    if open_terminal(cmd, f"lab: {vm}"):
        print(f"{D}(Opened a terminal logged in to {vm}.){X}")
    else:
        print(f"{D}Log in from another terminal:  {shlex.join(cmd)}{X}")


def _cli_fault(e: dict, what: str, cfg: dict) -> bool:
    done_on = []
    for vm in ALL_VMS:
        if (e.get(what) or {}).get(vm):
            rc, out = run_on(vm, e[what][vm], cfg, timeout=120)
            if rc != 0:
                print(f"{R}That didn't work on {vm}:{X} {out[-400:] or rc}")
                if what == "break":          # half broken: put back what did break, so nothing is left broken
                    for v in done_on:
                        run_on(v, (e.get("undo") or {}).get(v, "true"), cfg, timeout=120)
                return False
            done_on.append(vm)
    return True


def _cli_exercise(m: dict, i: int, cfg: dict, prog: dict) -> str:
    """One exercise, checked every few seconds. → 'done', 'done-quit' (done, then they quit), 'next' (put back /
    move on) or 'quit'."""
    e = m["exercise"][i]
    key = ex_key(m, e)
    set_position(prog, m, e)
    save_progress(prog)
    tag = "💥 Break-fix" if e.get("kind") == "breakfix" else f"Exercise {i + 1}/{len(m['exercise'])}"
    print("\n" + "─" * 78)
    print(f"{B}{C}{tag}: {e['title']}{X}")
    print(f"{B}{Y}🖥 Do this on: {e.get('where', 'server')}{X}\n")
    if e.get("intro"):
        print(reflow(fill(e["intro"])) + "\n")
    print(fill(e["steps"]).rstrip() + "\n")
    note = vm_only_note(m, e, cfg)
    if note:
        print(f"{Y}📦 {reflow(note)}{X}")
        try:
            a = input("Enter when you've read it — it's skipped (q: quit). ")
        except EOFError:
            a = "q"
        return "quit" if a.strip().lower() in ("q", "quit") else "done"
    if e.get("kind") == "breakfix":
        if key in prog["broken"]:
            print(f"{Y}💥 Still broken from last time — find out what's wrong and fix it.{X}")
        else:
            try:
                a = input(f"{Y}Press Enter when you're ready — something on the VMs will break (q: not now).{X} ")
            except EOFError:
                a = "q"
            if a.strip().lower() in ("q", "quit"):
                return "quit"
            if not _cli_fault(e, "break", cfg):
                return "quit"
            prog["broken"][key] = time.time()
            save_progress(prog)
            print(f"{Y}💥 Done. Now find out what's wrong and fix it.{X}  {D}(u: give up and put it back){X}")
    print(f"{D}{LINE_KEYS} — then Enter{X}")
    last, last_line = 0.0, ""
    watch = LessonWatch(key)          # 👀 hints when they go off track (src/lib/05w_watch.py)
    while True:
        res, down = [], False
        for c in e.get("check", []):
            rc, _o = run_on(c["vm"], c["run"], cfg, timeout=40)
            down = down or rc in (124, 255)
            res.append((rc == 0, fill(c["says"])))
        hints = []
        if res and not down and not all(ok for ok, _s in res):
            try:
                watch.poll(e, lambda vm, s, t: run_on(vm, s, cfg, timeout=t))
                hints = watch.hints(e, res)
            except Exception:     # a hint is never worth breaking the lesson for
                hints = []
        if res and all(ok for ok, _s in res):
            print(f"{G}✔ " + "\n✔ ".join(s for _o, s in res) + f"{X}")
            if e.get("done"):
                print(f"\n{reflow(fill(e['done']))}")
            if i == len(m["exercise"]) - 1:
                return "done"
            try:      # the checks can pass before the last steps are done: the learner says when to move on
                a = input(f"\n{G}The checks pass.{X} Finish any steps that are left, then press Enter for the next "
                          "exercise (q: quit). ")
            except EOFError:
                a = "q"
            return "done-quit" if a.strip().lower() in ("q", "quit") else "done"
        if down:
            try:
                why = not_answering(e, "Start the lab's VMs: ./learn-linux-101.py up")
            except Exception:
                why = "The VMs aren't answering. Start the lab's VMs: ./learn-linux-101.py up"
            line = f"{Y}{reflow(why)}{X}"
        elif res:
            line = "\n".join(("✔ " if ok else "· ") + s for ok, s in res) + \
                "".join(f"\n{Y}💡 {reflow(h)}{X}{D}" for h in hints)
        else:
            line = "(no automatic check — c + Enter when you're done)"
        if line != last_line or time.time() - last > 120:
            print(f"{D}{line}{X}")
            last, last_line = time.time(), line
        k = _wait_key(6)
        if k is None:
            continue
        if k in ("q", "quit"):
            return "quit"
        if k == "h":
            print(f"{C}💡 Hint:{X} {reflow(fill(e.get('hint') or 'No hint for this one — read the steps again.'))}")
        elif k == "s":
            if _yes("Show a solution? (Try it yourself first — it sticks much better.)"):
                print(f"{C}{fill(e.get('solution') or '(No solution written for this one.)').rstrip()}{X}")
        elif k == "t":
            _cli_terminal(e.get("where", "server") if e.get("where") in ALL_VMS else "server", cfg)
        elif k == "c" and not e.get("check"):
            return "done"
        elif k == "n":
            if not e.get("check") or _yes("Skip it? It's marked done without being checked."):
                return "done"      # (skipping moves on straight away)
        elif k == "u" and key in prog["broken"]:
            if _yes("Put it back as it was? (It isn't marked done — try it again some time.)"):
                if _cli_fault(e, "undo", cfg):
                    prog["broken"].pop(key, None)
                    save_progress(prog)
                    print("↩ Put back as it was.")
                    return "next"
        elif k in ("", "c"):
            last_line = ""          # check again now and show the result
        else:
            print(f"{D}{LINE_KEYS}{X}")


def cli_start(want: str | None = None) -> int:
    try:
        return _cli_start(want)
    except KeyboardInterrupt:                 # Ctrl+C anywhere (checking the VMs, a catch-up…): no traceback
        print(f"\nStopped. Your progress is saved — {B}./learn-linux-101.py start{X} carries on.")
        return 130


def _cli_start(want: str | None = None) -> int:
    cfg, prog, mods = load_cfg(), load_progress(), load_modules()
    m = _cli_pick(want, mods, prog)
    m = for_lab(m, cfg) if m is not None else None
    if m is None:
        if want is None:
            print(f"{G}You've finished every installed module. 🎉{X}  ./learn-linux-101.py modules lists them all; "
                  "start N does one (again).")
        return 0 if want is None else 1
    if not lab_built(cfg):
        print(f"{Y}The lab isn't built yet.{X} Build it in the app (🏗 Lab Setup), or run lab-up.sh if you've "
              "set it up before: ./learn-linux-101.py up")
        return 1
    print("Checking the VMs…", end=" ", flush=True)
    if not all(reachable(vm, cfg) for vm in VMS):
        print(f"{Y}not answering.{X} Start them: ./learn-linux-101.py up")
        return 1
    for vm in module_vms(m)[len(VMS):]:          # Module 12's rocky machine: built only for it
        if not reachable(vm, cfg):
            print(f"{Y}the {vm} machine isn't answering.{X} {EXTRA_HOW(vm)}")
            return 1
    print(f"{G}ok{X}")
    t = prog["touched"].get(m["id"], {})
    behind_ids = {x["id"] for x in mods if x["number"] < m["number"] and x["id"] not in prog["modules"]} | {e["id"] for e in cached_catalog().get("modules", [])
                                              if e.get("number", 0) < m["number"] and e["id"] not in prog["modules"]}
    if behind_ids and not t.get("asked_catchup"):
        set_position(prog, m, None)
        prog["touched"][m["id"]]["asked_catchup"] = True
        save_progress(prog)
        print(f"\n{Y}Module {m['number']} builds on earlier modules you haven't finished.{X} A catch-up sets the "
              "VMs up as if you had (a few minutes; safe to run again).")
        if _yes("Catch up now?", True):
            need, missing = modules_for_catchup(m, mods, cached_catalog())
            if missing:
                print(f"{R}Couldn't read {', '.join(missing)} (no internet?).{X}")
                return 1
            ok, msg = catch_up(need, cfg, lambda s: print(f"  🔧 {s}", flush=True))
            print(f"{G}The VMs are caught up.{X}" if ok else f"{R}{msg}{X}")
            if not ok:
                return 1
    s = module_stats(m, prog)
    start = next((i for i, e in enumerate(m["exercise"]) if e["id"] == s["left_off_id"]), None)
    start = start if start is not None else (first_open(m, prog) or 0)
    if m["id"] in prog["modules"]:           # doing a finished module again: from the start, not the break-fix
        start = 0
    print("\n" + "═" * 78)
    print(f"{B}Module {m['number']}: {m['title']}{X}   {D}({m.get('time', '')} · {s['done']}/{s['total']} done){X}\n")
    if system_warning(m, cfg):
        print(f"{Y}⚠ {system_warning(m, cfg)}{X}\n")
    if s["done"] == 0:
        print(reflow(fill(m["intro"])) + "\n")
    print(f"{D}Work in a second terminal logged in to the VM; this one checks your work every few seconds and "
          f"moves on by itself.{X}")
    _cli_terminal(m["exercise"][start].get("where", "server") if m["exercise"][start].get("where") in ALL_VMS
                  else "server", cfg)
    order = list(range(start, len(m["exercise"]))) + list(range(0, start))
    try:
        for i in order:
            e = m["exercise"][i]
            if ex_key(m, e) in prog["done"] and m["id"] not in prog["modules"]:
                continue
            what = _cli_exercise(m, i, cfg, prog)
            finished = what.startswith("done") and mark_done(prog, m, e)
            save_progress(prog)
            if what.endswith("quit"):
                print(f"\nProgress saved — {B}./learn-linux-101.py start{X} carries on here.")
                return 0
            if finished:
                break
    except KeyboardInterrupt:
        save_progress(prog)
        print(f"\nProgress saved — {B}./learn-linux-101.py start{X} carries on here.")
        return 130
    if m["id"] in prog["modules"]:
        print("\n" + "═" * 78 + f"\n{G}{B}Module {m['number']}: {m['title']} — done! 🎉{X}\n")
        if m.get("summary"):
            print(reflow(fill(m["summary"])) + "\n")
        nm = next_module(load_modules(), prog)
        if nm:
            print(f"Next: module {nm['number']} — {nm['title']}   ./learn-linux-101.py start")
    else:
        print("\nSome exercises are still open — ./learn-linux-101.py start carries on with them.")
    return 0
class LearnLinuxApp(App):
    """The app: a top bar with the ☰ menu, and one page at a time (ContentSwitcher). Each page's methods are in
    its own piece in src/app/. Buttons call do_<button id with _ for ->, tables' Enter calls menu_<table id>,
    showing a page calls refresh_<page>."""

    TITLE = "learn-linux-101"
    SUB_TITLE = f"v{APP_VERSION} · learn Linux by doing"
    CSS = """
    Input, Select > SelectCurrent { border: round $primary 60%; }
    Input:focus, Select:focus > SelectCurrent { border: round $accent; }
    Button { border: round $primary 45%; min-width: 6; padding: 0 1; height: 3; }
    Button:hover, Button:focus { border: round $accent; text-style: bold; }
    #top-bar { height: 3; background: $panel; }
    #top-bar Button { margin-right: 1; }
    #nav-location { padding: 1 2; width: 1fr; text-style: bold; color: $accent; }
    .hidden { display: none; }
    #pages { height: 1fr; }
    .view-pane { height: 1fr; padding: 0 1; }
    .toolbar { height: auto; min-height: 3; }
    .toolbar Button { margin-right: 1; }
    .summary { padding: 1 1 0 1; height: auto; }
    DataTable { height: 1fr; min-height: 6; margin: 1 0; }
    #home-cols { height: 1fr; }
    #home-left { width: 58%; padding: 1 1; }
    #home-right { width: 1fr; padding: 0 1; border-left: tall $panel; }
    #home-status { height: auto; margin-bottom: 1; }
    #home-buttons { height: auto; layout: grid; grid-size: 2; grid-gutter: 0 1; }
    #home-buttons Button { width: 100%; }
    #lesson-head { height: auto; padding: 1 1 0 1; }
    #lesson-cols { height: 1fr; }
    #lesson-text { width: 1fr; padding: 0 1; border: round $primary 40%; }
    #lesson-side { width: 44; padding: 0 1; }
    #lesson-checks { height: auto; border: round $primary 40%; padding: 0 1; margin-bottom: 1; }
    #lesson-msg { height: auto; padding: 0 1; }
    #img-progress { height: auto; margin: 0 1; }
    #img-bar { width: 60; }
    #setup-scroll, #upd-scroll { height: 1fr; padding: 1 1; }
    ModalScreen { align: center middle; }
    #modal-box { width: 92; max-width: 96%; height: auto; max-height: 90%; border: thick $accent;
                 background: $surface; padding: 1 2; }
    #modal-box Label { margin-top: 1; }
    #modal-box .form-note { margin-top: 1; }
    .modal-title { text-style: bold; color: $accent; margin-bottom: 1; }
    .modal-buttons { height: auto; margin-top: 1; }
    .modal-buttons Button { margin-right: 2; }
    #agree-box { width: 84; max-width: 96%; height: auto; max-height: 90%; border: heavy $error;
                 background: $surface; padding: 1 2; }
    #agree-head { color: $error; text-style: bold; margin-bottom: 1; }
    #agree-body { height: auto; max-height: 20; margin-bottom: 1; }
    #text-box { width: 100; max-width: 96%; height: 90%; border: thick $accent; background: $surface; padding: 1 2; }
    #text-scroll { height: 1fr; }
    MenuModal { align: center middle; }
    #menu-box { height: auto; max-height: 90%; border: round $accent; background: $panel; padding: 0 1; }
    .menu-title { color: $accent; text-style: bold; padding: 1 1; }
    .menu-heading { color: $text-muted; text-style: bold; padding: 1 1 0 1; }
    .menu-item { width: 100%; height: 1; border: none; background: $panel; content-align: left middle;
                 text-align: left; padding: 0 2; }
    .menu-item:hover, .menu-item:focus { background: $accent; color: auto 90%; border: none; tint: transparent; }
    """
    BINDINGS = [
        Binding("m", "menu", "Menu"),
        Binding("h", "go('view-home')", "Home"),
        Binding("l", "go('view-lesson')", "Lesson"),
        Binding("p", "go('view-progress')", "Progress"),
        Binding("v", "go('view-vms')", "Lab VMs"),
        Binding("f1", "help", "Help"),
        Binding("question_mark", "help", "Help", show=False),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self):
        super().__init__()
        self.cfg: dict = load_cfg()
        self.prog: dict = load_progress()
        self.mod_problems: list[str] = []
        self.mods: list[dict] = load_modules(problems=self.mod_problems)
        self.catalog: dict = cached_catalog()
        self.view = "view-home"
        self.update_info: dict = {}
        self.lesson_mod: dict | None = None
        self.lesson_idx = 0
        self.lesson_results: list[tuple[bool, str]] = []
        self.lesson_hints: list[str] = []            # 👀 what the watchers saw (src/lib/05w_watch.py)
        self.lesson_watch = None                     # LessonWatch of the exercise on screen
        self.lesson_checking = False
        self.lesson_busy_note = ""
        self.lesson_busy = ""          # "break", "undo" or "catch-up" while that runs on the VMs (no checks then)
        self.lesson_shown: tuple = ()  # which exercise the lesson text shows (scroll to the top only on a new one)
        self.lesson_last_check = 0.0
        self.lesson_reachable: bool | None = None
        self.lesson_down = ""          # why the VMs don't answer (not_answering), when they don't
        self.vm_rows: list[dict] = []
        self.img_stop = threading.Event()
        self.img_busy = ""

    # ----- layout -----
    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="top-bar"):
            yield Button("☰ Menu", variant="primary", id="nav-menu")
            yield Label(PAGES["view-home"], id="nav-location")
            yield Button("▶ Continue", variant="success", id="top-continue")
            yield Button("⬆ Update", variant="warning", id="top-update", classes="hidden")
            yield Button("🎨", id="top-theme")
            yield Button("❓ Help", id="top-help")
        with ContentSwitcher(initial="view-home", id="pages"):
            with Horizontal(id="view-home", classes="view-pane"):
                with Horizontal(id="home-cols"):
                    with VerticalScroll(id="home-left"):
                        yield Static("", id="home-status")
                        with Container(id="home-buttons"):
                            yield Button("▶ Continue learning", variant="success", id="home-continue")
                            yield Button("📈 Progress", id="home-progress")
                            yield Button("🧩 Modules", id="home-modules")
                            yield Button("🖥 Lab VMs", id="home-vms")
                            yield Button("🏗 Lab Setup", id="home-setup")
                            yield Button("💿 OS Images", id="home-images")
                    with VerticalScroll(id="home-right"):
                        yield Markdown(HELP["view-home"], id="home-md")
            with Vertical(id="view-lesson", classes="view-pane"):
                yield Static("", id="lesson-head")
                with Horizontal(id="lesson-cols"):
                    with VerticalScroll(id="lesson-text"):
                        yield Static("", id="lesson-body")
                    with VerticalScroll(id="lesson-side"):
                        yield Static("", id="lesson-checks")
                        yield Static("", id="lesson-msg")
                with Horizontal(classes="toolbar"):
                    yield Button("◀", id="lesson-prev")
                    yield Button("▶", id="lesson-next")
                    yield Button("✔ Check now", variant="primary", id="lesson-check")
                    yield Button("💡 Hint", id="lesson-hint")
                    yield Button("🔑 Solution", id="lesson-solution")
                    yield Button("⏭ Skip", id="lesson-skip")
                    yield Button("💥 Break it!", variant="error", id="lesson-break")
                    yield Button("↩ Put it back", variant="warning", id="lesson-undo")
                with Horizontal(classes="toolbar"):
                    yield Button("🖥 Server terminal", variant="success", id="lesson-term-server")
                    yield Button("🖥 Client terminal", variant="success", id="lesson-term-client")
                    yield Button("📚 Module…", id="lesson-pick")
                    yield Button("🔧 Catch up…", id="lesson-catchup")
            with Vertical(id="view-progress", classes="view-pane"):
                yield Static("", id="prog-summary", classes="summary")
                yield DataTable(id="prog-table", cursor_type="row", zebra_stripes=True)
                with Horizontal(classes="toolbar"):
                    yield Button("▶ Continue there", variant="success", id="prog-continue")
                    yield Button("📖 Exercises", id="prog-exercises")
                    yield Button("↺ Start over…", variant="warning", id="prog-reset")
                    yield Button("🔄 Refresh", id="prog-refresh")
            with Vertical(id="view-modules", classes="view-pane"):
                yield Static("", id="mod-summary", classes="summary")
                yield DataTable(id="mod-table", cursor_type="row", zebra_stripes=True)
                with Horizontal(classes="toolbar"):
                    yield Button("➕ Install", variant="success", id="mod-install")
                    yield Button("⬆ Update", variant="primary", id="mod-update")
                    yield Button("🗑 Remove…", variant="error", id="mod-remove")
                    yield Button("📥 Install all", id="mod-install-all")
                    yield Button("📖 Details", id="mod-details")
                    yield Button("🔄 Refresh list", id="mod-refresh")
            with Vertical(id="view-vms", classes="view-pane"):
                yield Static("", id="vm-summary", classes="summary")
                yield DataTable(id="vm-table", cursor_type="row", zebra_stripes=True)
                with Horizontal(classes="toolbar"):
                    yield Button("▶ Start", variant="success", id="vm-start")
                    yield Button("⏹ Shut down", id="vm-shutdown")
                    yield Button("⚡ Force off", variant="error", id="vm-force-off")
                    yield Button("🔄 Reboot", id="vm-reboot")
                    yield Button("🖥 Log in", variant="primary", id="vm-login")
                    yield Button("📺 Screen", id="vm-screen")
                    yield Button("▶▶ Start both", id="vm-start-all")
                with Horizontal(classes="toolbar"):
                    yield Button("📸 Save point…", variant="primary", id="vm-snap")
                    yield Button("↩ Go back…", variant="warning", id="vm-revert")
                    yield Button("🗑 Delete save point…", id="vm-snap-delete")
                    yield Button("⚙ Memory & CPUs…", id="vm-resources")
                    yield Button("🧱 Rebuild…", variant="error", id="vm-rebuild")
                    yield Button("🔍 Details", id="vm-details")
                    yield Button("🔄 Refresh", id="vm-refresh")
            with Vertical(id="view-images", classes="view-pane"):
                yield Static("", id="img-summary", classes="summary")
                yield DataTable(id="img-table", cursor_type="row", zebra_stripes=True)
                with Horizontal(id="img-progress"):
                    yield ProgressBar(total=100, show_eta=False, id="img-bar")
                    yield Label("", id="img-msg")
                with Horizontal(classes="toolbar"):
                    yield Button("⬇ Download", variant="success", id="img-download")
                    yield Button("✔ Verify", variant="primary", id="img-verify")
                    yield Button("🔍 Newer ones?", id="img-newer")
                    yield Button("⏹ Stop", variant="warning", id="img-stop")
                    yield Button("🗑 Delete…", variant="error", id="img-delete")
                    yield Button("📁 Cache folder…", id="img-folder")
            with Vertical(id="view-setup", classes="view-pane"):
                with VerticalScroll(id="setup-scroll"):
                    yield Static("", id="setup-status")
                with Horizontal(classes="toolbar"):
                    yield Button("🏗 Set up the lab…", variant="primary", id="setup-form")
                    yield Button("▶ Build / Start the lab", variant="success", id="setup-up")
                    yield Button("🧹 Remove the lab…", variant="error", id="setup-down")
                    yield Button("📜 The lab's scripts", id="setup-scripts")
                    yield Button("🔄 Refresh", id="setup-refresh")
            with Vertical(id="view-updates", classes="view-pane"):
                with VerticalScroll(id="upd-scroll"):
                    yield Static("", id="upd-status")
                with Horizontal(classes="toolbar"):
                    yield Button("🔍 Check now", variant="primary", id="upd-check")
                    yield Button("⬆ Install the update", variant="success", id="upd-install")
                    yield Button("🔁 Restart the app", id="upd-restart")
        yield Footer()

    def on_mount(self) -> None:
        if self.cfg.get("theme") in self.available_themes:
            self.theme = self.cfg["theme"]
        for tid, cols in (("prog-table", ("#", "Module", "Status", "Exercises", "Left off at", "Last worked on")),
                          ("mod-table", ("#", "Module", "Time", "Status", "Your progress")),
                          ("vm-table", ("VM", "State", "Address", "Memory", "CPUs", "Save points")),
                          ("img-table", ("System", "In the cache", "Size", "Downloaded", "Checked", "Lab uses"))):
            self.query_one(f"#{tid}", DataTable).add_columns(*cols)
        self.query_one("#img-progress").display = False
        self.go("view-home")
        self.set_interval(6, self.lesson_tick)
        if not OFFLINE:
            self.bg_catalog()
            if time.time() - float(self.cfg.get("update_checked") or 0) > UPDATE_CHECK_INTERVAL:
                self.bg_update_check()
        if self.mod_problems:
            self.notify("Some module files couldn't be used:\n" + "\n".join(self.mod_problems), severity="warning",
                        timeout=15)

    # ----- navigation -----
    def go(self, view: str) -> None:
        self.view = view
        self.query_one("#pages", ContentSwitcher).current = view
        self.query_one("#nav-location", Label).update(PAGES.get(view, ""))
        fn = getattr(self, "refresh_" + view.removeprefix("view-"), None)
        if fn:
            fn()

    def action_go(self, view: str) -> None:
        self.go(view)

    def action_menu(self) -> None:
        items: list[tuple[str, str | None]] = []
        for head, views in MENU:
            items.append((head, None))
            items += [(PAGES[v], v) for v in views]
        items += [("", None), ("🚪 Quit", "quit")]

        def picked(v: str | None) -> None:
            if v == "quit":
                self.action_quit()
            elif v:
                self.go(v)
        self.push_screen(MenuModal(items, focus=self.view), picked)

    def action_help(self) -> None:
        self.push_screen(TextModal(f"❓ {PAGES.get(self.view, '')}", HELP.get(self.view, ""), markdown=True))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        fn = getattr(self, "do_" + bid.replace("-", "_"), None)
        if fn:
            fn()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        fn = getattr(self, "menu_" + (event.data_table.id or "").replace("-", "_"), None)
        if fn:
            fn()

    def do_nav_menu(self) -> None:
        self.action_menu()

    def do_top_help(self) -> None:
        self.action_help()

    def do_top_continue(self) -> None:
        self.continue_learning()

    def do_top_update(self) -> None:
        self.go("view-updates")

    def do_top_theme(self) -> None:
        names = sorted(self.available_themes)

        def picked(v: str | None) -> None:
            if v:
                self.theme = v
                self.cfg["theme"] = v
                save_cfg(self.cfg)
        self.push_screen(MenuModal([(n, n) for n in names], "🎨 Colours", focus=self.theme), picked)

    # ----- shared helpers -----
    def reload(self) -> None:
        self.cfg, self.prog = load_cfg(), load_progress()
        self.mod_problems = []
        self.mods = [for_lab(m, self.cfg) for m in load_modules(problems=self.mod_problems)]

    def result(self, title: str, ok: bool, text: str) -> None:
        self.push_screen(TextModal(("✅ " if ok else "⚠️ ") + title, text))

    def show_text(self, title: str, text: str, markdown: bool = False) -> None:
        self.push_screen(TextModal(title, text, markdown))

    def ask(self, title: str, text: str, ok: str, then, variant: str = "primary") -> None:
        """A yes/no question: then() runs on OK."""
        self.push_screen(TextModal(title, text, ok=ok, variant=variant), lambda yes: yes and then())

    def action_quit(self) -> None:
        self.leave()

    def leave(self, code: int = 0) -> None:
        """Quit (or restart, code 75). Work on the VMs can't be interrupted: say so before waiting for it."""
        self.img_stop.set()            # a download stops at once (its .part is kept)
        if self.lesson_busy:
            self.ask("Still running", f"The {self.lesson_busy} is still running on the VMs; it can't be stopped "
                     "halfway. The app closes as soon as it has finished.", "Close when done",
                     lambda: self.exit(return_code=code), "warning")
            return
        self.exit(return_code=code)

    def ask_agree(self, title: str, text: str, ok: str, then) -> None:
        """For anything that deletes something: 'I agree' must be typed."""
        self.push_screen(AgreeModal(title, text, ok), lambda yes: yes and then())

    def table_row(self, tid: str, items: list):
        t = self.query_one(f"#{tid}", DataTable)
        i = t.cursor_row
        return items[i] if t.row_count and 0 <= i < len(items) else None

    def run_in_terminal(self, cmds: list[list[str]], intro: str, cwd: str | None = None) -> bool:
        """Leave the app for a moment and run commands in this terminal (they may ask for the sudo password).
        True when all of them worked."""
        ok = True
        try:
            with self.suspend():
                print(f"\n\033[1m{intro}\033[0m\n")
                try:
                    for cmd in cmds:
                        print(f"$ {shlex.join(cmd)}", flush=True)
                        if subprocess.run(cmd, cwd=cwd).returncode != 0:
                            ok = False
                            print("\n\033[31mThat didn't work (see above).\033[0m")
                            break
                except KeyboardInterrupt:      # Ctrl+C in the terminal stops the command, not the app
                    ok = False
                    print("\n\033[31mStopped.\033[0m")
                try:
                    input("\nPress Enter to go back to learn-linux-101… ")
                except (EOFError, KeyboardInterrupt):
                    pass
        except Exception as e:  # no real terminal (e.g. the tests)
            self.result("Run it yourself", False, f"This couldn't be run here ({e}). In a terminal:\n\n" +
                        "\n".join(("cd " + shlex.quote(cwd) + "\n" if cwd else "") + shlex.join(c) for c in cmds))
            return False
        self.refresh()
        return ok

    def ssh_into(self, vm: str) -> None:
        """A terminal logged in to a VM: a new window when there's a desktop, else this terminal for a while."""
        d = lab_dir(self.cfg)
        if not (d / "id_lab").exists():
            self.result("Log in", False, "The lab isn't built yet: 🏗 Lab Setup › ▶ Build / Start the lab.")
            return
        cmd = ["bash", str(d / "lab-ssh.sh"), vm]
        if open_terminal(cmd, f"lab: {vm}"):
            self.notify(f"Opened a terminal logged in to {vm}. (Leave it with: exit)", timeout=6)
        else:
            self.run_in_terminal([cmd], f"Logging in to {vm} — type exit to come back to the app.", str(d))

    # ----- background: module catalog and app updates -----
    @work(thread=True, exclusive=True, group="catalog")
    def bg_catalog(self) -> None:
        cat, _where = fetch_catalog()
        if cat:
            self.call_from_thread(self._catalog_loaded, cat)

    def _catalog_loaded(self, cat: dict) -> None:
        self.catalog = cat
        if self.view in ("view-modules", "view-progress", "view-home"):
            self.go(self.view)

    @work(thread=True, exclusive=True, group="update")
    def bg_update_check(self) -> None:
        info = check_for_update()
        self.call_from_thread(self._update_checked, info)

    def _update_checked(self, info: dict) -> None:
        self.update_info = info
        if not info.get("error"):
            self.cfg["update_checked"] = time.time()
            save_cfg(self.cfg)
        self.query_one("#top-update", Button).set_class(not info.get("newer"), "hidden")
        if self.view == "view-updates":
            self.refresh_updates()

    # ----- 🏠 home -----
    def refresh_home(self) -> None:
        self.reload()
        self.query_one("#home-status", Static).update(self.home_text())
        self.home_vms()

    def home_text(self, vms: list[dict] | None = None) -> str:
        p, mods = self.prog, self.mods
        lines = [f"[b]learn-linux-101[/b]  [dim]v{APP_VERSION}[/dim]", ""]
        cur = next((m for m in mods if m["id"] == p["current"].get("module")), None)
        target = cur if cur and cur["id"] not in p["modules"] else next_module(mods, p)
        if not mods:
            lines += ["[b]👋 Welcome![/b] No lab modules are installed yet.",
                      "Start with [b]🧩 Modules[/b] › install module 1.", ""]
        elif target:
            s = module_stats(target, p)
            lines += [f"[b]▶ Next up:[/b] module {target['number']} — {esc(target['title'])}",
                      f"   {bar(s['done'], s['total'])} {s['done']}/{s['total']} exercises"
                      + (f" · left off at [i]{esc(s['left_off'])}[/i]" if s["status"] == "active" and s["left_off"]
                         else ""), ""]
        else:
            lines += ["[b]🎉 You've finished every installed module.[/b] More in 🧩 Modules.", ""]
        n_done = sum(m["id"] in p["modules"] for m in mods)
        total = max(len(self.catalog.get("modules", [])), len(mods))
        lines.append(f"📈 {n_done} of {len(mods)} installed module(s) done · {total} in the course")
        if not lab_built(self.cfg):
            lines.append("🏗 The lab isn't built yet — [b]🏗 Lab Setup[/b].")
        elif vms is None:
            lines.append("🖥 Lab VMs: [dim]checking…[/dim]")
        else:
            lines.append("🖥 Lab VMs: " + " · ".join(f"{v['vm']} {self.state_icon(v['state'])} {v['state']}"
                                                   for v in vms))
        cached = [IMAGES[i]["name"] for i in IMAGES if image_path(i, self.cfg).is_file()]
        lines.append("💿 Images in the cache: " + (", ".join(cached) if cached else "none yet"))
        if self.update_info.get("newer"):
            lines.append(f"⬆ [b]Version {self.update_info['latest']} is out[/b] — ⬆ Updates.")
        return "\n".join(lines)

    @staticmethod
    def state_icon(state: str) -> str:
        return {"running": "🟢", "shut off": "⚫", "paused": "⏸", "not built": "⬜"}.get(state, "🟡")

    @work(thread=True, exclusive=True, group="home-vms")
    def home_vms(self) -> None:
        if not lab_built(self.cfg):
            return
        vms = lab_vms(self.cfg)
        self.call_from_thread(lambda: self.view == "view-home" and
                              self.query_one("#home-status", Static).update(self.home_text(vms)))

    def do_home_continue(self) -> None:
        self.continue_learning()

    def do_home_progress(self) -> None:
        self.go("view-progress")

    def do_home_modules(self) -> None:
        self.go("view-modules")

    def do_home_vms(self) -> None:
        self.go("view-vms")

    def do_home_setup(self) -> None:
        self.go("view-setup")

    def do_home_images(self) -> None:
        self.go("view-images")

    # ----- ▶ lesson: the exercise you're on, checked every few seconds -----
    def continue_learning(self) -> None:
        """Open the lesson where the learner left off (or the next module)."""
        self.reload()
        if not self.mods:
            self.notify("Install a module first (start with module 1).", timeout=6)
            self.go("view-modules")
            return
        p = self.prog
        cur = next((m for m in self.mods if m["id"] == p["current"].get("module")), None)
        m = cur if cur and cur["id"] not in p["modules"] else next_module(self.mods, p)
        if m is None:
            self.notify("🎉 You've finished every installed module. Pick one to do again, or install more.", timeout=8)
            self.go("view-progress")
            return
        self.open_module(m)

    def open_module(self, m: dict, idx: int | None = None) -> None:
        p = self.prog
        if idx is None:
            s = module_stats(m, p)
            idx = next((i for i, e in enumerate(m["exercise"]) if e["id"] == s["left_off_id"]), None)
            if idx is None:
                idx = first_open(m, p) or 0
        self.lesson_mod, self.lesson_idx, self.lesson_results = m, idx, []
        self.lesson_hints = []
        t = p["touched"].get(m["id"], {})
        set_position(p, m, m["exercise"][idx])
        behind = self.modules_before(m)
        first_time = not t.get("asked_catchup")
        p["touched"][m["id"]]["asked_catchup"] = True
        save_progress(p)
        self.go("view-lesson")
        if behind and first_time and lab_built(self.cfg):
            names = ", ".join(str(e["number"]) for e in behind)
            self.ask("🔧 Catch up first?",
                     f"Module {m['number']} builds on module(s) {names}, which you haven't finished.\n\nA catch-up "
                     "sets the VMs up as if you had (it runs those modules' catch-up steps on the VMs — a few "
                     "minutes). Without it, some steps may not work.\n\n(Already did them some other way? Cancel. "
                     "🔧 Catch up… on this page does it later.)", "🔧 Catch up now", lambda: self.lesson_catchup(m))

    def modules_before(self, m: dict) -> list[dict]:
        """Catalog entries / installed modules before m that aren't finished."""
        seen = {x["id"]: {"id": x["id"], "number": x["number"]} for x in self.catalog.get("modules", [])}
        seen.update({x["id"]: {"id": x["id"], "number": x["number"]} for x in self.mods})
        return sorted((e for e in seen.values() if e["number"] < m["number"] and e["id"] not in self.prog["modules"]),
                      key=lambda e: e["number"])

    def lesson_ex(self) -> dict | None:
        m = self.lesson_mod
        return m["exercise"][self.lesson_idx] if m and 0 <= self.lesson_idx < len(m["exercise"]) else None

    def refresh_lesson(self) -> None:
        if self.lesson_mod is None:
            p = self.prog
            cur = next((m for m in self.mods if m["id"] == p["current"].get("module")), None)
            m = cur or next_module(self.mods, p)
            if m is not None:
                s = module_stats(m, p)
                self.lesson_mod = m
                self.lesson_idx = next((i for i, e in enumerate(m["exercise"]) if e["id"] == s["left_off_id"]),
                                       first_open(m, p) or 0)
        else:   # the module may have been updated or removed meanwhile
            m = next((x for x in self.mods if x["id"] == self.lesson_mod["id"]), None)
            self.lesson_mod = m
            if m:
                self.lesson_idx = min(self.lesson_idx, len(m["exercise"]) - 1)
        self.render_lesson()
        if self.lesson_mod and not self.lesson_results:
            self.lesson_tick(force=True)

    def render_lesson(self) -> None:
        m, e = self.lesson_mod, self.lesson_ex()
        head, body = self.query_one("#lesson-head", Static), self.query_one("#lesson-body", Static)
        for bid in ("lesson-prev", "lesson-next", "lesson-check", "lesson-hint", "lesson-solution", "lesson-skip",
                    "lesson-break", "lesson-undo", "lesson-catchup"):
            self.query_one(f"#{bid}", Button).disabled = e is None
        if m is None or e is None:
            head.update("[b]No lesson open[/b]")
            body.update(Text("No module is installed yet — 🧩 Modules (m › Modules) installs one.\n\n"
                             "Or, if they're all done: 📚 Module… picks one to do again."
                             if not self.mods else "Pick a module: 📚 Module…"))
            self.query_one("#lesson-checks", Static).update("")
            self.query_one("#lesson-msg", Static).update("")
            return
        p, key = self.prog, ex_key(m, e)
        done, broken = key in p["done"], key in p["broken"]
        s = module_stats(m, p)
        tag = "💥 Break-fix" if e.get("kind") == "breakfix" else f"Exercise {self.lesson_idx + 1}/{len(m['exercise'])}"
        head.update(f"[b]Module {m['number']}: {esc(m['title'])}[/b]   {bar(s['done'], s['total'], 16)} "
                    f"{s['done']}/{s['total']}" + ("   [green]✅ module done[/green]" if m["id"] in p["modules"] else ""))
        t = Text()
        t.append(f"{tag}: {e['title']}", style="bold")
        t.append("   ✅ done" if done else "", style="green")
        t.append(f"\n🖥 Do this on: {e.get('where', 'server')}", style="bold yellow")
        self.query_one("#lesson-term-server", Button).label = \
            f"🖥 {(extra_machine(e) or 'server').capitalize()} terminal"
        warn = system_warning(m, self.cfg)
        if warn:
            t.append(f"\n⚠ {warn}", style="yellow")
        note = vm_only_note(m, e, self.cfg)
        if note:
            t.append(f"\n📦 {note}", style="yellow")
        t.append("\n\n")
        if self.lesson_idx == 0 and not done:
            t.append(reflow(fill(m["intro"])) + "\n\n", style="italic")
        if e.get("intro"):
            t.append(reflow(fill(e["intro"])) + "\n\n")
        t.append(fill(e["steps"]).rstrip() + "\n")
        if done and e.get("done"):
            t.append("\n✔ " + reflow(fill(e["done"])) + "\n", style="green")
        if done and self.lesson_idx < len(m["exercise"]) - 1:
            t.append("\n✔ The checks pass. Finish any steps that are left, then ▶ Next.\n", style="bold green")
        body.update(t)
        if self.lesson_shown != (m["id"], self.lesson_idx):     # a new exercise: start at the top
            self.lesson_shown = (m["id"], self.lesson_idx)
            self.query_one("#lesson-text", VerticalScroll).scroll_home(animate=False)
        bf = e.get("kind") == "breakfix"
        self.query_one("#lesson-break", Button).display = bf and not broken and not done and not note
        self.query_one("#lesson-undo", Button).display = bf and broken
        self.query_one("#lesson-prev", Button).disabled = self.lesson_idx == 0
        self.query_one("#lesson-next", Button).disabled = self.lesson_idx >= len(m["exercise"]) - 1
        self.query_one("#lesson-skip", Button).disabled = done
        self.render_checks()

    def render_checks(self) -> None:
        m, e = self.lesson_mod, self.lesson_ex()
        if m is None or e is None:
            return
        key = ex_key(m, e)
        done, broken = key in self.prog["done"], key in self.prog["broken"]
        lines = ["[b]Checks[/b]"]
        if vm_only_note(m, e, self.cfg) and not done:
            lines.append("[dim]Not checked in the container lab — ⏭ Skip when you've read it.[/dim]")
        elif not e.get("check"):
            lines.append("[dim]No automatic check here — ⏭ Skip when you're done.[/dim]")
        elif e.get("kind") == "breakfix" and not broken and not done:
            lines.append("[dim]Press 💥 Break it! when you're ready: something on the VMs breaks, and these checks "
                         "tell you when it's fixed.[/dim]")
        else:
            res = {s: ok for ok, s in self.lesson_results}
            for c in e["check"]:
                says = fill(c["says"])
                ok = done or res.get(says)
                lines.append(("[green]✔[/green] " if ok else "[dim]·[/dim] ") + esc(says))
            if not done and self.lesson_watch is not None and self.lesson_watch.key == key:   # this exercise's
                for h in self.lesson_hints:
                    lines.append(f"[yellow]💡 {esc(h)}[/yellow]")
        self.query_one("#lesson-checks", Static).update("\n".join(lines))
        msg = []
        if self.lesson_busy:
            msg.append(f"[b]⏳ {self.lesson_busy.capitalize()} running on the VMs…[/b] "
                       f"{esc(getattr(self, 'lesson_busy_note', ''))}")
        elif not lab_built(self.cfg):
            msg.append("[yellow]The lab isn't built yet — 🏗 Lab Setup › ▶ Build / Start the lab.[/yellow]")
        elif self.lesson_reachable is False:
            msg.append(f"[yellow]{esc(self.lesson_down or START_VMS)}[/yellow]")
        elif self.lesson_checking:
            msg.append("[dim]Checking…[/dim]")
        elif self.lesson_last_check and e.get("check") and not done:
            msg.append(f"[dim]Checked {time.strftime('%H:%M:%S', time.localtime(self.lesson_last_check))} — again "
                       "every few seconds.[/dim]")
        if broken:
            msg.append("[red]💥 Broken — find out what's wrong and fix it.[/red] (↩ Put it back gives up.)")
        msg.append("\nWork in a terminal logged in to the VM: 🖥 Server terminal / 🖥 Client terminal.")
        self.query_one("#lesson-msg", Static).update("\n".join(msg))

    def lesson_tick(self, force: bool = False) -> None:
        """Every few seconds while the lesson is showing: check the exercise on the VMs."""
        m, e = self.lesson_mod, self.lesson_ex()
        if self.view != "view-lesson" or m is None or e is None or self.lesson_checking or not e.get("check") \
                or self.lesson_busy:
            return
        key = ex_key(m, e)
        if key in self.prog["done"] or not lab_built(self.cfg) or vm_only_note(m, e, self.cfg):
            return
        if e.get("kind") == "breakfix" and key not in self.prog["broken"]:
            return       # before it's broken, the checks pass anyway
        if not force and time.time() - self.lesson_last_check < 5:
            return
        self.lesson_checking = True
        self.lesson_check_worker(m, self.lesson_idx, e)

    @work(thread=True, exclusive=True, group="lesson-check")
    def lesson_check_worker(self, m: dict, idx: int, e: dict) -> None:
        results, unreachable = [], False
        for c in e["check"]:
            rc, _out = run_on(c["vm"], c["run"], self.cfg, timeout=40)
            unreachable = unreachable or rc in (124, 255)
            results.append((rc == 0, fill(c["says"])))
        hints, down = [], ""
        if unreachable:       # off, or running but locked out (a firewall, sshd): say which
            try:
                down = not_answering(e, START_VMS_HOW)
            except Exception:
                down = ""
        elif not all(ok for ok, _s in results):      # 👀 hints only while it's still open
            watch = self.lesson_watch
            if watch is None or watch.key != ex_key(m, e):
                watch = self.lesson_watch = LessonWatch(ex_key(m, e))
            try:
                watch.poll(e, lambda vm, s, t: run_on(vm, s, self.cfg, timeout=t))
                hints = watch.hints(e, results)
            except Exception:     # a hint is never worth breaking the lesson for
                hints = []
        self.call_from_thread(self.lesson_checked, m, idx, results, unreachable, hints, down)

    def lesson_checked(self, m: dict, idx: int, results: list, unreachable: bool, hints: list | None = None,
                       down: str = "") -> None:
        self.lesson_checking = False
        self.lesson_down = down
        self.lesson_hints = hints or []
        self.lesson_last_check = time.time()
        self.lesson_reachable = not unreachable
        if self.lesson_mod is None or self.lesson_mod["id"] != m["id"] or self.lesson_idx != idx:
            return
        e = m["exercise"][idx]
        if self.lesson_busy or (e.get("kind") == "breakfix" and ex_key(m, e) not in self.prog["broken"]):
            return       # a break/undo ran meanwhile: these results are about a state that's gone
        self.lesson_results = results
        if results and all(ok for ok, _s in results) and ex_key(m, e) not in self.prog["done"]:
            self.exercise_done(m, idx)
            return
        self.render_checks()

    def exercise_done(self, m: dict, idx: int, advance: bool = False) -> None:
        """Tick it off. The lesson stays on it (the checks can pass before the last steps are done) unless
        advance (⏭ Skip): the learner moves on with ▶ Next when they've finished."""
        e = m["exercise"][idx]
        finished = mark_done(self.prog, m, e)
        save_progress(self.prog)
        self.notify(f"⏭ {e['title']} — skipped." if advance else
                    f"✔ {e['title']} — the checks pass!\nFinish any steps that are left, then ▶ Next.", timeout=10)
        if finished:
            self.render_lesson()
            self.module_finished(m)
            return
        nxt = first_open(m, self.prog) if advance else None
        if nxt is not None:
            self.lesson_idx, self.lesson_results = nxt, []
            set_position(self.prog, m, m["exercise"][nxt])
            save_progress(self.prog)
        self.render_lesson()

    def module_finished(self, m: dict) -> None:
        nxt = next_module(self.mods, self.prog)
        later = [e for e in self.catalog.get("modules", []) if e["number"] > m["number"]
                 and not any(x["id"] == e["id"] for x in self.mods)]
        text = f"Module {m['number']}: {m['title']} — done! 🎉\n\n" + fill(m.get("summary", "")).strip()
        if nxt:
            self.ask("🎉 Module done", text, f"▶ Module {nxt['number']}", lambda: self.open_module(nxt), "success")
        elif later:
            self.ask("🎉 Module done", text + f"\n\nModule {later[0]['number']} isn't installed yet.",
                     "🧩 Install the next module", lambda: self.go("view-modules"), "success")
        else:
            self.show_text("🎉 Module done", text)

    # ----- the buttons -----
    def _lesson_move(self, step: int) -> None:
        m = self.lesson_mod
        if m is None:
            return
        self.lesson_idx = max(0, min(len(m["exercise"]) - 1, self.lesson_idx + step))
        self.lesson_results = []
        set_position(self.prog, m, m["exercise"][self.lesson_idx])
        save_progress(self.prog)
        self.render_lesson()
        self.lesson_tick(force=True)

    def do_lesson_prev(self) -> None:
        self._lesson_move(-1)

    def do_lesson_next(self) -> None:
        self._lesson_move(1)

    def do_lesson_check(self) -> None:
        e = self.lesson_ex()
        if e is None:
            return
        if not e.get("check"):
            self.notify("This exercise has no automatic check — ⏭ Skip marks it done.", timeout=6)
        elif e.get("kind") == "breakfix" and ex_key(self.lesson_mod, e) not in self.prog["broken"]:
            self.notify("Press 💥 Break it! first.", timeout=5)
        elif not lab_built(self.cfg):
            self.notify("The lab isn't built yet — 🏗 Lab Setup.", severity="warning", timeout=6)
        elif self.lesson_checking:
            self.notify("Already checking…", timeout=3)
        else:
            self.lesson_tick(force=True)
            self.render_checks()

    def do_lesson_hint(self) -> None:
        e = self.lesson_ex()
        if e:
            self.show_text("💡 Hint", fill(e.get("hint") or "No hint for this one — read the steps again, slowly."))

    def do_lesson_solution(self) -> None:
        e = self.lesson_ex()
        if e:
            self.ask("🔑 Show a solution?", "Try it yourself first — it sticks much better than reading the answer.",
                     "Show it", lambda: self.show_text("🔑 Solution", fill(e.get("solution") or
                                                                         "(No solution written for this one.)")))

    def lesson_is_busy(self) -> bool:
        if self.lesson_busy:
            self.notify(f"Wait — the {self.lesson_busy} is still running on the VMs.", severity="warning", timeout=5)
        return bool(self.lesson_busy)

    def do_lesson_skip(self) -> None:
        m, e = self.lesson_mod, self.lesson_ex()
        if m is None or e is None or self.lesson_is_busy():
            return
        if ex_key(m, e) in self.prog["broken"]:
            self.notify("It's 💥 broken on the VMs right now: fix it, or ↩ Put it back first — skipping would leave "
                        "the VMs broken.", severity="warning", timeout=8)
            return
        if e.get("check") and not vm_only_note(m, e, self.cfg):
            self.ask("⏭ Skip this exercise?", "It's marked done without being checked. Later exercises may "
                     "depend on what it sets up (🔧 Catch up… can do that for you).", "⏭ Skip it",
                     lambda: self.exercise_done(m, self.lesson_idx, advance=True), "warning")
        else:
            self.exercise_done(m, self.lesson_idx, advance=True)

    def do_lesson_break(self) -> None:
        m, e = self.lesson_mod, self.lesson_ex()
        if m is None or e is None or not e.get("break") or self.lesson_is_busy() or vm_only_note(m, e, self.cfg):
            return
        if not lab_built(self.cfg):
            self.notify("The lab isn't built yet — 🏗 Lab Setup.", severity="warning")
            return
        self.ask("💥 Ready?", f"{fill(e.get('intro', '')).strip()}\n\nSomething on the VMs will be broken on purpose. "
                 "Then find out what's wrong and fix it; the checks tell you when it's fixed.", "💥 Break it!",
                 lambda: self.lesson_run_fault(m, e, "break"), "error")

    def do_lesson_undo(self) -> None:
        m, e = self.lesson_mod, self.lesson_ex()
        if m and e and e.get("undo") and not self.lesson_is_busy():
            self.ask("↩ Put it back?", "Undoes the damage without you fixing it. The exercise isn't marked done "
                     "— try it again some time.", "↩ Put it back", lambda: self.lesson_run_fault(m, e, "undo"))

    def lesson_run_fault(self, m: dict, e: dict, what: str) -> None:
        if self.lesson_is_busy():
            return
        self.lesson_busy, self.lesson_busy_note, self.lesson_results = what, "", []
        self.render_checks()
        self.lesson_fault_worker(m, e, what)

    @work(thread=True, exclusive=True, group="lesson-fault", exit_on_error=False)
    def lesson_fault_worker(self, m: dict, e: dict, what: str) -> None:
        errors, done_on = [], []
        try:
            for vm in module_vms(m):
                if (e.get(what) or {}).get(vm):
                    rc, out = run_on(vm, e[what][vm], self.cfg, timeout=120)
                    if rc != 0:
                        errors.append(f"{vm}: {out[-400:] or rc}")
                        break
                    done_on.append(vm)
            if what == "break" and errors and done_on:      # half broken: put back what did break
                for vm in done_on:
                    run_on(vm, (e.get("undo") or {}).get(vm, "true"), self.cfg, timeout=120)
        except Exception as ex:                             # never leave the lesson stuck as "busy"
            errors.append(str(ex))
        self.call_from_thread(self.lesson_fault_done, m, e, what, errors)

    def lesson_fault_done(self, m: dict, e: dict, what: str, errors: list[str]) -> None:
        key = ex_key(m, e)
        self.lesson_busy = ""
        if errors:
            self.render_checks()
            self.result("💥" if what == "break" else "↩", False, "That didn't work on the VMs (are they running?):\n\n"
                        + "\n".join(errors))
            return
        if what == "break":
            self.prog["broken"][key] = time.time()
            self.notify("💥 Done. Now find out what's wrong and fix it.", timeout=8)
        else:
            self.prog["broken"].pop(key, None)
            self.notify("↩ Put back as it was.", timeout=6)
        save_progress(self.prog)
        self.lesson_results = []
        self.render_lesson()

    def do_lesson_term_server(self) -> None:
        self.ssh_into(extra_machine(self.lesson_ex()) or "server")   # Module 12: the rocky machine instead

    def do_lesson_term_client(self) -> None:
        self.ssh_into("client")

    def do_lesson_pick(self) -> None:
        self.reload()
        items: list[tuple[str, str | None]] = []
        for m in self.mods:
            s = module_stats(m, self.prog)
            mark = {"done": "✅", "active": "▶", "new": "⬜"}[s["status"]]
            items.append((f"{mark} {m['number']}. {m['title']}  ({s['done']}/{s['total']})", m["id"]))
        items += [("", None), ("🧩 Install more modules…", "@modules")]

        def picked(v: str | None) -> None:
            if v == "@modules":
                self.go("view-modules")
            elif v:
                m = next(x for x in self.mods if x["id"] == v)
                self.open_module(m)
        self.push_screen(MenuModal(items, "📚 Which module?", focus=(self.lesson_mod or {}).get("id")), picked)

    def do_lesson_catchup(self) -> None:
        m = self.lesson_mod
        if m is None:
            return
        if not lab_built(self.cfg):
            self.notify("The lab isn't built yet — 🏗 Lab Setup.", severity="warning")
            return
        if self.lesson_is_busy():
            return
        before_ids = {e["id"] for e in self.catalog.get("modules", []) if e["number"] < m["number"]} | \
            {x["id"] for x in self.mods if x["number"] < m["number"]}
        if not before_ids:
            self.notify(f"Module {m['number']} doesn't build on earlier modules — nothing to catch up.", timeout=6)
            return
        self.ask("🔧 Catch up the VMs?", f"Sets the VMs up as if you'd done every module before {m['number']} (it "
                 "runs their catch-up steps — safe to run again, a few minutes). What you've done in those "
                 "modules on the VMs is kept or redone; your ticks aren't changed.", "🔧 Catch up",
                 lambda: self.lesson_catchup(m))

    def lesson_catchup(self, m: dict) -> None:
        if self.lesson_is_busy():
            return
        self.lesson_busy, self.lesson_busy_note = "catch-up", ""
        self.render_checks()
        self.lesson_catchup_worker(m)

    @work(thread=True, exclusive=True, group="lesson-catchup", exit_on_error=False)
    def lesson_catchup_worker(self, m: dict) -> None:
        def say(text: str) -> None:
            def show() -> None:
                self.lesson_busy_note = text
                self.render_checks()
            self.call_from_thread(show)
        try:
            need, missing = modules_for_catchup(m, self.mods, self.catalog)
            if missing:
                ok, msg = False, ("Couldn't read " + ", ".join(missing) +
                                  " (no internet?). Install those modules first, then try again.")
            else:
                ok, msg = catch_up(need, self.cfg, say)
        except Exception as ex:                             # never leave the lesson stuck as "busy"
            ok, msg = False, f"The catch-up stopped: {ex}"
        self.call_from_thread(self.lesson_catchup_done, ok, msg)

    def lesson_catchup_done(self, ok: bool, msg: str) -> None:
        self.lesson_busy = ""
        self.result("🔧 Catch-up", ok, "The VMs are caught up." if ok else msg)
        self.render_checks()

    # ----- 📈 progress: every module, how far, where you left off -----
    def progress_rows(self) -> list[dict]:
        installed = {m["id"]: m for m in self.mods}
        rows = []
        for e in self.catalog.get("modules", []):
            if e["id"] not in installed:
                rows.append({"number": e["number"], "title": e["title"], "mod": None, "entry": e,
                             "total": e.get("exercises", 0)})
        rows += [{"number": m["number"], "title": m["title"], "mod": m, "entry": None, "total": len(m["exercise"])}
                 for m in self.mods]
        return sorted(rows, key=lambda r: r["number"])

    def refresh_progress(self) -> None:
        self.reload()
        p, t = self.prog, self.query_one("#prog-table", DataTable)
        self.prog_items = self.progress_rows()
        t.clear()
        ex_done = ex_total = 0
        for r in self.prog_items:
            m = r["mod"]
            if m is None:
                done = sum(k.startswith(r["entry"]["id"] + "/") for k in p["done"])
                status = "✅ done (not installed)" if r["entry"]["id"] in p["modules"] else "📦 not installed"
                left, last = "", p["touched"].get(r["entry"]["id"], {}).get("last")
            else:
                s = module_stats(m, p)
                done, left, last = s["done"], s["left_off"] if s["status"] == "active" else "", s["last"]
                status = {"done": "✅ done", "active": "▶ in progress", "new": "⬜ not started"}[s["status"]]
                if any(k.startswith(m["id"] + "/") for k in p["broken"]):
                    status += " 💥"
            ex_done += done
            ex_total += r["total"]
            t.add_row(str(r["number"]), esc(short(r["title"], 50)), status,
                      f"{bar(done, r['total'])} {done}/{r['total']}" if r["total"] else "—", esc(short(left, 40)), when(last))
        n = len(self.prog_items)
        finished = sum(1 for r in self.prog_items if (r["mod"] or r["entry"])["id"] in p["modules"])
        pct = round(100 * ex_done / ex_total) if ex_total else 0
        cur = next((m for m in self.mods if m["id"] == p["current"].get("module")), None)
        where = ""
        if cur:
            s = module_stats(cur, p)
            where = (f"\nYou left off in module {cur['number']} — {esc(cur['title'])}"
                     + (f", at [i]{esc(s['left_off'])}[/i]" if s["left_off"] else "") + f" ({when(s['last'])}).")
        self.query_one("#prog-summary", Static).update(
            f"[b]{finished} of {n} module(s) done[/b] · {ex_done}/{ex_total} exercises ({pct}%)   "
            f"{bar(ex_done, ex_total, 24)}{where}\n[dim]Enter on a module for what you can do with it.[/dim]")

    def prog_selected(self) -> dict | None:
        return self.table_row("prog-table", getattr(self, "prog_items", []))

    def menu_prog_table(self) -> None:
        r = self.prog_selected()
        if not r:
            return
        if r["mod"] is None:
            self.push_screen(MenuModal([("🧩 Install it (🧩 Modules)", "install")],
                                       f"Module {r['number']}: {r['title']}"),
                             lambda v: v and self.go("view-modules"))
            return
        acts = {"go": self.do_prog_continue, "list": self.do_prog_exercises, "reset": self.do_prog_reset,
                "done": lambda: self.prog_mark_done(r["mod"])}
        self.push_screen(MenuModal([("▶ Continue there", "go"), ("📖 Its exercises", "list"),
                                    ("↺ Start it over…", "reset"), ("✅ Mark it all done…", "done")],
                                   f"Module {r['number']}: {r['title']}"), lambda v: v and acts[v]())

    def do_prog_continue(self) -> None:
        r = self.prog_selected()
        if not r:
            return
        if r["mod"] is None:
            self.notify("Install it first (🧩 Modules).", timeout=5)
            return
        self.open_module(r["mod"])

    def do_prog_exercises(self) -> None:
        r = self.prog_selected()
        if not r or r["mod"] is None:
            return
        m, p = r["mod"], self.prog
        s = module_stats(m, p)
        lines = [f"Module {m['number']}: {m['title']}   ({s['done']}/{s['total']} done)", ""]
        for i, e in enumerate(m["exercise"]):
            k = ex_key(m, e)
            mark = "✅" if k in p["done"] else ("👉" if e["id"] == s["left_off_id"] else "⬜")
            lines.append(f" {mark} {i + 1}. {e['title']}" + ("   💥 broken right now" if k in p["broken"] else ""))
        self.show_text("📖 Exercises", "\n".join(lines))

    def do_prog_reset(self) -> None:
        r = self.prog_selected()
        if not r:
            return
        mid = (r["mod"] or r["entry"])["id"]

        def go() -> None:
            reset_module(self.prog, mid)
            save_progress(self.prog)
            if self.lesson_mod and self.lesson_mod["id"] == mid:
                self.lesson_mod = None
            self.refresh_progress()
            self.notify(f"Module {r['number']} starts over.", timeout=5)
        self.ask_agree("↺ Start it over?", f"Forgets which exercises of module {r['number']} you've done, so it starts "
                 "from the beginning. The VMs aren't changed.", "↺ Start over", go)

    def prog_mark_done(self, m: dict) -> None:
        def go() -> None:
            for e in m["exercise"]:
                mark_done(self.prog, m, e)
            save_progress(self.prog)
            self.refresh_progress()
        self.ask("✅ Mark it all done?", f"Every exercise of module {m['number']} is ticked off (e.g. you know this "
                 "already). Before the next module, 🔧 Catch up… sets the VMs up as if you'd done it.", "✅ Mark done",
                 go)

    def do_prog_refresh(self) -> None:
        self.refresh_progress()

    # ----- 🧩 modules: install, update and remove them one by one -----
    MOD_STATE = {"installed": "✅ installed", "update": "⬆ update", "available": "📦 available",
                 "local": "✏️ local"}

    def refresh_modules(self) -> None:
        self.reload()
        t = self.query_one("#mod-table", DataTable)
        self.mod_items = module_rows(self.mods, self.catalog, self.prog)
        t.clear()
        for r in self.mod_items:
            done = sum(k.startswith(r["id"] + "/") for k in self.prog["done"])
            total = len(r["mod"]["exercise"]) if r["mod"] else (r["entry"] or {}).get("exercises", 0)
            prog = "✅ done" if r["id"] in self.prog["modules"] else (f"{done}/{total}" if done else "—")
            t.add_row(str(r["number"]), esc(short(r["title"], 64)), r["time"], self.MOD_STATE[r["state"]], prog)
        n = {k: sum(r["state"] == k for r in self.mod_items) for k in self.MOD_STATE}
        at = self.catalog.get("_at")
        src = f"list from GitHub, {when(at)}" if at else "list that came with this copy (GitHub not asked yet)"
        self.query_one("#mod-summary", Static).update(
            f"[b]{n['installed'] + n['update'] + n['local']} installed[/b] · {n['available']} more available"
            + (f" · [yellow]{n['update']} update(s)[/yellow]" if n["update"] else "") + f"   [dim]({src})[/dim]\n"
            "[dim]Enter on a module for what you can do with it. Removing one keeps your progress.[/dim]")

    def mod_selected(self) -> dict | None:
        return self.table_row("mod-table", getattr(self, "mod_items", []))

    def menu_mod_table(self) -> None:
        r = self.mod_selected()
        if not r:
            return
        acts = []
        if r["state"] == "available":
            acts.append(("➕ Install", "install"))
        if r["state"] == "update":
            acts.append(("⬆ Update to the newer version", "update"))
        if r["mod"]:
            acts += [("▶ Start / continue it", "go"), ("🗑 Remove…", "remove")]
        acts.append(("📖 Details", "details"))
        fns = {"install": self.do_mod_install, "update": self.do_mod_update, "remove": self.do_mod_remove,
               "details": self.do_mod_details, "go": lambda: self.open_module(r["mod"])}
        self.push_screen(MenuModal(acts, f"Module {r['number']}: {r['title']}"), lambda v: v and fns[v]())

    def do_mod_install(self) -> None:
        r = self.mod_selected()
        if not r:
            return
        if r["state"] != "available":
            self.notify("It's installed already." + (" ⬆ Update gets the newer version." if r["state"] == "update"
                                                    else ""), timeout=5)
            return
        self.mod_install_worker([r["entry"]])

    def do_mod_update(self) -> None:
        r = self.mod_selected()
        if not r:
            return
        if r["state"] != "update":
            self.notify("No newer version of this one." if r["mod"] else "Install it first.", timeout=5)
            return
        self.mod_install_worker([r["entry"]])

    def do_mod_install_all(self) -> None:
        todo = [r["entry"] for r in getattr(self, "mod_items", []) if r["state"] in ("available", "update")]
        if not todo:
            self.notify("Every module is installed and up to date.", timeout=5)
            return
        self.mod_install_worker(todo)

    @work(thread=True, exclusive=True, group="modules", exit_on_error=False)
    def mod_install_worker(self, entries: list[dict]) -> None:
        self.call_from_thread(self.notify, f"Installing {len(entries)} module(s)…", timeout=4)
        msgs, all_ok = [], True
        for e in entries:
            try:
                ok, msg = install_module(e)
            except Exception as ex:               # one bad entry mustn't take the app down
                ok, msg = False, f"{e.get('file', '?')}: {ex}"
            all_ok = all_ok and ok
            msgs.append(("✔ " if ok else "✘ ") + msg)
        self.call_from_thread(self._mod_installed, all_ok, msgs)

    def _mod_installed(self, ok: bool, msgs: list[str]) -> None:
        self.refresh_modules()
        if ok and len(msgs) == 1:
            self.notify(msgs[0], timeout=6)
        else:
            self.result("🧩 Modules", ok, "\n".join(msgs))

    def do_mod_remove(self) -> None:
        r = self.mod_selected()
        if not r or not r["mod"]:
            self.notify("That module isn't installed.", timeout=4)
            return
        m = r["mod"]

        def go() -> None:
            ok, msg = remove_module(m)
            if ok and self.lesson_mod and self.lesson_mod["id"] == m["id"]:
                self.lesson_mod = None
            self.refresh_modules()
            self.notify(msg, severity="information" if ok else "error", timeout=8)
        local = r["state"] == "local"
        self.ask_agree("🗑 Remove the module?", f"Module {m['number']}: {m['title']}\n\nIts file is deleted:\n  {m['_file']}"
                 "\n\nYour progress in it is kept (install it again to carry on). The VMs aren't changed."
                 + ("\n\n⚠ This one isn't in the catalog (a module you're writing?) — it can't be installed again "
                    "from here. Keep a copy if you need it." if local else ""), "🗑 Remove", go)

    def do_mod_details(self) -> None:
        r = self.mod_selected()
        if not r:
            return
        e, m = r["entry"] or {}, r["mod"]
        lines = [f"Module {r['number']}: {r['title']}", f"Time: {r['time'] or '?'}   ·   "
                 f"{self.MOD_STATE[r['state']]}", ""]
        if m:
            lines += [fill(m["intro"]).strip(), "", "Exercises:"]
            lines += [f"  {i + 1}. {x['title']}" + ("  (break-fix)" if x.get("kind") == "breakfix" else "")
                      for i, x in enumerate(m["exercise"])]
            lines += ["", f"File: {m['_file']}"]
        else:
            lines += [e.get("about", ""), "", f"{e.get('exercises', '?')} exercises. Install it to see them."]
        systems = module_systems(m) if m else (e.get("systems") or DEFAULT_SYSTEMS)
        lines.append("Written for: " + ", ".join(IMAGES.get(s, {}).get("name", s) for s in systems))
        if e.get("requires"):
            lines.append(f"Needs learn-linux-101 {e['requires']} or newer.")
        self.show_text("📖 Module details", "\n".join(lines))

    def do_mod_refresh(self) -> None:
        self.query_one("#mod-summary", Static).update("[dim]Asking GitHub for the list of modules…[/dim]")
        self.mod_refresh_worker()

    @work(thread=True, exclusive=True, group="catalog")
    def mod_refresh_worker(self) -> None:
        cat, where = fetch_catalog()
        self.call_from_thread(self._mod_refreshed, cat, where)

    def _mod_refreshed(self, cat: dict | None, where: str) -> None:
        if cat:
            self.catalog = cat
        self.refresh_modules()
        if where != "GitHub":
            self.notify(where, severity="warning", timeout=10)

    # ----- 🖥 lab VMs: only ll-server and ll-client -----
    def refresh_vms(self) -> None:
        self.reload()
        self.query_one("#vm-summary", Static).update("[dim]Asking libvirt…[/dim]")
        self.vm_worker()

    @work(thread=True, exclusive=True, group="vms")
    def vm_worker(self) -> None:
        rows, net = lab_vms(self.cfg), network_state(self.cfg)
        self.call_from_thread(self._vm_show, rows, net)

    def _vm_show(self, rows: list[dict], net: str) -> None:
        self.vm_rows = rows
        t = self.query_one("#vm-table", DataTable)
        t.clear()
        for r in rows:
            t.add_row(r["name"], f"{self.state_icon(r['state'])} {r['state']}", r["ip"] if r["exists"] else "—",
                      f"{r['mem_mb']} MB" if r["mem_mb"] else "—", str(r["vcpus"] or "—"),
                      ", ".join(r["snapshots"]) or "—")
        ct = lab_kind(self.cfg) == "container"
        if not shutil.which("podman" if ct else "virsh"):
            msg = (f"[yellow]{'podman' if ct else 'libvirt'} isn't installed here.[/yellow] 🏗 Lab Setup says what "
                   "to install.")
        elif not any(r["exists"] for r in rows):
            msg = f"The lab's {'containers' if ct else 'VMs'} aren't built yet — 🏗 Lab Setup › ▶ Build / Start the lab."
        elif ct:
            msg = (f"Lab network {NET_NAME}: {net} · system: {IMAGES.get(self.cfg.get('image', DEFAULT_IMAGE), {}).get('name', '?')} "
                   "· two containers (rootless podman)\n"
                   "[dim]Only the lab's own containers are shown and changed. Enter on one for everything you can "
                   "do.[/dim]")
        else:
            kind = {"zvol": "ZFS zvols", "btrfs": "a Btrfs subvolume", "dir": "a folder"}.get(
                self.cfg.get("store_kind", ""), "?")
            msg = (f"Lab network {NET_NAME}: {net} · system: {IMAGES.get(self.cfg.get('image', DEFAULT_IMAGE), {}).get('name', '?')} "
                   f"· disks in {kind} ({esc(self.cfg.get('store', '?'))})\n"
                   "[dim]Only the lab's own VMs are shown and changed. Enter on a VM for everything you can do.[/dim]")
        self.query_one("#vm-summary", Static).update(msg)

    def vm_selected(self, need_built: bool = True) -> dict | None:
        r = self.table_row("vm-table", self.vm_rows)
        if r is None:
            self.notify("Pick a VM in the list first.", timeout=4)
        elif need_built and not r["exists"]:
            self.notify(f"{r['name']} isn't built yet — 🏗 Lab Setup.", timeout=5)
            return None
        return r

    def menu_vm_table(self) -> None:
        r = self.vm_selected(need_built=False)    # a VM that isn't built still needs 🧱 Rebuild and 🔍 Details
        if not r:
            return
        items = [("▶ Start", "vm-start"), ("⏹ Shut down", "vm-shutdown"), ("⚡ Force off", "vm-force-off"),
                 ("🔄 Reboot", "vm-reboot"), ("🖥 Log in", "vm-login"), ("📺 Screen", "vm-screen"),
                 ("📸 Make a save point…", "vm-snap"), ("↩ Go back to a save point…", "vm-revert"),
                 ("🗑 Delete a save point…", "vm-snap-delete"), ("⚙ Memory & CPUs…", "vm-resources"),
                 ("🧱 Rebuild…", "vm-rebuild"), ("🔍 Details", "vm-details")]
        self.push_screen(MenuModal(items, f"🖥 {r['name']} ({r['state']})"),
                         lambda v: v and getattr(self, "do_" + v.replace("-", "_"))())

    def _vm_act(self, action: str) -> None:
        r = self.vm_selected()
        if r:
            self.vm_action_worker(r["vm"], action)

    @work(thread=True, group="vm-action")
    def vm_action_worker(self, vm: str, action: str) -> None:
        ok, msg = vm_action(vm, action, self.cfg)
        self.call_from_thread(self.notify, f"{dom(vm)}: {msg}" if not ok else
                              f"{dom(vm)}: " + {"start": "starting", "shutdown": "shutting down",
                                                "force-off": "switched off", "reboot": "rebooting"}[action],
                              severity="information" if ok else "error", timeout=6)
        time.sleep(2)
        self.call_from_thread(self.refresh_vms)

    def do_vm_start(self) -> None:
        self._vm_act("start")

    def do_vm_shutdown(self) -> None:
        self._vm_act("shutdown")

    def do_vm_force_off(self) -> None:
        r = self.vm_selected()
        if r:
            self.ask("⚡ Force off?", f"Like pulling the plug of {r['name']}: anything not saved in it is lost. Use "
                     "⏹ Shut down unless it hangs.", "⚡ Force off", lambda: self.vm_action_worker(r["vm"], "force-off"),
                     "error")

    def do_vm_reboot(self) -> None:
        self._vm_act("reboot")

    def do_vm_start_all(self) -> None:
        if not lab_built(self.cfg):
            self.notify("The lab isn't built yet — 🏗 Lab Setup.", timeout=5)
            return
        self.vm_start_all_worker()

    @work(thread=True, group="vm-action")
    def vm_start_all_worker(self) -> None:
        virsh("net-start", NET_NAME)
        out = [f"{dom(vm)}: {vm_action(vm, 'start', self.cfg)[1]}" for vm in VMS]
        self.call_from_thread(self.notify, "\n".join(out), timeout=6)
        time.sleep(2)
        self.call_from_thread(self.refresh_vms)

    def do_vm_login(self) -> None:
        r = self.vm_selected()
        if r:
            self.ssh_into(r["vm"])

    def do_vm_screen(self) -> None:
        r = self.vm_selected()
        if r and lab_kind(self.cfg) == "container":
            self.result("📺 Screen", False, "A container has no screen. When SSH doesn't let you in (a firewall rule, "
                        f"sshd stopped), this gets you a root shell inside it anyway (lab-podman.sh is podman with the "
                        f"lab's own storage):\n\n  {lab_dir(self.cfg)}/lab-podman.sh exec -it {r['name']} bash\n\n"
                        "(Leave it with exit.)")
        elif r and not open_screen(r["vm"]):
            self.result("📺 Screen", False, "virt-viewer isn't installed, or there's no desktop here. Other ways to "
                        f"see its screen:\n\n  virt-manager  (double-click {r['name']})\n  virsh -c qemu:///system "
                        f"console {r['name']}   (a text console; leave it with Ctrl+])\n\nInstall virt-viewer:  sudo "
                        "apt install virt-viewer")

    # ----- save points -----
    def do_vm_snap(self) -> None:
        r = self.vm_selected()
        if not r:
            return
        default = datetime.now().strftime("before-%m%d-%H%M")
        zfs = self.cfg.get("store_kind") == "zvol"

        def go(v: dict | None) -> None:
            if not v:
                return
            vms = [x["vm"] for x in self.vm_rows if x["exists"]] if v["which"] == "both" else [r["vm"]]
            if zfs:
                cmds = [c for vm in vms for c in save_point_cmds(vm, v["name"], self.cfg, "create")]
                self.run_in_terminal(cmds, "📸 Making the save point (ZFS snapshots — needs sudo):")
                self.refresh_vms()
            else:
                self.vm_snap_worker(vms, v["name"], "create")
        self.push_screen(FormModal("📸 Make a save point", [
            {"kind": "note", "value": "A save point is a snapshot: everything on the VM right now, to come back to "
                                      "with ↩ Go back. Make one before something risky."
                                      + ("\n[dim]This lab's disks are ZFS zvols: these are ZFS snapshots (they need "
                                         "sudo).[/dim]" if zfs else "\n[dim]A running VM's memory is saved too: "
                                                                    "going back resumes it as it was.[/dim]")},
            {"kind": "input", "id": "name", "label": "Name (letters, digits, - _ .):", "value": default},
            {"kind": "select", "id": "which", "label": "Of:", "value": "both",
             "options": [("Both VMs (the whole lab)", "both"), (f"Only {r['name']}", "one")]},
        ], "📸 Make it", "success", lambda v: None if SP_RE.match(v["name"]) else "Use letters, digits, - _ . (no "
                                                                                   "spaces), at most 40."), go)

    def _pick_save_point(self, title: str, then) -> None:
        r = self.vm_selected()
        if not r:
            return
        if not r["snapshots"]:
            self.notify(f"{r['name']} has no save points.", timeout=5)
            return
        self.push_screen(MenuModal([(s, s) for s in r["snapshots"]], f"{title} — {r['name']}"),
                         lambda name: name and then(r, name))

    def do_vm_revert(self) -> None:
        def go(r: dict, name: str) -> None:
            both = all(name in v["snapshots"] for v in self.vm_rows if v["exists"])
            vms = [v["vm"] for v in self.vm_rows if v["exists"]] if both else [r["vm"]]

            def run() -> None:
                if self.cfg.get("store_kind") == "zvol":
                    cmds = [c for vm in vms for c in save_point_cmds(vm, name, self.cfg, "revert")]
                    self.run_in_terminal(cmds, f"↩ Going back to {name} (ZFS rollback — needs sudo):")
                    self.refresh_vms()
                else:
                    self.vm_snap_worker(vms, name, "revert")
            self.ask_agree("Go back to a save point?", f"{', '.join(dom(v) for v in vms)} go back to how they were at "
                           f"'{name}'. Everything changed on them since is lost"
                           + (" (on a ZFS lab, later save points too)" if self.cfg.get("store_kind") == "zvol" else "")
                           + ".\n\nYour ticks in the lessons aren't changed.", "↩ Go back", run)
        self._pick_save_point("↩ Go back to", go)

    def do_vm_snap_delete(self) -> None:
        def go(r: dict, name: str) -> None:
            def run() -> None:
                if self.cfg.get("store_kind") == "zvol":
                    self.run_in_terminal(save_point_cmds(r["vm"], name, self.cfg, "delete"),
                                         f"🗑 Deleting the save point {name}:")
                    self.refresh_vms()
                else:
                    self.vm_snap_worker([r["vm"]], name, "delete")
            self.ask_agree("🗑 Delete the save point?", f"'{name}' of {r['name']} is deleted (the VM itself isn't "
                     "changed).", "🗑 Delete", run)
        self._pick_save_point("🗑 Delete", go)

    @work(thread=True, group="vm-snap")
    def vm_snap_worker(self, vms: list[str], name: str, what: str) -> None:
        self.call_from_thread(self.notify, {"create": "📸 Saving…", "revert": "↩ Going back…",
                                            "delete": "🗑 Deleting…"}[what], timeout=4)
        out, ok = [], True
        for vm in vms:
            good, msg = save_point(vm, name, self.cfg, what)
            ok = ok and good
            out.append(f"{dom(vm)}: {msg}")
        self.call_from_thread(self.result, "📸 Save points", ok, "\n".join(out))
        self.call_from_thread(self.refresh_vms)

    def do_vm_resources(self) -> None:
        r = self.vm_selected()
        if not r:
            return
        if r["state"] != "shut off":
            self.notify(f"Shut {r['name']} down first (⏹ Shut down).", timeout=6)
            return

        def check(v: dict) -> str | None:
            if not (v["mem"].isdigit() and 512 <= int(v["mem"]) <= 16384):
                return "Memory: a number of MB between 512 and 16384."
            if not (v["cpus"].isdigit() and 1 <= int(v["cpus"]) <= 8):
                return "CPUs: 1 to 8."
            return None

        def go(v: dict | None) -> None:
            if v:
                ok, msg = set_resources(r["vm"], int(v["mem"]), int(v["cpus"]), self.cfg)
                self.notify(msg, severity="information" if ok else "error", timeout=8)
                self.refresh_vms()
        self.push_screen(FormModal(f"⚙ {r['name']}: memory & CPUs", [
            {"kind": "note", "value": "Used from its next start. 1536 MB and 2 CPUs are enough for every module."},
            {"kind": "input", "id": "mem", "label": "Memory (MB):", "value": str(r["mem_mb"] or 1536)},
            {"kind": "input", "id": "cpus", "label": "CPUs:", "value": str(r["vcpus"] or 2)},
        ], "Save", "primary", check), go)

    def do_vm_rebuild(self) -> None:
        r = self.vm_selected(need_built=False)
        if not r:
            return
        d = lab_dir(self.cfg)
        if not (d / "lab-down.sh").exists():
            self.notify("The lab isn't set up yet — 🏗 Lab Setup.", timeout=5)
            return

        def run() -> None:
            ok = self.run_in_terminal([["bash", "lab-down.sh", r["vm"]], ["bash", "lab-up.sh"]],
                                      f"🧱 Rebuilding {r['name']}: removing it, then building a fresh one.", str(d))
            self.refresh_vms()
            if ok and self.prog["modules"]:
                self.ask("🔧 Catch it up?", f"The new {r['name']} is like the first day. To carry on where you are, "
                         "the lesson's 🔧 Catch up… sets the VMs up as if you'd done the modules before it.",
                         "▶ Open the lesson", lambda: self.go("view-lesson"))
        self.ask_agree(f"Rebuild {r['name']}?", f"{r['name']} and its disks are deleted, with its save points, and a "
                       "fresh one is built from the system image (a few minutes; asks for sudo).\n\nYour progress in "
                       "the lessons is kept.", "🧱 Rebuild", run)

    def do_vm_details(self) -> None:
        r = self.vm_selected(need_built=False)
        if not r:
            return
        lines = [f"{r['name']}   {r['state']}", f"Address: {r['ip']}   (log in: ./lab-ssh.sh {r['vm']}, user lab, "
                 f"password {PASSWORD})", f"Memory: {r['mem_mb'] or '?'} MB   CPUs: {r['vcpus'] or '?'}", "",
                 "Disks:"] + [f"  • {x}" for x in r["disks"] or ["(none)"]] + ["", "Save points:"] + \
            [f"  • {s}" for s in r["snapshots"] or ["(none)"]]
        self.show_text(f"🔍 {r['name']}", "\n".join(lines))

    def do_vm_refresh(self) -> None:
        self.refresh_vms()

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

    # ----- 🏗 lab setup: where the VMs go, what they run; build, remove -----
    def refresh_setup(self) -> None:
        self.reload()
        self.query_one("#setup-status", Static).update(self.setup_text(None, None))
        self.setup_worker()

    @work(thread=True, exclusive=True, group="setup")
    def setup_worker(self) -> None:
        problems = preflight(self.cfg)
        vms = lab_vms(self.cfg) if shutil.which("podman" if lab_kind(self.cfg) == "container" else "virsh") else []
        self.call_from_thread(lambda: self.view == "view-setup" and
                              self.query_one("#setup-status", Static).update(self.setup_text(problems, vms)))

    def setup_text(self, problems: list[str] | None, vms: list[dict] | None) -> str:
        c = self.cfg
        lines = ["[b]The lab[/b]", ""]
        ct = lab_kind(c) == "container"
        if ct:
            img = IMAGES.get(c.get("image", DEFAULT_IMAGE), {})
            lines += [f"Lab folder:   {esc(str(lab_dir(c)))}   [dim](the scripts, the Containerfile and the SSH key)[/dim]",
                      "Kind:         two containers (rootless podman) — the disk and netplan exercises need the VMs",
                      f"System:       {img.get('name', '?')}",
                      f"Storage:      {esc(str(ct_store(c)))}   [dim](the lab's own podman images — not yours)[/dim]", ""]
        elif not c.get("store"):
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
            lines.append(f"[b]The {'containers' if ct else 'VMs'}[/b]   " + ("  ".join(f"{v['name']}: {self.state_icon(v['state'])} {v['state']}"
                                                         for v in vms) or "—"))
            lines += ["", "[b]This computer[/b]"]
            lines += [f"[yellow]⚠ {esc(p)}[/yellow]" for p in problems or []] or \
                (["✔ podman works for your user (rootless), and ssh is there."] if ct else
                 ["✔ libvirt/KVM, virt-install, qemu-img, curl and ssh are all there, and you may use libvirt."])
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
            {"kind": "note", "value": "Two small machines, [b]server[/b] and [b]client[/b], on a private network only "
                                      "this computer can reach. VMs: every module; about 6 GB of disk (up to 34 GB). "
                                      "Containers: no KVM and no sudo needed, about 1 GB — but the disk exercises "
                                      "(module 6, ZFS in 9 and 11) and netplan need the VMs."},
            {"kind": "select", "id": "kind", "label": "Kind of lab:", "value": lab_kind(c),
             "options": [(v, k) for k, v in LAB_KINDS.items()]},
            {"kind": "input", "id": "dir", "label": "Lab folder (its scripts and SSH key):",
             "value": str(lab_dir(c))},
            {"kind": "input", "id": "ct_store", "label": "Containers only — their storage (blank: in the lab folder; "
                                                     "not on an encrypted home or a network disk):",
             "value": c.get("ct_store", ""), "placeholder": "/var/tmp/ll101-podman"},
            {"kind": "select", "id": "image", "label": "System in the VMs:", "value": c.get("image", DEFAULT_IMAGE),
             "options": img_opts},
            {"kind": "select", "id": "store", "label": "VMs only — where their disks go (there's no default — pick one):",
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
            if not os.path.expanduser(v["dir"]).startswith("/"):
                return "The lab folder: a full path, please."
            if v["kind"] == "container":
                st = os.path.expanduser(v.get("ct_store", "").strip())
                if st and not st.startswith("/"):
                    return "The containers' storage: a full path, please (or leave it blank)."
                if st and Path(st).is_dir() and not (Path(st) / STORE_MARK).exists() and any(Path(st).iterdir()):
                    return f"{st} isn't empty: pick a new or empty folder for the containers' storage."
                if v["image"] not in container_images():
                    return (f"{IMAGES[v['image']]['name']} has no container lab — pick " +
                            ", ".join(x["name"] for x in container_images().values()) + ".")
                return None
            if not v["store"]:
                return "Pick where the VMs' disks go."
            kind, where = where_of(v)
            if not where.startswith("/") and kind != "zvol":
                return "Type the folder for the disks (a full path)."
            tested = {s for m in self.mods for s in module_systems(m)} or {DEFAULT_IMAGE}
            if v["image"] not in tested and not self.cfg.get("_warned_image"):
                self.cfg["_warned_image"] = True
                return (f"Note: the modules are tested on " + ", ".join(IMAGES[s]["name"] for s in IMAGES if s in tested)
                        + f"; with {IMAGES[v['image']]['name']} some steps and checks won't work. Press the button "
                        "again to use it anyway.")
            return None

        def go(v: dict | None) -> None:
            self.cfg.pop("_warned_image", None)
            if not v:
                return
            ct = v["kind"] == "container"
            kind, where = where_of(v) if not ct else (self.cfg.get("store_kind", ""), self.cfg.get("store", ""))
            free = None if ct else (opts[int(v["store"])]["free"] if opts[int(v["store"])]["where"] else _free(where))
            built = any(r["exists"] for r in lab_vms(self.cfg)) \
                if shutil.which("podman" if lab_kind(self.cfg) == "container" else "virsh") else False

            def write() -> None:
                new = dict(self.cfg, dir=os.path.expanduser(v["dir"]).rstrip("/"), kind=v["kind"], ram=int(v["ram"]),
                           image=v["image"])
                if not ct:
                    new.update(store_kind=kind, store=where)
                else:
                    new["ct_store"] = os.path.expanduser(v.get("ct_store", "").strip()).rstrip("/")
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
                    self.result("🏗 Lab setup", True, f"The scripts in {d} are updated. The machines you have keep "
                                "running as they are; a new system or memory size is used when one is (re)built.")
                elif ct:
                    self.ask("🏗 The lab is set up", f"Its scripts are in {d} — plain bash (and a Containerfile) you "
                             "can read and run without this app.\n\nBuild the containers now? No sudo: podman makes "
                             "the lab's image once (it downloads about 300 MB; a few minutes), then the two "
                             "containers start in seconds.", "▶ Build it now", self.do_setup_up, "success")
                else:
                    self.ask("🏗 The lab is set up", f"Its scripts are in {d} — plain bash you can read and run "
                             "without this app.\n\nBuild the VMs now? It asks for your sudo password, downloads the "
                             "system image once (if it isn't in the cache) and takes 10–20 minutes the first time.",
                             "▶ Build it now", self.do_setup_up, "success")
            warn = []
            if built and v["kind"] != lab_kind(self.cfg):
                warn.append(f"Your lab is built as {'containers' if lab_kind(self.cfg) == 'container' else 'VMs'}. "
                            "New scripts for the other kind can't remove those any more, and both kinds use the same "
                            "addresses (podman won't make its network while the VMs' is there) — 🧹 Remove the lab "
                            "first, then set it up again.")
            if free is not None and free < 10 * 1024 ** 3:
                warn.append(f"Only {human(free)} is free there — the lab wants at least 10 GB.")
            new_dir = os.path.expanduser(v["dir"]).rstrip("/")
            if built and self.cfg.get("dir") and new_dir != str(lab_dir(self.cfg)):
                warn.append(f"Your VMs were built from {lab_dir(self.cfg)}, where their SSH key is. A new folder has "
                            "no key, so the app can't log in to them any more — 🧹 Remove the lab first, then set it "
                            "up again.")
            if built and not ct and self.cfg.get("store") and (kind, where) != (self.cfg.get("store_kind"), self.cfg.get("store")):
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
        problems = preflight(self.cfg)
        if problems:
            self.result("🏗 Not yet", False, "This computer needs something first:\n\n" + "\n\n".join(problems))
            return
        self.cfg = load_cfg()
        try:
            write_lab(self.cfg)      # the scripts of this version (and the image cache folder in use)
        except OSError as e:
            self.result("🏗 Not yet", False, f"Couldn't write the lab's scripts in {d}: {e.strerror or e}")
            return
        ok = self.run_in_terminal([["bash", "lab-up.sh"]], "🏗 Building / starting the lab (lab-up.sh). " +
                                  ("No sudo; the first build makes the lab's image (a few minutes)."
                                   if lab_kind(self.cfg) == "container" else
                                   "It asks for your sudo password; the first build takes 10–20 minutes."), str(d))
        self.refresh_setup()
        if ok:
            self.notify("The lab is up. ▶ Continue learning!", timeout=8)

    def do_setup_down(self) -> None:
        d = lab_dir(self.cfg)
        if not (d / "lab-down.sh").exists():
            self.notify("There's no lab to remove.", timeout=4)
            return

        ct = lab_kind(self.cfg) == "container"

        def go() -> None:
            self.run_in_terminal([["bash", "lab-down.sh"]], "🧹 Removing the lab's " + (
                "containers, their save points and their network:" if ct else "VMs, their disks and their network:"),
                str(d))
            self.refresh_setup()
        self.ask_agree("Remove the lab?", "ll-server and ll-client are deleted, with " +
                       ("their save points" if ct else "their disks, save points") + " and everything you did on "
                       "them, and the lab network.\n\nKept: your progress, the lab's scripts and " +
                       ("the lab's image" if ct else "the image cache") + ". ▶ Build / Start the lab makes fresh "
                       "ones.", "🧹 Remove", go)

    def do_setup_scripts(self) -> None:
        d = lab_dir(self.cfg)
        f = d / "lab-up.sh"
        if not f.exists():
            self.notify("Not set up yet — 🏗 Set up the lab…", timeout=4)
            return
        self.show_text("📜 The lab's scripts", f"They're in {d}:\n\n  ./lab-up.sh          build the VMs, or start "
                       "them\n  ./lab-down.sh        remove them (./lab-down.sh client: just that one)\n  "
                       "./lab-ssh.sh server  log in\n\n──── lab-up.sh ────\n\n" + f.read_text())

    # ----- ⬆ updates -----
    def refresh_updates(self) -> None:
        i = self.update_info
        lines = [f"[b]This version:[/b] {APP_VERSION}   [dim]({esc(str(SCRIPT))})[/dim]",
                 "[dim]This copy is a git clone: updating runs git pull.[/dim]" if git_checkout() else "", ""]
        if not i:
            lines.append("Not checked yet — 🔍 Check now.")
        elif i.get("error"):
            lines.append(f"[yellow]Couldn't check: {esc(i['error'])}[/yellow]")
        elif i.get("newer"):
            lines += [f"[b green]⬆ Version {i['latest']} is out.[/b green]  ⬆ Install the update.", "",
                      "[b]What's new[/b]", "", esc(i.get("changelog") or "(no notes)")]
        else:
            lines.append(f"✔ You have the newest version (checked {when(i.get('at'))}).")
        n_upd = sum(r["state"] == "update" for r in module_rows(self.mods, self.catalog, self.prog))
        if n_upd:
            lines += ["", f"🧩 {n_upd} installed module(s) have a newer version — 🧩 Modules › ⬆ Update."]
        self.query_one("#upd-status", Static).update("\n".join(lines))
        self.query_one("#upd-install", Button).disabled = not i.get("newer")

    def do_upd_check(self) -> None:
        self.query_one("#upd-status", Static).update("[dim]Asking GitHub…[/dim]")
        self.bg_update_check()

    def do_upd_install(self) -> None:
        i = self.update_info
        if not i.get("newer"):
            return
        self.ask("⬆ Install the update?", f"learn-linux-101 {APP_VERSION} → {i['latest']}. "
                 + ("This copy is a git clone, so it runs git pull." if git_checkout() else
                    f"The current version is kept as {SCRIPT.name}.bak-{APP_VERSION}.")
                 + " Then restart the app to use it.", "⬆ Install", self.upd_install_worker, "success")

    @work(thread=True, exclusive=True, group="update")
    def upd_install_worker(self) -> None:
        ok, msg = install_update(self.update_info.get("latest", ""))
        self.call_from_thread(self._upd_installed, ok, msg)

    def _upd_installed(self, ok: bool, msg: str) -> None:
        if ok:
            self.update_info = {}
            self.query_one("#top-update", Button).set_class(True, "hidden")
            self.ask("⬆ Updated", msg + "\n\nRestart now to use the new version?", "🔁 Restart", self.do_upd_restart,
                     "success")
        else:
            self.result("⬆ Update", False, msg)
        self.refresh_updates()

    def do_upd_restart(self) -> None:
        self.leave(75)                 # main() starts the script again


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
