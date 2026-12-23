# =========================================================================================
# --- ❓ HELP: one text per page (❓ Help or F1) ---
# =========================================================================================
PAGES: dict[str, str] = {           # view id → title (the menu and the top bar)
    "view-home": "🏠 Home",
    "view-lesson": "▶ Lesson",
    "view-progress": "📈 Progress",
    "view-modules": "🧩 Modules",
    "view-vms": "🖥 Lab VMs",
    "view-images": "💿 OS Images",
    "view-setup": "🏗 Lab Setup",
    "view-updates": "⬆ Updates",
}
MENU: list[tuple[str, list[str]]] = [
    ("Learn", ["view-home", "view-lesson", "view-progress", "view-modules"]),
    ("Lab", ["view-vms", "view-setup", "view-images"]),
    ("App", ["view-updates"]),
]

HELP: dict[str, str] = {
    "view-home": """
# learn-linux-101

Learn Linux by doing. Two small practice machines (VMs) run on your computer: **server** and **client**. Each lab
module walks you through real tasks on them, **checks your work by itself**, and ends with a machine that's been
**broken on purpose** for you to fix.

**Getting started**

1. **🧩 Modules** — install the modules you want to do (start with module 1). Remove them again whenever you like:
   your progress is kept.
2. **🏗 Lab Setup** — choose where the VMs go and which system they run, then build them (10–20 minutes the first
   time). **💿 OS Images** keeps the system images, so they're downloaded only once.
3. **▶ Continue learning** — the lesson opens where you left off. Do the steps in a terminal logged in to a VM;
   the lesson ticks them off as you go.

Keys: **m** menu · **h** home · **l** lesson · **p** progress · **v** lab VMs · **F1** help · **q** quit
""",
    "view-lesson": """
# ▶ Lesson

The exercise you're on. Do the steps in a terminal **logged in to the VM** (🖥 Server terminal / 🖥 Client
terminal opens one). This page checks the VMs every few seconds and ticks each part off by itself; when every
check passes, the exercise is done and the next one opens.

- **💡 Hint** — a nudge. **🔑 Solution** — the commands (try first: it sticks better).
- **✔ Check now** — don't wait for the next automatic check.
- **⏭ Skip** — mark it done without doing it (for an exercise without checks, this is how you finish it).
- **💥 Break it!** — the last exercise of every module: something on the VMs gets broken, you find out what and
  fix it. **↩ Put it back** gives up and undoes the damage.
- **📚 Module…** — do another module. If it builds on modules you haven't finished, a **catch-up** can set the VMs
  up as if you had.

Your progress is saved as you go: closing the app and coming back carries on at the same exercise.
""",
    "view-progress": """
# 📈 Progress

How far you are in every module: exercises done, where you left off, and when you last worked on it. Modules
that aren't installed are listed too (📦), so you can see the whole course.

Enter on a module: **▶ Continue there**, see its exercises, **↺ Start it over** (forgets the ticks; the VMs are
not changed), or mark it done.
""",
    "view-modules": """
# 🧩 Modules

Every lab module is a single file you install and remove on its own. The list comes from the project on GitHub,
so new modules show up here as they're written — no app update needed (unless a module says it needs a newer app).

- **✅ installed** · **⬆ update** a newer version is out · **📦 available** not installed · **✏️ local** installed
  but not in the catalog (one you're writing yourself)
- Every download is checked against the catalog's fingerprint (SHA-256) before it's installed.
- **Removing** a module deletes only its file. Your progress in it is kept for when you install it again.

Modules build on each other, but you don't need the earlier ones installed: when you start a later module, its
catch-up reads what it needs from the catalog.

Writing a module? The format is in `modules/README.md`. Point the app at your folder with
`LL101_MODULES=/path/to/folder ./learn-linux-101.py`.
""",
    "view-vms": """
# 🖥 Lab VMs

The lab's two VMs — **ll-server** and **ll-client** — and their network. Nothing else on this computer is touched.

- **▶ Start / ⏹ Shut down / ⚡ Force off / 🔄 Reboot** — Shut down asks the VM nicely; Force off is pulling the
  plug (use it when it hangs).
- **🖥 Log in** — a terminal logged in to the VM over SSH. **📺 Screen** — the VM's own screen (virt-viewer), for
  when SSH doesn't work: a firewall locked you out, or it doesn't boot.
- **📸 Save point** — a snapshot of the VM to come back to: make one before something risky, then **↩ Go back** if
  it goes wrong. On a folder or Btrfs lab, a running VM's memory is saved too. On a ZFS lab they're ZFS snapshots
  (they need sudo, and going back restarts the VM).
- **⚙ Memory & CPUs** — for the next start (shut it down first).
- **🧱 Rebuild** — throw the VM away and build a fresh one. Afterwards the lesson can catch it up to where you are.
""",
    "view-images": """
# 💿 OS Images

The system images the VMs are made from (official cloud images). They're downloaded **once** into the image cache
and checked against the publisher's checksum, so building or rebuilding the lab doesn't download them again.

- **⬇ Download** — get one (an interrupted download carries on where it stopped). Download it again when a newer
  one is out.
- **✔ Verify** — reads the cached file and checks it's intact, and asks the publisher whether there's a newer one.
- **🗑 Delete** — frees the space. VMs already made from it keep working (the lab keeps its own copy).

The cache folder must be one libvirt can read, so it's outside your home folder
(`/var/lib/libvirt/images/ll101-images` unless you change it). It's made once with sudo, owned by you, so
downloads don't need sudo after that.

The modules are written for **Ubuntu 24.04** and tested on it, **Ubuntu 26.04** and **Debian 13** (Debian leaves
some tools out — parted, ufw, cron, rsync, ZFS — and the lessons say how to add them there). Rocky and Alma are
there to look around: the lessons have "On Rocky/Alma" notes, but a lesson warns that its checks aren't tested there.
""",
    "view-setup": """
# 🏗 Lab Setup

Two kinds of lab:

- **Two VMs** (libvirt/KVM) — every module. Needs KVM and asks for sudo to build.
- **Two containers** (rootless podman) — no KVM and no sudo; about 1 GB. The same names, users and addresses, so
  the lessons read the same. A container has no disks and no netplan: module 6, the ZFS parts of 9 and 11 and the
  DNS exercise of 7 say "needs the VM lab", aren't checked there, and ⏭ Skip moves on. The containers run as your
  own user: even their firewall rules (ufw) stay inside them. They keep their own podman storage (not your own
  images); `lab-podman.sh` in the lab folder is podman with it. Not on an encrypted home or a network disk: podman
  then uses fuse-overlayfs, where a folder's setgid bit (module 1) doesn't work — pick a folder on another disk.

For the VMs, where they go and what they run:

- **The lab folder** holds the lab's plain bash scripts (`lab-up.sh`, `lab-down.sh`, `lab-ssh.sh`) and its SSH key.
  You can read and run the scripts without this app.
- **The system** the VMs run (from 💿 OS Images).
- **Where the disks go** — a folder, a ZFS pool (a zvol per disk) or a Btrfs subvolume. It's asked every time:
  nothing is picked for you. About 6 GB is used, up to about 40 GB if the VMs fill their disks.

**▶ Build / Start** runs `lab-up.sh` in this terminal (it asks for your sudo password). **🧹 Remove the lab**
deletes the VMs and their disks — your progress and the image cache are kept.
""",
    "view-updates": """
# ⬆ Updates

Checks GitHub for a newer learn-linux-101 and installs it. The old version is kept next to the new one
(`learn-linux-101.py.bak-<version>`). If this copy is a git clone, updating runs `git pull` instead.

The app checks by itself at most once a day; **⬆ Update** appears at the top when there's one. Newer versions of
installed **modules** are on 🧩 Modules (⬆ update).
""",
}


