# -*- coding: utf-8 -*-
"""The Update button in real IronPython, with programs that behave badly in place of Git and pyrevit.exe: one that writes a lot,
one that never ends, one that asks a question. Needs the .NET 8 SDK and a Linux or Mac shell."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "lib")
sys.path[:0] = [os.path.join(HERE, "simulator"), LIB]
# ---- the notice that a newer Poché is out: Git is started and never waited for, and only a file is read
started = []
diagnostics = types.ModuleType("System.Diagnostics")
diagnostics.Process = types.SimpleNamespace(Start=started.append)
diagnostics.ProcessStartInfo = lambda path, arguments: types.SimpleNamespace(path=path, arguments=arguments, EnvironmentVariables={})
sys.modules["System"], sys.modules["System.Diagnostics"] = types.ModuleType("System"), diagnostics
import poche_outside as outside
work = tempfile.mkdtemp()
try:
    copy, answer = os.path.join(work, "Poche.extension"), os.path.join(work, "Poche", "newest.txt")
    os.makedirs(os.path.join(copy, ".git", "refs", "heads"))
    for name, text in (("HEAD", "ref: refs/heads/main\n"), ("refs/heads/main", "a" * 40 + "\n")):
        with open(os.path.join(copy, ".git", name), "w") as f:
            f.write(text)
    assert not outside.newer(copy, answer)
    outside.git = lambda: None
    assert not outside.look_for_newer(copy, answer) and not started
    outside.git = lambda: "C:\\Git\\git.exe"
    assert outside.look_for_newer(copy, answer) and not outside.look_for_newer(work, answer) and len(started) == 1
    how = started[0]
    assert how.path == "cmd.exe" and how.CreateNoWindow and not how.UseShellExecute and how.EnvironmentVariables == {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
    assert how.arguments == '/d /s /c ""C:\\Git\\git.exe" -C "%s" -c http.lowSpeedLimit=1 -c http.lowSpeedTime=20 ls-remote origin refs/heads/main > "%s" 2>nul"' % (copy, answer)
    for text, says in (("", False), ("fatal: no way in", False), ("a" * 40 + "\trefs/heads/main\n", False), ("b" * 40 + "\trefs/heads/main\n", True)):
        with open(answer, "w") as f:
            f.write(text)
        assert outside.newer(copy, answer) is says, text
    assert not outside.look_for_newer(copy, answer) and len(started) == 1      # asked a moment ago
    os.utime(answer, (1, 1))
    assert outside.look_for_newer(copy, answer) and len(started) == 2
    os.makedirs(os.path.join(copy, ".git", "objects", "bb"))
    with open(os.path.join(copy, ".git", "objects", "bb", "b" * 38), "w"):
        pass
    assert not outside.newer(copy, answer)           # fetched already, or this copy is ahead of it
finally:
    shutil.rmtree(work)
print("NEWER VERSION NOTICE PASSED")

if shutil.which("dotnet") is None or os.name == "nt":
    print("UPDATE TESTS SKIPPED: they need the .NET SDK and a shell")
    sys.exit(0)
import in_ironpython

BUTTON = os.path.join("Poche.tab", "Help.panel", "Update.pushbutton")
OLD, NEW = "a" * 40, "b" * 40


def press(program, seconds=8, packed=False, name="git.exe"):
    """click Update once with this shell script as git.exe, or as pyrevit.exe when there is no Git."""
    work = tempfile.mkdtemp()
    try:
        ext = os.path.join(work, "Poche.extension")
        shutil.copytree(os.path.join(HERE, "..", BUTTON), os.path.join(ext, BUTTON))
        git = os.path.join(ext, ".git")
        os.makedirs(os.path.join(git, "refs", "heads"))
        for part, text in (("HEAD", "ref: refs/heads/main\n"),
                           ("packed-refs" if packed else "refs/heads/main", OLD + (" refs/heads/main\n" if packed else "\n"))):
            with open(os.path.join(git, part), "w") as f:
                f.write(text)
        cli = os.path.join(work, name)
        with open(cli, "w") as f:
            f.write("#!/bin/sh\nGIT=%s\nPID=%s\n%s\n" % (git, os.path.join(work, "pid"), program))
        os.chmod(cli, 0o755)
        out = os.path.join(work, "out.json")
        done = subprocess.run(["dotnet", in_ironpython.console(), os.path.join(in_ironpython.SOURCE, "run_update.py"),
                               os.path.join(ext, BUTTON, "script.py"), str(seconds), out], timeout=60,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                              env=dict(os.environ, IPYPATH=LIB, PATH=work + os.pathsep + os.environ["PATH"]))
        assert done.returncode == 0 and os.path.isfile(out), done.stdout[-2000:]
        with open(out, encoding="utf-8") as f:
            r = json.load(f)
        assert len(r["said"]) == 1 and r["slowest look"] < 0.5, r         # no look holds Revit up
        r["alive"], r["ext"] = False, ext
        if os.path.isfile(os.path.join(work, "pid")):
            time.sleep(0.5)
            with open(os.path.join(work, "pid")) as f:
                r["alive"] = [p for p in f.read().split() if running(p)]
        return r["said"][0], r
    finally:
        shutil.rmtree(work, ignore_errors=True)


def running(pid):
    try:
        with open("/proc/%s/stat" % pid) as f:
            return f.read().split(")")[-1].split()[0] != "Z"
    except (IOError, OSError):
        return False


pull = "echo %s > $GIT/refs/heads/main" % NEW
for name, asks in (("git.exe", '"$1 $2 $3 $4" = "-C ${GIT%/.git} pull --ff-only"'), ("pyrevit.exe", '"$1 $2 $3" = "extensions update Poche"')):
    said, r = press("[ %s ] && %s" % (asks, pull), name=name)
    assert said[0] == u"Poch\u00e9 is updated" and said[2] == "aaaaaaa to bbbbbbb", said
said, r = press(pull, packed=True)
assert said[0] == u"Poch\u00e9 is updated", said
said, r = press("echo Already there")
assert said[0] == "Nothing new came in" and said[2] == "Already there" and not r["opened"], said
# more than a pipe holds, on both, the error side first. Read one after the other, this never ends
said, r = press("head -c 3000000 /dev/zero | tr '\\0' x >&2; head -c 3000000 /dev/zero | tr '\\0' y; exit 1", seconds=20)
assert said[0] == "The update did not finish" and said[2] == "x" * 800 and r["seconds"] < 15, (said[:2], r["seconds"])
said, r = press("echo \"fatal: could not read Username for 'https://github.com': terminal prompts disabled\" >&2; exit 128")
assert "sign in" in said[0] and len(r["opened"]) == 1, said
assert r["opened"][0].startswith('/d /s /k ""') and r["opened"][0].endswith('/git.exe" -C "%s" pull --ff-only"' % r["ext"]), r
# a question gets no answer, and Git is told not to ask
said, r = press('read name; echo "got [$name] $GIT_TERMINAL_PROMPT $GCM_INTERACTIVE"; exit 1')
assert "got [] 0 never" in said[2] and r["seconds"] < 6, said
# never ends: stopped at the limit, with what it started, and a lock left behind is named
said, r = press("echo $$ > $PID; sleep 600 & echo $! >> $PID; touch $GIT/index.lock; wait", seconds=2)
assert said[0] == "The update was stopped" and "no answer in 2 minutes" in said[1] and "index.lock" in said[2], said
assert r["alive"] == [] and r["seconds"] < 8, r
# it ends, but something it started lives on and keeps the pipe open
said, r = press("sleep 5 & exit 0")
assert said[0] == "Nothing new came in" and r["seconds"] < 5, r
print("UPDATE BUTTON PASSED (9 programs, in real IronPython)")
