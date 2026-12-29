# -*- coding: utf-8 -*-
"""Run a program outside Revit without ever waiting for it on Revit's own thread.

    job = Job(path, arguments)       starts it, with no window and nothing to type into
    job.finished()                   True once it has ended. Answers at once
    job.text(), job.code()           what it wrote, and its exit code. Only after finished()
    job.stop()                       ends it, with everything it started
    window(path, arguments)          the same in a console window the person can see
    look_for_newer(folder, answer)   asks GitHub in the background which commit is the newest. Nothing waits for the answer
    newer(folder, answer)            True when the last answer names a commit that this copy doesn't have

What it writes is read as it comes, both kinds at the same time. Reading one to its end and then the other can lock up
both sides for good: https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.process.standardoutput
"""
import io
import os
import time
from System.Diagnostics import Process, ProcessStartInfo


class Job(object):
    def __init__(self, path, arguments):
        start = ProcessStartInfo(path, arguments)
        start.UseShellExecute = False
        start.CreateNoWindow = True
        start.RedirectStandardInput = start.RedirectStandardOutput = start.RedirectStandardError = True
        start.EnvironmentVariables["GIT_TERMINAL_PROMPT"] = "0"          # Git: never ask for a name or a password
        start.EnvironmentVariables["GCM_INTERACTIVE"] = "never"          # nor its sign-in window
        self.process = Process.Start(start)
        self.process.StandardInput.Close()                               # a question gets no answer, so it can't wait for one
        self.reads = [self.process.StandardOutput.ReadToEndAsync(), self.process.StandardError.ReadToEndAsync()]

    def finished(self):
        return bool(self.process.HasExited)

    def code(self):
        return self.process.ExitCode

    def text(self):
        out = []
        for read in self.reads:
            read_all = False
            try:
                read_all = read.Wait(1000)           # at most a second: it has ended, but what it started may live on
                out.append(read.Result if read_all else u"")
            except Exception as ex:
                out.append(u"(%s)" % ex)
        return u"\n".join(x.strip() for x in out if x.strip())

    def stop(self):
        try:
            self.process.Kill(True)                  # with what it started. Only Revit 2025 and newer know this
        except Exception:
            try:
                self.process.Kill()
            except Exception:                        # it ended by itself in the meantime
                return


def window(path, arguments):
    """the same program in a console window that stays open. Nothing in Revit waits for it."""
    Process.Start(ProcessStartInfo(u"cmd.exe", command_line(path, arguments)))


def command_line(path, arguments):
    return u'/d /s /k ""%s" %s"' % (path, arguments)   # with /s, cmd takes off the outer quotes only


def find(name, places):
    """the path of a program: from PATH, or from one of these folders."""
    for d in os.environ.get("PATH", "").split(os.pathsep) + [os.path.expandvars(p) for p in places]:
        if d and os.path.isfile(os.path.join(d, name)):
            return os.path.join(d, name)
    return None


def git():
    return find("git.exe", (r"%ProgramFiles%\Git\cmd", r"%LOCALAPPDATA%\Programs\Git\cmd"))


def answer_file():
    """where the last answer about the newest version is kept on this computer."""
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Poche", "newest.txt")


def look_for_newer(folder, answer, every=1800):
    """ask GitHub for its newest commit and leave the answer in a file, for newer(). The program runs by itself with no window, asks
    nothing, and gives up after some seconds without an answer. Not again within every seconds. True when it was started."""
    tool = git()
    if not tool or not os.path.isdir(os.path.join(folder, ".git")):
        return False
    if os.path.isfile(answer) and 0 <= time.time() - os.path.getmtime(answer) < every:
        return False
    if not os.path.isdir(os.path.dirname(answer)):
        os.makedirs(os.path.dirname(answer))
    start = ProcessStartInfo(u"cmd.exe", u'/d /s /c ""%s" -C "%s" -c http.lowSpeedLimit=1 -c http.lowSpeedTime=20 ls-remote origin refs/heads/main > "%s" 2>nul"' % (
        tool, folder, answer))
    start.UseShellExecute, start.CreateNoWindow = False, True
    start.EnvironmentVariables["GIT_TERMINAL_PROMPT"] = "0"
    start.EnvironmentVariables["GCM_INTERACTIVE"] = "never"
    Process.Start(start)
    return True


def newer(folder, answer):
    """does the last answer name a commit that this copy doesn't have? Reads files, runs nothing. No answer is no."""
    try:
        with io.open(answer, encoding="utf-8", errors="replace") as f:
            there = (f.read().split() or [u""])[0]
    except (IOError, OSError):
        return False
    here = commit(folder)
    if len(there) != 40 or not here or there == here:
        return False
    return not os.path.isfile(os.path.join(folder, ".git", "objects", there[:2], there[2:]))


def commit(folder):
    """the commit a Git folder is at, or None when it can't be read. Reads files, runs nothing."""
    git = os.path.join(folder, ".git")
    try:
        with io.open(os.path.join(git, "HEAD"), encoding="utf-8") as f:
            head = f.read().strip()
        if not head.startswith(u"ref: "):
            return head
        ref = head[5:]
        path = os.path.join(git, *ref.split(u"/"))
        if os.path.isfile(path):
            with io.open(path, encoding="utf-8") as f:
                return f.read().strip()
        with io.open(os.path.join(git, "packed-refs"), encoding="utf-8") as f:
            for line in f:
                if line.strip().endswith(u" " + ref):
                    return line.split()[0]
    except (IOError, OSError):
        return None
    return None
