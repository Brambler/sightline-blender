"""What the starter runs: `main.py <the starter's pipe>`. Everything else comes down the pipe (starter_line)."""
import json
import os
import sys
from pathlib import Path

ENDING = 20         # seconds the others have to stop when nobody waits for the clip any more. Sightline waits 60 for this program to go
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]        # this add-on's own files, then the render program's
sys.dont_write_bytecode = True


def main():
    import starter_line
    job = starter_line.end_together()       # before anything is started  # noqa: F841
    starter = starter_line.Starter(sys.argv[1])
    asked = starter.request()
    args, data, typed = asked["args"], asked["data"], asked.pop("typed", None)
    os.environ["LOCALAPPDATA"] = asked["local"]     # where the lock for this PC lies, also for a Sightline with settings of its own
    if args[:1] == ["setup"]:
        starter.end_with_it()
        import setup_rows
        starter.answer(json.dumps(setup_rows.answer(args[1:], data, typed)).encode())
    elif args == ["share", "look"]:
        starter.end_with_it()
        import clips
        try:
            starter.answer(clips.look(data, starter.gone.is_set))
        except clips.Refused as no:
            starter.answer(code=1, error=str(no))
        except Exception as fault:      # its words could hold a path
            starter.answer(code=1, error=f"Your computers couldn't be asked ({type(fault).__name__}).")
    elif args[:2] == ["share", "draw"] and len(args) == 3:
        starter.end_with_it(within=ENDING)
        import clips
        code, error = clips.draw(args[2], data, asked["run"], starter.gone.is_set)
        starter.answer(code=code, error=error)
    else:
        starter.answer(code=2, error="This add-on doesn't know that command.")
    starter.close()
    os._exit(0)         # also when something is still waiting for another computer


main()
