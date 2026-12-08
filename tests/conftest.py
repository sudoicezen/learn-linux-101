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
