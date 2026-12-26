# -*- coding: utf-8 -*-
"""Run a program outside Revit without ever waiting for it on Revit's own thread.

    job = Job(path, arguments)       starts it, with no window and nothing to type into
    job.finished()                   True once it has ended. Answers at once
    job.text(), job.code()           what it wrote, and its exit code. Only after finished()
    job.stop()                       ends it, with everything it started
    window(path, arguments)          the same in a console window the person can see

What it writes is read as it comes, both kinds at the same time. Reading one to its end and then the other can lock up
both sides for good: https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.process.standardoutput
"""
import io
import os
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
