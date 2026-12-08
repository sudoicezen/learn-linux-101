# Writing a module

A module is one TOML file in this folder, named `NN-short-name.toml`. Modules are numbered and build on each
other: module N may assume everything modules 1…N-1 set up.

Learners install and remove modules one by one in the app (🧩 Modules). The list they choose from is
`index.json` in this folder — the catalog, with each file's SHA-256 — which `python3 tools/build.py` writes from
the .toml files. So after adding or changing a module: run the build, run the tests, commit both. Installed
modules live in `~/.local/share/learn-linux-101/modules/`.

While writing one, point the app at this folder instead of the installed modules:

```bash
LL101_MODULES=modules ./learn-linux-101.py
```

```toml
id = "02-files-and-text"          # unique, never changes (progress is stored by it)
number = 2
title = "Files & text"
time = "1–2 hours"                # aim for 1–2 hours: 6–8 exercises plus the break-fix
intro = '''What this module is about, and why.'''
summary = '''Shown when it's done: what they can do now, and what comes next.'''
about = "optional: one line for the catalog (default: the intro's first sentence)"
systems = ["ubuntu-24.04"]        # optional: the systems it's written and tested for (default: Ubuntu 24.04)
requires = "2026.12.07.4"         # optional: the oldest learn-linux-101 that can run it

[[exercise]]
id = "find"                       # unique within the module
title = "Find files"
where = "server"                  # shown to the learner: which VM to work on
intro = '''The idea behind it, in plain words — before any command.'''
steps = '''
  1. numbered steps, one command each, with what it does
'''
hint = "a nudge, not the answer"
solution = '''the commands, for when they're stuck'''
done = "optional: one line that sums up what they just learned"

[[exercise.check]]                # one or more; ALL must pass to tick the exercise off
vm = "server"                     # server or client
run = "test -f /home/lab/found.txt"   # bash, run as root on that VM; exit code 0 = done
says = "found.txt exists"         # what passing means, shown with ✔

[[exercise]]                      # the last exercise of every module is a break-fix
id = "breakfix"
kind = "breakfix"
title = "Something's wrong"
intro = '''The story: what the users report.'''
steps = '''Where to start looking.'''
[exercise.break]                  # run when the learner presses Enter
server = "commands that break something"
[exercise.undo]                   # "u" — give up and put it back
server = "commands that undo it"
[[exercise.check]]
vm = "server"
run = "a test that passes once it's fixed"
says = "fixed"

[catchup]                         # makes the VMs look as if this module was done (for skipping ahead)
server = '''idempotent commands'''
client = '''…'''
```

In any text or command, `{server_ip}`, `{client_ip}` and `{password}` are filled in.

Rules of thumb:

- Explain the idea before the command. Assume nothing beyond the earlier modules.
- One command per step, with what it does. Point out the classic mistake before they make it.
- Checks look at the *result* (the file, the setting, the service), not at which command was typed.
- The break-fix uses what this module taught, and has one clear cause.
- `catchup` must be safe to run twice.
- Run the tests: `python -m pytest -q tests` — they check the format, that every command is valid bash, and
  run module checks against a real Linux.
