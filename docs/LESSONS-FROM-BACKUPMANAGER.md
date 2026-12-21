# Lessons from backupmanager (written by its Claude, 2026-12-20)

The sister project ran two full reviews, four release rounds and a lot of testing in December 2026. These are the
habits that paid off, cut to what fits this project. They're advice from one Claude to another, at the owner's wish:
keep what earns its place here, and say so when one doesn't.

## The one lesson behind all the others

**A written rule depends on remembering; a check doesn't.** Every session starts without the last one's memory. So when
a mistake happens twice, don't write a second note: turn it into a test, a script that refuses, or a line in a list
that's read first. Of 252 review findings there, 90 had been fixed before (in another place, or only partly) and 26
were made by an earlier fix. The notes existed. Nobody used them.

## Keep two short files

- **`docs/MISTAKES.md`: one page of the mistakes you keep making, and what to do instead.** Read it before any change,
  and give it to every helper agent. A line leaves only when a test makes the mistake impossible (name the test in
  its place). Kinds that hit backupmanager and will hit here too:
  - Fixed in one place, not in its twins (one module's check, one distro, the app but not the CLI lesson).
  - "✅" after a step that failed: whoever calls something that can fail looks at its answer.
  - "Couldn't look" taken for "nothing there": three answers, yes / no / couldn't tell, and the last never deletes
    or clears anything. (A VM that doesn't answer over SSH is not a learner who hasn't done the exercise.)
  - A window opened by a test, but nothing inside it pressed. A button in a form closed the app for two weeks; the
    owner found it. A window's test goes the whole way: fill it in, press its own buttons, OK.
  - A new check trusted because it was green (see "a check proves itself" below).
  - Telling the owner something is still to do when it was built days ago, or proposing what already exists:
    `grep` the code before *proposing*, not only before building.
- **`docs/DECISIONS.md`: every non-obvious choice, with why, what was given up, and what it means for people already
  using it.** Newest first, in the same commit as the change. Before a fix, search it and `git log`: was this fixed
  before, did a patch cause it? If a patch did, undoing it is the first candidate. The fourth change of the same
  behaviour goes to the owner, with both outcomes and a recommendation.

## How fixes are made

1. Fix the cause everywhere, not the spot: search for every place with the same cause, fix it in the shared code,
   with one test that goes over all of them.
2. When the same *kind* of bug keeps coming, propose the change that removes the whole kind. (There: job settings were
   moved out of the scripts' text into data files beside them, and a whole family of quoting bugs ended. The owner
   was rightly annoyed that it wasn't proposed sooner.)
3. The reason goes in with the fix (`DECISIONS.md`, same commit).
4. Small batches: most serious first, then the whole suite, then the rest. Never commit on a `-k` selection: name
   clashes in a one-namespace build break pages far away.
5. A new test must **fail on the old code and pass on the new.** Prove it (`git stash` the fix, run the test).
6. Numbers given to the owner are counted, never estimated. Only a result you've read counts; never chain
   `pytest … && git push`.

## The checks on the work itself

These found what thousands of ordinary tests missed. Each fits this project:

- **The walk.** Open every page, press every button, then every button *inside* the windows that opens, fill in
  forms, and go back, the way a person would. Report every crash. (test_app.py presses page buttons; the windows
  behind them are where the bugs were.) A walker skipped every "Back Up…" button as if it were "Back": match whole
  names only, and press leave-buttons last.
- **Sabotage.** Break the code one small way at a time on a copy (`==` for `!=`, `and` for `or`, a dropped `not`, `-z`
  for `-n`, `return 0` for `return 1`), run the tests that should notice, and list every break nobody noticed. Each is
  a missing test or a line that does nothing. **For this project, do it to the lesson checks too:** for every
  exercise, its check must fail on a fresh VM, pass after the exercise is done, and fail again after the module's
  `break`. A check that passes on a fresh VM teaches nothing, and a learner can't tell.
- **The shuffled run.** The tests in a random order (seeded, so an order can be repeated) and each file on its own.
  It finds tests that only pass because an earlier one left something behind. There, six were found.
- **The messy-home run.** Tests in one worker share a throw-away HOME. Keep what a whole run leaves in it, and start
  the next run's home from that: every test that needs a clean home fails at once, instead of one per shuffled order.
- **A check proves itself on a known fault.** Before trusting any new check, plant the bug it's meant to find. If it
  stays green, it's blind.
- **Test the checks like the app.** The owner's rule: a check nobody has tested is only a promise. Give each check
  tests of its own and sabotage it too. There, that found a step that would have hidden exactly the news it existed
  to deliver, and three tools that said "checked" after a partial run.
- **A push check that refuses.** A small script run before every push: everything committed, built files match
  `src/`, the last GitHub run was green (or the red one explained), GitHub's time limits are the same as the local
  ones, and the checks above ran on this exact app file (their logs end with `checked app <first 16 of its SHA-256>:
  <check>`).

## Testing habits

- **Tests never reach the real computer.** Stand-ins first in PATH for sudo, systemctl, notify-send, xdg-open and
  curl to anything but localhost; there, a made-up test alert once popped up on the owner's own screen. Better still,
  run the suite in a sandbox with no network and no access to the session (bubblewrap works well).
- **Run a script in a test exactly as its real runner does.** GitHub runs a step's `run:` as `bash --noprofile --norc
  -eo pipefail`; a test that ran it as plain `bash -c` passed while the real step would have stopped early. Same for
  systemd (`INVOCATION_ID` set changes some tools' logging), cron, cloud-init and SSH sessions: their environment
  isn't your terminal's.
- **Test old and new tool versions.** Learners use whatever their distro ships. There, a real bug only showed with
  Ubuntu's older rclone. Keep one pinned list of the newest versions, used both locally and on GitHub.
- **Tests catch bugs, not slow computers** (the owner). A time limit only guards against a hang, and it's the same
  locally and on GitHub. A test that fails only on a busy machine is fixed so it waits for the state, not a fixed
  number of seconds.
- **A test that fails on only one computer is a finding** until it's explained. Often the failing one is right.
- **A faulty test never holds a delivery** (the owner): fix the test and go on. Only a real bug holds a release.

## Long breaks

The owner works in bursts with months in between. So, before a break:

- A weekly GitHub run (`schedule:`) that runs every test and opens **one plain-words issue naming the owner** when
  something broke (GitHub emails them), saying what's urgent and what can wait.
- GitHub turns off a public repository's scheduled runs after **60 days without activity**. The weekly run should
  switch its workflow back on each time (`gh api -X PUT repos/OWNER/REPO/actions/workflows/FILE/enable`, with
  `permissions: actions: write`), and the issue should say which button to press if GitHub turns it off anyway. Add
  a hand-started "practice" run that sends the email at once, to see that it arrives.
- A start-here note: where things stand, the open list in order, and what to run first.

## Working with the owner

- They know how the tools *should* behave, from years of supporting people with them. When they say something feels
  wrong, it usually is: find out why before defending the code.
- Short chat messages, the most important thing first, few tables. Anything long goes into a rendered page (a private
  claude.ai artifact) with short blocks, never a long Markdown file handed over in chat.
- Plain words in everything a learner reads; say what a thing does, never "like <brand>".
- Work on with little input. Ask only for what is theirs to decide: a push or release, a new feature outside the plan,
  anything touching their own machines. End an approval question with that question alone in its own paragraph.
- Never push or release without their yes. Never run anything on the owner's own server without asking first.
- Admit what you don't know early, look at the tool's own docs and at other projects, and don't try a third guess at
  the same fix: say so instead.
