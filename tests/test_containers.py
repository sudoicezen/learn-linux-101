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
    assert set(files) == {"lab-up.sh", "lab-down.sh", "lab-ssh.sh", "lab-podman.sh", "Containerfile",
                          "Containerfile.rocky"}
    assert "FROM docker.io/rockylinux/rockylinux:9" in files["Containerfile.rocky"]
    assert "90-cloud-init-users" in files["Containerfile.rocky"] and "systemctl enable sshd" in files["Containerfile.rocky"]
    # found building it (2026-12-24): with Rocky's 0000 shadow every SSH login was refused in a rootless container
    assert "chmod 0400 /etc/shadow" in files["Containerfile.rocky"] and "--allowerasing" in files["Containerfile.rocky"]
    # …and logins collided in logind's session 1 (all share audit session id 1) and hung: no pam_systemd there
    assert "/pam_systemd.so/d" in files["Containerfile.rocky"] and "/etc/pam.d/system-auth" in files["Containerfile.rocky"]
    for name, text in files.items():
        if name.endswith(".sh"):
            assert bash_ok(text), name
        assert "@@" not in text, name
    up, cf = files["lab-up.sh"], files["Containerfile"]
    assert f"FROM {LL.IMAGES[image]['container']}" in cf and "CMD [\"/sbin/init\"]" in cf
    assert "policy-rc.d" in cf and "90-cloud-init-users" in cf and "50-cloud-init.conf" in cf
    assert "--systemd=always" in up and "--no-hosts" in up and f"--cap-add {LL.CT_CAPS}" in up
    assert '-p "127.0.0.1:$port:22"' in up                         # ssh only from this computer
    # Debian's image has no /etc/hosts; podman build leaves an empty one, mode 700: only root could look names up
    # (the checks, as root, passed; the learner's curl shop.lab failed — test bed, 2026-12-23)
    assert "chmod 644 /etc/hosts" in up
    assert f"--subnet {LL.NET}.0/24" in up and LL.PASSWORD in up
    # rootless: nothing runs with sudo (the only "sudo" is the install hint)
    assert not re.search(r"(^|[;&|]\s*)sudo\s", "\n".join(l for l in up.splitlines() if "Install:" not in l), re.M)
    down = files["lab-down.sh"]
    assert 'podman rm -f -t 5 "ll-$n"' in down and "prune" not in down
    # the only rm -rf: podman's own folder inside the lab's storage, and only with the lab's mark there
    assert {l.split("rm -rf")[1].split()[0] for l in down.splitlines() if "rm -rf" in l} == {'"$LAB_STORE/root"'}
    for name in ("lab-up.sh", "lab-down.sh", "lab-podman.sh"):     # every podman call uses the lab's own storage
        assert 'podman() { command podman --root "$LAB_STORE/root" --runroot "$LAB_RUN" "$@"; }' in files[name]
        assert "command -v podman" not in files[name]              # a function named podman would always "exist"
    assert "-p \"$port\"" in files["lab-ssh.sh"] and "lab@127.0.0.1" in files["lab-ssh.sh"]


def test_only_systems_with_a_container_image_are_offered():
    assert set(LL.container_images()) == {"ubuntu-24.04", "ubuntu-26.04", "debian-13"}
    assert LL.ct_lab_files("rocky-9")["Containerfile"] == LL.ct_lab_files(LL.DEFAULT_IMAGE)["Containerfile"]


def test_ubuntu_images_lose_their_uid_1000_user_and_get_the_tools_the_cloud_image_has():
    u, d = LL.container_file("ubuntu-24.04"), LL.container_file("debian-13")
    assert "userdel -r ubuntu" in u and "unminimize" in u and "ufw" in u
    assert "unminimize" not in d and " ufw" not in d       # Debian's "On Debian" notes add what Debian lacks


FAKE_PODMAN = r'''#!/bin/bash
root=none
while [ "${1:-}" = --root ] || [ "${1:-}" = --runroot ]; do [ "$1" = --root ] && root=$2; shift 2; done
echo "$root" >> "$LOG.root"
echo "podman $*" >> "$LOG"
case "$1 $2" in
    "info "*) echo true; exit 0 ;;
    "image exists") exit 1 ;;
    "network exists") exit 1 ;;
    "network create") [ -n "${CLASH:-}" ] && { echo "Error: subnet 192.168.124.0/24 is already used on the host or by another config" >&2; exit 125; }; exit 0 ;;
    "container exists") [ -n "${EXISTS:-}" ] && exit 0; exit 1 ;;
    "inspect -f") echo true; exit 0 ;;
    "exec ll-server") [ -n "${NO_SETGID:-}" ] && exit 1; exit 0 ;;
    "system reset") exit 0 ;;
    "unshare rm") shift; exec "$@" ;;
    "exec -i") cat > /dev/null; exit 0 ;;
esac
exit 0
'''


def _fake_bin(tmp_path, ssh_rc=0):
    b = tmp_path / "bin"
    if b.is_dir():
        return b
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
    for vm in LL.VMS:
        port = LL.CT_PORTS[vm]
        run = next(c for c in calls if c.startswith("podman run") and f"--name ll-{vm} " in c)
        assert f"--ip {LL.ip_of(vm)}" in run and f"-p 127.0.0.1:{port}:22" in run and "--no-hosts" in run
        assert any(c.startswith(f"podman exec -i ll-{vm} bash -c") for c in calls)
    assert (lab / "id_lab").exists() and "The lab is up" in r.stdout
    assert not any(c.startswith(("podman run", "podman build")) and "rocky" in c for c in calls), \
        "Module 12's machine only when asked"
    # ./lab-up.sh rocky: its own image from its own file, then that one container alone
    log.write_text("")
    r = subprocess.run(["bash", "lab-up.sh", "rocky"], cwd=lab, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    calls = log.read_text().splitlines()
    assert any(c.startswith("podman build --pull=missing -t localhost/ll101-rocky-9 -f Containerfile.rocky")
               for c in calls)
    runs = [c for c in calls if c.startswith("podman run")]
    assert len(runs) == 1 and "--name ll-rocky " in runs[0] and f"--ip {LL.ip_of('rocky')}" in runs[0]
    assert "-p 127.0.0.1:2230:22" in runs[0] and runs[0].rstrip().endswith("localhost/ll101-rocky-9")


def test_lab_up_explains_when_the_computer_already_uses_the_labs_addresses(tmp_path):
    """podman won't create the network while the VM lab's libvirt network (same range) is up — found on the test bed
    2026-12-23. lab-up.sh stops there, says why and how to free the range, and starts no container."""
    lab = tmp_path / "lab"
    lab.mkdir()
    for name, text in LL.ct_lab_files("ubuntu-24.04").items():
        (lab / name).write_text(text)
    log = tmp_path / "log"
    env = {**os.environ, "PATH": f"{_fake_bin(tmp_path)}:{os.environ['PATH']}", "LOG": str(log), "CLASH": "1"}
    r = subprocess.run(["bash", "lab-up.sh"], cwd=lab, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 1
    assert "already used" in r.stdout and "net-destroy ll101" in r.stdout and "lab-down.sh --all" in r.stdout
    assert not any(c.startswith("podman run") for c in log.read_text().splitlines())


def _lab(tmp_path, store=""):
    lab = tmp_path / "lab"
    lab.mkdir()
    for name, text in LL.ct_lab_files("ubuntu-24.04", store).items():
        (lab / name).write_text(text)
    return lab


def _env(tmp_path, **kw):
    return {**os.environ, "PATH": f"{_fake_bin(tmp_path)}:{os.environ['PATH']}", "LOG": str(tmp_path / "log"), **kw}


def test_the_lab_uses_its_own_podman_storage_never_the_learners(tmp_path, ll, monkeypatch):
    """--root on every call, from the scripts and from the app: the learner's own images are never touched, and the
    storage can live on a disk where setgid works (2026-12-23)."""
    lab = _lab(tmp_path)
    r = subprocess.run(["bash", "lab-up.sh"], cwd=lab, env=_env(tmp_path), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    roots = set((tmp_path / "log.root").read_text().split())
    assert roots == {str(lab / "podman" / "root")}
    assert (lab / "podman" / LL.STORE_MARK).exists()
    (tmp_path / "log.root").unlink()
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:{os.environ['PATH']}")
    monkeypatch.setenv("LOG", str(tmp_path / "log"))
    cfg = {"kind": "container", "dir": str(lab), "ct_store": str(tmp_path / "elsewhere")}
    LL.run_on("server", "true", cfg, timeout=20)
    LL.ct_info("server", cfg)
    LL.save_point("server", "fresh", cfg, "create")
    assert set((tmp_path / "log.root").read_text().split()) == {str(tmp_path / "elsewhere" / "root")}


def test_each_storage_has_its_own_runroot_and_the_scripts_agree_with_the_app(tmp_path):
    """podman caches "its own overlay doesn't work" in the runroot: one shared by two storages carried an encrypted
    home's answer over to a storage on ext4 (test bed, 2026-12-23). The scripts and the app must name the same one."""
    a, b = {"kind": "container", "dir": str(tmp_path), "ct_store": "/var/tmp/x"}, {"kind": "container", "dir": str(tmp_path)}
    assert LL.ct_runroot(a) != LL.ct_runroot(b)
    pm = LL.ct_lab_files("ubuntu-24.04", "/var/tmp/x")["lab-podman.sh"]
    out = subprocess.run(["bash", "-c", pm.replace('podman "$@"\n', "") + 'echo "$LAB_RUN"'], capture_output=True,
                         text=True, env={**os.environ, "XDG_RUNTIME_DIR": "/run/user/77"}).stdout.strip()
    old = os.environ.get("XDG_RUNTIME_DIR")
    os.environ["XDG_RUNTIME_DIR"] = "/run/user/77"
    try:
        assert out == LL.ct_runroot(a)
    finally:
        if old is None:
            os.environ.pop("XDG_RUNTIME_DIR")
        else:
            os.environ["XDG_RUNTIME_DIR"] = old


def test_lab_down_all_empties_only_the_labs_own_storage(tmp_path):
    """A storage folder the learner picked may hold other things: --all removes podman's folder in it and the mark,
    nothing else. lab-up.sh refuses a folder that isn't empty and isn't the lab's."""
    store = tmp_path / "store"
    store.mkdir()
    (store / "mine.txt").write_text("keep me")
    lab = _lab(tmp_path, str(store))
    r = subprocess.run(["bash", "lab-up.sh"], cwd=lab, env=_env(tmp_path), capture_output=True, text=True, timeout=60)
    assert r.returncode == 1 and "isn't empty" in r.stdout and not (store / LL.STORE_MARK).exists()
    (store / "root" / "x").mkdir(parents=True)              # not marked: --all leaves it alone
    r = subprocess.run(["bash", "lab-down.sh", "--all"], cwd=lab, env=_env(tmp_path), capture_output=True, text=True,
                       timeout=60)
    assert r.returncode == 0 and (store / "root" / "x").is_dir()
    assert "podman system reset --force" not in (tmp_path / "log").read_text()
    (store / LL.STORE_MARK).write_text("")                  # the lab's own (made by lab-up.sh before)
    r = subprocess.run(["bash", "lab-down.sh", "--all"], cwd=lab, env=_env(tmp_path), capture_output=True, text=True,
                       timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (store / "mine.txt").read_text() == "keep me" and not (store / "root").exists()
    assert not (store / LL.STORE_MARK).exists()


def test_lab_up_warns_when_setgid_doesnt_work_in_the_containers(tmp_path):
    """fuse-overlayfs (podman's fallback on an encrypted home) ignores a folder's setgid bit: Module 1's shared
    folder would go wrong (test bed, 2026-12-23). lab-up.sh tries it and says what to do."""
    lab = _lab(tmp_path)
    r = subprocess.run(["bash", "lab-up.sh"], cwd=lab, env=_env(tmp_path, EXISTS="1", NO_SETGID="1"),
                       capture_output=True, text=True, timeout=60)
    assert "setgid bit doesn't work" in r.stdout and "Lab Setup" in r.stdout
    r = subprocess.run(["bash", "lab-up.sh"], cwd=lab, env=_env(tmp_path, EXISTS="1"), capture_output=True,
                       text=True, timeout=60)
    assert "setgid" not in r.stdout
    up = LL.ct_lab_files("ubuntu-24.04")["lab-up.sh"]       # the stand-in can't run it: the test itself, as written
    assert 'chmod 2777 "$d"' in up and 'g=$(stat -c %G "$d/f")' in up and '[ "$g" = users ]' in up


def test_preflight_warns_about_storage_on_an_encrypted_home(tmp_path, ll, monkeypatch):
    b = _fake_bin(tmp_path)
    (b / "findmnt").write_text("#!/bin/bash\necho ecryptfs\n")
    (b / "findmnt").chmod(0o755)
    monkeypatch.setenv("PATH", f"{b}:{os.environ['PATH']}")
    monkeypatch.setenv("LOG", str(tmp_path / "log"))
    cfg = {"kind": "container", "dir": str(tmp_path / "lab")}
    assert any("fuse-overlayfs" in p and "setgid" in p for p in LL.preflight(cfg))
    assert (tmp_path / "lab" / "podman" / LL.STORE_MARK).exists()   # the app's first podman call marks it (test bed)
    (b / "findmnt").write_text("#!/bin/bash\necho ext4\n")
    assert not any("fuse-overlayfs" in p for p in LL.preflight(cfg))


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
