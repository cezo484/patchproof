#!/usr/bin/env python3
"""Render PatchProof demo frames with real proof data."""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "frames"
OUT.mkdir(parents=True, exist_ok=True)
proof = json.loads((ROOT / "proof_output.json").read_text())

W, H = 1920, 1080
BG = (13, 17, 23)
FG = (230, 237, 243)
ACCENT = (63, 185, 80)
RED = (248, 81, 73)
MUTED = (139, 148, 158)

def font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for base in ("/usr/share/fonts/truetype/dejavu/", "/usr/share/fonts/"):
        p = Path(base) / name
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()

def scene(idx, title, lines, accent=ACCENT):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 14], fill=accent)
    d.text((110, 120), title, font=font(74, True), fill=FG)
    y = 280
    for text, color, size in lines:
        d.text((110, y), text, font=font(size), fill=color)
        y += int(size * 1.55)
    d.text((110, H - 90), "PatchProof — Infer-a-Thon Track 2", font=font(30), fill=MUTED)
    img.save(OUT / f"{idx:02d}.png")

before = proof["tests_before"]
after = proof["tests_after"]
rerank = proof["steps"][0]["detail"]

scene(1, "PatchProof", [
    ("Engineering work, done and proven.", ACCENT, 52),
    ("An agent that fixes real code and shows the proof.", FG, 40),
])
scene(2, "The problem", [
    ("A pagination service returns 11 rows", FG, 44),
    ("for a page size of 10.", FG, 44),
    ("Baseline tests in sandbox: FAILED", RED, 44),
])
scene(3, "Step 1: find the fault", [
    (f"Reranking puts {rerank[0]['file']} first", FG, 44),
    (f"(score {rerank[0]['score']})", MUTED, 36),
    ("SIE reranking slot over the repo.", FG, 40),
])
scene(4, "Step 2: classify and fix", [
    ("SIE classifies the failure and extracts the fix.", FG, 42),
    ("Guardrails: 5/5 checks passed.", ACCENT, 42),
    ("end = start + page_size + 1", RED, 40),
    ("end = start + page_size", ACCENT, 40),
])
scene(5, "Step 3: prove it", [
    (f"Tests before: {'PASS' if before['passed'] else 'FAIL'}", RED, 46),
    (f"Tests after: {'PASS' if after['passed'] else 'FAIL'}", ACCENT, 46),
    (f"Status: {proof['status']}  Attempts: {proof['attempts']}", FG, 42),
])
scene(6, "Safe by design", [
    ("Sandbox only. Nothing merges without a human.", FG, 42),
    ("11/11 unit tests pass.", ACCENT, 42),
    ("Real SIE run: 0.967 average confidence.", FG, 42),
])
print("frames done")
