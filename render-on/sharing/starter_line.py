"""The program's end of the line to its starter, and what makes both end together. Windows only.

Sightline runs the starter, a small .exe. In the first stage the program runs with the Store's Blender's own Python, which can
only be started through a launcher that returns at once and passes no input on. So the starter makes a named pipe with a random
name, for this account only and for one reader, and only that name is on a command line. Down the pipe comes one line of JSON:

    {"format": "sightline-render-on starter 1", "args": ["setup", "do", "connect"], "data": "<folder>", "local": "<this account's AppData\\Local>",
     "run": "<SIGHTLINE_ADDON_RUN>", "typed": "<what the player typed, or null>"}

and back go a line with the exit code, a line for standard error and then what goes to standard output (`answer`). `typed` can be a code that opens a computer: it
is never written, printed or passed on.
"""
import ctypes
import json
import os
import re
import subprocess
import threading
from ctypes import wintypes

NAME = re.compile(r"\\\\\.\\pipe\\sightline-render-on-[0-9a-f]{32}")
FORMAT = "sightline-render-on starter 1"
LONGEST = 64 * 1024
SYNCHRONIZE, FOREVER, SIGNALLED = 0x00100000, 0xFFFFFFFF, 0
KILL_ON_JOB_CLOSE, EXTENDED_LIMITS = 0x2000, 9

kernel = ctypes.WinDLL("kernel32", use_last_error=True)
for name, gives, takes in (
        ("CreateJobObjectW", wintypes.HANDLE, (wintypes.LPVOID, wintypes.LPCWSTR)),
        ("SetInformationJobObject", wintypes.BOOL, (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)),
        ("AssignProcessToJobObject", wintypes.BOOL, (wintypes.HANDLE, wintypes.HANDLE)),
        ("GetCurrentProcess", wintypes.HANDLE, ()),
        ("OpenProcess", wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)),
        ("WaitForSingleObject", wintypes.DWORD, (wintypes.HANDLE, wintypes.DWORD)),
        ("CloseHandle", wintypes.BOOL, (wintypes.HANDLE,)),
        ("GetNamedPipeServerProcessId", wintypes.BOOL, (wintypes.HANDLE, ctypes.POINTER(wintypes.ULONG)))):
    f = getattr(kernel, name)
    f.restype, f.argtypes = gives, takes


class Basic(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]


class Extended(ctypes.Structure):
    _fields_ = [("Basic", Basic), ("Io", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


def failed(what):
    return OSError(ctypes.get_last_error(), f"{what}: {ctypes.FormatError(ctypes.get_last_error())}")


def end_together():
    """Everything this program starts from now on ends with it, however it ends: Windows closes the one handle to the job then. The
    handle isn't inherited, or a child would keep the job open. It is never closed here, since that would end this program too.

    From a program of the Store, Windows starts what isn't in the same package outside of every job, so SSH would stay behind (tried
    with Blender 5.3.1, 27 December 2026). So each one is put into the job by hand, whoever starts it."""
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise failed("CreateJobObject")
    limits = Extended()
    limits.Basic.LimitFlags = KILL_ON_JOB_CLOSE
    if not kernel.SetInformationJobObject(job, EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)):
        raise failed("SetInformationJobObject")
    if not kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess()):
        raise failed("AssignProcessToJobObject")

    class Together(subprocess.Popen):
        def __init__(self, *args, **named):
            super().__init__(*args, **named)
            if not kernel.AssignProcessToJobObject(job, int(self._handle)):
                fault = failed("AssignProcessToJobObject")
                if self.poll() is None:         # one that has ended already needs no job
                    self.kill()
                    self.wait()
                    raise fault
    subprocess.Popen = Together         # `subprocess.run` takes it from there too
    return job


class Starter:
    """The line to it. `gone` is set when its process has ended."""

    def __init__(self, name):
        if not NAME.fullmatch(name):
            raise ValueError("that isn't the starter's pipe")
        import msvcrt
        self.pipe = open(name, "r+b", buffering=0)
        self.gone = threading.Event()
        pid = wintypes.ULONG()
        if not kernel.GetNamedPipeServerProcessId(msvcrt.get_osfhandle(self.pipe.fileno()), ctypes.byref(pid)):
            raise failed("GetNamedPipeServerProcessId")
        # While its pipe is open that number is still its own.
        self.process = kernel.OpenProcess(SYNCHRONIZE, False, pid.value)
        if not self.process:
            raise failed("OpenProcess")
        threading.Thread(target=self._wait, daemon=True).start()

    def _wait(self):
        if kernel.WaitForSingleObject(self.process, FOREVER) == SIGNALLED:
            self.gone.set()

    def request(self):
        line = bytearray()
        while not line.endswith(b"\n"):
            piece = self.pipe.read(1)
            if not piece or len(line) > LONGEST:
                raise ConnectionError("the starter sent no request")
            line += piece
        r = json.loads(line)
        if r.get("format") != FORMAT or not isinstance(r.get("args"), list) or not isinstance(r.get("data"), str) \
                or not isinstance(r.get("local"), str) or not isinstance(r.get("run"), str):
            raise ValueError("the starter and this program don't fit together")
        return r

    def answer(self, out=b"", code=0, error=""):
        """The one answer, right before the end."""
        data = memoryview(f"{code}\n{' '.join(error.split())}\n".encode() + out)
        while data:
            data = data[self.pipe.write(data):]

    def end_with_it(self, last=None, within=0):
        """When the starter goes, `last` is called, and after `within` seconds this program ends with everything it started."""
        def wait():
            self.gone.wait()
            if last:
                last()
            threading.Event().wait(within)
            os._exit(3)
        threading.Thread(target=wait, daemon=True).start()

    def close(self):
        self.pipe.close()
