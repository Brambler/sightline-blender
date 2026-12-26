"""How long a run still takes, told from its first second. Before the first frame nothing can be counted, so it goes by how long each
step took the last time on this PC, and before there is a last time by what was measured on one PC, corrected as the steps go by."""
import json
import math
import time

# What a step's message begins with, and its seconds: de_cache for the first time, on a PC with an RTX 4070 Ti, 26 December 2026.
STEPS = (("Working out how the players move", 6), ("Loading", 150), ("Preparing map geometry", 135), ("Preparing surface lighting", 215),
         ("Reading", 75), ("Building the surfaces", 300), ("Preparing recorded effects", 185), ("Finalizing", 3), ("Repairing", 5),
         ("Copying", 22), ("Merging", 32), ("Saving the scene", 20), ("Opening the scene", 8), ("Applying the look", 50),
         ("Saving this version", 22), ("Rendering", 0))
NAMES = [name for name, _ in STEPS]
HAD = {"Loading": 6}          # with the map converted before
FRAME = 20.0                  # a finished one, 1920x1080 with 48 samples
STEADY = 300                  # seconds: how much goes by before this run's own speed counts for half
WORK = 1920 * 1080 * 48


LONGEST = 7200         # seconds. A step that took longer slept with the PC


def seconds(value, least=0.0, most=LONGEST):
    """A number out of the file, which can be damaged. Python's JSON also reads NaN and Infinity."""
    value = float(value)
    if not (math.isfinite(value) and least <= value <= most):
        raise ValueError(value)
    return value


class Pace:
    """`frames` more frames of `work` each (pixels times samples) end the run. `file` keeps the times of the last one."""

    def __init__(self, file, place, had, frames, work, begins, now=time.monotonic):
        self.file, self.place, self.now, self.had, self.work = file, place, now, had, work
        try:
            self.known = json.loads(file.read_text(encoding="utf-8")) if file else {}
            self.guess(frames)
        except (OSError, ValueError, TypeError, AttributeError, ArithmeticError, RecursionError):
            self.known = {}
            self.guess(frames)
        self.at, self.took, self.since = NAMES.index(begins), {}, now()

    def guess(self, frames):
        each, was = self.known.get("frame", (FRAME, WORK))
        each, was = seconds(each, 0.001), seconds(was, 1, 1e15)
        speed, last = seconds(self.known.get("speed", 1), 0.001), self.known.setdefault(self.key(self.had), {})
        self.plan = [seconds(last.get(name, (HAD.get(name, s) if self.had else s) * speed)) for name, s in STEPS]
        self.frames = frames * each * (0.3 + 0.7 * self.work / was)     # about a third of a frame is getting its scene ready

    def key(self, had):
        return f"{self.place} {'again' if had else 'first'}"

    def step(self, message):
        """A step begins. Steps only go forward: SourceMVM says some words twice."""
        n = next((i for i, name in enumerate(NAMES) if message.startswith(name) and i > self.at), None)
        if n is not None:
            t = self.now()
            self.took[NAMES[self.at]] = t - self.since
            self.at, self.since = n, t

    def speed(self):
        """How much slower than planned this PC is, as far as the steps behind it say: one step alone says little."""
        planned = sum(self.plan[NAMES.index(n)] for n in self.took)
        return min(4.0, max(0.4, (sum(self.took.values()) + STEADY) / (planned + STEADY)))

    def left(self):
        speed, been = self.speed(), self.now() - self.since
        this = self.plan[self.at] * speed
        return max(this - been, this * 0.1, been * 0.25) + sum(self.plan[self.at + 1:]) * speed + self.frames

    def keep(self, frame=None):
        """For the next time. Only what really ran is taken over."""
        if not self.file:
            return
        if self.took:
            usual = sum((HAD.get(n, s) if self.had else s) for n, s in STEPS if n in self.took)
            if usual > 200 and max(self.took.values()) <= LONGEST:
                self.known["speed"] = round(min(8.0, max(0.2, sum(self.took.values()) / usual)), 2)
            self.known.setdefault(self.key(self.had), {}).update({n: round(s, 1) for n, s in self.took.items() if s <= LONGEST})
        if frame and frame <= LONGEST:
            self.known["frame"] = [round(frame, 2), self.work]
        part = self.file.with_suffix(".part")
        try:
            part.write_text(json.dumps(self.known, indent=1), encoding="utf-8")
            part.replace(self.file)
        except OSError:
            pass        # it only makes the next guess better
