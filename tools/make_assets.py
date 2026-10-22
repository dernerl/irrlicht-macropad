#!/usr/bin/env python3
"""Generate logo, app icon, keymap and social preview from one pixel sprite.

    python3 tools/make_assets.py

Writes SVGs to assets/, renders PNGs with headless Chrome and writes
assets/AppIcon.icon (Icon Composer format, compiled by launcher/build.sh with
actool). See docs/adr/0006 for the design.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ASSETS = REPO / "assets"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# The sprite lives in the firmware (boot screen); one source for device and graphics.
sys.path.insert(0, str(REPO / "firmware"))
from boot_screen import WISP  # noqa: E402

WORKING, WAITING, READY = "#8b5cf6", "#ff9500", "#34c759"
WORKING_HI, WAITING_HI, READY_HI = "#a78bfa", "#ffad42", "#4fd672"
INK = "#e8f6ff"
FONT = "-apple-system, 'SF Pro Display', 'Helvetica Neue', Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

DEFS = f"""<defs>
  <radialGradient id="vig" cx=".5" cy=".42" r=".6">
    <stop offset="0" stop-color="#14202a"/><stop offset="1" stop-color="#040607"/>
  </radialGradient>
  <filter id="glow" x="-50%" y="-50%" width="200%" height="200%">
    <feGaussianBlur stdDeviation="5"/>
  </filter>
</defs>"""


def sprite(x0, y0, px, fill=INK):
    # One path instead of one rect per pixel: separate rects leave hairline
    # seams between neighbours when anti-aliased.
    d = "".join(
        f"M{x0 + x * px} {y0 + y * px}h{px}v{px}h-{px}z"
        for y, row in enumerate(WISP) for x, c in enumerate(row) if c == "#")
    return f'<path fill="{fill}" d="{d}"/>'


def mark():
    """Icon body on a 128 grid: wisp above three status pixels (design E3)."""
    dots = [(38, WORKING, WORKING_HI), (58, WAITING, WAITING_HI), (78, READY, READY_HI)]
    glow = "".join(f'<rect x="{x}" y="94" width="12" height="12" fill="{c}"/>' for x, c, _ in dots)
    top = "".join(f'<rect x="{x}" y="94" width="12" height="12" fill="{h}"/>' for x, _, h in dots)
    return (f'<rect width="128" height="128" rx="28" fill="url(#vig)"/>'
            + sprite(32, 14, 4)
            + f'<g filter="url(#glow)" opacity=".8">{glow}</g>{top}')


def svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}">{DEFS}{body}</svg>\n')


def keycap(x, y, s, color=None, hi=None, label=""):
    """Glowing keycap (design E1); dark when color is None."""
    r = s * 0.22
    out = ""
    if color:
        out += f'<rect x="{x}" y="{y}" width="{s}" height="{s}" rx="{r}" fill="{color}" filter="url(#glow)" opacity=".75"/>'
    base, face = (color, hi) if color else ("#2a2731", "#36323f")
    out += f'<rect x="{x}" y="{y}" width="{s}" height="{s}" rx="{r}" fill="{base}"/>'
    out += (f'<rect x="{x + s * .15}" y="{y + s * .1}" width="{s * .7}" height="{s * .65}" '
            f'rx="{r * .7}" fill="{face}"/>')
    if label:
        ink = "#16131b" if color else "#d9d4e4"
        out += (f'<text x="{x + s / 2}" y="{y + s * .52}" text-anchor="middle" dominant-baseline="middle" '
                f'font-family="{MONO}" font-weight="600" font-size="{s * .3}" fill="{ink}">{label}</text>')
    return out


def knob(cx, cy, r):
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#2a2731"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r * .78}" fill="#36323f" stroke="#4a4556" '
            f'stroke-width="{r * .08}" stroke-dasharray="{r * .12} {r * .1}"/>'
            f'<rect x="{cx - r * .06}" y="{cy - r * .7}" width="{r * .12}" height="{r * .4}" rx="{r * .06}" fill="#d9d4e4"/>')


# Key, colour, function. Colour only where it means something (ADR 0006).
KEYS = [
    ("1", READY, READY_HI, "Status screen"),
    ("2", None, None, "Dictate (hold)"),
    ("3", None, None, "Playlist"),
    ("4", WORKING, WORKING_HI, "New claude"),
    ("5", None, None, "Lock screen"),
    ("6", WAITING, WAITING_HI, "Jump to waiting"),
]


def keymap():
    w, h, s, gap = 1100, 240, 96, 52
    body = f'<rect width="{w}" height="{h}" rx="22" fill="#18161d"/>'
    for i, (label, c, hi, text) in enumerate(KEYS):
        x = 40 + i * (s + gap)
        body += keycap(x, 40, s, c, hi, label)
        body += (f'<text x="{x + s / 2}" y="178" text-anchor="middle" font-family="{FONT}" '
                 f'font-size="17" fill="#cfcad9">{text}</text>')
    kx = 40 + 6 * (s + gap) + s / 2
    body += knob(kx, 88, 50)
    body += (f'<text x="{kx}" y="178" text-anchor="middle" font-family="{FONT}" font-size="17" '
             f'fill="#cfcad9">Volume</text>'
             f'<text x="{kx}" y="202" text-anchor="middle" font-family="{FONT}" font-size="14" '
             f'fill="#8f89a0">press: play/pause</text>')
    return svg(w, h, body)


def social():
    w, h = 1280, 640
    body = f'<rect width="{w}" height="{h}" fill="#090c10"/>'
    body += f'<g transform="translate(96 150) scale(2.65)">{mark()}</g>'
    body += (f'<text x="520" y="250" font-family="{FONT}" font-weight="700" font-size="76" '
             f'fill="#f2f6fa">irrlicht-macropad</text>')
    body += (f'<text x="522" y="306" font-family="{FONT}" font-size="30" fill="#a9b4c0">'
             f'Claude Code sessions on a desk display,</text>')
    body += (f'<text x="522" y="346" font-family="{FONT}" font-size="30" fill="#a9b4c0">'
             f'with keys that act on them.</text>')
    for i, (label, c, hi, _) in enumerate(KEYS):
        body += keycap(522 + i * 104, 410, 80, c, hi, label)
    body += knob(522 + 6 * 104 + 40, 450, 42)
    return svg(w, h, body)


def app_icon(path):
    """Icon Composer bundle: macOS 26+ masks it and adds the glass look itself.

    A plain .icns lands in a grey tile on macOS 26+. Background is the fill,
    wisp and status pixels are separate layers on the full 1024 canvas.
    """
    shutil.rmtree(path, ignore_errors=True)
    (path / "Assets").mkdir(parents=True)
    dots = "".join(f'<rect x="{x}" y="94" width="12" height="12" fill="{c}"/>'
                   for x, c in ((38, WORKING_HI), (58, WAITING_HI), (78, READY_HI)))
    layer = '<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 128 128">{}</svg>\n'
    (path / "Assets" / "wisp.svg").write_text(layer.format(sprite(32, 14, 4)))
    (path / "Assets" / "dots.svg").write_text(layer.format(dots))
    group = lambda name, shadow: {
        "layers": [{"image-name": f"{name}.svg", "name": name}],
        "shadow": {"kind": shadow, "opacity": 0.5},
        "translucency": {"enabled": False, "value": 0.5},
    }
    icon = {
        "fill": {"solid": "srgb:0.05490,0.07843,0.10196,1.00000"},
        "groups": [group("wisp", "neutral"), group("dots", "layer-color")],
        "supported-platforms": {"squares": ["macOS"]},
    }
    (path / "icon.json").write_text(json.dumps(icon, indent=2) + "\n")


def render(svg_path, png_path, w, h):
    """Rasterise an SVG with headless Chrome (handles the blur filters)."""
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "page.html"
        page.write_text(f'<html><body style="margin:0;background:transparent">'
                        f'<img src="{svg_path.as_uri()}" width="{w}" height="{h}" style="display:block">'
                        f'</body></html>')
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        "--default-background-color=00000000", f"--window-size={w},{h}",
                        f"--screenshot={png_path}", page.as_uri()],
                       check=True, capture_output=True)


def main():
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "logo.svg").write_text(svg(128, 128, mark()))
    # macOS icon grid: 824 px body with 100 px margin on a 1024 canvas.
    (ASSETS / "icon.svg").write_text(
        svg(1024, 1024, f'<g transform="translate(100 100) scale({824 / 128})">{mark()}</g>'))
    (ASSETS / "keymap.svg").write_text(keymap())
    (ASSETS / "social-preview.svg").write_text(social())

    render(ASSETS / "social-preview.svg", ASSETS / "social-preview.png", 1280, 640)
    render(ASSETS / "logo.svg", ASSETS / "logo-512.png", 512, 512)
    app_icon(ASSETS / "AppIcon.icon")
    print("Assets in", ASSETS)


if __name__ == "__main__":
    main()
