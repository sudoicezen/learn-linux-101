"""Load learn-linux-101.py once, with HOME, config and data folders in a throw-away place and no network."""
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_TMP = Path(tempfile.mkdtemp(prefix="ll101-tests-"))
os.environ.update(HOME=str(_TMP / "home"), XDG_CONFIG_HOME=str(_TMP / "config"), XDG_DATA_HOME=str(_TMP / "data"),
                  LL101_OFFLINE="1")
os.environ.pop("LL101_MODULES", None)
(_TMP / "home").mkdir()
# The messy-home run (docs/LESSONS-FROM-BACKUPMANAGER.md): LL101_KEEP_HOME=DIR keeps what a whole run leaves in its
# throw-away home, config and data folders; LL101_HOME_FROM=DIR starts this run from such a folder instead of empty.
# A test that only passes in a clean home then fails at once.
if os.environ.get("LL101_HOME_FROM"):
    import shutil
    for _d in ("home", "config", "data"):
        _src = Path(os.environ["LL101_HOME_FROM"]) / _d
        if _src.is_dir():
            shutil.copytree(_src, _TMP / _d, symlinks=True, dirs_exist_ok=True)

_spec = importlib.util.spec_from_file_location("ll", ROOT / "learn-linux-101.py")
LL = importlib.util.module_from_spec(_spec)
sys.modules["ll"] = LL
_spec.loader.exec_module(LL)
MODS = LL.load_modules([ROOT / "modules"])


@pytest.fixture
def ll(tmp_path, monkeypatch):
    """The module, with its settings, progress, installed modules and image cache in this test's own folder."""
    monkeypatch.setattr(LL, "CONFIG", tmp_path / "config.json")
    monkeypatch.setattr(LL, "PROGRESS", tmp_path / "progress.json")
    monkeypatch.setattr(LL, "CATALOG_CACHE", tmp_path / "catalog.json")
    monkeypatch.setattr(LL, "MODULES_DIR", tmp_path / "modules")
    monkeypatch.setattr(LL, "LAB_DIR_DEFAULT", tmp_path / "lab")
    (tmp_path / "cache").mkdir()
    LL.save_cfg({"image_cache": str(tmp_path / "cache")})
    return LL


def pytest_collection_modifyitems(config, items):
    """LL101_SHUFFLE=SEED runs the tests in a random order that SEED repeats: it finds a test that passes only
    because an earlier one left something behind (docs/LESSONS-FROM-BACKUPMANAGER.md, "the shuffled run")."""
    seed = os.environ.get("LL101_SHUFFLE")
    if seed:
        import random
        random.Random(seed).shuffle(items)
        config.ll101_seed = seed


def pytest_report_header(config):
    seed = os.environ.get("LL101_SHUFFLE")
    return f"shuffled with LL101_SHUFFLE={seed}" if seed else None


def pytest_sessionfinish(session, exitstatus):
    keep = os.environ.get("LL101_KEEP_HOME")
    if keep:
        import shutil
        shutil.copytree(_TMP, keep, symlinks=True, dirs_exist_ok=True)
