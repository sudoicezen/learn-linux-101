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

APP_VERSION = "2026.12.23.2"  # shown in the title bar and by --version; bump on every release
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


