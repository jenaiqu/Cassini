"""Export an offline archer animation for review without changing application branding."""
import html
import json
import sys
from pathlib import Path

WIDTH, HEIGHT = 64, 17
ARCHER = r"""
                      .-____-.
                     /  _   _ \
                    |  / \\_/ \_>
                    |  |  .   _/
                     \__\'-._/
                      / |___/
                ___  /     /|
              .'   '/|    / |
             /      \|   /  |
             \______/|  /   |
                     |___\___|
                    /    |   \
                   /     |    \
                  /     / \    \
                 /_____/   \____\
                /_____/     \_____\
""".strip("\n").replace("\\\\_", "\\_")


def pose(state: str) -> list[str]:
    lines = [list(line[:WIDTH].ljust(WIDTH)) for line in ARCHER.splitlines()]
    lines.append(list(" " * WIDTH))
    low = {"assemble": 2, "raise": 0, "draw": 0, "release": 0, "settle": 1}[state]
    draw = state == "draw"
    bow = ("!", "\\", "\\", ")", ")", ")", ")", ")", "/", "/", "!")
    for y, (x, char) in enumerate(zip((43, 45, 47, 48, 49, 50, 50, 49, 48, 46, 43), bow, strict=True), 2 + low):
        lines[y][x] = char
    for y in range(3, 12):
        x = 43 - (min(y - 2, 12 - y) * 2 if draw else 0)
        lines[y + low][x] = "\\" if draw and y > 7 else "/" if draw else "|"
    first, second = {
        "assemble": (r" \_______o", r"\____________________o"),
        "raise": (r" \___________o", r"\____________________o"),
        "draw": (r" \___o------------------------->", r"\____________________o"),
        "release": (r" \__o", r"\____________________o"),
        "settle": (r" \_________o", r"\____________________o"),
    }[state]
    lines[7 + low][27:27 + len(first)] = first
    lines[8 + low][28:28 + len(second)] = second
    if state == "release":
        lines[7][51:63] = "----------->"
    return ["".join(line) for line in lines]


def storyboard() -> list[dict]:
    source = "".join(pose("assemble"))
    frames = []
    for count in range(48, len(source), 72):
        padded = source[:count].ljust(len(source))
        text = "\n".join(padded[start:start+WIDTH] for start in range(0, len(source), WIDTH))
        frames.append(dict(label="Assemble", ms=28, text=text))
    frames.extend({"label": label, "ms": duration, "text": "\n".join(pose(key))}
                  for key, label, duration in (("assemble", "Assembled", 150), ("raise", "Raise", 240),
                                                ("draw", "Draw", 390), ("release", "Release", 140),
                                                ("settle", "Settle", 300)))
    return frames


TEMPLATE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SKEVRO archer preview</title>
<style>
body{margin:0;background:#0d0f13;color:#e5e8ef;font:16px system-ui}
main{max-width:780px;margin:auto;padding:24px}
header{display:flex;justify-content:space-between;align-items:center;gap:8px}
figure{margin:0;padding:16px;background:#12151c;border:1px solid #2b3140}
figure,details{container-type:inline-size}
pre{font:min(15px,2.45cqw)/1.1 monospace;color:#d8dee8;margin:0;white-space:pre}
button,select{border:1px solid #424b63;background:#171b25;color:inherit;padding:8px}
figcaption,summary{margin:12px 0}
</style>
<main>
<header><h1>SKEVRO</h1><div><button id="replay">Replay</button> <button id="pause">Stop</button></div></header>
<figure><pre id="art" aria-hidden="true"></pre><figcaption id="stage"></figcaption></figure>
<h2>Review frames</h2>%%PANELS%%
</main>
<script>
const frames = %%DATA%%;
const art = document.querySelector('#art'), stage = document.querySelector('#stage');
const reduce = matchMedia('(prefers-reduced-motion: reduce)');
let timer = 0;
function show(i) {
  art.textContent = frames[i].text;
  stage.textContent = frames[i].label + ' / ASCII archer branding preview';
}
function play() {
  clearTimeout(timer);
  if (reduce.matches) { show(frames.length - 1); return; }
  const begun = performance.now();
  function tick() {
    const elapsed = performance.now() - begun;
    let end = 0, index = frames.findIndex(f => { end += f.ms; return elapsed < end; });
    if (index < 0) { show(frames.length - 1); return; }
    show(index);
    timer = setTimeout(tick, Math.max(12, end - elapsed));
  }
  tick();
}
document.querySelector('#replay').onclick = play;
document.querySelector('#pause').onclick = () => { clearTimeout(timer); show(frames.length - 1); };
reduce.addEventListener('change', play);
show(frames.length - 1);
</script></html>"""


def preview() -> str:
    frames = storyboard()
    selected = [frame for frame in frames if frame["label"] != "Assemble"]
    panels = "".join(f'<details><summary>{f["label"]}</summary><pre>{html.escape(f["text"])}</pre></details>'
                     for f in selected)
    data = json.dumps(frames).replace("<", "\\u003c")
    return TEMPLATE.replace("%%PANELS%%", panels).replace("%%DATA%%", data)


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(preview(), encoding="utf-8")
