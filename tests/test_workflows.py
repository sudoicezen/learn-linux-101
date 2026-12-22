"""The GitHub workflows: they parse, and the weekly run's "Tell the owner" step does the right thing — run exactly as
GitHub runs a step (bash --noprofile --norc -eo pipefail), with a stand-in gh that only writes down its arguments."""
import os
import subprocess

import pytest
import yaml
from conftest import ROOT

WEEKLY = ROOT / ".github" / "workflows" / "weekly.yml"


def load(path):
    w = yaml.safe_load(path.read_text())
    w["on"] = w.pop(True, w.get("on"))              # YAML 1.1 reads the key `on` as True
    return w


@pytest.mark.parametrize("path", sorted((ROOT / ".github" / "workflows").glob("*.yml")), ids=lambda p: p.name)
def test_workflows_parse(path):
    w = load(path)
    assert w["on"] and w["jobs"]


def test_weekly_runs_on_a_schedule_switches_itself_on_and_can_practice():
    w = load(WEEKLY)
    assert w["on"]["schedule"] and w["on"]["workflow_dispatch"]["inputs"]["practice"]["type"] == "boolean"
    assert w["permissions"] == {"contents": "read", "issues": "write", "actions": "write"}
    steps = w["jobs"]["weekly"]["steps"]
    assert "actions/workflows/weekly.yml/enable" in steps[0]["run"]
    names = [s.get("name", "") for s in steps]
    assert names.index("Tests with the pinned Textual") < names.index("Tests with the newest Textual") \
        < names.index("Tell the owner") < names.index("Fail the run when the tests failed")
    assert "pip install -U textual" in steps[names.index("Tests with the newest Textual")]["run"]


def tell_the_owner(tmp_path, pinned, newest, practice, open_issue=""):
    step = next(s for s in load(WEEKLY)["jobs"]["weekly"]["steps"] if s.get("name") == "Tell the owner")
    assert "${{" not in step["run"]                 # values come in through env, never pasted into the script
    log = tmp_path / "gh.log"
    gh = tmp_path / "bin" / "gh"
    gh.parent.mkdir()
    gh.write_text(f'#!/bin/bash\nprintf "%s\\n---\\n" "$*" >> {log}\n'
                  f'[ "$1 $2" = "issue list" ] && echo "{open_issue}"\nexit 0\n')
    gh.chmod(0o755)
    (tmp_path / "newest.txt").write_text("Textual 9.0.0\n")
    env = dict(os.environ, PATH=f"{gh.parent}:{os.environ['PATH']}", PINNED=pinned, NEWEST=newest,
               PRACTICE=practice, OWNER="the-owner", RUN="https://example.invalid/run/1")
    r = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", step["run"]], cwd=tmp_path,
                       env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return log.read_text()


def test_a_broken_app_is_urgent(tmp_path):
    out = tell_the_owner(tmp_path, "failure", "failure", "false")
    assert "issue create --title Weekly check: the tests fail" in out and "@the-owner URGENT" in out


def test_a_new_textual_that_breaks_the_app_names_its_version(tmp_path):
    out = tell_the_owner(tmp_path, "success", "failure", "false")
    assert "Textual 9.0.0 breaks the tests" in out and "bump the pin" in out and "@the-owner" in out


def test_an_issue_already_open_gets_a_comment_not_a_second_issue(tmp_path):
    out = tell_the_owner(tmp_path, "success", "failure", "false", open_issue="42")
    assert "issue comment 42" in out and "issue create" not in out


def test_a_practice_run_says_nothing_is_wrong(tmp_path):
    out = tell_the_owner(tmp_path, "success", "success", "true", open_issue="42")
    assert "practice run (nothing is wrong)" in out and "issue create" in out
