"""
job_slide.py -- the job slides (slides 2 onward of a carousel)
==============================================================
One job per slide, and only what helps someone decide to keep reading: who,
what, where, and when it starts or closes. Same rule as poster_template.py:
every word comes from the listing, and anything the listing does not say is
left off rather than guessed.

The look: white, a big app-icon logo, centred text, and a colour glow rising
from the bottom. Every slide in a post has the same glow as its cover, the
category's (slide_art/bg_*.jpg), so the post reads as one set. With
GLOW_FROM = "logo" below, each slide takes its company's colour instead, and
only a company with no usable logo gets the category's. The soft shapes for
that (slide_art/glow_*.png) are drawn ahead of time because the blur needs a
browser and the daily run has none; they are only coloured in here.

To choose a company's glow by hand (GLOW_FROM = "logo"): add "glow": ["main colour", "second"] to
its entry in slide_art/marks.json, as for TikTok.
To change the wording, sizes or positions: edit this file.
To go back to the old white card: SLIDE_STYLE = "card" in poster_template.py.
"""

import functools
import json
import math
import os
import re

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.join(HERE, "slide_art")
FONTS = os.path.join(HERE, "fonts")

INK = (29, 29, 31)
SOFT = (63, 63, 72)
WHITE = (255, 255, 255)

MID = 540                   # everything but the bottom line is centred here
TEXT_W = 880                # how wide text may run
GLOW_FROM = "category"                        # or "logo", see the top
ICON, ICON_Y = 240, 112
COMPANY_Y = 436             # baseline
TITLE_TOP, TITLE_BOTTOM = 480, 752
TITLE_MAX, TITLE_MIN = 104, 50
FACTS_Y = 836               # baseline of the last row of facts
# A logo smaller than this would have to be blown up until it is a smudge, so
# the company's initials are used instead.
MIN_LOGO_PX = 96

BACKGROUNDS = {
    "Technology, Data & AI": "tech",
    "Business, Commerce, Marketing & Finance": "business",
    "Engineering": "engineering",
    "Architecture": "architecture",
    "Medicine & Health": "medicine",
    "Law": "law",
}


# --------------------------------------------------------------------------
# Wording
# --------------------------------------------------------------------------
_MONTH = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|"
          r"Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)")
_WHEN = rf"(?:(?:{_MONTH}\s*[-\u2013]\s*)?{_MONTH}\s+)?20\d\d"
# ": November 2027", "- 2027 Start", "January - March 2027 Intake"
_TRAILING_DATE = re.compile(
    rf"\s*(?:[:|,(\u2013-]\s*|\s)(?P<when>{_WHEN})(?P<cue>\s+(?:start|intake|commencement))?\)?\s*$",
    re.I)
_TRAILING_PLACE = re.compile(
    r"\s*(?:[-\u2013|,]\s*|\()\s*(?:sydney|nsw|australia|new south wales)"
    r"(?:\s*,\s*(?:sydney|nsw|australia|new south wales))*\)?\s*$", re.I)
# Brackets that change what the job IS. Never dropped, however long the title.
_KEEP = re.compile(r"paid|placement|volunt|phd|part[- ]?time|casual|nations|aborig|"
                   r"intern|grad|program|clerk|cadet|remote|20\d\d", re.I)
LONG_TITLE = 45


# "2028 | APEJ | Sydney | Engineering Division, Engineering | Summer Analyst":
# the way Goldman Sachs files its jobs, not the way anyone says them.
_FILED = re.compile(r"^(20\d\d)\s*\|\s*(?:APEJ|APAC|EMEA|Americas)\s*\|[^|]+\|([^|]+)\|([^|]+)$", re.I)


def _plain_title(title):
    """That example becomes '2028 Summer Analyst, Engineering'."""
    m = _FILED.match(title)
    if not m:
        return title
    year, team, role = (x.strip() for x in m.groups())
    division, _, group = (x.strip() for x in team.partition(","))
    # the wider division adds nothing when the team already says it
    if group and (re.search(r"\bdivision$", division, re.I) or division.lower() in group.lower()):
        team = group
    return f"{year} {role}, {team}"


def tidy_title(title):
    """(title, start) -- the role on its own, and the start date if the
    advertiser put one on the end of the title."""
    t = _plain_title(re.sub(r"\s+", " ", title or "").strip())
    start = None
    for _ in range(4):                       # the extras come in any order
        before = t
        if len(t) > LONG_TITLE:
            m = re.search(r"\s*\(([^()]*)\)\s*$", t)
            if m and not _KEEP.search(m.group(1)):
                t = t[:m.start()]
        m = _TRAILING_DATE.search(t)
        # A bare year is a start date only when the ad says so ("2027 Start")
        # or names the month. "Summer Internship 2027" keeps its year.
        if m and len(t[:m.start()]) >= 6 and (
                m.group("cue") or re.search(_MONTH, m.group("when"), re.I)):
            start = start or re.sub(r"\s*[-\u2013]\s*", " to ", m.group("when"))
            t = t[:m.start()]
        m = _TRAILING_PLACE.search(t)
        if m and len(t[:m.start()]) >= 6:
            t = t[:m.start()]
        t = t.rstrip(" -\u2013|:,")
        if t == before:
            break
    if len(t) > LONG_TITLE:                  # brackets in the middle
        t = re.sub(r"\s*\(([^()]*)\)",
                   lambda m: m.group(0) if _KEEP.search(m.group(1)) else "", t)
    return t or (title or "").strip(), start


def start_phrase(when):
    """'late October 2026' -> 'Starts late October 2026'. A span such as
    'January to March 2027' is when it runs, so it is shown as it is."""
    if re.match(r"\s*\d+/\d+", when or ""):
        return None                 # 12/1/27 could be January or December
    if not when:
        return ""
    when = re.sub(r"^(Early|Mid|Late)\b", lambda m: m.group(0).lower(), when)
    return when if " to " in when else f"Starts {when}"


def short_place(place):
    """'North Sydney, New South Wales, Australia' -> 'North Sydney'.
    Suburbs without Sydney in the name keep 'NSW' so nobody has to guess."""
    parts = [p.strip() for p in (place or "").split(",") if p.strip()]
    if not parts:
        return ""
    first = parts[0]
    rest = " ".join(parts[1:]).lower()
    if "sydney" in first.lower() or not re.search(r"\bnsw\b|new south wales", rest):
        return first
    return f"{first}, NSW"


def short_pay(pay):
    """'$67126.0 - $67126.0' -> '$67k'. Text a person wrote is left alone."""
    if not pay or re.search(r"[a-z]", pay, re.I):
        return pay or ""
    out = []
    for n in re.findall(r"\d[\d,]*(?:\.\d+)?", pay):
        v = float(n.replace(",", ""))
        s = f"${v / 1000:.0f}k" if v >= 1000 else f"${v:.2f}".replace(".00", "")
        if s not in out:
            out.append(s)
    return " to ".join(out[:2])


# --------------------------------------------------------------------------
# Type. Pillow has no letter-spacing, so letters are placed one at a time.
# --------------------------------------------------------------------------
@functools.lru_cache(maxsize=None)
def _font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


TITLE_FONT, MEDIUM, REGULAR = ("InterDisplay-SemiBold.otf", "Inter-Medium.otf",
                               "Inter-Regular.otf")


def _width(text, font, track):
    return font.getlength(text) + track * font.size * max(0, len(text) - 1)


def _text(draw, x, y, text, font, fill, track=-0.018):
    """y is the baseline."""
    for i, ch in enumerate(text):
        # measuring the pair keeps the font's own kerning
        at = font.getlength(text[:i + 1]) - font.getlength(ch)
        draw.text((x + at + i * track * font.size, y), ch, font=font,
                  fill=fill, anchor="ls")


def _words(text):
    """Words to wrap on. A dash stays with the word before it, so no line ever
    starts with one."""
    return [w.replace("\u00a0", " ") for w in
            re.sub(r" ([-\u2013|&]) ", "\u00a0\\1 ", text).split(" ") if w]


def _lines(text, font, max_w, track):
    """Greedy wrap, or None if one word is wider than the line."""
    lines, cur = [], ""
    for w in _words(text):
        if _width(w, font, track) > max_w:
            return None
        test = f"{cur} {w}".strip()
        if _width(test, font, track) <= max_w:
            cur = test
        else:
            lines.append(cur)
            cur = w
    return lines + [cur]


def _fit_title(text, max_h):
    """The biggest size at which the WHOLE title fits. Nothing is cut off:
    only a title too long even for the smallest size gets an ellipsis."""
    track, lead = -0.032, 1.05
    for size in range(TITLE_MAX, TITLE_MIN - 1, -2):
        f = _font(TITLE_FONT, size)
        lines = _lines(text, f, TEXT_W, track)
        if lines and len(lines) * size * lead <= max_h:
            # even the lines out, so there is no lone word at the end
            w = TEXT_W
            while w > 200:
                tighter = _lines(text, f, w - 10, track)
                if not tighter or len(tighter) > len(lines):
                    break
                lines, w = tighter, w - 10
            return f, lines, track, lead
    f = _font(TITLE_FONT, TITLE_MIN)
    return f, [_clip(line, f, TEXT_W, track) for line in
               _clip_lines(text, f, track, int(max_h // (TITLE_MIN * lead)))], track, lead


def _clip_lines(text, font, track, n):
    lines, cur = [], ""
    for w in _words(text):
        test = f"{cur} {w}".strip()
        if not cur or _width(test, font, track) <= TEXT_W:
            cur = test
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    if len(lines) > n:
        lines = lines[:n]
        lines[-1] += "\u2026"
    return lines


def _clip(text, font, max_w, track=-0.018):
    if _width(text, font, track) <= max_w:
        return text
    text = text.rstrip("\u2026")
    while text and _width(text + "\u2026", font, track) > max_w:
        text = text[:-1].rstrip()
    return text + "\u2026"


# --------------------------------------------------------------------------
# The logo tile
# --------------------------------------------------------------------------
@functools.lru_cache(maxsize=None)
def _tile_mask(size):
    """An app-icon shape: a superellipse, softer than a rounded rectangle."""
    big, pts = size * 4, []
    for i in range(360):
        a = 2 * math.pi * i / 360
        c, s = math.cos(a), math.sin(a)
        pts.append((big / 2 * (1 + math.copysign(abs(c) ** 0.4, c)),
                    big / 2 * (1 + math.copysign(abs(s) ** 0.4, s))))
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(pts, fill=255)
    return m.resize((size, size), Image.LANCZOS)


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _light(rgb):
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2] > 165


def _gradient(rgb):
    """The brand colour, lit from above."""
    top, bottom = _mix(rgb, WHITE, 0.18), _mix(rgb, (0, 0, 0), 0.10)
    col = Image.new("RGB", (1, ICON))
    for y in range(ICON):
        col.putpixel((0, y), _mix(top, bottom, y / (ICON - 1)))
    return col.resize((ICON, ICON))


@functools.lru_cache(maxsize=None)
def _marks():
    with open(os.path.join(ART, "marks.json"), encoding="utf-8") as f:
        return json.load(f)


def _centre(tile, img):
    tile.paste(img, ((ICON - img.width) // 2, (ICON - img.height) // 2), img)


def _mark_tile(key):
    """A hand-checked, sharp logo from slide_art/marks, or None."""
    m = _marks().get(key)
    path = m and os.path.join(ART, "marks", m["file"] + ".png")
    if not m or not os.path.exists(path):
        return None
    rgb = tuple(int(m["hex"][i:i + 2], 16) for i in (0, 2, 4))
    tile = _gradient(rgb)
    side = round(ICON * m.get("scale", 0.6))
    alpha = Image.open(path).convert("RGBA").getchannel("A").resize((side, side), Image.LANCZOS)
    glyph = Image.new("RGBA", (side, side), (INK if _light(rgb) else WHITE) + (0,))
    glyph.putalpha(alpha)
    _centre(tile, glyph)
    return tile


def _logo_tile(path):
    """The logo we already have on disk, on a tile of its own background."""
    try:
        logo = Image.open(path).convert("RGBA")
    except Exception:
        return None
    flat = Image.new("RGBA", logo.size, (255, 255, 255, 255))
    flat.alpha_composite(logo)
    flat = flat.convert("RGB")
    w, h = flat.size
    corners = [flat.getpixel(p) for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
    same = all(max(abs(a - b) for a, b in zip(corners[0], c)) < 24 for c in corners)
    # A square picture that is coloured right to its edges is already an app
    # icon (a gradient, say): let it fill the tile, not float on white.
    if (not same and min(w, h) >= MIN_LOGO_PX and max(w, h) <= 1.05 * min(w, h)
            and all(min(c) < 200 for c in corners)):
        return flat.resize((ICON, ICON), Image.LANCZOS)
    bg = corners[0] if same else WHITE
    if same:                                  # trim the margin it came with
        diff = ImageChops.difference(flat, Image.new("RGB", flat.size, bg)).convert("L")
        box = diff.point(lambda v: 255 if v > 24 else 0).getbbox()
        if not box:
            return None                       # a blank picture
        flat = flat.crop(box)
    if max(flat.size) < MIN_LOGO_PX:
        return None
    tile = Image.new("RGB", (ICON, ICON), bg)
    room = ICON * (0.72 if same else 0.66)
    k = min(room / flat.width, room / flat.height)
    _centre(tile, flat.resize((max(1, round(flat.width * k)), max(1, round(flat.height * k))),
                              Image.LANCZOS).convert("RGBA"))
    return tile


def _initials_tile(text, ink):
    tile = _gradient(ink)
    f = _font(TITLE_FONT, 115 if len(text) > 1 else 140)
    ImageDraw.Draw(tile).text((ICON / 2, ICON / 2 + f.size * 0.36), text,
                              font=f, fill=WHITE, anchor="ms")
    return tile


def _place_tile(img, tile):
    mask = _tile_mask(ICON)
    for dy, blur, strength in ((24, 30, 0.26), (3, 4, 0.20)):
        sh = Image.new("L", img.size, 0)
        sh.paste(mask, (MID - ICON // 2, ICON_Y + dy))
        sh = sh.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(v * strength))
        img.paste((15, 15, 45), (0, 0), sh)
    img.paste(tile, (MID - ICON // 2, ICON_Y), mask)


# --------------------------------------------------------------------------
# The glow, in the company's own colours
# --------------------------------------------------------------------------
def _to_lch(rgb):
    """RGB -> OKLCH: lightness, colourfulness, hue. Unlike plain RGB, equal
    steps here look equal, so a yellow and a navy can be treated alike."""
    r, g, b = ((c / 255 / 12.92) if c <= 10 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb)
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    a = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    bb = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            math.hypot(a, bb), math.degrees(math.atan2(bb, a)) % 360)


def _from_lch(L, C, h):
    """OKLCH -> RGB, easing the colourfulness down until the screen can show it."""
    while True:
        a, b = C * math.cos(math.radians(h)), C * math.sin(math.radians(h))
        l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
        m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
        s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
        lin = (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
               -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
               -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)
        if C < 0.004 or all(-0.0005 <= c <= 1.0005 for c in lin):
            return tuple(round(255 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055))
                         for c in (min(1, max(0, c)) for c in lin))
        C *= 0.96


def _logo_colours(tile):
    """The one or two main colours in a logo, strongest first. Empty for a
    logo that is only black, white or grey."""
    small = tile.convert("RGB").resize((48, 48), Image.LANCZOS)
    bins = {}
    for n, rgb in small.getcolors(48 * 48):
        L, C, h = _to_lch(rgb)
        if C < 0.05:
            continue
        b = bins.setdefault(int(h // 20), [0, 0, 0, 0, 0])
        w = n * C
        b[0] += w; b[1] += w * L; b[2] += w * C
        b[3] += w * math.cos(math.radians(h)); b[4] += w * math.sin(math.radians(h))
    if sum(b[0] for b in bins.values()) < 48 * 48 * 0.004:
        return []
    best = sorted(bins.values(), key=lambda b: -b[0])
    found = [(b[1] / b[0], b[2] / b[0], math.degrees(math.atan2(b[4], b[3])) % 360, b[0]) for b in best]
    main = found[0]
    other = next((f for f in found[1:] if f[3] > main[3] * 0.25
                  and 50 < abs((f[2] - main[2] + 180) % 360 - 180)), None)
    return [main[:3]] + ([other[:3]] if other else [])


def _glow_colours(colours):
    """Four colours for the glow, palest to deepest."""
    if not colours:                           # black and white logos: graphite
        return [_from_lch(L, C, 265) for L, C in ((0.86, .012), (0.72, .016), (0.50, .02), (0.32, .02))]
    (L, C, h), (_, C2, h2) = colours[0], colours[-1]
    C, C2 = max(C, 0.13), max(C2, 0.13)
    if len(colours) == 2:                     # two-colour logo: one at each end
        return [_from_lch(0.84, min(C2, .14), h2), _from_lch(0.80, min(C, .13), h),
                _from_lch(0.58, min(C * 1.1, .22), h), _from_lch(0.40, min(C, .16), h)]
    # One colour: the pale end leans towards its neighbour, the way light does,
    # so blue opens out to cyan, red to orange and green to lime.
    if 50 < h < 120:                          # yellow deepens to amber, not green
        h2, h = h, h - 30
    else:
        lean = 28 if h <= 50 else -20 if h < 240 else -45 if h < 290 else 25
        h2 = h + lean
    return [_from_lch(0.88, .12, h2), _from_lch(0.77, .15, (h + h2) / 2),
            _from_lch(0.57, min(C * 1.15, .23), h), _from_lch(0.40, min(C, .17), h)]


def _glow(colours):
    size = (1080, 1080)
    img = Image.new("RGB", size, WHITE)
    cover = Image.new("L", size, 0)
    for i, rgb in enumerate(_glow_colours(colours), 1):
        mask = Image.open(os.path.join(ART, f"glow_{i}.png")).convert("L").resize(size, Image.BICUBIC)
        img.paste(rgb, (0, 0), mask)
        cover = ImageChops.lighter(cover, mask)
    # a little grain, or the smooth fades show as stripes once compressed;
    # only on the glow, so the white stays clean
    grain = ImageChops.add(img, Image.effect_noise(size, 5).convert("RGB"), 1, -128)
    img.paste(grain, (0, 0), cover)
    return img


def _centred(draw, y, text, font, fill, track=-0.018):
    _text(draw, MID - _width(text, font, track) / 2, y, text, font, fill, track)


def _fact_row(draw, y, parts, font, gap=42):
    """Sydney | Starts November 2027, centred, with a thin line between."""
    room = TEXT_W - gap * (len(parts) - 1)
    used = sum(_width(p, font, -0.018) for p in parts[:-1])
    parts = parts[:-1] + [_clip(parts[-1], font, room - used)]
    x = MID - (sum(_width(p, font, -0.018) for p in parts) + gap * (len(parts) - 1)) / 2
    for i, part in enumerate(parts):
        if i:
            draw.line([(x + gap / 2, y - 34), (x + gap / 2, y + 8)], fill=(165, 165, 175), width=2)
            x += gap
        _text(draw, x, y, part, font, SOFT)
        x += _width(part, font, -0.018)


# --------------------------------------------------------------------------
def draw(*, title, company, place, starts=None, closing=None, pay=None,
         category=None, handle="", slide_no=None, logo_path=None,
         company_key="", initials="?", ink=(13, 116, 128)):
    """Draw one slide and return it as a Pillow image. `closing` is the finished phrase ("Closing in 3 days")."""
    title, from_title = tidy_title(title)
    starts = starts or from_title

    tile = _mark_tile(company_key) or (logo_path and _logo_tile(logo_path))
    if tile and GLOW_FROM == "logo":
        # a hand-checked logo can name its colours; otherwise read them off it
        named = (_marks().get(company_key) or {}).get("glow")
        img = _glow([_to_lch(tuple(bytes.fromhex(c))) for c in named] if named
                    else _logo_colours(tile))
    else:
        tile = tile or _initials_tile(initials, ink)
        bg = BACKGROUNDS.get((category or "").strip(), "tech")
        img = Image.open(os.path.join(ART, f"bg_{bg}.jpg")).convert("RGB")
    _place_tile(img, tile)
    d = ImageDraw.Draw(img)

    if company:
        f = next((f for f in (_font(MEDIUM, s) for s in (42, 38, 34))
                  if _width(company, f, -0.018) <= TEXT_W), _font(MEDIUM, 34))
        _centred(d, COMPANY_Y, _clip(company, f, TEXT_W), f, INK)

    facts = [x for x in (short_place(place), start_phrase(starts)) if x]
    # Closing first: if the row is too long it is the pay that gets shortened.
    closes = re.sub(r"\s+20\d\d$", "", closing or "")
    more = [x for x in (closes, short_pay(pay)) if x]
    rows = [r for r in (facts, more) if r]
    extra = 54 * max(0, len(rows) - 1)        # a second row pushes the title up

    room = TITLE_BOTTOM - TITLE_TOP - extra
    f, lines, track, lead = _fit_title(title, room)
    y = TITLE_TOP + (room - len(lines) * f.size * lead) / 2 + f.size * 0.90
    for line in lines:
        # a dash left hanging at the end of a centred line looks like a mistake
        _centred(d, y, re.sub(r"\s+[-\u2013|]$", "", line), f, INK, track)
        y += f.size * lead

    f = _font(REGULAR, 42)
    for n, row in enumerate(rows):
        _fact_row(d, FACTS_Y - extra + 54 * n, row, f)

    f = _font(MEDIUM, 29)
    _text(d, 88, 1002, f"@{handle}", f, INK)
    if slide_no:
        note = f"Link {slide_no} in caption"
        _text(d, 992 - _width(note, f, -0.018), 1002, note, f, WHITE)
    return img
