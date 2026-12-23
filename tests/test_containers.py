"""The container lab (rootless podman): its scripts, run with a stand-in podman, and how the app and the lessons
treat VM-only exercises. No real podman needed."""
import os
import re
import subprocess

import pytest
from conftest import LL, MODS


def bash_ok(script: str) -> bool:
    return subprocess.run(["bash", "-n"], input=script, text=True, capture_output=True).returncode == 0


@pytest.mark.parametrize("image", list(LL.container_images()))
def test_container_lab_scripts(image):
    files = LL.ct_lab_files(image)
    assert set(files) == {"lab-up.sh", "lab-down.sh", "lab-ssh.sh", "Containerfile"}
    for name, text in files.items():
        if name.endswith(".sh"):
            assert bash_ok(text), name
        assert "@@" not in text, name
    up, cf = files["lab-up.sh"], files["Containerfile"]
    assert f"FROM {LL.IMAGES[image]['container']}" in cf and "CMD [\"/sbin/init\"]" in cf
    assert "policy-rc.d" in cf and "90-cloud-init-users" in cf and "50-cloud-init.conf" in cf
    assert "--systemd=always" in up and "--no-hosts" in up and f"--cap-add {LL.CT_CAPS}" in up
    assert '-p "127.0.0.1:$port:22"' in up                         # ssh only from this computer
    assert f"--subnet {LL.NET}.0/24" in up and LL.PASSWORD in up
    # rootless: nothing runs with sudo (the only "sudo" is the install hint)
    assert not re.search(r"(^|[;&|]\s*)sudo\s", "\n".join(l for l in up.splitlines() if "Install:" not in l), re.M)
    down = files["lab-down.sh"]
    assert 'podman rm -f -t 5 "ll-$n"' in down and "rm -rf" not in down and "prune" not in down
    assert "-p \"$port\"" in files["lab-ssh.sh"] and "lab@127.0.0.1" in files["lab-ssh.sh"]


def test_only_systems_with_a_container_image_are_offered():
    assert set(LL.container_images()) == {"ubuntu-24.04", "ubuntu-26.04", "debian-13"}
    assert LL.ct_lab_files("rocky-9")["Containerfile"] == LL.ct_lab_files(LL.DEFAULT_IMAGE)["Containerfile"]


def test_ubuntu_images_lose_their_uid_1000_user_and_get_the_tools_the_cloud_image_has():
    u, d = LL.container_file("ubuntu-24.04"), LL.container_file("debian-13")
    assert "userdel -r ubuntu" in u and "unminimize" in u and "ufw" in u
    assert "unminimize" not in d and " ufw" not in d       # Debian's "On Debian" notes add what Debian lacks


FAKE_PODMAN = r'''#!/bin/bash
echo "podman $*" >> "$LOG"
case "$1 $2" in
    "info "*) echo true; exit 0 ;;
    "image exists") exit 1 ;;
    "network exists") exit 1 ;;
    "container exists") exit 1 ;;
    "exec -i") cat > /dev/null; exit 0 ;;
esac
exit 0
'''


def _fake_bin(tmp_path, ssh_rc=0):
    b = tmp_path / "bin"
    b.mkdir()
    (b / "podman").write_text(FAKE_PODMAN)
    (b / "ssh").write_text(f"#!/bin/bash\necho \"ssh $*\" >> \"$LOG\"\nexit {ssh_rc}\n")
    for f in b.iterdir():
        f.chmod(0o755)
    return b


def test_lab_up_builds_the_image_then_the_two_containers(tmp_path):
    lab = tmp_path / "lab"
    lab.mkdir()
    for name, text in LL.ct_lab_files("ubuntu-24.04").items():
        (lab / name).write_text(text)
    log = tmp_path / "log"
    env = {**os.environ, "PATH": f"{_fake_bin(tmp_path)}:{os.environ['PATH']}", "LOG": str(log)}
    r = subprocess.run(["bash", "lab-up.sh"], cwd=lab, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    calls = log.read_text().splitlines()
    assert any(c.startswith("podman build --pull=missing -t localhost/ll101-ubuntu-24.04") for c in calls)
    assert any(c.startswith(f"podman network create --subnet {LL.NET}.0/24") for c in calls)
    for vm, port in LL.CT_PORTS.items():
        run = next(c for c in calls if c.startswith("podman run") and f"--name ll-{vm} " in c)
        assert f"--ip {LL.ip_of(vm)}" in run and f"-p 127.0.0.1:{port}:22" in run and "--no-hosts" in run
        assert any(c.startswith(f"podman exec -i ll-{vm} bash -c") for c in calls)
    assert (lab / "id_lab").exists() and "The lab is up" in r.stdout


def test_going_back_to_a_save_point_makes_the_container_again_from_it(tmp_path):
    lab = tmp_path / "lab"
    lab.mkdir()
    for name, text in LL.ct_lab_files("ubuntu-24.04").items():
        (lab / name).write_text(text)
    log = tmp_path / "log"
    env = {**os.environ, "PATH": f"{_fake_bin(tmp_path)}:{os.environ['PATH']}", "LOG": str(log),
           "LAB_FROM": "localhost/ll101-save-server:fresh"}
    r = subprocess.run(["bash", "lab-up.sh", "server"], cwd=lab, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    calls = log.read_text().splitlines()
    assert "podman rm -f ll-server" in calls
    run = [c for c in calls if c.startswith("podman run")]
    assert len(run) == 1 and run[0].endswith("localhost/ll101-save-server:fresh") and "--name ll-server " in run[0]


def test_the_app_runs_checks_in_a_container_through_podman_exec(ll, tmp_path, monkeypatch):
    log = tmp_path / "log"
    monkeypatch.setenv("PATH", f"{_fake_bin(tmp_path)}:{os.environ['PATH']}")
    monkeypatch.setenv("LOG", str(log))
    cfg = {"kind": "container", "dir": str(tmp_path / "lab")}
    assert LL.run_on("server", "true", cfg, timeout=20)[0] == 0
    assert "podman exec -i ll-server bash -c" in log.read_text()
    # podman's own "no such container" is 255 (the lab isn't up), not a check that failed
    (tmp_path / "bin" / "podman").write_text("#!/bin/bash\necho 'Error: no such container ll-server' >&2\nexit 125\n")
    assert LL.run_on("server", "true", cfg, timeout=20)[0] == 255
    assert LL.lab_kind({}) == "vm" and LL.lab_kind(cfg) == "container"


def test_write_lab_writes_the_container_files(ll, tmp_path):
    cfg = {"kind": "container", "dir": str(tmp_path / "lab"), "image": "ubuntu-26.04"}
    d = LL.write_lab(cfg)
    assert (d / "Containerfile").read_text().startswith("# learn-linux-101")
    assert "ubuntu:26.04" in (d / "Containerfile").read_text() and os.access(d / "lab-up.sh", os.X_OK)


def test_vm_only_exercises_are_notes_in_the_container_lab():
    m6 = next(m for m in MODS if m["number"] == 6)
    m7 = next(m for m in MODS if m["number"] == 7)
    dns = next(e for e in m7["exercise"] if e["id"] == "dns")
    ports = next(e for e in m7["exercise"] if e["id"] == "ports")
    vm, ct = {"kind": "vm"}, {"kind": "container"}
    assert LL.vm_only_note(m7, dns, vm) == "" and LL.vm_only_note(m6, m6["exercise"][0], vm) == ""
    assert "podman" in LL.vm_only_note(m7, dns, ct) and LL.vm_only_note(m7, ports, ct) == ""
    assert "disks" in LL.vm_only_note(m6, m6["exercise"][0], ct)


def test_catch_up_skips_a_vm_only_module_in_the_container_lab(monkeypatch):
    ran = []
    monkeypatch.setattr(LL, "run_on", lambda vm, s, cfg=None, timeout=60: (ran.append(vm), (0, ""))[1])
    m5, m6 = (next(m for m in MODS if m["number"] == n) for n in (5, 6))
    said = []
    assert LL.catch_up([m5, m6], {"kind": "container"}, said.append)[0]
    assert any("Module 6 — needs the VM lab" in s for s in said) and not any(s.startswith("Module 6 —  ") for s in said)
    ran.clear()
    LL.catch_up([m6], {"kind": "vm"}, said.append)
    assert ran                                 # on VMs it runs as before


def test_every_vm_only_part_says_why():
    for m in MODS:
        for x in [m] + m["exercise"]:
            labs = x.get("labs")
            if labs is not None:
                assert set(labs) <= {"vm", "container"} and labs, (m["id"], x.get("id"))
                if "container" not in labs:
                    assert x.get("vm_only"), (m["id"], x.get("id"))


def test_the_container_lab_leaves_out_vm_only_checks_and_hints():
    m11 = next(m for m in MODS if m["number"] == 11)
    bf = lambda m: next(e for e in m["exercise"] if e["id"] == "breakfix")
    ct = LL.for_lab(m11, {"kind": "container"})
    says = [c["says"] for c in bf(ct)["check"]]
    assert not any(s.startswith(("1. ", "6. ")) for s in says) and len(says) == len(bf(m11)["check"]) - 2
    assert len(bf(ct)["watch"]) == len(bf(m11)["watch"]) - 1
    assert LL.for_lab(m11, {"kind": "vm"}) is m11                 # the VMs see the module as it is
    assert len(ct["exercise"]) == len(m11["exercise"])            # no exercise disappears (progress keys stay)


def test_every_labs_list_names_known_kinds():
    for m in MODS:
        for e in m["exercise"]:
            for x in e.get("check", []) + e.get("watch", []):
                if "labs" in x:
                    assert x["labs"] and set(x["labs"]) <= {"vm", "container"}, (m["id"], e["id"], x["says"][:40])


def test_nothing_that_fills_a_disk_runs_in_a_container(tmp_path):
    """In a container, /data is a folder on the learner's own disk: Module 11's 'disk full' fault would fill it.
    Every break and catch-up is RUN here as if in a container — each command a harmless stand-in that only writes
    its name down — and fallocate / dd must never be reached."""
    log = tmp_path / "called"
    stub = lambda n: f'{n}() {{ echo {n} >> "{log}"; return 0; }}\n'
    names = ("fallocate dd sed systemctl gpasswd ufw chmod chown zpool zfs df mkdir rm usermod mount umount "
             "mkfs.ext4 parted install runuser useradd apt-get tee cp mv ln curl nginx openssl ssh restic").split()
    prelude = "".join(stub(n) for n in names) + "systemd-detect-virt() { return 0; }\n" + \
        f'df() {{ echo df >> "{log}"; printf "Avail\\n5000\\n"; }}\n'     # plenty free: a fill would go ahead
    for m in MODS:
        if not LL.runs_here(m, {"kind": "container"}):
            continue
        scripts = [(e["id"], s) for e in m["exercise"] for s in (e.get("break") or {}).values()] + \
            [("catchup", s) for k, s in (m.get("catchup") or {}).items() if k != "order"]
        for where, s in scripts:
            if not re.search(r"\bfallocate\b|\bdd\s+if=", s):
                continue
            log.write_text("")
            subprocess.run(["bash", "-c", prelude + LL.fill(s).replace("set -e\n", "")], capture_output=True,
                           text=True, timeout=60, env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)})
            called = log.read_text().split()
            assert "fallocate" not in called and "dd" not in called, (m["id"], where)
