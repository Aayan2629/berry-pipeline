"""
cover_slide.py -- the first and last slides of a carousel
=========================================================
They match the job slides in between (job_slide.py): white, the same type, and
a colour glow from the bottom. A carousel's category sets the glow here,
because these two slides speak for the whole post and not one company.

    cover    the logos of the companies inside, floating, then the category
    end      your logo, and what to comment

Nothing is invented: the logos and the count come from the jobs in the post.

To go back to the old photo covers: SLIDE_STYLE = "card" in poster_template.py.
"""

import os

from PIL import Image, ImageDraw, ImageFilter

from job_slide import (ART, BACKGROUNDS, INK, MEDIUM, MID, REGULAR, SOFT,
                       TITLE_FONT, WHITE, _centred, _font, _initials_tile,
                       _logo_tile, _mark_tile, _text, _tile_mask, _width)

# Instagram's profile grid crops a square post to its middle 810px, so
# everything that matters stays inside that.
SAFE_W = 790

NAMES = {
    "Technology, Data & AI": "Tech & Data",
    "Business, Commerce, Marketing & Finance": "Business",
}

# Where the logos float: (centre x, centre y, size, tilt), biggest first.
SPOTS = {
    1: [(540, 290, 290, -5)],
    2: [(400, 285, 240, -7), (685, 300, 240, 6)],
    3: [(540, 245, 250, 3), (285, 330, 205, -8), (795, 325, 205, 8)],
    4: [(532, 205, 225, 3), (285, 290, 185, -8), (785, 260, 195, 7), (600, 425, 155, -5)],
    5: [(455, 200, 215, 3), (232, 290, 180, -8), (685, 240, 185, 8), (862, 365, 150, -5),
        (520, 418, 145, -6)],
    6: [(440, 192, 205, 3), (230, 282, 175, -8), (660, 220, 180, 7), (855, 322, 155, -6),
        (428, 408, 138, 6), (605, 420, 142, -5)],
}


def _background(category):
    bg = BACKGROUNDS.get((category or "").strip(), "tech")
    return Image.open(os.path.join(ART, f"bg_{bg}.jpg")).convert("RGB")


def _float(img, tile, cx, cy, size, tilt):
    """One logo tile, tilted, with the same soft shadow as the job slides."""
    big = size * 2                            # turn it large, then shrink: smooth edges
    mask = _tile_mask(big).rotate(-tilt, Image.BICUBIC, expand=True)
    face = tile.convert("RGB").resize((big, big), Image.LANCZOS)
    # rotate() fills the corners with black, which would rim the edge
    face = face.rotate(-tilt, Image.BICUBIC, expand=True,
                       fillcolor=face.getpixel((big // 2, 3)))
    half = (mask.width // 2, mask.height // 2)
    mask, face = mask.resize(half, Image.LANCZOS), face.resize(half, Image.LANCZOS)
    at = (round(cx - half[0] / 2), round(cy - half[1] / 2))
    for dy, blur, strength in ((size * 0.10, size * 0.12, 0.28), (3, 4, 0.20)):
        sh = Image.new("L", img.size, 0)
        sh.paste(mask, (at[0], at[1] + round(dy)))
        sh = sh.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(v * strength))
        img.paste((15, 15, 45), (0, 0), sh)
    img.paste(face, at, mask)


def _tiles(companies, ink):
    """Sharpest logos first, no logo twice. Initials only fill in when there
    are fewer than three real logos."""
    sharp, cached, letters, seen = [], [], [], set()
    for c in companies:
        tile, pile = _mark_tile(c["key"]), sharp
        if not tile and c["logo_path"]:
            tile, pile = _logo_tile(c["logo_path"]), cached
        if not tile:
            tile, pile = _initials_tile(c["initials"], ink), letters
        look = tile.convert("RGB").tobytes()
        if look not in seen:
            seen.add(look)
            pile.append(tile)
    real = sharp + cached
    return (real if len(real) >= 3 else (real + letters)[:max(3, len(real))])[:6]


def _fit(text, font_file, sizes, track):
    return next((f for f in (_font(font_file, s) for s in sizes)
                 if _width(text, f, track) <= SAFE_W), _font(font_file, sizes[-1]))


def _handle(d, handle):
    f = _font(MEDIUM, 29)
    _centred(d, 1002, f"@{handle}", f, WHITE)


def what_is_inside(category, count, n_grad):
    """'5 internships in Sydney', said the way the jobs inside actually are."""
    if category == "Law":                     # clerkships and paralegals too
        kind = "role" if count == 1 else "roles"
    elif n_grad >= count:
        kind = "grad role" if count == 1 else "grad roles"
    elif n_grad:
        kind = "internships & grad roles"
    else:
        kind = "internship" if count == 1 else "internships"
    return f"{count} {kind} in Sydney"


def cover(*, category, count, n_grad, companies, handle, ink, name=None):
    img = _background(category)
    tiles = _tiles(companies, ink)
    for tile, spot in reversed(list(zip(tiles, SPOTS.get(len(tiles), [])))):
        _float(img, tile, *spot)

    d = ImageDraw.Draw(img)
    title = NAMES.get(category) or name or category
    f = _fit(title, TITLE_FONT, range(180, 70, -4), -0.045)
    _centred(d, 690 + (f.size - 140) * 0.3, title, f, INK, -0.045)
    line = what_is_inside(category, count, n_grad)
    _centred(d, 806, line, _fit(line, MEDIUM, range(48, 30, -2), -0.018), INK)
    _handle(d, handle)
    return img


def end(*, category, lead, word, tail, handle):
    img = _background(category)
    logo = Image.open(os.path.join(ART, "berry.png")).convert("RGB")
    _float(img, logo, MID, 226, 210, 0)

    d = ImageDraw.Draw(img)
    _centred(d, 436, lead, _font(MEDIUM, 48), SOFT)
    f = _fit(word, TITLE_FONT, range(190, 70, -4), -0.04)
    _centred(d, 436 + f.size * 0.90, word, f, INK, -0.04)
    _centred(d, 690, tail, _fit(tail, REGULAR, range(42, 28, -2), -0.018), SOFT)

    # the comment box, with the word already typed in
    box, r = (165, 754, 915, 862), 54
    sh = Image.new("L", img.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle((box[0], box[1] + 16, box[2], box[3] + 16), r, fill=60)
    img.paste((15, 15, 45), (0, 0), sh.filter(ImageFilter.GaussianBlur(24)))
    # drawn at 3x and shrunk, or the round ends come out jagged
    m = Image.new("L", (1080 * 3, 1080 * 3), 0)
    ImageDraw.Draw(m).rounded_rectangle([v * 3 for v in box], r * 3, fill=255)
    img.paste(WHITE, (0, 0), m.resize(img.size, Image.LANCZOS))
    d = ImageDraw.Draw(img)
    f = _font(MEDIUM, 42)
    _text(d, 217, 823, word.lower(), f, INK)
    cursor = 217 + _width(word.lower(), f, -0.018) + 8
    d.rectangle((cursor, 786, cursor + 3, 830), fill=(0, 122, 255))
    _text(d, 863 - _width("Post", f, -0.018), 823, "Post", f, (0, 122, 255))
    _handle(d, handle)
    return img
