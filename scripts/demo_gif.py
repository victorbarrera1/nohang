"""Render docs/demo.gif by running the real nohang on a small Node project.

Usage:  pip install pillow && python scripts/demo_gif.py      (needs Node 20+)

The project has five scripts: tests that return, tests in watch mode, a dev server,
a check that asks a question when .env is missing, and a deploy script nohang won't touch.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DEMO = ["nohang --tty --timeout 5 --write AGENTS.md", "cat AGENTS.md"]
FILES = {
    "package.json": """{
  "name": "shop",
  "private": true,
  "scripts": {
    "test": "node --test",
    "test:watch": "node --test --watch",
    "dev": "node server.js",
    "check:env": "node scripts/check-env.js",
    "deploy": "node scripts/deploy.js"
  }
}
""",
    "server.js": (
        'const http = require("node:http");\n'
        'http.createServer((req, res) => res.end("shop"))'
        '.listen(5173, () => console.log("Listening on http://localhost:5173"));\n'
    ),
    "scripts/check-env.js": (
        'const fs = require("node:fs");\nconst readline = require("node:readline");\n'
        'if (fs.existsSync(".env") || process.env.CI) { console.log("env ok"); process.exit(0); }\n'
        "const rl = readline.createInterface({ input: process.stdin, output: process.stdout });\n"
        'rl.question("No .env found. Create one now? (y/N) ", (a) => { rl.close(); });\n'
    ),
    "test/cart.test.mjs": (
        "import test from 'node:test';\nimport assert from 'node:assert';\n"
        "test('cart total', () => assert.equal(Math.round(19.99 * 300), 5997));\n"
    ),
}

WIDTH, HEIGHT = 1180, 560
MARGIN, LINE, SIZE = 22, 23, 16
BG, FG, PROMPT, GREY = (24, 26, 33), (230, 232, 238), (126, 211, 133), (140, 146, 160)
RED, YELLOW, GREEN, BLUE = (240, 113, 120), (229, 192, 123), (126, 211, 133), (130, 170, 255)
FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/Library/Fonts/Menlo.ttc",
    "C:/Windows/Fonts/consola.ttf",
]


def font() -> ImageFont.FreeTypeFont:
    for path in FONTS:
        if Path(path).exists():
            return ImageFont.truetype(path, SIZE)
    return ImageFont.load_default()


def run(project: Path, command: str) -> list[str]:
    if command.startswith("cat "):
        return (project / command.split()[1]).read_text(encoding="utf-8").rstrip().splitlines()
    args = [sys.executable, "-m", "nohang", *command.split()[1:]]
    env = {**os.environ, "NO_COLOR": "1", "PYTHONPATH": str(ROOT / "src")}
    out = subprocess.run(args, cwd=project, capture_output=True, text=True, env=env, encoding="utf-8")
    lines = (out.stdout + out.stderr).rstrip().splitlines()
    return [line.replace("0.1.0.dev0", "0.1.0") for line in lines if not line.startswith("nohang: added")]


def color(line: str) -> tuple[int, int, int]:
    s = line.strip()
    if s.startswith("✓"):
        return GREEN
    if s.startswith(("?", "↻")):
        return RED
    if s.startswith(("◉", "…")):
        return YELLOW
    if s.startswith("→ use"):
        return GREEN
    if s.startswith(("→", "·", "nohang ", "<!--", "_")):
        return GREY
    if s.startswith("#"):
        return BLUE
    return FG


def frame(lines, fnt, cursor: bool) -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        draw.ellipse((MARGIN + i * 22, 12, MARGIN + i * 22 + 12, 24), fill=c)
    visible = lines[-((HEIGHT - 50) // LINE) :]
    y = 44
    for text, col in visible:
        if text.startswith("$ "):
            draw.text((MARGIN, y), "$", font=fnt, fill=PROMPT)
            draw.text((MARGIN + 20, y), text[2:], font=fnt, fill=FG)
        else:
            draw.text((MARGIN, y), text, font=fnt, fill=col)
        y += LINE
    if cursor and visible:
        last = visible[-1][0]
        x = MARGIN + (fnt.getlength(last[2:]) + 20 if last.startswith("$ ") else 0)
        draw.rectangle((x + 2, y - LINE + 3, x + 11, y - 3), fill=GREY)
    return img


def main(commands: list[str]) -> None:
    fnt = font()
    frames, durations, screen = [], [], []

    def add(cursor: bool, ms: int) -> None:
        frames.append(frame(screen, fnt, cursor))
        durations.append(ms)

    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "shop"
        for rel, text in FILES.items():
            path = project / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        for n, command in enumerate(commands):
            output = run(project, command)
            screen.append(("$ ", FG))
            add(True, 400)
            for i in range(2, len(command) + 1, 2):
                screen[-1] = ("$ " + command[:i], FG)
                add(True, 50)
            screen[-1] = ("$ " + command, FG)
            add(True, 500)
            for line in output:
                screen.append((line, color(line)))
                add(False, 70)
            add(False, 4500 if n == len(commands) - 1 else 3200)
            screen.clear()
    screen.append(("$ ", FG))
    add(True, 1200)
    target = ROOT / "docs" / "demo.gif"
    pal = [f.quantize(colors=32, method=Image.Quantize.MEDIANCUT) for f in frames]
    pal[0].save(target, save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True)
    print(f"{target} ({target.stat().st_size // 1024} KB, {len(frames)} frames)")


if __name__ == "__main__":
    main(sys.argv[1:] or DEMO)
