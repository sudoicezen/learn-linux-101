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


