"""A small shot folder with no game data: two players, a kill, a smoke and a grenade."""

import json
import math


def write(folder, frames=16, fps=30):
    folder.mkdir(parents=True)
    rows = ["frame,tick,x,y,z,pitch,yaw,roll,fov"]
    rows += [f"{f},{1000 + (f - 1) * 64 / fps:.6f},{-400 + 4 * f},{10 * math.sin(f / 5):.4f},120,8,{f / 4},0,90"
             for f in range(1, frames + 1)]
    (folder / "camera.csv").write_text("\n".join(rows) + "\n")
    line = [1] * frames
    tracks = [{"id": n, "team": team, "model": None, "alive": line if n == 1 else [1] * 8 + [0] * (frames - 8),
               "pos": [[3.0 * f, 60.0 * (n - 1.5), 0.0] for f in range(frames)], "body_yaw": [0.0] * frames,
               "look": [[0.0, 0.0]] * frames, "clip": [0] * frames, "clip_seconds": [f / fps for f in range(frames)],
               "weapon": [-1] * frames, "crouched": [0] * frames, "airborne": [0] * frames}
              for n, team in ((1, "T"), (2, "CT"))]
    (folder / "players.json").write_text(json.dumps({
        "format": "sightline-players", "version": 1, "frames": frames, "about": "", "clips": ["idle_rifle"],
        "weapons": [], "players": tracks}))
    (folder / "shot.json").write_text(json.dumps({
        "format": "sightline-shot", "version": 1, "made_by": "a test", "name": "Made up", "kind": "path",
        "map": "de_test", "animation": "demo",
        "time": {"tick_rate": 64.0, "start_tick": 1000, "end_tick": 1000 + (frames - 1) * 64 / fps, "fps": fps,
                 "frames": frames},
        "size": [320, 180], "units": "",
        "players": [{"id": 1, "label": "Player 1", "team": "T", "alive": [1, frames]},
                    {"id": 2, "label": "Player 2", "team": "CT", "alive": [1, 8]}],
        "kills": [{"frame": 9, "tick": 1017, "attacker": 1, "victim": 2, "weapon": "ak47", "headshot": True,
                   "at": [24.0, 30.0, 0.0], "from": [24.0, -30.0, 0.0]}],
        "effects": [{"kind": "smoke", "frames": [5, 14], "at": [200.0, 250.0, 0.0]},
                    {"kind": "fire", "frames": [-5, 40], "at": [150.0, -200.0, 0.0]}],
        "grenades": [{"kind": "he", "first_frame": 3, "path": [[10.0 * f, 0.0, 90.0] for f in range(8)]}]}))
