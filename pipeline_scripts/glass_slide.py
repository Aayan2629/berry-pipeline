"""
glass_slide.py -- the frosted-glass job slide (slides 2 onward of a carousel)
=============================================================================
One job per slide, and only what helps someone decide to keep reading: who,
what, where, and when it starts or closes. Same rule as poster_template.py:
every word comes from the listing, and anything the listing does not say is
left off rather than guessed.

The background and the empty glass card are pictures (glass/bg_*.jpg), one per
category, because real frosted glass needs a browser to render and the daily
run has none. This file only puts the logo and the text on top.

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
GLASS = os.path.join(HERE, "glass")
FONTS = os.path.join(HERE, "fonts")

INK = (29, 29, 31)
SOFT = (63, 63, 72)
WHITE = (255, 255, 255)

X = 136                     # left edge of everything on the card
TEXT_W = 808                # and how wide text may run before the card ends
ICON, ICON_Y = 150, 260
TITLE_Y, TITLE_H = 462, 262
TITLE_MAX, TITLE_MIN = 104, 50
# A logo smaller than this would have to be blown up until it is a smudge, so
# the company's initials are used instead.
MIN_LOGO_PX = 48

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


def tidy_title(title):
    """(title, start) -- the role on its own, and the start date if the
    advertiser put one on the end of the title."""
    t = re.sub(r"\s+", " ", title or "").strip()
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


def _fit_title(text, max_h=TITLE_H):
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
    with open(os.path.join(GLASS, "marks.json"), encoding="utf-8") as f:
        return json.load(f)


def _centre(tile, img):
    tile.paste(img, ((ICON - img.width) // 2, (ICON - img.height) // 2), img)


def _mark_tile(key):
    """A hand-checked, sharp logo from glass/marks, or None."""
    m = _marks().get(key)
    path = m and os.path.join(GLASS, "marks", m["file"] + ".png")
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
    f = _font(TITLE_FONT, 72 if len(text) > 1 else 88)
    ImageDraw.Draw(tile).text((ICON / 2, ICON / 2 + f.size * 0.36), text,
                              font=f, fill=WHITE, anchor="ms")
    return tile


def _place_tile(img, tile):
    mask = _tile_mask(ICON)
    for dy, blur, strength in ((14, 18, 0.26), (2, 2, 0.20)):
        sh = Image.new("L", img.size, 0)
        sh.paste(mask, (X, ICON_Y + dy))
        sh = sh.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(v * strength))
        img.paste((15, 15, 45), (0, 0), sh)
    img.paste(tile, (X, ICON_Y), mask)


# --------------------------------------------------------------------------
def draw(*, title, company, place, starts=None, closing=None, pay=None,
         category=None, handle="", slide_no=None, logo_path=None,
         company_key="", initials="?", ink=(13, 116, 128)):
    """Draw one slide and return it as a Pillow image. `closing` is the finished phrase ("Closing in 3 days")."""
    bg = BACKGROUNDS.get((category or "").strip(), "tech")
    img = Image.open(os.path.join(GLASS, f"bg_{bg}.jpg")).convert("RGB")

    title, from_title = tidy_title(title)
    starts = starts or from_title

    tile = _mark_tile(company_key) or (logo_path and _logo_tile(logo_path)) \
        or _initials_tile(initials, ink)
    _place_tile(img, tile)
    d = ImageDraw.Draw(img)

    if company:
        cx = X + ICON + 32
        room = X + TEXT_W - cx
        size = next((s for s in (44, 40, 37)
                     if _width(company, _font(MEDIUM, s), -0.018) <= room), 0)
        if size:
            _text(d, cx, ICON_Y + 91, company, _font(MEDIUM, size), INK)
        else:                                 # a long name gets two lines
            f = _font(MEDIUM, 37)
            two = _lines(company, f, room, -0.018) or [company]
            if len(two) > 2:
                two = [two[0], " ".join(two[1:])]
            for i, line in enumerate(two):
                _text(d, cx, ICON_Y + 66 + i * 46, _clip(line, f, room), f, INK)

    facts = [x for x in (short_place(place), start_phrase(starts)) if x]
    # Closing first: if the row is too long it is the pay that gets shortened.
    closes = re.sub(r"\s+20\d\d$", "", closing or "")
    more = [x for x in (closes, short_pay(pay)) if x]
    rows = [r for r in (facts, more) if r]

    f, lines, track, lead = _fit_title(title, TITLE_H if len(rows) < 2 else 236)
    y = TITLE_Y + f.size * 0.90
    for line in lines:
        _text(d, X - 4, y, line, f, INK, track)
        y += f.size * lead

    f = _font(REGULAR, 42)
    y = 808 if len(rows) < 2 else 782
    for row in rows:
        x = X
        for i, part in enumerate(row):
            if i:
                d.line([(x + 20, y - 34), (x + 20, y + 8)], fill=(140, 140, 155), width=2)
                x += 42
            part = _clip(part, f, X + TEXT_W - x)
            _text(d, x, y, part, f, SOFT)
            x += _width(part, f, -0.018)
        y += 56

    f = _font(MEDIUM, 29)
    _text(d, 88, 1002, f"@{handle}", f, WHITE)
    if slide_no:
        note = f"Link {slide_no} in caption"
        _text(d, 992 - _width(note, f, -0.018), 1002, note, f, WHITE)
    return img
