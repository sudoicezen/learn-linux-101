#!/usr/bin/env python3
"""Build learn-linux-101.py from the pieces in src/, and modules/index.json from the module files.

learn-linux-101.py is shipped as ONE file on purpose (like its sister project backupmanager): it installs with a
single download and updates itself by swapping that one file. For reading and reviewing, the same code is kept
in src/ as pieces, listed in order in src/PARTS. Joining the pieces gives back learn-linux-101.py byte for byte.

modules/index.json is the module catalog the app reads from GitHub: one entry per modules/NN-*.toml with its
SHA-256, so a downloaded module is installed only if it's exactly the file this catalog lists.

  python3 tools/build.py            src/ → learn-linux-101.py, modules/*.toml → modules/index.json
  python3 tools/build.py --check    fail if either differs from what the build would write (CI runs this)
  python3 tools/build.py --split    learn-linux-101.py → src/ (after editing the big file)

The pieces are plain slices of the file, not separate Python modules: the ones in src/app/ are methods of
LearnLinuxApp, so they start indented.
"""
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
TARGET = ROOT / "learn-linux-101.py"
MODULES = ROOT / "modules"
INDEX = MODULES / "index.json"


def pieces() -> list[tuple[str, str]]:
    """[(file, anchor)] — anchor = the piece's first line with letters or digits in it."""
    out = []
    for line in (SRC / "PARTS").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            name, _, anchor = line.partition("\t")
            out.append((name, anchor))
    return out


def anchor_of(text: str) -> str:
    for line in text.splitlines():
        if any(c.isalnum() for c in line):
            return line
    raise SystemExit("a piece has no text in it")


def about_of(intro: str) -> str:
    """The first sentence of a module's intro: the one-line description in the catalog."""
    flat = re.sub(r"\s+", " ", intro).strip()
    m = re.match(r"(.+?[.!?])(\s|$)", flat)
    return (m.group(1) if m else flat)[:200]


def index_text() -> str:
    entries = []
    for f in sorted(MODULES.glob("*.toml")):
        data = f.read_bytes()
        m = tomllib.loads(data.decode("utf-8"))
        entries.append({"id": m["id"], "number": m["number"], "title": m["title"], "time": m.get("time", ""),
                        "about": m.get("about") or about_of(m.get("intro", "")),
                        "systems": m.get("systems", ["ubuntu-24.04"]), "requires": m.get("requires", ""),
                        "exercises": len(m.get("exercise", [])), "file": f.name,
                        "sha256": hashlib.sha256(data).hexdigest()})
    entries.sort(key=lambda e: e["number"])
    return json.dumps({"format": 1, "modules": entries}, indent=2, ensure_ascii=False) + "\n"


def outputs() -> dict[Path, str]:
    return {TARGET: "".join((SRC / p).read_text(encoding="utf-8") for p, _ in pieces()), INDEX: index_text()}


def split(text: str) -> dict[str, str]:
    """Cut the built file at each piece's anchor, in order."""
    lines = text.splitlines(keepends=True)
    ps, starts, pos = pieces(), [0], 0
    for name, anchor in ps[1:]:
        for i in range(pos + 1, len(lines)):
            if lines[i].rstrip("\n") == anchor:
                j = i      # also take the bar of '#' lines right above a banner
                while j - 1 > pos and lines[j - 1].strip().startswith("#") and not any(c.isalnum() for c in lines[j - 1]):
                    j -= 1
                starts.append(j)
                pos = i
                break
        else:
            raise SystemExit(f"❌ can't find where {name} starts — its first line was:\n   {anchor}\n"
                             f"   If you renamed that line, change it in src/PARTS too.")
    starts.append(len(lines))
    return {name: "".join(lines[starts[k]:starts[k + 1]]) for k, (name, _) in enumerate(ps)}


def main() -> int:
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "--check":
        bad = [str(p.relative_to(ROOT)) for p, t in outputs().items()
               if not p.is_file() or p.read_text(encoding="utf-8") != t]
        if not bad:
            print("✅ learn-linux-101.py matches src/, and modules/index.json matches the module files")
            return 0
        print(f"❌ out of date: {', '.join(bad)}\n   Edited src/ or a module?  run: python3 tools/build.py\n"
              "   Edited learn-linux-101.py?  run: python3 tools/build.py --split, then python3 tools/build.py")
        return 1
    if arg == "--split":
        changed = 0
        for name, body in split(TARGET.read_text(encoding="utf-8")).items():
            p = SRC / name
            if not p.exists() or p.read_text(encoding="utf-8") != body:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(body, encoding="utf-8")
                changed += 1
        print(f"✅ src/ updated ({changed} piece(s) changed)")
        return 0
    if arg:
        print(__doc__)
        return 2
    for name, anchor in pieces():
        if anchor_of((SRC / name).read_text(encoding="utf-8")) != anchor:
            print(f"❌ the first line of src/{name} changed — update its line in src/PARTS to:\n"
                  f"   {anchor_of((SRC / name).read_text(encoding='utf-8'))}")
            return 1
    for p, text in outputs().items():
        if not p.is_file() or p.read_text(encoding="utf-8") != text:
            p.write_text(text, encoding="utf-8")
    TARGET.chmod(0o755)
    print("✅ learn-linux-101.py built from src/, modules/index.json from the module files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
