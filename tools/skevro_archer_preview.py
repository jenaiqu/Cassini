"""Export the installed ASCII archer and its animation for offline viewing."""
import html
import json
import sys
from itertools import groupby
from pathlib import Path

from skevro.brand import COLS, DURATION, ROWS, frame_at, layers

WIDTH, HEIGHT = COLS, ROWS


def render(pose: str, shown: int) -> tuple[str, str]:
    grid = [[(" ", "") for _ in range(WIDTH)] for _ in range(HEIGHT)]
    for x, y, text, color in layers(pose, shown):
        for offset, glyph in enumerate(text):
            if glyph != " ":
                grid[y][x+offset] = (glyph, color)
    plain = "\n".join("".join(glyph for glyph, _ in row) for row in grid)
    markup = "\n".join("".join(f'<span style="color:{color}">{html.escape(glyph)}</span>' if color else glyph
                               for glyph, color in row) for row in grid)
    return plain, markup


def storyboard() -> list[dict]:
    frames = []
    for (pose, shown), times in groupby(range(DURATION), key=frame_at):
        label = pose.capitalize()
        if pose == "draw" and frames[-1]["label"] == "Release":
            label = "Settle"
        elif pose == "assemble" and shown == 100:
            label = "Assembled"
        plain, markup = render(pose, shown)
        frames.append(dict(label=label, ms=len(list(times)), text=plain, markup=markup))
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
pre{font:min(15px,1.75cqw)/1.1 monospace;color:#d8dee8;margin:0;white-space:pre}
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
  art.innerHTML = frames[i].markup;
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
    panels = "".join(f'<details><summary>{f["label"]}</summary><pre>{f["markup"]}</pre></details>'
                     for f in selected)
    data = json.dumps(frames).replace("<", "\\u003c")
    return TEMPLATE.replace("%%PANELS%%", panels).replace("%%DATA%%", data)


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(preview(), encoding="utf-8")
