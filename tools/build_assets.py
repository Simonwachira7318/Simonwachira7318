#!/usr/bin/env python3
"""Build the animated SVG assets used by README.md.

Every visual in the profile README comes from this one script, so the whole
page shares one palette, two typefaces and one animation language.

    pip install pillow numpy fonttools
    python tools/build_assets.py

Fonts (SIL OFL: Space Grotesk, JetBrains Mono) and brand icons (Simple Icons,
Devicon) are downloaded once from pinned versions into tools/.cache/, which is
git-ignored. Fonts are subset to the glyphs each file uses and embedded as
WOFF, so text renders identically on every machine. Every animation starts
from a visible resting state and stops under prefers-reduced-motion.

To change content, edit the data blocks (STACK, PROJECTS, PRINCIPLES, SOCIAL,
SECTIONS) and re-run.
"""
from __future__ import annotations

import base64
import io
import math
import random
import re
import urllib.request
from functools import lru_cache
from pathlib import Path

import numpy as np
from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
CACHE = ROOT / "tools" / ".cache"
PORTRAIT_SRC = ROOT / "tools" / "profile.png"  # background-removed portrait (same photo as itswachira.netlify.app)

GH = "Simonwachira7318"

# ── pinned sources ───────────────────────────────────────────────────────────
SIMPLE_ICONS = "https://cdn.jsdelivr.net/npm/simple-icons@16.35.0/icons/{}.svg"
DEVICON = "https://cdn.jsdelivr.net/gh/devicons/devicon@v2.17.0/icons/{}.svg"
FONT_URLS = {
    ("d", 500): "https://cdn.jsdelivr.net/npm/@fontsource/space-grotesk@5.2.10/files/space-grotesk-latin-500-normal.woff",
    ("d", 700): "https://cdn.jsdelivr.net/npm/@fontsource/space-grotesk@5.2.10/files/space-grotesk-latin-700-normal.woff",
    ("m", 400): "https://cdn.jsdelivr.net/npm/@fontsource/jetbrains-mono@5.2.8/files/jetbrains-mono-latin-400-normal.woff",
    ("m", 600): "https://cdn.jsdelivr.net/npm/@fontsource/jetbrains-mono@5.2.8/files/jetbrains-mono-latin-600-normal.woff",
}

# ── palette ──────────────────────────────────────────────────────────────────
INK = "#070A12"
CARD = "#0B1020"
RAISED = "#111A30"
LINE = "#1C2540"
LINE_HI = "#2A3760"
TEXT = "#E6EDF7"
MUTED = "#9AA4B8"
DIM = "#66728C"
BLUE = "#3D8BFF"
CYAN = "#22D3EE"
VIOLET = "#8B5CF6"


# ── fetching ─────────────────────────────────────────────────────────────────
def fetch(url: str, name: str) -> bytes:
    path = CACHE / name
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(url, headers={"User-Agent": "profile-asset-builder"})
        with urllib.request.urlopen(req, timeout=30) as r:
            path.write_bytes(r.read())
    return path.read_bytes()


# ── type ─────────────────────────────────────────────────────────────────────
FAMILY = {"d": "SG", "m": "JB"}
FALLBACK = {"d": "'Segoe UI',system-ui,-apple-system,sans-serif", "m": "Consolas,'SFMono-Regular',Menlo,monospace"}


def font_bytes(fam: str, wt: int) -> bytes:
    url = FONT_URLS[(fam, wt)]
    return fetch(url, url.rsplit("/", 1)[1])


@lru_cache(None)
def ttfont(fam: str, wt: int) -> TTFont:
    return TTFont(io.BytesIO(font_bytes(fam, wt)))


def measure(s: str, fam: str = "d", wt: int = 500, size: float = 16, ls: float = 0) -> float:
    f = ttfont(fam, wt)
    cmap, hmtx, upem = f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm
    adv = sum(hmtx[cmap.get(ord(ch), cmap[ord("?")])][0] for ch in s)
    return adv * size / upem + ls * len(s)


def wrap(s: str, width: float, fam="d", wt=500, size=14) -> list[str]:
    lines, cur = [], ""
    for word in s.split():
        trial = f"{cur} {word}".strip()
        if measure(trial, fam, wt, size) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + ([cur] if cur else [])


def font_face(fam: str, wt: int, chars: str) -> str:
    opts = subset.Options()
    opts.flavor = "woff"
    opts.layout_features = ["kern"]
    opts.hinting = False
    font = TTFont(io.BytesIO(font_bytes(fam, wt)), recalcTimestamp=False)  # same input → byte-identical SVGs
    sub = subset.Subsetter(opts)
    sub.populate(text=chars + " ")
    sub.subset(font)
    buf = io.BytesIO()
    subset.save_font(font, buf, opts)
    b64 = base64.b64encode(buf.getvalue()).decode()
    return f"@font-face{{font-family:{FAMILY[fam]};font-weight:{wt};src:url(data:font/woff;base64,{b64}) format('woff')}}"


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def n(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


class Svg:
    """Collects markup and the glyphs each font needs, then writes one SVG."""

    def __init__(self, w: float, h: float, title: str):
        self.w, self.h, self.title = w, h, title
        self.css: list[str] = []
        self.defs: list[str] = []
        self.body: list[str] = []
        self.glyphs: dict[tuple[str, int], set[str]] = {}

    def text(self, x, y, s, fam="d", wt=500, size=16, fill=TEXT, anchor="start", ls=0.0, cls="", attrs="") -> str:
        cmap = ttfont(fam, wt).getBestCmap()
        missing = [c for c in s if ord(c) not in cmap]
        if missing:
            raise ValueError(f"glyphs {missing!r} not in font {fam}{wt}: {s!r}")
        self.glyphs.setdefault((fam, wt), set()).update(s)
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        l = f' letter-spacing="{n(ls)}"' if ls else ""
        c = f"{fam} {cls}".strip()
        return (f'<text x="{n(x)}" y="{n(y)}" class="{c}" font-weight="{wt}" font-size="{n(size)}" '
                f'fill="{fill}"{a}{l}{attrs}>{esc(s)}</text>')

    def add(self, *parts: str) -> None:
        self.body.extend(parts)

    def save(self, rel: str) -> Path:
        faces = "".join(font_face(f, w, "".join(sorted(g))) for (f, w), g in sorted(self.glyphs.items()))
        base = (".d{font-family:SG," + FALLBACK["d"] + "}.m{font-family:JB," + FALLBACK["m"] + "}"
                "text{font-variant-ligatures:none}"
                "@media (prefers-reduced-motion:reduce){*{animation:none!important}}")
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
               f'width="{n(self.w)}" height="{n(self.h)}" viewBox="0 0 {n(self.w)} {n(self.h)}" fill="none" '
               f'role="img" aria-labelledby="title"><title id="title">{esc(self.title)}</title>'
               f"<style>{faces}{base}{''.join(self.css)}</style>"
               f"<defs>{''.join(self.defs)}</defs>{''.join(self.body)}</svg>")
        path = OUT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(svg, encoding="utf-8")
        return path


# ── colour helpers ───────────────────────────────────────────────────────────
def rgb(hexstr: str) -> tuple[int, int, int]:
    h = hexstr.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def lum(hexstr: str) -> float:
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in rgb(hexstr))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def legible(color: str, bg: str = RAISED, target: float = 3.4) -> str:
    """Lighten a brand colour toward white until it reads on the dark tiles."""
    r, g, b = rgb(color)
    for t in np.linspace(0, 1, 41):
        c = "#%02X%02X%02X" % tuple(round(v + (255 - v) * t) for v in (r, g, b))
        if contrast(c, bg) >= target:
            return c
    return "#FFFFFF"


# ── icons ────────────────────────────────────────────────────────────────────
# key: (label, source, ref, brand colour or None for multi-colour originals)
ICONS = {
    "reactnative": ("React Native", "si", "react", "#61DAFB"),
    "react": ("React", "si", "react", "#61DAFB"),
    "expo": ("Expo", "si", "expo", "#FFFFFF"),
    "flutter": ("Flutter", "si", "flutter", "#47C5FB"),
    "dart": ("Dart", "si", "dart", "#0175C2"),
    "android": ("Android", "si", "android", "#3DDC84"),
    "java": ("Java", "dv", "java/java-original", None),
    "next": ("Next.js", "si", "nextdotjs", "#FFFFFF"),
    "typescript": ("TypeScript", "si", "typescript", "#3178C6"),
    "javascript": ("JavaScript", "si", "javascript", "#F7DF1E"),
    "html": ("HTML5", "si", "html5", "#E34F26"),
    "css": ("CSS3", "si", "css", "#2965F1"),
    "tailwind": ("Tailwind CSS", "si", "tailwindcss", "#06B6D4"),
    "bootstrap": ("Bootstrap", "si", "bootstrap", "#7952B3"),
    "node": ("Node.js", "si", "nodedotjs", "#5FA04E"),
    "express": ("Express", "si", "express", "#FFFFFF"),
    "php": ("PHP", "si", "php", "#777BB4"),
    "python": ("Python", "si", "python", "#3776AB"),
    "flask": ("Flask", "si", "flask", "#FFFFFF"),
    "csharp": ("C#", "dv", "csharp/csharp-original", None),
    "mysql": ("MySQL", "dv", "mysql/mysql-original", "#4479A1"),  # single-path dolphin; reads better than the SI wordmark
    "postgres": ("PostgreSQL", "si", "postgresql", "#4169E1"),
    "supabase": ("Supabase", "si", "supabase", "#3FCF8E"),
    "prisma": ("Prisma", "si", "prisma", "#FFFFFF"),
    "jupyter": ("Jupyter", "si", "jupyter", "#F37626"),
    "pytorch": ("PyTorch", "si", "pytorch", "#EE4C2C"),
    "huggingface": ("Hugging Face", "si", "huggingface", "#FFD21E"),
    "streamlit": ("Streamlit", "si", "streamlit", "#FF4B4B"),
    "gemini": ("Gemini API", "si", "googlegemini", "#8E75B2"),
    "docker": ("Docker", "si", "docker", "#2496ED"),
    "nginx": ("Nginx", "si", "nginx", "#009639"),
    "linux": ("Linux", "si", "linux", "#FCC624"),
    "actions": ("GitHub Actions", "si", "githubactions", "#2088FF"),
    "vercel": ("Vercel", "si", "vercel", "#FFFFFF"),
    "netlify": ("Netlify", "si", "netlify", "#00C7B7"),
    "git": ("Git", "si", "git", "#F05032"),
    "github": ("GitHub", "si", "github", "#FFFFFF"),
    "vscode": ("VS Code", "dv", "vscode/vscode-original", None),
    "xampp": ("XAMPP", "si", "xampp", "#FB7A24"),
    "figma": ("Figma", "si", "figma", "#F24E1E"),
    "photoshop": ("Photoshop", "dv", "photoshop/photoshop-original", None),
    "canva": ("Canva", "dv", "canva/canva-original", None),
    # social
    "linkedin": ("LinkedIn", "dv", "linkedin/linkedin-plain", "#0A66C2"),
    "gmail": ("Email", "si", "gmail", "#EA4335"),
    "x": ("X", "si", "x", "#FFFFFF"),
    "instagram": ("Instagram", "si", "instagram", "#E4405F"),
    "facebook": ("Facebook", "si", "facebook", "#0866FF"),
}


def icon(key: str, x: float, y: float, size: float, bg: str = RAISED) -> str:
    label, src, ref, color = ICONS[key]
    if src == "si":
        raw = fetch(SIMPLE_ICONS.format(ref), f"si-{ref}.svg").decode()
        d = re.search(r'<path d="([^"]+)"', raw).group(1)
        return (f'<svg x="{n(x)}" y="{n(y)}" width="{n(size)}" height="{n(size)}" viewBox="0 0 24 24">'
                f'<path d="{d}" fill="{legible(color, bg)}"/></svg>')
    raw = fetch(DEVICON.format(ref), f"dv-{ref.split('/')[1]}.svg").decode()
    if color:  # single-colour "plain" glyph
        paths = "".join(f'<path d="{d}"/>' for d in re.findall(r'<path[^>]* d="([^"]+)"', raw))
        return (f'<svg x="{n(x)}" y="{n(y)}" width="{n(size)}" height="{n(size)}" viewBox="0 0 128 128">'
                f'<g fill="{legible(color, bg)}">{paths}</g></svg>')
    data = base64.b64encode(raw.encode()).decode()
    return (f'<image x="{n(x)}" y="{n(y)}" width="{n(size)}" height="{n(size)}" '
            f'xlink:href="data:image/svg+xml;base64,{data}"/>')


ARROW = "M0 8 8 0M2.5 0H8v5.5"  # north-east arrow, 8×8, stroked


def arrow(x, y, color=DIM, scale=1.0) -> str:
    return (f'<path d="{ARROW}" transform="translate({n(x)} {n(y)}) scale({n(scale)})" stroke="{color}" '
            f'stroke-width="{n(1.6 / scale)}" stroke-linecap="round" stroke-linejoin="round"/>')


GLOBE = ('<g fill="none" stroke="{c}" stroke-width="1.7"><circle cx="12" cy="12" r="9.2"/>'
         '<path d="M2.8 12h18.4M12 2.8c2.6 2.6 3.9 5.7 3.9 9.2s-1.3 6.6-3.9 9.2c-2.6-2.6-3.9-5.7-3.9-9.2S9.4 5.4 12 2.8z"/></g>')


# ── portrait ─────────────────────────────────────────────────────────────────
# Portrait look — "hacker": phosphor monitor, CRT lines, code rain and glitches (tinted by HACKER_TINT);
#                 "mono": black and white;  "colour": the original photo with a cinematic grade.
PORTRAIT_STYLE = "hacker"
HACKER_TINT = "blue"  # or "green"
TINTS = {
    "blue": dict(rain="#4DA3FF", head="#DDEEFF", glow=BLUE, sweep=CYAN, disc=("#0A1F4D", "#06112E", "#020610"),
                 stops=[(0, "#00030A"), (.3, "#041634"), (.55, "#1450C8"), (.78, "#4A9BFF"), (.93, "#B8DEFF"), (1, "#EEF7FF")]),
    "green": dict(rain="#2BFF88", head="#D8FFE9", glow="#2BFF88", sweep="#2BFF88", disc=("#0B3A20", "#05170D", "#020A06"),
                  stops=[(0, "#000502"), (.3, "#02200F"), (.55, "#0A7A40"), (.78, "#2FD67C"), (.93, "#A8FFD0"), (1, "#EAFFF3")]),
}
TINT = TINTS[HACKER_TINT]

# Circle (in source-image pixels) that frames the shoulders; the head pops out above it.
SRC_CX, SRC_CY, SRC_R = 296, 372, 226
CROP = (60, 60, 532, 600)


def portrait_data_uri() -> str:
    """The portrait in PORTRAIT_STYLE, as a WebP data URI. Only the photo changes; the scene keeps its colours."""
    im = Image.open(PORTRAIT_SRC).convert("RGBA")
    a = np.asarray(im).astype(np.float32)

    # Pull the cut-out edge in by a pixel and soften it, so no background halo survives on dark.
    A = Image.fromarray(a[..., 3].astype(np.uint8)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.7))
    alpha = np.asarray(A, np.float32)

    sharp = Image.fromarray(a[..., :3].astype(np.uint8)).filter(ImageFilter.UnsharpMask(1.6, 55, 2))
    c = np.asarray(sharp, np.float32) / 255
    # Rim light: a soft band just inside the silhouette, screened on so the figure separates from the disc.
    edge = alpha - np.asarray(A.filter(ImageFilter.MinFilter(13)), np.float32)
    edge = np.asarray(Image.fromarray(edge.clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(4)), np.float32) / 255

    if PORTRAIT_STYLE == "colour":
        c = (0.5 + (c - 0.5) * 1.1).clip(0, 1)                  # a touch more contrast
        luma = (c @ np.array([0.299, 0.587, 0.114], np.float32))[..., None]
        c = (luma + (c - luma) * 1.08).clip(0, 1)                # and saturation
        shade = (1 - luma) ** 2.2 * 0.32                         # cool, blue-violet shadows
        c = c * (1 - shade) + np.array([0.07, 0.11, 0.30], np.float32) * shade
        c = 1 - (1 - c) * (1 - np.array(rgb("#5CB8FF"), np.float32) / 255 * (edge * 0.7)[..., None])
    else:
        # Red-leaning mono mix, the usual portrait choice: smoother skin and a brighter shirt than plain luma.
        g = c @ np.array([0.42, 0.46, 0.12], np.float32)
        g = (0.5 + (g - 0.5) * 1.15).clip(0, 1)
        g = 1 - (1 - g) * (1 - 0.6 * edge)
        if PORTRAIT_STYLE == "hacker":                           # map tones onto the phosphor tint, dark-terminal heavy
            g = g ** 1.35
            stops = TINT["stops"]
            xs, cols = [s for s, _ in stops], np.array([rgb(h) for _, h in stops], np.float32) / 255
            c = np.stack([np.interp(g, xs, cols[:, i]) for i in range(3)], -1)
        else:
            c = np.repeat(g[..., None], 3, axis=-1)

    img = Image.fromarray(np.dstack([c * 255, alpha]).clip(0, 255).astype(np.uint8), "RGBA").crop(CROP)
    buf = io.BytesIO()
    img.save(buf, "WEBP", quality=82, alpha_quality=90, method=6)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


# ── hero ─────────────────────────────────────────────────────────────────────
ORBIT = ["react", "flutter", "node", "typescript", "python", "figma"]  # badges circling the portrait


def orbit_badges(cx: float, cy: float, r: float) -> list[str]:
    """Icon badges spaced round a circle. The parent group spins; each badge counter-spins to stay upright."""
    out = []
    for i, key in enumerate(ORBIT):
        a = math.radians(-60 + i * 360 / len(ORBIT))  # start off the top so none sits behind the head at t=0
        bx, by = cx + r * math.cos(a), cy + r * math.sin(a)
        out.append(f'<g class="upright" style="transform-origin:{bx:.1f}px {by:.1f}px">'
                   f'<circle cx="{n(bx)}" cy="{n(by)}" r="19" fill="{CARD}" stroke="{LINE_HI}" stroke-width="1.5"/>'
                   f'{icon(key, bx - 10, by - 10, 20, CARD)}</g>')
    return out


RAIN_CHARS = "01<>{}[]/=;:$#*+ABCDEF"


def hacker_layers(s: Svg, cx: float, cy: float, R: float) -> tuple[str, str]:
    """Code rain for behind the portrait, and CRT lines + glitch slices for over it. Returns (behind, over)."""
    rnd = random.Random(7318)  # seeded, so rebuilds stay byte-identical
    lh, count = 17, 16
    travel_from, travel_to = cy - R - count * lh, cy + R + lh
    cols, x = [], cx - R + 10
    while x < cx + R:
        dur = rnd.uniform(5, 10)
        spans = "".join(
            f'<tspan x="{n(x)}" y="{j * lh}" fill="{TINT["head"] if j == count - 1 else TINT["rain"]}" '
            f'fill-opacity="{0.12 + 0.88 * (j / (count - 1)) ** 2:.2f}">{esc(rnd.choice(RAIN_CHARS))}</tspan>'
            for j in range(count))  # faint tail above, bright head at the bottom
        cols.append(f'<text class="m rain" font-size="13" font-weight="400" '
                    f'style="animation-duration:{dur:.2f}s;animation-delay:{-rnd.uniform(0, dur):.2f}s">{spans}</text>')
        x += 20
    s.glyphs.setdefault(("m", 400), set()).update(RAIN_CHARS)

    s.css.append(f"""
.rain{{animation:rain 7s linear infinite}}
@keyframes rain{{from{{transform:translateY({travel_from}px)}}to{{transform:translateY({travel_to}px)}}}}
.gA,.gB,.gC{{opacity:0;animation:6.5s steps(1) infinite}}
.gA{{animation-name:gA}}.gB{{animation-name:gB}}.gC{{animation-name:gC}}
@keyframes gA{{0%,90%{{opacity:0;transform:none}}91%{{opacity:.6;transform:translateX(-7px)}}92.5%{{opacity:.6;transform:translateX(5px)}}94%,100%{{opacity:0;transform:none}}}}
@keyframes gB{{0%,91%{{opacity:0;transform:none}}92%{{opacity:.55;transform:translateX(9px)}}93.5%,100%{{opacity:0;transform:none}}}}
@keyframes gC{{0%,90.5%{{opacity:0;transform:none}}91.5%{{opacity:1;transform:translateX(10px)}}93%{{opacity:1;transform:translateX(-4px)}}94%,100%{{opacity:0;transform:none}}}}
""")
    band = lambda i, y, h: f'<clipPath id="band{i}"><rect x="{cx - R - 20}" y="{y}" width="{2 * R + 40}" height="{h}"/></clipPath>'
    s.defs.append(f"""
<pattern id="crt" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="1.6" fill="#000" fill-opacity=".38"/></pattern>
<filter id="solid"><feColorMatrix type="matrix" values="0 0 0 0 1 0 0 0 0 1 0 0 0 0 1 0 0 0 1 0"/></filter>
<filter id="chM" color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values=".55 .55 .55 0 0 .06 .06 .06 0 0 .45 .45 .45 0 0 0 0 0 1 0"/></filter>
<filter id="chC" color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="0 0 0 0 0 .45 .45 .45 0 0 .6 .6 .6 0 0 0 0 0 1 0"/></filter>
<mask id="meMask"><use xlink:href="#me" filter="url(#solid)"/></mask>
{band(1, cy - 104, 14)}{band(2, cy - 40, 10)}{band(3, cy, 16)}
""")
    behind = f'<g clip-path="url(#discClip)" opacity=".6">{"".join(cols)}</g>'
    over = (f'<rect x="{cx - R}" y="0" width="{2 * R}" height="{cy + R}" fill="url(#crt)" mask="url(#meMask)"/>'
            '<g clip-path="url(#band1)"><use class="gA" xlink:href="#me" filter="url(#chM)"/></g>'
            '<g clip-path="url(#band2)"><use class="gB" xlink:href="#me" filter="url(#chC)"/></g>'
            '<g clip-path="url(#band3)"><use class="gC" xlink:href="#me"/></g>')
    return behind, over


def build_hero() -> None:
    W, H = 1200, 500
    s = Svg(W, H, "Simon Wachira — Mobile App Developer, Software Developer and Full-Stack Developer "
                  "based in Nairobi, Kenya. Animated portrait ringed by orbiting technology badges.")
    cx, cy, R = 935, 268, 168
    RO = R + 42  # orbit radius for the badges
    k = R / SRC_R
    ix, iy = cx - (SRC_CX - CROP[0]) * k, cy - (SRC_CY - CROP[1]) * k
    iw, ih = (CROP[2] - CROP[0]) * k, (CROP[3] - CROP[1]) * k
    uri = portrait_data_uri()
    hacker = PORTRAIT_STYLE == "hacker"
    glow = TINT["glow"] if hacker else BLUE  # the portrait's own glow and scan sweep follow its style
    sweep = TINT["sweep"] if hacker else CYAN
    disc = TINT["disc"] if hacker else ("#2447A8", "#14286A", "#0B1433")
    behind, over = hacker_layers(s, cx, cy, R) if hacker else ("", "")
    warm = f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="url(#warm)"/>' if PORTRAIT_STYLE == "colour" else ""

    s.css.append(f"""
.float{{animation:float 7s ease-in-out infinite}}
@keyframes float{{50%{{transform:translateY(-9px)}}}}
.spin{{transform-origin:{cx}px {cy}px;animation:spin 48s linear infinite}}
.spin-r{{transform-origin:{cx}px {cy}px;animation:spin 22s linear infinite reverse}}
@keyframes spin{{to{{transform:rotate(360deg)}}}}
.glow{{animation:glow 5s ease-in-out infinite}}
@keyframes glow{{50%{{opacity:.45}}}}
.scan{{animation:scan 6s cubic-bezier(.6,0,.4,1) infinite}}
@keyframes scan{{0%{{transform:translateY(0);opacity:0}}15%{{opacity:1}}70%{{opacity:1}}85%,100%{{transform:translateY({2 * R + 80}px);opacity:0}}}}
.caret{{animation:blink 1.1s steps(1) infinite}}
@keyframes blink{{50%{{opacity:0}}}}
.pulse{{transform-origin:84px 438px;animation:pulse 2.4s ease-out infinite}}
@keyframes pulse{{0%{{transform:scale(1);opacity:.7}}100%{{transform:scale(3.2);opacity:0}}}}
.orbit{{transform-origin:{cx}px {cy}px;animation:spin 64s linear infinite}}
.upright{{animation:spin 64s linear infinite reverse}}
.arc{{transform-origin:{cx}px {cy}px;animation:spin 9s linear infinite}}
.rise{{animation:rise .9s cubic-bezier(.2,.7,.2,1) both}}
.r2{{animation-delay:.12s}}.r3{{animation-delay:.24s}}.r4{{animation-delay:.36s}}
@keyframes rise{{from{{opacity:0;transform:translateY(14px)}}}}
.sheen{{animation:sheen 7s ease-in-out infinite}}
@keyframes sheen{{0%{{transform:translateX(-500px)}}60%,100%{{transform:translateX(900px)}}}}
""")
    s.defs.append(f"""
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0C1224"/><stop offset="1" stop-color="{INK}"/></linearGradient>
<radialGradient id="halo"><stop offset="0" stop-color="{BLUE}" stop-opacity=".55"/><stop offset=".55" stop-color="{BLUE}" stop-opacity=".12"/><stop offset="1" stop-color="{BLUE}" stop-opacity="0"/></radialGradient>
<radialGradient id="haze"><stop offset="0" stop-color="{VIOLET}" stop-opacity=".28"/><stop offset="1" stop-color="{VIOLET}" stop-opacity="0"/></radialGradient>
<radialGradient id="disc" cx=".5" cy=".38" r=".62"><stop offset="0" stop-color="{disc[0]}"/><stop offset=".55" stop-color="{disc[1]}"/><stop offset="1" stop-color="{disc[2]}"/></radialGradient>
<linearGradient id="ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{CYAN}"/><stop offset=".5" stop-color="{BLUE}"/><stop offset="1" stop-color="{VIOLET}"/></linearGradient>
<linearGradient id="name" x1="72" y1="0" x2="560" y2="0" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{BLUE}"/><stop offset=".55" stop-color="#7DB6FF"/><stop offset="1" stop-color="{VIOLET}"/></linearGradient>
<linearGradient id="scanG" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{sweep}" stop-opacity="0"/><stop offset=".8" stop-color="{sweep}" stop-opacity=".1"/><stop offset="1" stop-color="#FFFFFF" stop-opacity=".28"/></linearGradient>
<radialGradient id="warm" cx=".5" cy=".95" r=".7"><stop offset="0" stop-color="#F97316" stop-opacity=".32"/><stop offset="1" stop-color="#F97316" stop-opacity="0"/></radialGradient>
<linearGradient id="arcG" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{CYAN}" stop-opacity="0"/><stop offset="1" stop-color="{CYAN}"/></linearGradient>
<linearGradient id="sheenG" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".07"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse"><path d="M40 0H0V40" stroke="#FFFFFF" stroke-opacity=".045"/></pattern>
<pattern id="lines" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="1.2" fill="#FFFFFF" fill-opacity=".05"/></pattern>
<radialGradient id="fadeG" cx=".35" cy=".45" r=".75"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#000"/></radialGradient>
<mask id="fade"><rect width="{W}" height="{H}" fill="url(#fadeG)"/></mask>
<clipPath id="card"><rect width="{W}" height="{H}" rx="28"/></clipPath>
<clipPath id="discClip"><circle cx="{cx}" cy="{cy}" r="{R}"/></clipPath>
<clipPath id="pop"><circle cx="{cx}" cy="{cy}" r="{R}"/><rect x="{cx - R}" y="0" width="{2 * R}" height="{cy}"/></clipPath>
<filter id="rim" x="-20%" y="-20%" width="140%" height="140%"><feFlood flood-color="{glow}"/><feComposite in2="SourceAlpha" operator="in"/><feGaussianBlur stdDeviation="10"/></filter>
<image id="me" x="{n(ix)}" y="{n(iy)}" width="{n(iw)}" height="{n(ih)}" xlink:href="{uri}"/>
""")
    nameW = measure("Wachira", "d", 700, 112)
    s.add(
        '<g clip-path="url(#card)">',
        f'<rect width="{W}" height="{H}" fill="url(#bg)"/>',
        f'<rect width="{W}" height="{H}" fill="url(#grid)" mask="url(#fade)"/>',
        f'<circle cx="150" cy="40" r="360" fill="url(#haze)"/>',
        f'<circle cx="{cx}" cy="{cy}" r="330" fill="url(#halo)" class="glow"/>',
        f'<g transform="skewX(-18)"><rect class="sheen" x="0" y="0" width="420" height="{H}" fill="url(#sheenG)"/></g>',
        # window chrome
        *[f'<circle cx="{40 + i * 20}" cy="40" r="5.5" fill="{c}"/>' for i, c in enumerate(("#2A3760", "#2A3760", "#2A3760"))],
        s.text(104, 45, "~/simon-wachira", "m", 400, 14, DIM),
        # copy
        f'<g class="rise">{s.text(72, 146, "// hello, world — I am", "m", 400, 19, BLUE)}</g>',
        f'<g class="rise r2">{s.text(66, 250, "Simon", "d", 700, 112, TEXT, ls=-3)}</g>',
        f'<g class="rise r3">{s.text(66, 356, "Wachira", "d", 700, 112, "url(#name)", ls=-3)}'
        f'<rect class="caret" x="{n(66 + nameW - 3 * 7 + 14)}" y="282" width="10" height="78" rx="2" fill="{CYAN}"/></g>',
        f'<g class="rise r4">{s.text(72, 400, "MOBILE  ·  SOFTWARE  ·  FULL-STACK", "m", 600, 16, MUTED, ls=3)}'
        f'<circle cx="84" cy="438" r="4.5" fill="{CYAN}"/><circle class="pulse" cx="84" cy="438" r="4.5" fill="{CYAN}"/>'
        f'{s.text(98, 443, "Nairobi, Kenya", "m", 400, 14, DIM)}'
        f'{s.text(232, 443, "/  BSc Software Engineering", "m", 400, 14, DIM)}</g>',
        # rings and orbiting badges, drawn behind the avatar so they pass behind the head
        f'<g class="spin"><circle cx="{cx}" cy="{cy}" r="{R + 20}" stroke="url(#ring)" stroke-opacity=".5" stroke-width="1.5" stroke-dasharray="2 9" stroke-linecap="round"/></g>',
        f'<circle cx="{cx}" cy="{cy}" r="{RO}" stroke="{VIOLET}" stroke-opacity=".22"/>',
        f'<g class="orbit">{"".join(orbit_badges(cx, cy, RO))}</g>',
        # avatar
        '<g class="float">',
        f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="url(#disc)"/>',
        f'<g clip-path="url(#discClip)"><rect x="{cx - R}" y="{cy - R}" width="{2 * R}" height="{2 * R}" fill="url(#lines)"/>{warm}</g>',
        behind,
        f'<circle cx="{cx}" cy="{cy}" r="{R}" stroke="url(#ring)" stroke-width="2"/>',
        f'<g class="arc"><circle cx="{cx}" cy="{cy}" r="{R + 7}" stroke="url(#arcG)" stroke-width="3" pathLength="100" '
        f'stroke-dasharray="20 80" stroke-linecap="round"/></g>',
        '<g clip-path="url(#pop)">',
        '<use class="glow" xlink:href="#me" filter="url(#rim)"/>',  # the photo is embedded once and drawn twice
        '<use xlink:href="#me"/>',
        over,
        "</g>",
        f'<g clip-path="url(#discClip)"><rect class="scan" x="{cx - R}" y="{cy - R - 80}" width="{2 * R}" height="80" fill="url(#scanG)"/></g>',
        "</g>",
        "</g>",
        f'<rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="27.5" stroke="{LINE}" stroke-width="1.5"/>',
    )
    s.save("hero.svg")


# ── section header ───────────────────────────────────────────────────────────
SECTIONS = [
    ("about", "About me"),
    ("journey", "Professional journey"),
    ("education", "Education"),
    ("stack", "Tech stack"),
    ("projects", "Featured projects"),
    ("activity", "GitHub activity"),
    ("philosophy", "Philosophy"),
    ("connect", "Connect"),
]


def build_header(i: int, slug: str, title: str) -> None:
    H = 56
    tw = measure(title, "d", 700, 21)
    W = math.ceil(70 + tw + 30)
    s = Svg(W, H, f"{i:02d} — {title}")
    s.css.append(".run{animation:run 6s linear infinite}@keyframes run{from{stroke-dashoffset:100}to{stroke-dashoffset:0}}")
    s.defs.append(f'<linearGradient id="g" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{CYAN}"/>'
                  f'<stop offset="1" stop-color="{VIOLET}"/></linearGradient>')
    s.add(
        f'<rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="{(H - 1.5) / 2}" fill="{CARD}" stroke="{LINE}" stroke-width="1.5"/>',
        f'<rect class="run" x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="{(H - 1.5) / 2}" stroke="url(#g)" '
        f'stroke-width="1.5" pathLength="100" stroke-dasharray="14 86" stroke-linecap="round"/>',
        f'<rect x="8" y="8" width="50" height="40" rx="20" fill="#12204A"/>',
        s.text(33, 33, f"{i:02d}", "m", 600, 14, BLUE, "middle"),
        s.text(72, 35.5, title, "d", 700, 21, TEXT),
    )
    s.save(f"headers/{i:02d}-{slug}.svg")


# ── divider ──────────────────────────────────────────────────────────────────
def build_divider() -> None:
    W, H = 1200, 24
    s = Svg(W, H, "Section divider")
    s.css.append(".pulse{animation:go 6s cubic-bezier(.5,0,.5,1) infinite}@keyframes go{from{transform:translateX(0)}to{transform:translateX(1500px)}}")
    s.defs.append(f"""
<linearGradient id="base" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#8A94A8" stop-opacity="0"/><stop offset=".5" stop-color="#8A94A8" stop-opacity=".45"/><stop offset="1" stop-color="#8A94A8" stop-opacity="0"/></linearGradient>
<linearGradient id="beam" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{BLUE}" stop-opacity="0"/><stop offset=".6" stop-color="{BLUE}"/><stop offset=".9" stop-color="{CYAN}"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/></linearGradient>
<linearGradient id="mg" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#000"/><stop offset=".2" stop-color="#fff"/><stop offset=".8" stop-color="#fff"/><stop offset="1" stop-color="#000"/></linearGradient>
<mask id="m"><rect width="{W}" height="{H}" fill="url(#mg)"/></mask>""")
    s.add(
        f'<rect x="0" y="11.5" width="{W}" height="1" fill="url(#base)"/>',
        f'<g mask="url(#m)"><rect class="pulse" x="-260" y="11" width="220" height="2" rx="1" fill="url(#beam)"/></g>',
        f'<rect x="{W / 2 - 5}" y="7" width="10" height="10" rx="2" transform="rotate(45 {W / 2} 12)" fill="{CARD}" stroke="{BLUE}" stroke-width="1.5"/>',
    )
    s.save("divider.svg")


# ── tech stack ───────────────────────────────────────────────────────────────
STACK = [
    ("Mobile", "Cross-platform and native apps", ["reactnative", "expo", "flutter", "dart", "android", "java"]),
    ("Frontend", "Fast, responsive interfaces", ["react", "next", "typescript", "javascript", "html", "css", "tailwind", "bootstrap"]),
    ("Backend", "APIs, services and business logic", ["node", "express", "php", "python", "flask", "csharp"]),
    ("Databases", "Data modelling and persistence", ["mysql", "postgres", "supabase", "prisma"]),
    ("AI & Data", "Models, notebooks and AI APIs", ["jupyter", "pytorch", "huggingface", "streamlit", "gemini"]),
    ("DevOps & Cloud", "Containers, servers and delivery", ["docker", "nginx", "linux", "actions", "vercel", "netlify"]),
    ("Tools", "The everyday workflow", ["git", "github", "vscode", "xampp"]),
    ("UI/UX & Design", "From wireframe to polished UI", ["figma", "photoshop", "canva"]),
]
CARD_W, PAD = 400, 20
PILL_H, PILL_GAP, ROW_GAP = 34, 7, 10
STACK_TOP = 96  # first pill row


def pill_layout(keys):
    rows, x, row = [], 0.0, []
    for key in keys:
        w = 10 + 16 + 7 + measure(ICONS[key][0], "d", 500, 13.5) + 12
        if row and x + w > CARD_W - 2 * PAD:
            rows.append(row)
            row, x = [], 0.0
        row.append((key, x, w))
        x += w + PILL_GAP
    return rows + [row]


def build_stack_card(i: int, name: str, caption: str, keys: list[str], height: float) -> None:
    s = Svg(CARD_W, height, f"{name}: " + ", ".join(ICONS[k][0] for k in keys))
    s.css.append(".in{animation:in .7s cubic-bezier(.2,.7,.2,1) both}@keyframes in{from{opacity:0;transform:translateY(8px)}}"
                 ".sweep{animation:sw 8s ease-in-out infinite}@keyframes sw{0%{transform:translateX(-160px)}55%,100%{transform:translateX(560px)}}"
                 ".dot{animation:dot 3s ease-in-out infinite}@keyframes dot{50%{opacity:.25}}")
    s.defs.append(f'<linearGradient id="top" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{CYAN}" stop-opacity="0"/>'
                  f'<stop offset=".5" stop-color="{CYAN}"/><stop offset="1" stop-color="{VIOLET}" stop-opacity="0"/></linearGradient>'
                  f'<linearGradient id="rule" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{LINE_HI}"/>'
                  f'<stop offset="1" stop-color="{LINE_HI}" stop-opacity="0"/></linearGradient>'
                  f'<clipPath id="c"><rect width="{CARD_W}" height="{height}" rx="18"/></clipPath>')
    count = f"{len(keys):02d}"
    s.add(
        f'<rect x=".75" y=".75" width="{CARD_W - 1.5}" height="{height - 1.5}" rx="17.5" fill="{CARD}" stroke="{LINE}" stroke-width="1.5"/>',
        f'<g clip-path="url(#c)"><rect class="sweep" x="0" y="0" width="140" height="1.5" fill="url(#top)"/></g>',
        s.text(PAD, 38, f"{i:02d}", "m", 600, 12, BLUE),
        s.text(PAD + 26, 38, name.upper(), "m", 600, 12, TEXT, ls=1.8),
        f'<circle class="dot" cx="{CARD_W - PAD - 3}" cy="34" r="3" fill="{CYAN}"/>',
        s.text(CARD_W - PAD - 14, 38, count, "m", 400, 12, DIM, "end"),
        f'<rect x="{PAD}" y="52" width="{CARD_W - 2 * PAD}" height="1" fill="url(#rule)"/>',
        s.text(PAD, 78, caption, "d", 500, 14, MUTED),
    )
    rows = pill_layout(keys)
    # Centre the pill block in the space left when this card's partner is taller.
    y = STACK_TOP + (height - stack_height(keys)) / 2
    idx = 0
    for row in rows:
        for key, x, w in row:
            px = PAD + x
            s.add(f'<g class="in" style="animation-delay:{idx * 0.06:.2f}s">'
                  f'<rect x="{n(px)}" y="{n(y)}" width="{n(w)}" height="{PILL_H}" rx="10" fill="{RAISED}" stroke="{LINE_HI}"/>',
                  icon(key, px + 10, y + 9, 16),
                  s.text(px + 33, y + 21.5, ICONS[key][0], "d", 500, 13.5, TEXT),
                  "</g>")
            idx += 1
        y += PILL_H + ROW_GAP
    s.save(f"stack/{i:02d}-{re.sub(r'[^a-z]+', '-', name.lower()).strip('-')}.svg")


def stack_height(keys) -> float:
    return STACK_TOP + len(pill_layout(keys)) * (PILL_H + ROW_GAP) - ROW_GAP + 22


def build_stack() -> None:
    heights = [stack_height(k) for _, _, k in STACK]
    for i, (name, caption, keys) in enumerate(STACK):
        pair = heights[i - i % 2: i - i % 2 + 2]
        build_stack_card(i + 1, name, caption, keys, max(pair))


# ── projects ─────────────────────────────────────────────────────────────────
PROJECTS = [
    dict(slug="sdealers", repo="SDealers_APP", title="S!Dealers", kind="MOBILE  ·  E-COMMERCE",
         desc="Shopping app with catalogue, cart, checkout, order tracking and support, "
              "backed by its own REST API with JWT authentication.",
         tech=["React Native", "Expo", "Node.js", "Express", "MySQL"]),
    dict(slug="boma", repo="Boma", title="Boma Properties", kind="FULL-STACK  ·  PROPTECH",
         desc="Property management for rentals and Airbnb: tenants, leases, payments, "
              "maintenance and automated reminders.",
         tech=["Next.js", "TypeScript", "Prisma", "MySQL"], live="boma-lovat.vercel.app"),
    dict(slug="scheduling-agent", repo="AI-Powered-Appointment-Scheduling-Agent", title="AI Scheduling Agent",
         kind="AI  ·  CONVERSATIONAL",
         desc="Books, moves and checks appointments through natural-language chat and voice, "
              "synced with Google Calendar.",
         tech=["Gemini", "React", "TypeScript", "Flask", "PostgreSQL"]),
    dict(slug="aurasync-mail", repo="AuraSync_Mail", title="AuraSync Mail", kind="FULL-STACK  ·  PRODUCTIVITY",
         desc="Branded business mailbox: custom templates with logos and social links, "
              "a full compose editor and light and dark themes.",
         tech=["React", "Tailwind CSS", "Node.js", "PostgreSQL"]),
    dict(slug="wifi-sense", repo="SIGNALS", title="WiFi Sense", kind="SYSTEMS  ·  SENSING",
         desc="Passive Wi-Fi motion and presence sensing for Windows. Receive-only, "
              "with a live web dashboard, tray app and packaged .exe.",
         tech=["Python", "MySQL", "JavaScript", "PowerShell"]),
    dict(slug="text-summarizer", repo="text-summarization-model", title="Text Summarizer", kind="AI  ·  NLP",
         desc="Extractive (TextRank, LexRank, LSA) and abstractive (BART, T5) summarization "
              "with a Streamlit app, CLI and Python API.",
         tech=["Python", "Transformers", "PyTorch", "Streamlit"]),
]
PW = 400


def project_height(p) -> float:
    return 112 + len(wrap(p["desc"], PW - 2 * PAD, size=14)) * 21 + 92


def build_project(i: int, p: dict, H: float) -> None:
    s = Svg(PW, H, f"{p['title']} — {p['desc']} Built with {', '.join(p['tech'])}.")
    s.css.append(".sweep{animation:sw 9s ease-in-out infinite}@keyframes sw{0%{transform:translateX(-200px)}50%,100%{transform:translateX(600px)}}"
                 ".live{transform-box:fill-box;transform-origin:center;animation:lv 2.2s ease-out infinite}"
                 "@keyframes lv{from{transform:scale(1);opacity:.7}to{transform:scale(2.6);opacity:0}}")
    s.defs.append(f'<linearGradient id="top" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{BLUE}"/>'
                  f'<stop offset="1" stop-color="{VIOLET}" stop-opacity="0"/></linearGradient>'
                  f'<linearGradient id="sh" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{CYAN}" stop-opacity="0"/>'
                  f'<stop offset=".5" stop-color="{CYAN}"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/></linearGradient>'
                  f'<clipPath id="c"><rect width="{PW}" height="{H}" rx="18"/></clipPath>')
    s.add(
        f'<rect x=".75" y=".75" width="{PW - 1.5}" height="{H - 1.5}" rx="17.5" fill="{CARD}" stroke="{LINE}" stroke-width="1.5"/>',
        f'<g clip-path="url(#c)"><rect x="0" y="0" width="{PW * .55}" height="2" fill="url(#top)"/>'
        f'<rect class="sweep" x="0" y="0" width="160" height="2" fill="url(#sh)"/></g>',
        s.text(PAD, 40, p["kind"], "m", 600, 11, BLUE, ls=1.2),
    )
    if p.get("live"):
        lw = measure("LIVE", "m", 600, 10.5, 1.2) + 30
        x0 = PW - PAD - lw
        s.add(f'<rect x="{n(x0)}" y="23" width="{n(lw)}" height="24" rx="12" fill="#0E2A2E" stroke="#155E63"/>',
              f'<circle cx="{n(x0 + 13)}" cy="35" r="3.5" fill="{CYAN}"/>',
              f'<circle class="live" cx="{n(x0 + 13)}" cy="35" r="3.5" fill="{CYAN}"/>',
              s.text(x0 + 22, 39, "LIVE", "m", 600, 10.5, CYAN, ls=1.2))
    else:
        s.add(arrow(PW - PAD - 10, 28, DIM, 1.2))
    s.add(s.text(PAD, 78, p["title"], "d", 700, 24, TEXT))
    y = 108
    for line in wrap(p["desc"], PW - 2 * PAD, size=14):
        s.add(s.text(PAD, y, line, "d", 500, 14, MUTED))
        y += 21
    # tech chips
    x, cy = PAD, H - 86
    for t in p["tech"]:
        w = measure(t, "m", 400, 11) + 18
        s.add(f'<rect x="{n(x)}" y="{n(cy)}" width="{n(w)}" height="24" rx="7" fill="{RAISED}" stroke="{LINE_HI}"/>',
              s.text(x + 9, cy + 16, t, "m", 400, 11, TEXT))
        x += w + 6
    # footer
    s.add(f'<rect x="{PAD}" y="{n(H - 46)}" width="{PW - 2 * PAD}" height="1" fill="{LINE}"/>',
          icon("github", PAD, H - 30, 13, CARD),
          s.text(PAD + 20, H - 19.5, f"{GH}/{p['repo']}" if len(p["repo"]) < 18 else p["repo"], "m", 400, 11, DIM))
    if p.get("live"):
        s.add(f'<svg x="{n(PW - PAD - 13)}" y="{n(H - 30)}" width="13" height="13" viewBox="0 0 24 24">{GLOBE.format(c=CYAN)}</svg>',
              s.text(PW - PAD - 19, H - 19.5, p["live"], "m", 400, 11, CYAN, "end"))
    s.save(f"projects/{i:02d}-{p['slug']}.svg")


def build_projects() -> None:
    H = max(project_height(p) for p in PROJECTS)
    for i, p in enumerate(PROJECTS, 1):
        build_project(i, p, H)


# ── philosophy ───────────────────────────────────────────────────────────────
GLYPHS = {
    "learn": "M4 7.5c3.5-1.8 7-1.6 10 .8 3-2.4 6.5-2.6 10-.8v14c-3.5-1.8-7-1.6-10 .8-3-2.4-6.5-2.6-10-.8zM14 8.3v14",
    "feedback": "M23.5 11A9.8 9.8 0 0 0 6.2 7.4M5 3.2v4.6h4.6M4.5 17a9.8 9.8 0 0 0 17.3 3.6M23 24.8v-4.6h-4.6",
    "solve": "M14 3.5a7.3 7.3 0 0 0-4.2 13.3v3.2h8.4v-3.2A7.3 7.3 0 0 0 14 3.5zM10.8 24h6.4",
    "collab": "M9.5 9.8l9 0M8.4 11.7l4.2 7.6M19.6 11.7l-4.2 7.6",
    "growth": "M3.5 22.5l7-7 5 4 9.5-10.5M19 9h6v6",
    "innovate": "M14 2.8l2.6 8.6 8.6 2.6-8.6 2.6L14 25.2l-2.6-8.6L2.8 14l8.6-2.6z",
}
PRINCIPLES = [
    ("learn", "Continuous Learning", "Staying ahead through constant growth"),
    ("feedback", "Feedback-Driven", "Embracing input to improve and refine"),
    ("solve", "Problem Solver", "Finding innovative solutions to challenges"),
    ("collab", "Collaborative", "Working together to achieve more"),
    ("growth", "Growth Mindset", "Viewing challenges as opportunities"),
    ("innovate", "Innovation", "Pushing boundaries and creating impact"),
]


def build_principle(i: int, glyph: str, title: str, line: str) -> None:
    W, H = 266, 164
    s = Svg(W, H, f"{title} — {line}")
    s.css.append(f".g{{animation:g 4s ease-in-out {i * 0.5:.1f}s infinite}}@keyframes g{{50%{{opacity:.55}}}}")
    s.defs.append(f'<linearGradient id="gl" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{CYAN}"/>'
                  f'<stop offset="1" stop-color="{BLUE}"/></linearGradient>'
                  f'<radialGradient id="tile" cx=".3" cy=".25" r="1"><stop offset="0" stop-color="#1A2D66"/>'
                  f'<stop offset="1" stop-color="{RAISED}"/></radialGradient>')
    extra = ""
    if glyph == "collab":
        extra = "".join(f'<circle cx="{x}" cy="{y}" r="3.2"/>' for x, y in ((7, 9.8), (21, 9.8), (14, 21.8)))
    s.add(
        f'<rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="17.5" fill="{CARD}" stroke="{LINE}" stroke-width="1.5"/>',
        f'<rect x="20" y="20" width="48" height="48" rx="14" fill="url(#tile)" stroke="{LINE_HI}"/>',
        f'<g class="g" transform="translate(30 30)" stroke="url(#gl)" stroke-width="2" stroke-linecap="round" '
        f'stroke-linejoin="round" fill="none"><path d="{GLYPHS[glyph]}"/>{extra}</g>',
        s.text(W - 20, 38, f"{i:02d}", "m", 600, 12, DIM, "end"),
        s.text(20, 100, title, "d", 700, 18, TEXT),
    )
    y = 124
    for ln in wrap(line, W - 40, size=13.5):
        s.add(s.text(20, y, ln, "d", 500, 13.5, MUTED))
        y += 19
    s.save(f"philosophy/{i:02d}-{glyph}.svg")


# ── social pills ─────────────────────────────────────────────────────────────
SOCIAL = [
    ("portfolio", "Portfolio", None),
    ("linkedin", "LinkedIn", "linkedin"),
    ("email", "Email", "gmail"),
    ("x", "X", "x"),
    ("instagram", "Instagram", "instagram"),
    ("facebook", "Facebook", "facebook"),
]


def build_pill(slug: str, label: str, icon_key: str | None) -> None:
    H = 44
    W = math.ceil(16 + 18 + 10 + measure(label, "d", 500, 15) + 14 + 9 + 16)
    s = Svg(W, H, label)
    ic = (icon(icon_key, 16, 13, 18, CARD) if icon_key else
          f'<svg x="16" y="13" width="18" height="18" viewBox="0 0 24 24">{GLOBE.format(c=BLUE)}</svg>')
    s.add(
        f'<rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="{(H - 1.5) / 2}" fill="{CARD}" stroke="{LINE_HI}" stroke-width="1.5"/>',
        ic,
        s.text(44, 27.5, label, "d", 500, 15, TEXT),
        arrow(W - 25, 18, DIM, 1.05),
    )
    s.save(f"social/{slug}.svg")


# ── terminal ─────────────────────────────────────────────────────────────────
def build_terminal() -> None:
    W, H = 560, 268
    s = Svg(W, H, "Terminal: whoami — Simon Wachira, mobile, software and full-stack developer. "
                  "Principles: learn, build, ship, listen, improve. Ready to turn your next idea into software.")
    T = 13.0  # loop length, seconds
    fs, cw = 14, measure("x", "m", 400, 14)
    x0, y0, lh = 24, 80, 30
    prompt = [("simon", CYAN, 0), ("@nairobi", BLUE, 5), ("~", VIOLET, 14), ("$", DIM, 16)]  # (text, colour, column)
    pw = 18 * cw
    lines = [
        ("cmd", "whoami", 0.5, 1.3),
        ("out", "Simon Wachira — mobile · software · full-stack", 1.6, None),
        ("cmd", "cat principles.txt", 2.4, 3.6),
        ("out", "learn -> build -> ship -> listen -> improve", 3.9, None),
        ("cmd", './collaborate --idea "yours"', 4.7, 6.4),
        ("ok", "ready to turn it into software", 6.8, None),
    ]
    css = [".all{animation:all %gs linear infinite}@keyframes all{0%%,93%%{opacity:1}97%%,100%%{opacity:0}}" % T,
           ".caret{animation:blink 1s steps(1) infinite}@keyframes blink{50%{opacity:0}}"]
    body = []
    for j, (kind, txt, t0, t1) in enumerate(lines):
        y = y0 + j * lh
        a, b = 100 * t0 / T, 100 * (t1 or t0) / T
        if kind == "cmd":
            for part, col, column in prompt:
                body.append(s.text(x0 + column * cw, y, part, "m", 400, fs, col))
            body.append(s.text(x0 + pw, y, txt, "m", 400, fs, TEXT))
            w = len(txt) * cw + 4
            css.append(f".c{j}{{animation:c{j} {T}s infinite}}"
                       f"@keyframes c{j}{{0%,{a:.2f}%{{transform:translateX(0);animation-timing-function:steps({len(txt)},end)}}"
                       f"{b:.2f}%,100%{{transform:translateX({w:.1f}px)}}}}")
            body.append(f'<rect class="c{j}" x="{n(x0 + pw)}" y="{y - 17}" width="{n(w)}" height="24" fill="#0A0F1D" '
                        f'style="transform:translateX({w:.1f}px)"/>')
        else:
            css.append(f".o{j}{{animation:o{j} {T}s infinite}}@keyframes o{j}{{0%,{a:.2f}%{{opacity:0}}{a + 1.5:.2f}%,100%{{opacity:1}}}}")
            if kind == "ok":
                body.append(f'<g class="o{j}">{s.text(x0, y, "[ok]", "m", 600, fs, "#3FCF8E")}'
                            f'{s.text(x0 + 5 * cw, y, txt, "m", 400, fs, TEXT)}'
                            f'<rect class="caret" x="{n(x0 + (6 + len(txt)) * cw)}" y="{y - 14}" width="{n(cw)}" height="18" fill="{CYAN}"/></g>')
            else:
                body.append(f'<g class="o{j}">{s.text(x0, y, txt, "m", 400, fs, MUTED)}</g>')
    s.css.extend(css)
    s.defs.append(f'<clipPath id="win"><rect x="2" y="43" width="{W - 4}" height="{H - 45}" rx="14"/></clipPath>')
    s.add(
        f'<rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="15.5" fill="#0A0F1D" stroke="{LINE}" stroke-width="1.5"/>',
        f'<path d="M.75 16.25a15.5 15.5 0 0 1 15.5-15.5h{W - 33}a15.5 15.5 0 0 1 15.5 15.5V42H.75z" fill="{CARD}"/>',
        f'<rect x=".75" y="42" width="{W - 1.5}" height="1" fill="{LINE}"/>',
        *[f'<circle cx="{22 + i * 18}" cy="22" r="5" fill="{LINE_HI}"/>' for i in range(3)],
        s.text(W / 2, 26.5, "zsh — simon@nairobi", "m", 400, 12, DIM, "middle"),
        f'<g clip-path="url(#win)"><g class="all">{"".join(body)}</g></g>',
    )
    s.save("terminal.svg")


# ── education tile ───────────────────────────────────────────────────────────
def build_education_tile() -> None:
    s = Svg(56, 56, "Graduation cap")
    s.defs.append(f'<linearGradient id="gl" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{CYAN}"/>'
                  f'<stop offset="1" stop-color="{BLUE}"/></linearGradient>'
                  f'<radialGradient id="tile" cx=".3" cy=".25" r="1"><stop offset="0" stop-color="#1A2D66"/>'
                  f'<stop offset="1" stop-color="{RAISED}"/></radialGradient>')
    s.add(f'<rect x=".75" y=".75" width="54.5" height="54.5" rx="15.5" fill="url(#tile)" stroke="{LINE_HI}" stroke-width="1.5"/>',
          '<g transform="translate(14 14)" stroke="url(#gl)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
          '<path d="M2 10.5 14 4.5l12 6-12 6z"/><path d="M7.5 13.3v5.4c0 1.9 2.9 3.6 6.5 3.6s6.5-1.7 6.5-3.6v-5.4"/>'
          '<path d="M26 10.5v7"/></g>')
    s.save("education.svg")


# ── footer ───────────────────────────────────────────────────────────────────
def build_footer() -> None:
    W, H = 800, 230
    s = Svg(W, H, "Thanks for visiting — let's connect and build something amazing together.")
    s.css.append(".wave{animation:wave 10s ease-in-out infinite alternate}@keyframes wave{to{transform:translateX(-200px)}}"
                 ".wave2{animation:wave 13s ease-in-out -4s infinite alternate-reverse}"
                 ".beat{transform-box:fill-box;transform-origin:center;animation:beat 2.6s ease-in-out infinite}"
                 "@keyframes beat{50%{transform:scale(1.18);opacity:.7}}")
    s.defs.append(f"""
<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{CARD}"/><stop offset="1" stop-color="{INK}"/></linearGradient>
<linearGradient id="w1" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{BLUE}" stop-opacity="0"/><stop offset=".3" stop-color="{BLUE}"/><stop offset=".7" stop-color="{VIOLET}"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/></linearGradient>
<linearGradient id="txt" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{BLUE}"/><stop offset=".5" stop-color="#7DB6FF"/><stop offset="1" stop-color="{VIOLET}"/></linearGradient>
<clipPath id="c"><rect width="{W}" height="{H}" rx="24"/></clipPath>""")
    wave = "M-50 40 C 100 10, 200 70, 350 40 S 600 10, 750 40 S 1000 70, 1150 40"
    s.add(
        f'<g clip-path="url(#c)"><rect width="{W}" height="{H}" fill="url(#bg)"/>',
        f'<path class="wave" d="{wave}" stroke="url(#w1)" stroke-width="2"/>',
        f'<g transform="translate(0 10)"><path class="wave2" d="{wave}" stroke="url(#w1)" stroke-opacity=".4" stroke-width="1.2"/></g></g>',
        f'<rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="23.5" stroke="{LINE}" stroke-width="1.5"/>',
        s.text(W / 2, 98, "THANKS FOR VISITING", "m", 600, 15, BLUE, "middle", ls=4),
        s.text(W / 2, 148, "Let's connect and build", "d", 700, 40, TEXT, "middle", ls=-1),
        s.text(W / 2, 194, "something amazing together.", "d", 700, 40, "url(#txt)", "middle", ls=-1),
    )
    s.save("footer.svg")


def main() -> None:
    build_hero()
    build_divider()
    for i, (slug, title) in enumerate(SECTIONS, 1):
        build_header(i, slug, title)
    build_stack()
    build_projects()
    for i, p in enumerate(PRINCIPLES, 1):
        build_principle(i, *p)
    for p in SOCIAL:
        build_pill(*p)
    build_terminal()
    build_education_tile()
    build_footer()
    total = 0
    for f in sorted(OUT.rglob("*.svg")):
        total += f.stat().st_size
        print(f"{f.relative_to(ROOT).as_posix():48s} {f.stat().st_size / 1024:7.1f} KB")
    print(f"{'total':48s} {total / 1024:7.1f} KB")


if __name__ == "__main__":
    main()
