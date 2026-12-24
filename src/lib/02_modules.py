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
