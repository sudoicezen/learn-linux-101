"""The parts without screens: lab scripts, images, the module catalog, installing/removing, progress."""
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

import pytest
from conftest import LL, MODS, ROOT


def bash_ok(script: str) -> bool:
    return subprocess.run(["bash", "-n"], input=script, text=True, capture_output=True).returncode == 0


@pytest.mark.parametrize("kind,where", [("dir", "/var/lib/libvirt/images/ll101"), ("zvol", "tank/ll101"),
                                         ("btrfs", "/data/ll101-vms")])
@pytest.mark.parametrize("image", list(LL.IMAGES))
def test_lab_scripts(kind, where, image):
    files = LL.lab_files(kind, where, 1536, image, "/var/lib/libvirt/images/ll101-images")
    for name, text in files.items():
        if name.endswith(".sh"):
            assert bash_ok(text), name
            assert "@@" not in text, name
    up = files["lab-up.sh"]
    assert "-C -" in up and "--speed-limit" in up and LL.PASSWORD in up
    assert "listen=127.0.0.1" in up and f"STORE_KIND={kind}" in up
    assert LL.IMAGES[image]["url"] in up and LL.IMAGES[image]["file"] in up and 'BASE="$IMGDIR/base-$1.img"' in up
    assert f"MAIN_IMAGE={image}" in up and f"{image}) NAME=" in up
    assert "rocky) MAC=1e; IMAGE=rocky-9" in up and "rocky-9) NAME=" in up    # Module 12's machine, its own system
    # Rocky: cloud-init status as a normal user fails once the VM has been up a while (2026-12-24)
    assert "sudo -n cloud-init status" in up
    assert "CACHE=/var/lib/libvirt/images/ll101-images" in up
    assert "%%PUBKEY%%" in files["user-data-server.yaml"] and "%%PW%%" in files["user-data-server.yaml"]
    assert 's|%%PUBKEY%%|$PUB|' in up and 's|%%PW%%|$PW|g' in up            # filled in when each VM is made
    assert "server|client" in files["lab-down.sh"]                           # one VM can be removed (rebuild)
    assert "serial=spare$i" in up and 'disk_data "ll-$n-data$i" 1' in up    # the server's extra disks (storage)
    assert 'for i in 1 2 3 4; do disk_rm "ll-$n-data$i"' in files["lab-down.sh"]


FAKE_VIRT = r'''#!/bin/bash
# a stand-in for virsh / virt-install / qemu-img: logs each call; "built" VMs are files in $STATE
me=$(basename "$0"); echo "$me $*" >> "$LOG"
[ "$me" = virsh ] && [ "${1:-}" = -c ] && shift 2
case "$me ${1:-}" in
    "virsh list") exit 0 ;;
    "virsh dominfo"|"virsh domstate") [ -f "$STATE/$2" ] || exit 1; echo running ;;
    "virsh net-info") exit 0 ;;
    "virsh net-dumpxml") echo "<host mac='52:54:00:c1:01:0a' name='server' ip='192.168.124.10'/>"
                         echo "<host mac='52:54:00:c1:01:14' name='client' ip='192.168.124.20'/>" ;;
    "virt-install --osinfo") echo "rocky9 ubuntu24.04" ;;
    virt-install*) n=$(printf '%s\n' "$@" | grep -A1 -x -- --name | tail -n 1); touch "$STATE/$n" ;;
    "qemu-img create") for a; do :; done; f=$(printf '%s\n' "$@" | grep '\.qcow2$' | tail -n 1); touch "$f" ;;
esac
exit 0
'''


def test_lab_up_builds_rocky_only_when_asked(tmp_path):
    """lab-up.sh, run for real with stand-ins for libvirt: the usual run builds server and client from the lab's
    system; `./lab-up.sh rocky` builds Module 12's machine alone, from Rocky's own image, with its fixed address
    added to a lab network made before it existed; a later plain run starts it with the others."""
    lab, store, cache, state, bin_ = (tmp_path / x for x in ("lab", "store", "cache", "state", "bin"))
    for d in (lab, store, cache, state, bin_):
        d.mkdir()
    for name, text in LL.lab_files("dir", str(store), 1536, "ubuntu-24.04", str(cache)).items():
        (lab / name).write_text(text)
    (cache / LL.IMAGES["ubuntu-24.04"]["file"]).write_text("u")
    (cache / LL.IMAGES["rocky-9"]["file"]).write_text("r")
    for t in ("virsh", "virt-install", "qemu-img"):
        (bin_ / t).write_text(FAKE_VIRT)
    (bin_ / "ssh").write_text("#!/bin/bash\necho done\n")
    (bin_ / "curl").write_text("#!/bin/bash\nexit 1\n")
    for f in bin_.iterdir():
        f.chmod(0o755)
    log = tmp_path / "log"
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "LOG": str(log), "STATE": str(state), "SUDO": ""}

    def run(*args):
        log.write_text("")
        r = subprocess.run(["bash", "lab-up.sh", *args], cwd=lab, env=env, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout, log.read_text().splitlines()

    out, calls = run()
    installs = [c for c in calls if c.startswith("virt-install --connect")]
    assert [c.split("--name ")[1].split()[0] for c in installs] == ["ll-server", "ll-client"]
    assert (store / "base-ubuntu-24.04.img").exists() and not (store / "base-rocky-9.img").exists()
    assert "rocky" not in out

    out, calls = run("rocky")
    installs = [c for c in calls if c.startswith("virt-install --connect")]
    assert len(installs) == 1 and "--name ll-rocky" in installs[0] and "--osinfo rocky9" in installs[0]
    assert "mac=52:54:00:c1:01:1e" in installs[0] and (store / "base-rocky-9.img").exists()
    assert any("net-update ll101 add ip-dhcp-host" in c and "ip='192.168.124.30'" in c for c in calls)
    assert not any("net-update" in c and "192.168.124.10" in c for c in calls)
    assert "rocky" in out

    out, calls = run()                     # built before: started with the others, nothing new made
    assert not any(c.startswith("virt-install --connect") for c in calls)
    assert all(any(f"dominfo ll-{vm}" in c for c in calls) for vm in ("server", "client", "rocky"))


def test_parse_sums_formats():
    h64, h128 = "a" * 64, "b" * 128
    assert LL.parse_sums(f"{h64} *noble.img\n{'c' * 64} *other.img", "noble.img") == ("sha256", h64)
    assert LL.parse_sums(f"{h128}  debian-13.qcow2\n", "debian-13.qcow2") == ("sha512", h128)
    assert LL.parse_sums(f"# x\nSHA256 (Rocky-9.qcow2) = {h64}\n", "Rocky-9.qcow2") == ("sha256", h64)
    assert LL.parse_sums(f"{h64}  Rocky-9.qcow2.extra\n", "Rocky-9.qcow2") is None
    assert LL.parse_sums("nothing here", "x.img") is None


def test_image_download_verify_delete(ll, tmp_path, monkeypatch):
    """A fake download: resumed from a .part, checked against the checksum list, verified, deleted."""
    data = b"cloud image " * 50000
    good = hashlib.sha256(data).hexdigest()
    iid = "ubuntu-24.04"
    cfg = ll.load_cfg()
    part = ll.image_path(iid, cfg).with_name(ll.IMAGES[iid]["file"] + ".part")
    part.write_bytes(data[:1000])                         # an earlier, interrupted try

    class Resp:
        def __init__(self, body, status=206):
            self.body, self.status, self.headers = body, status, {"Content-Length": str(len(body))}

        def read(self, n=-1):
            out, self.body = (self.body, b"") if n < 0 else (self.body[:n], self.body[n:])
            return out

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    seen = {}

    def urlopen(req, timeout=0):
        seen["range"] = req.headers.get("Range")
        return Resp(data[1000:])
    monkeypatch.setattr(ll.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(ll, "expected_hash", lambda i: ("sha256", good))
    ok, msg = ll.download_image(iid, cfg)
    assert ok, msg
    assert seen["range"] == "bytes=1000-"
    assert ll.image_path(iid, cfg).read_bytes() == data and not part.exists()
    st = ll.image_status(iid, cfg)
    assert st["cached"] and st["sha"] == good and not st["newer"]
    ok, msg = ll.verify_image(iid, cfg)
    assert ok and "newest" in msg
    monkeypatch.setattr(ll, "expected_hash", lambda i: ("sha256", "0" * 64))
    assert ll.check_newer(iid, cfg) is True
    ll.image_path(iid, cfg).write_bytes(b"changed")
    ok, msg = ll.verify_image(iid, cfg)
    assert not ok and "changed" in msg
    ok, _ = ll.delete_image(iid, cfg)
    assert ok and not ll.image_path(iid, cfg).exists()


def test_bad_download_is_thrown_away(ll, monkeypatch):
    class Resp:
        status, headers = 200, {"Content-Length": "5"}

        def __init__(self):
            self.left = b"wrong"

        def read(self, n=-1):
            out, self.left = self.left, b""
            return out

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(ll.urllib.request, "urlopen", lambda req, timeout=0: Resp())
    monkeypatch.setattr(ll, "expected_hash", lambda i: ("sha256", "1" * 64))
    cfg = ll.load_cfg()
    ok, msg = ll.download_image("debian-13", cfg)
    assert not ok and "thrown away" in msg
    assert not ll.image_path("debian-13", cfg).exists()


def test_install_update_remove_modules(ll, monkeypatch):
    """From the catalog next to the script (offline): install, see an update, remove — progress is kept."""
    cat = json.loads((ROOT / "modules" / "index.json").read_text())
    assert [e["id"] for e in cat["modules"]] == [m["id"] for m in MODS]
    entry = cat["modules"][0]
    ok, msg = ll.install_module(entry)
    assert ok, msg
    mods = ll.load_modules()
    assert [m["id"] for m in mods] == [entry["id"]]
    rows = {r["id"]: r for r in ll.module_rows(mods, cat, {})}
    assert rows[entry["id"]]["state"] == "installed" and rows[cat["modules"][1]["id"]]["state"] == "available"
    bad = dict(entry, sha256="0" * 64)                   # GitHub sends a file the catalog doesn't list: refused
    monkeypatch.setattr(ll, "_http_get", lambda url, timeout=15, max_bytes=None: b"id = 'x'")
    ok, msg = ll.install_module(bad)
    assert not ok and "fingerprint" in msg
    newer = dict(entry, sha256="f" * 64)                 # a newer version listed: shown as an update
    assert ll.module_rows(mods, {"modules": [newer]}, {})[0]["state"] == "update"
    assert not ll.install_module(dict(entry, requires="9999.01.01.1"))[0]
    p = ll.load_progress()
    ll.mark_done(p, mods[0], mods[0]["exercise"][0])
    ll.save_progress(p)
    ok, _ = ll.remove_module(mods[0])
    assert ok and ll.load_modules() == []
    assert ll.load_progress()["done"], "progress survives removing the module"


def test_progress_position_and_stats():
    m = MODS[0]
    p = {"done": [], "modules": [], "touched": {}, "current": {}, "broken": {}}
    assert LL.module_stats(m, p)["status"] == "new"
    LL.set_position(p, m, m["exercise"][2])
    s = LL.module_stats(m, p)
    assert s["status"] == "active" and s["left_off"] == m["exercise"][2]["title"]
    assert LL.mark_done(p, m, m["exercise"][2]) is False
    assert LL.module_stats(m, p)["left_off"] == m["exercise"][0]["title"], "carries on at the first open one"
    finished = [LL.mark_done(p, m, e) for e in m["exercise"]]
    assert finished[-1] is True and m["id"] in p["modules"]
    assert LL.next_module(MODS, p) == MODS[1]
    LL.reset_module(p, m["id"])
    assert LL.module_stats(m, p)["done"] == 0 and m["id"] not in p["modules"]


def test_old_progress_is_read_from_the_lab_folder(ll, tmp_path):
    (tmp_path / "lab").mkdir()
    (tmp_path / "lab" / "progress.json").write_text(json.dumps({"done": ["01-introduction/around"],
                                                                "modules": []}))
    p = ll.load_progress()
    assert p["done"] == ["01-introduction/around"] and p["touched"] == {}


def test_changelog_since():
    readme = "# x\n## Changelog\n### 2026.12.08.1\n- new\n### 2026.12.07.4\n- old\n## License\n"
    assert LL.changelog_since(readme, "2026.12.07.4").startswith("### 2026.12.08.1")
    assert "old" not in LL.changelog_since(readme, "2026.12.07.4")


def test_built_file_matches_src():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "build.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_split_gives_back_the_pieces(tmp_path):
    """build.py --split on the built file reproduces src/ exactly."""
    copy = tmp_path / "repo"
    shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    r = subprocess.run([sys.executable, str(copy / "tools" / "build.py"), "--split"], capture_output=True, text=True)
    assert r.returncode == 0 and "0 piece(s) changed" in r.stdout, r.stdout + r.stderr


def test_catch_up_runs_in_the_modules_order(monkeypatch):
    """A module may run its client catch-up before the server's (Module 5: keys first, then SSH hardening)."""
    calls = []
    monkeypatch.setattr(LL, "run_on", lambda vm, script, cfg=None, timeout=60: calls.append((vm, script)) or (0, ""))
    mods = [{"number": 1, "catchup": {"server": "a", "client": "b"}},
            {"number": 5, "catchup": {"order": ["client", "server"], "server": "c", "client": "d"}}]
    assert LL.catch_up(mods, {}, say=lambda *_: None)[0]
    assert calls == [("server", "a"), ("client", "b"), ("client", "d"), ("server", "c")]
    calls.clear()                                 # a partial order still runs every VM, each once
    assert LL.catch_up([{"number": 6, "catchup": {"order": ["client"], "server": "e", "client": "f"}}], {},
                       say=lambda *_: None)[0]
    assert calls == [("client", "f"), ("server", "e")]
    assert LL.module_problems({"id": "x", "number": 9, "title": "t", "time": "1", "intro": "i", "exercise": [],
                               "catchup": {"order": ["nope"]}})


def test_remote_runner_keeps_the_script_whole():
    """A command in a module's script that reads stdin (ssh, a prompt) mustn't eat the rest of the script."""
    inner = LL.REMOTE_RUNNER.removeprefix("sudo ")
    r = subprocess.run(["bash", "-c", inner], input="cat > /dev/null\necho still here\nexit 3\n",
                       text=True, capture_output=True)
    assert r.stdout.strip() == "still here" and r.returncode == 3
    r = subprocess.run(["bash", "-c", inner], input="exit 255\n", text=True, capture_output=True)
    assert r.returncode == 1                     # the script's own 255 isn't mistaken for "ssh couldn't connect"


def test_lab_down_removes_only_the_labs_own_files():
    """The disk folder may be shared (e.g. libvirt's images folder): removing the lab never rm -rf's it."""
    for kind in ("dir", "btrfs", "zvol"):
        files = LL.lab_files(kind, "/var/lib/libvirt/images", 1536)
        funcs = files["lab-down.sh"]
        assert 'rm -rf "$STORE"' not in funcs and 'rm -rf "$IMGDIR"' not in funcs
        assert 'zfs destroy -r "$STORE"' not in funcs
    with pytest.raises(ValueError):
        LL.lab_files("dir; rm -rf /", "/x", 1536)


def test_broken_module_files_are_reported_not_fatal(tmp_path):
    good = open(MODS[0]["_file"], "rb").read()
    (tmp_path / "01.toml").write_bytes(good)
    (tmp_path / "02.toml").write_text('id = "02-x"\nnumber = "2"\ntitle = "t"\ntime = "1"\nintro = "i"\n'
                                       '[[exercise]]\nid = "a"\ntitle = "a"\nsteps = "s"\ncheck = ["oops"]\n')
    (tmp_path / "03.toml").write_text('id = "03-x"\nnumber = 3\ntitle = "t"\ntime = "1"\nintro = "i"\nexercise = []\n')
    problems = []
    mods = LL.load_modules([tmp_path], problems)
    assert [m["id"] for m in mods] == [MODS[0]["id"]] and len(problems) == 2


def test_unreadable_progress_is_kept_aside(ll):
    ll.PROGRESS.write_text('{"done": ["01-introduction/aro')         # cut off by a power cut
    assert ll.load_progress()["done"] == []
    assert list(ll.PROGRESS.parent.glob("progress.json.bad-*"))


def test_update_refuses_old_incomplete_or_damaged_files(ll, monkeypatch, tmp_path):
    script = tmp_path / "learn-linux-101.py"
    script.write_text(f'APP_VERSION = "{ll.APP_VERSION}"\nsys.exit(main())\n')
    monkeypatch.setattr(ll, "SCRIPT", script)
    monkeypatch.setattr(ll, "git_checkout", lambda: False)
    newer = "9999.01.01.1"

    def serve(body):
        monkeypatch.setattr(ll, "_http_get", lambda *a, **k: body)
    serve(f'APP_VERSION = "{ll.APP_VERSION}"\nsys.exit(main())\n'.encode())
    assert not ll.install_update("")[0]                                   # not newer
    serve(f'APP_VERSION = "{newer}"\nimport sys\n'.encode())
    assert not ll.install_update(newer)[0]                                # cut off
    serve(f'APP_VERSION = "{newer}"\n# \xff\nsys.exit(main())\n'.encode("latin-1"))
    assert not ll.install_update(newer)[0]                                # not valid UTF-8
    assert ll.APP_VERSION in script.read_text()                           # untouched so far
    serve(f'APP_VERSION = "{newer}"\nimport sys\nsys.exit(main())\n'.encode())
    assert ll.install_update(newer)[0] and newer in script.read_text()


def test_complete_part_after_a_stop_is_checked_not_refetched(ll, monkeypatch):
    """A .part that's already whole: the server answers 416 to the resume — check it instead of failing."""
    import urllib.error
    data = b"whole image " * 1000
    iid = "ubuntu-24.04"
    cfg = ll.load_cfg()
    part = ll.image_path(iid, cfg).with_name(ll.IMAGES[iid]["file"] + ".part")
    part.write_bytes(data)
    monkeypatch.setattr(ll, "expected_hash", lambda i: ("sha256", hashlib.sha256(data).hexdigest()))

    def urlopen(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 416, "Range Not Satisfiable", {}, None)
    monkeypatch.setattr(ll.urllib.request, "urlopen", urlopen)
    ok, msg = ll.download_image(iid, cfg)
    assert ok, msg


def test_lab_scripts_use_sudo_only_where_needed(tmp_path):
    """A disk folder the user can write to (or whose nearest existing parent they can) needs no sudo; one they
    can't does; SUDO= turns it off, SUDO=x is used as given; zvol and btrfs always use it."""
    def sudo_for(kind, store, env_sudo=None):
        funcs = LL.lab_files(kind, str(store))["lab-up.sh"].split("for t in virsh")[0]
        env = {"PATH": "/usr/bin:/bin"} | ({} if env_sudo is None else {"SUDO": env_sudo})
        r = subprocess.run(["bash", "-c", funcs.split("\n", 1)[1].replace('cd "$(dirname', ': "$(dirname')
                            + '\necho "[$SUDO]"'], env=env, capture_output=True, text=True)
        return r.stdout.strip().splitlines()[-1]
    assert sudo_for("dir", tmp_path / "vms" / "deeper") == "[]"
    assert sudo_for("dir", "/proc/ll101-not-writable") == "[sudo]"
    assert sudo_for("dir", "/proc/ll101-not-writable", "") == "[]"
    assert sudo_for("dir", tmp_path, "doas") == "[doas]"
    assert sudo_for("zvol", "tank/ll101") == "[sudo]"
    assert sudo_for("btrfs", tmp_path / "sub") == "[sudo]"


@pytest.mark.parametrize("image", list(LL.IMAGES))
def test_lab_up_checks_the_image_by_the_publishers_name(image, tmp_path):
    """lab-up.sh's verify(), run for real with curl replaced by the publisher's list: it must find the image under
    the name the publisher uses (the last part of its URL — as the app's 💿 page does), not the cache's file name.
    (Found on the first real build, 2026-12-20: "The checksum list doesn't mention ubuntu-24.04.img".)"""
    up = LL.lab_files("dir", str(tmp_path), 1536, image)["lab-up.sh"]
    verify = up[up.index("verify() {"):up.index("\n}\n", up.index("verify() {")) + 3]
    info = up[up.index("img_info() {"):up.index("\n}\n", up.index("img_info() {")) + 3]
    img = tmp_path / "download"
    img.write_bytes(b"pretend image")
    good = hashlib.sha256(b"pretend image").hexdigest()
    pub = LL.IMAGES[image]["url"].rsplit("/", 1)[1]
    sums = f"{'0' * 64} *other.img\n{good} *{pub}\n"
    script = (f"curl() {{ printf '%s' {shlex.quote(sums)}; }}\n{info}\n{verify}\nimg_info {image}\n"
              f"verify {shlex.quote(str(img))}")
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert r.returncode == 0 and "matches" in r.stdout, r.stdout + r.stderr
    assert LL.parse_sums(sums, pub) is not None, "the app's own lookup finds it under the same name"
    bad = subprocess.run(["bash", "-c", script.replace(good, "f" * 64)], capture_output=True, text=True)
    assert bad.returncode == 1 and not img.exists(), "a mismatch deletes the download"


BLKLIST = """ Type   Device   Target   Source
------------------------------------------------
 file   disk     vda      /x/ll-server.qcow2
 file   cdrom    sda      /var/lib/libvirt/boot/virtinst-abc-cloudinit.iso
 file   cdrom    sdb      -
"""


def test_save_point_ejects_the_first_boot_disc_first(monkeypatch):
    """Found on the test bed (2026-12-20): a save point that still named virt-install's deleted first-boot disc
    couldn't be restored. The disc is ejected before every save point; an empty drive is left alone."""
    calls = []

    def virsh(*a, timeout=30):
        calls.append(a)
        return (0, BLKLIST) if a[0] == "domblklist" else (0, "ok")
    monkeypatch.setattr(LL, "virsh", virsh)
    assert LL.save_point("server", "s1", {}, "create")[0]
    names = [c[0] for c in calls]
    assert names == ["domblklist", "change-media", "snapshot-create-as"]
    assert calls[1] == ("change-media", "ll-server", "sda", "--eject", "--live")


def test_a_failed_revert_starts_the_vm_again_and_says_why(monkeypatch):
    state = {"s": "running"}
    calls = []

    def virsh(*a, timeout=30):
        calls.append(a[0])
        if a[0] == "snapshot-revert":
            state["s"] = "shut off"
            return 1, "error: Cannot access storage file '/var/lib/libvirt/boot/virtinst-x-cloudinit.iso'"
        if a[0] == "start":
            state["s"] = "running"
        return 0, ""
    monkeypatch.setattr(LL, "virsh", virsh)
    monkeypatch.setattr(LL, "vm_info", lambda vm, cfg=None: {"state": state["s"]})
    ok, msg = LL.save_point("server", "fresh", {}, "revert")
    assert not ok and "start" in calls and state["s"] == "running"
    assert "names a file that no longer exists" in msg


@pytest.mark.parametrize("answers,said", [([255, 255, 0], False), ([1], True)])
def test_going_back_sets_the_vms_clock(monkeypatch, answers, said):
    """Found on the test bed (2026-12-21): a save point resumes the VM with the clock it had then, and apt refused the
    package lists ("not valid yet") — Module 1's catch-up failed right after going back. The clock is set from this
    computer's (once SSH answers); when it can't be, the learner is told why apt may complain."""
    calls, scripts = [], []
    monkeypatch.setattr(LL, "virsh", lambda *a, timeout=30: (calls.append(a[0]), (0, ""))[1])
    monkeypatch.setattr(LL, "vm_info", lambda vm, cfg=None: {"state": "running"})
    monkeypatch.setattr(LL.time, "sleep", lambda s: None)

    def run_on(vm, script, cfg=None, timeout=60):
        scripts.append(script)
        return answers[min(len(scripts), len(answers)) - 1], ""
    monkeypatch.setattr(LL, "run_on", run_on)
    ok, msg = LL.save_point("server", "fresh", {}, "revert")
    assert ok and calls == ["snapshot-revert"] and len(scripts) == len(answers)
    assert re.search(r"date -u -s @\d{10}", scripts[-1]) and bash_ok(scripts[-1])
    assert ("not valid yet" in msg) == said


def test_a_save_point_of_a_vm_that_was_off_boots_it_without_touching_the_clock(monkeypatch):
    state = {"s": "shut off"}
    monkeypatch.setattr(LL, "virsh", lambda *a, timeout=30: (state.update(s="running") if a[0] == "start" else None,
                                                             (0, ""))[1])
    monkeypatch.setattr(LL, "vm_info", lambda vm, cfg=None: {"state": state["s"]})
    monkeypatch.setattr(LL, "run_on", lambda *a, **k: pytest.fail("no SSH: the VM boots with the right clock"))
    assert LL.save_point("server", "fresh", {}, "revert")[0] and state["s"] == "running"


def test_lab_up_ejects_the_first_boot_disc_when_a_vm_is_ready(tmp_path):
    up = LL.lab_files("dir", str(tmp_path))["lab-up.sh"]
    assert 'eject_seed "$n"; break' in up
    fn = up[up.index("eject_seed() {"):up.index("\n}\n", up.index("eject_seed() {")) + 3]
    script = ("VIRSH=fake\nfake() { if [ \"$1\" = domblklist ]; then printf '%s' " + shlex.quote(BLKLIST) +
              "; else echo \"$@\"; fi; }\n" + fn.replace(">/dev/null 2>&1 || true", "|| true") + "\neject_seed server")
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert r.stdout.strip() == "change-media ll-server sda --eject --live", r.stdout + r.stderr


@pytest.mark.parametrize("vm", ["server", "client"])
def test_user_data_names_the_vm_on_every_family(vm):
    """Found on the test bed (Rocky 9.9, 2026-12-21): with only `hostname:` cloud-init on the Red Hat family looked
    for a full domain name, found none, and named both VMs "localhost" — the prompt then lies about the machine."""
    ud = LL.user_data(vm)
    lines = ud.splitlines()
    assert lines[0] == "#cloud-config"
    assert f"hostname: {vm}" in lines and "prefer_fqdn_over_hostname: false" in lines


def test_a_lesson_warns_when_the_lab_runs_a_system_the_module_isnt_tested_on():
    """Warn, never block: '' on a listed system (or no image set), a warning naming both systems otherwise."""
    m = {"number": 6, "systems": ["ubuntu-24.04", "ubuntu-26.04"]}
    assert LL.system_warning(m, {"image": "ubuntu-24.04"}) == ""
    assert LL.system_warning(m, {"image": "ubuntu-26.04"}) == ""
    assert LL.system_warning(m, {}) == ""
    w = LL.system_warning(m, {"image": "debian-13"})
    assert "Module 6" in w and "Debian 13" in w and "Ubuntu 24.04 LTS and Ubuntu 26.04 LTS" in w
    w3 = LL.system_warning({"number": 2, "systems": ["ubuntu-24.04", "ubuntu-26.04", "debian-13"]}, {"image": "rocky-9"})
    assert "Ubuntu 24.04 LTS, Ubuntu 26.04 LTS and Debian 13; your lab runs Rocky Linux 9" in w3
    assert LL.system_warning({"number": 2, "systems": ["ubuntu-24.04", "ubuntu-26.04", "debian-13"]},
                             {"image": "debian-13"}) == ""
    assert "Ubuntu 24.04" in LL.system_warning({"number": 1}, {"image": "ubuntu-26.04"})   # no systems: 24.04 only
