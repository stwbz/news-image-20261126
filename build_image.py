#!/usr/bin/env python3
"""Render the 26 November 2026 world-news newspaper as one portrait image.

Fresh implementation for the news-image-20261126 bounty. Pure Pillow,
no network, no clock, no randomness: the same run always produces the
same bytes. Layout is measured from real font metrics before anything is
drawn, so no text is ever clipped by an illustration or split mid-word.

Data: 45 stories / 10 regions (3 spot-checked aggregator-only items were
dropped after verification: Kushner warning, Italy-Libya rebuke and the
Australia visa quotas all trace to earlier dates, not 26 Nov).
"""

import math
import os
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(HERE, "fonts")

PAGE_W, PAGE_H = 819, 1024
MARGIN = 24
CONTENT_W = PAGE_W - 2 * MARGIN

# ---- palette: cream paper, ink, navy, one brick-red accent, muted gold ----
PAPER = (246, 241, 227)
PAPER_DARK = (238, 231, 212)
INK = (20, 18, 16)
NAVY = (27, 42, 74)
NAVY_SOFT = (58, 74, 110)
RED = (166, 58, 42)
RED_DARK = (140, 44, 30)
GOLD = (200, 155, 60)
GREY = (110, 104, 92)
RULE = (180, 170, 148)
SKY_NIGHT = (24, 32, 54)
TEAL = (46, 110, 102)
OLIVE = (120, 118, 60)
SLATE = (90, 100, 118)

# region chip colours (muted, print-friendly, distinct on cream)
CHIP_COLOURS = {
    "North America": (166, 58, 42),
    "South America": (46, 110, 102),
    "Europe": (58, 74, 110),
    "Middle East": (178, 118, 40),
    "Africa": (120, 118, 60),
    "East Asia": (140, 60, 90),
    "South Asia": (90, 100, 118),
    "Southeast Asia": (70, 120, 70),
    "Oceania": (150, 90, 140),
    "Global": (110, 104, 92),
}

BADGE_FILL = {
    "CONFIRMED": (27, 42, 74),
    "OFFICIAL": (46, 110, 102),
    "REPORTED": (120, 118, 60),
    "CLAIM": (166, 58, 42),
}


def load_font(name, size):
    return ImageFont.truetype(os.path.join(FONT_DIR, name), size)


def F_serif(size):
    return load_font("PlayfairDisplay.ttf", size)


def F_serif_it(size):
    return load_font("PlayfairDisplay-Italic.ttf", size)


def F_sans(size):
    return load_font("Inter.ttf", size)


def text_w(font, text):
    """Measured pixel width of a string in a font."""
    return font.getlength(text)


def wrap_lines(font, text, max_w):
    """Greedy word wrap using measured widths; never splits a word."""
    words = text.split()
    lines, cur = [], ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if text_w(font, trial) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def fit_size(font_name, text, max_w, start, minimum=7):
    """Largest size (<= start) at which text fits max_w; returns (font, size)."""
    size = start
    while size > minimum:
        f = load_font(font_name, size)
        if text_w(f, text) <= max_w:
            return f, size
        size -= 1
    return load_font(font_name, minimum), minimum


def draw_centered(draw, cx, y, text, font, fill):
    w = text_w(font, text)
    draw.text((cx - w / 2, y), text, font=font, fill=fill)
    return y + font.size


def tracked_w(font, text, tracking):
    """Width of text drawn with `tracking` extra px between characters."""
    if len(text) <= 1:
        return text_w(font, text)
    return sum(text_w(font, ch) for ch in text) + tracking * (len(text) - 1)


def draw_tracked(draw, cx, y, text, font, fill, tracking):
    """Draw text centred on cx with `tracking` px between characters.

    Playfair's side bearings are so tight at display sizes that its
    letters read as one merged blob; a couple of px of tracking opens
    them up. Char-by-char drawing also drops kerning, which is fine
    here: the point is air between letters, not pair-perfect joins.
    """
    total = tracked_w(font, text, tracking)
    x = cx - total / 2
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += text_w(font, ch) + tracking
    return y + font.size


def draw_rule(draw, x0, x1, y, fill=RULE, width=1):
    draw.line([(x0, y), (x1, y)], fill=fill, width=width)


def draw_vrule(draw, x, y0, y1, fill=RULE, width=1):
    draw.line([(x, y0), (x, y1)], fill=fill, width=width)


def draw_badge(draw, x, y, label):
    """Small coloured status badge; returns its width."""
    f = F_sans(8)
    w = int(text_w(f, label)) + 10
    h = 13
    draw.rounded_rectangle([x, y, x + w, y + h], radius=2,
                           fill=BADGE_FILL[label])
    draw.text((x + 5, y + 2), label, font=f, fill=(255, 255, 255))
    return w


# ---------------------------------------------------------------- data ----
# status: OFFICIAL on the record / CONFIRMED 2+ wires agree /
# REPORTED one outlet / CLAIM one side's account, unverified.

HEROES = [
    {
        "n": 1, "region": "NORTH AMERICA", "place": "STORM",
        "badge": "CONFIRMED",
        "headline": "Thanksgiving storm cuts power to 650,000+",
        "body": ("A powerful nor'easter slammed the US East Coast on Thanksgiving Day, "
                 "knocking out power for more than 650,000 customers, cancelling 400+ "
                 "flights and delaying 2,000+, with gusts to 70 mph and flooding from "
                 "Virginia to New York. A state of emergency was declared in New Jersey."),
        "source": "REUTERS, WSJ",
    },
    {
        "n": 2, "region": "MIDDLE EAST", "place": "ENERGY",
        "badge": "CLAIM",
        "headline": "Two tankers \u201chit mines\u201d in Hormuz, Iran claims",
        "body": ("Iran's Revolutionary Guards said two tankers \u2014 one a supertanker carrying "
                 "over 2 million barrels \u2014 exploded and caught fire after hitting sea mines "
                 "north of Oman's Khasab port. No vessel was named and the claim was not "
                 "independently confirmed. Brent settled at $96.57, its highest since 6 November."),
        "source": "IRGC VIA TASNIM \u00b7 BRENT: REUTERS",
    },
    {
        "n": 3, "region": "MIDDLE EAST", "place": "GAZA",
        "badge": "CONFIRMED",
        "headline": "Israeli strikes kill 9 in Gaza, including Hamas minister",
        "body": ("Israeli airstrikes and gunfire killed at least nine Palestinians overnight, "
                 "medics said, including Khaled Abu Nada, the Hamas-appointed deputy education "
                 "minister, and his wife in an apartment in Deir al-Balah \u2014 a third "
                 "consecutive night of attacks despite a one-year-old ceasefire."),
        "source": "REUTERS, AP",
    },
]

GRID = [
    {
        "n": 4, "region": "NORTH AMERICA", "place": "WASHINGTON",
        "badge": "CONFIRMED",
        "headline": "Trump calls GDP \u201cfake\u201d, demands probe",
        "deck": ("The BEA revised Q3 growth to 4.3% from 3.4%; Trump demanded "
                 "a probe."),
        "source": "REUTERS",
    },
    {
        "n": 5, "region": "NORTH AMERICA", "place": "NFL",
        "badge": "CONFIRMED",
        "headline": "Thanksgiving tripleheader, three last-second wins",
        "deck": ("Bears 39\u201335 Lions, Eagles 39\u201338 Cowboys, Bills 13\u201310 Chiefs "
                 "\u2014 all in the final minute."),
        "source": "REUTERS, AP",
    },
    {
        "n": 6, "region": "MIDDLE EAST", "place": "JAZAN",
        "badge": "CONFIRMED",
        "headline": "Projectile hits Jazan refinery, 1 killed",
        "deck": ("A projectile struck Aramco's Jazan refinery, killing a Nepalese "
                 "worker and halting operations."),
        "source": "SAUDI ENERGY MINISTRY",
    },
    {
        "n": 7, "region": "MIDDLE EAST", "place": "KUWAIT",
        "badge": "CONFIRMED",
        "headline": "Iranian drone shrapnel kills 2 Italians in Kuwait",
        "deck": ("Two Italian technicians were killed by shrapnel from an Iranian "
                 "drone intercepted over Kuwait."),
        "source": "REUTERS, AP",
    },
    {
        "n": 8, "region": "EUROPE", "place": "FRANKFURT",
        "badge": "CONFIRMED",
        "headline": "De Cos chosen as next ECB president",
        "deck": ("Spain's Pablo Hern\u00e1ndez de Cos was chosen as the next ECB president, "
                 "EU officials said."),
        "source": "REUTERS",
    },
    {
        "n": 9, "region": "EUROPE", "place": "LONDON",
        "badge": "CONFIRMED",
        "headline": "UK net migration 77,000 \u2014 lowest since 1997",
        "deck": ("Net migration fell to 77,000 in the year to June 2026, down from "
                 "204,000, the ONS said."),
        "source": "ONS VIA REUTERS",
    },
    {
        "n": 10, "region": "EUROPE", "place": "BRUSSELS",
        "badge": "CONFIRMED",
        "headline": "UK\u2013EU deal carries 10-year exit clause",
        "deck": ("Treaty texts reveal a 10-year exit clause: quitting means paying "
                 "to rebuild border checks."),
        "source": "BBC, REUTERS",
    },
    {
        "n": 11, "region": "EUROPE", "place": "PARIS",
        "badge": "CONFIRMED",
        "headline": "Depardieu to face rape trial",
        "deck": ("A Paris court ordered G\u00e9rard Depardieu, 77, to stand trial over an "
                 "alleged 2018 rape. He denies it."),
        "source": "REUTERS, AP",
    },
    {
        "n": 12, "region": "AFRICA", "place": "BISSAU",
        "badge": "CONFIRMED",
        "headline": "Guinea-Bissau vote delayed to 2028",
        "deck": ("Military rulers delayed elections to November 2028, breaking the "
                 "transition promised after the coup."),
        "source": "REUTERS, AP",
    },
    {
        "n": 13, "region": "AFRICA", "place": "ITURI",
        "badge": "CONFIRMED",
        "headline": "Ebola cases pass 12,000 in DR Congo",
        "deck": ("Confirmed cases reached 12,021, with 5,904 deaths \u2014 the deadliest "
                 "outbreak on record."),
        "source": "DRC HEALTH MINISTRY",
    },
]

# List items 14-45: (headline, one-line clause). Renumbered after the three
# dropped aggregator-only items (#16 Kushner, #30 Italy-Libya, #47 visas).
LIST_ITEMS = [
    ("FedEx jet overruns Miami runway",
     "MD-11 freighter in heavy rain; no injuries"),
    ("Macy's parade postponed to Saturday",
     "first weather delay in its 100-year history"),
    ("Brazil and China denounce new US tariffs",
     "a day after Washington's proposals"),
    ("Brazil inflation cools to 4.64%",
     "IPCA-15 up 0.22% on the month, IBGE said"),
    ("Brazil probes Grupo Fictor fraud",
     "fraud probe opened into financial group"),
    ("US, Qatar to help Venezuela clear arrears",
     "help with development-bank arrears"),
    ("Spain votes Sunday in snap election",
     "polls put PP ~31%, PSOE ~30%, Vox ~18%"),
    ("Le Pen and M\u00e9lenchon lead French polls",
     "new centrist challenger at 11%"),
    ("EU leaders clash over Ukraine loan and budget",
     "Brussels summit row over loan"),
    ("UK sanctions the Houthis",
     "Britain sanctions group over attacks on shipping"),
    ("UK man guilty over train stabbing",
     "guilty of 14 counts of attempted murder"),
    ("Russian strikes hit Kharkiv, 113 drones",
     "at least three killed in wider overnight attack"),
    ("Ukrainian drone attack kills 5 in Zaporizhia",
     "five killed in the region, officials said"),
    ("Europa League: Bournemouth stay perfect",
     "Milan fight back too: 4\u20132 Olympiakos"),
    ("S\u00e1nchez pledges \u20ac22bn pre-election spending",
     "pensions, pay, tax cuts before vote"),
    ("Qatar and Egypt discuss Gaza ceasefire in Cairo",
     "ceasefire and prisoner exchanges"),
    ("Kurdish protests erupt in Iraq",
     "protests in Irbil as Baghdad moves on oil and border posts"),
    ("Blast in Sanaa; missiles over Riyadh",
     "coalition intercepts missiles overnight"),
    ("ISIL suicide attack kills 2 in Hasakah",
     "two killed in north-east Syria"),
    ("Iraq sentences 8 French IS members to life",
     "court sentences eight French nationals"),
    ("Kenya court: Ebola facility unconstitutional",
     "US-backed site voided"),
    ("Zambia bans protest over term limits",
     "authorities ban protest on term-limit moves"),
    ("Kim orders wider tactical nuclear deployment",
     "state media says Kim ordered it"),
    ("Nvidia tells partners: halt chip shipments",
     "FT: servers to four Asian states"),
    ("Bank of Korea raises rate to 3.25%",
     "base rate up 25bp; Kospi pared gains"),
    ("China criticises US over Huawei conviction",
     "Beijing hits back at US"),
    ("Mumbai marks 18 years since 26/11",
     "tributes at Gateway of India; 166 killed in 2008"),
    ("Myanmar rejects parts of ICJ genocide ruling",
     "junta leader rejects parts"),
    ("Bangkok refinery blast injures at least 9",
     "Bangchak plant blast; 3 critical"),
    ("13 dead in flooded Bogor gold mine",
     "thirteen die in flooded illegal mine, officials said"),
    ("Australia set to drop Nathan Lyon",
     "spinner out for first Test vs NZ"),
    ("World stocks rally as tariff fears ease",
     "STOXX 600 +1.8%, DAX +2.1%"),
]

NUMBERS = [
    ("650,000+", "power out in the nor'easter"),
    ("$96.57", "Brent, highest since 6 Nov"),
    ("12,021", "Ebola cases in DR Congo"),
    ("77,000", "UK net migration, 1997 low"),
    ("4.3%", "US Q3 growth, up from 3.4%"),
    ("100 yrs", "Macy's parade postponed"),
]

TIMELINE = ("00:52 Macy's parade delayed \u00b7 01:40 FedEx runway overrun "
            "\u00b7 07:45 Bangkok blast \u00b7 11:55 IRGC: tankers hit "
            "\u00b7 17:13 Guinea-Bissau vote to 2028 \u00b7 19:21 Jazan refinery hit")

REGIONS = [
    ("North America", 5), ("South America", 4), ("Europe", 13),
    ("Middle East", 9), ("Africa", 4), ("East Asia", 4),
    ("South Asia", 2), ("Southeast Asia", 2), ("Oceania", 1),
    ("Global", 1),
]

DATE_CHECK = ("LEFT OUT \u2014 NOT 26 NOV: Cairo tanker fire (25 Nov) \u00b7 Kyiv shopping-centre "
              "missiles (25 Nov) \u00b7 US tariff plan proposed (25 Nov) \u00b7 SpaceX 1M-satellite "
              "licence (25 Nov) \u00b7 Hera asteroid images (25 Nov) \u00b7 NATO AWACS decision "
              "(23 Nov) \u00b7 LUMA ruling (25 Nov) \u00b7 Savasleyka claim (25 Nov) \u00b7 Spain vote "
              "called 5 Oct (polls 29 Nov) \u00b7 Mumbai attacks 2008 (18th anniversary today).")

# Map pins: story number -> (lat, lon). Real coordinates, story numbers 1-13.
PINS = [
    (1, 38.5, -76.5), (2, 26.2, 56.2), (3, 31.4, 34.35),
    (4, 38.9, -77.0), (5, 42.3, -83.0), (6, 16.9, 42.5),
    (7, 29.3, 47.9), (8, 50.1, 8.7), (9, 51.5, -0.1),
    (10, 50.85, 4.35), (11, 48.85, 2.35), (12, 11.85, -15.6),
    (13, 1.6, 30.2),
]

TOTAL_STORIES = 3 + len(GRID) + len(LIST_ITEMS)
assert TOTAL_STORIES == 45, TOTAL_STORIES
assert sum(c for _, c in REGIONS) == TOTAL_STORIES, "region chips must sum to 45"


# ------------------------------------------------------- coastline (pure) --
# Minimal ESRI shapefile reader for polyline (type 3) records, written from
# the public .shp layout: 100-byte header, then records of [number BE,
# length BE (16-bit words), shape type LE, bbox, parts, points]. No library.

def read_coastline(path):
    polylines = []
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:4] != b"\x00\x00\x27\x0a":
        raise ValueError("not a shapefile")
    off = 100
    while off + 8 <= len(data):
        rec_no, words = struct.unpack(">ii", data[off:off + 8])
        content_len = words * 2
        body = data[off + 8:off + 8 + content_len]
        off += 8 + content_len
        if len(body) < 4:
            continue
        (shape_type,) = struct.unpack("<i", body[:4])
        if shape_type != 3 or len(body) < 44:
            continue
        num_parts, num_points = struct.unpack("<ii", body[36:44])
        parts = struct.unpack("<%di" % num_parts, body[44:44 + 4 * num_parts])
        pts_off = 44 + 4 * num_parts
        pts = struct.unpack("<%dd" % (num_points * 2),
                            body[pts_off:pts_off + 16 * num_points])
        coords = [(pts[i], pts[i + 1]) for i in range(0, num_points * 2, 2)]
        for p in range(num_parts):
            start = parts[p]
            end = parts[p + 1] if p + 1 < num_parts else num_points
            polylines.append(coords[start:end])
    return polylines


COAST_PATH = os.path.join(
    os.path.expanduser("~"), "workspace", "makefun", "news-image-refs",
    "refs", "natural-earth-vector", "110m_physical", "ne_110m_coastline.shp")


# ------------------------------------------------------------ illustrations --
# Every scene is drawn with primitives inside its own box; nothing drawn
# here ever overlaps text because text is drawn after, in its own band.

def scene_storm(dr, x, y, w, h):
    """Hero 1: nor'easter over East Coast houses, toppled power line."""
    sky = (38, 48, 74)
    dr.rectangle([x, y, x + w, y + h], fill=sky)
    # storm clouds
    for cx, cy, r in [(x + 30, y + 16, 26), (x + 62, y + 10, 32),
                      (x + 100, y + 18, 28), (x + 150, y + 12, 30),
                      (x + 195, y + 20, 26), (x + 225, y + 14, 22)]:
        dr.ellipse([cx - r, cy - r // 2, cx + r, cy + r // 2], fill=(24, 30, 50))
    # rain
    for i in range(26):
        rx = x + 8 + (i * 37) % (w - 16)
        ry = y + 30 + (i * 23) % (h - 44)
        dr.line([(rx, ry), (rx - 4, ry + 10)], fill=(150, 170, 200), width=1)
    # lightning bolt in the gap between the first two houses: the one
    # unmistakable storm mark (the rain alone read as plain drizzle)
    dr.line([(x + 70, y + 2), (x + 62, y + 16), (x + 69, y + 16),
             (x + 60, y + 32), (x + 67, y + 32), (x + 61, y + 44)],
            fill=(250, 210, 90), width=3)
    # ground + houses
    gy = y + h - 26
    dr.rectangle([x, gy, x + w, y + h], fill=(52, 58, 52))
    for hx, hw, hh in [(x + 12, 46, 22), (x + 78, 52, 26), (x + 158, 48, 24)]:
        dr.rectangle([hx, gy - hh, hx + hw, gy], fill=(214, 196, 160))
        dr.polygon([(hx - 3, gy - hh), (hx + hw // 2, gy - hh - 12),
                    (hx + hw + 3, gy - hh)], fill=(140, 44, 30))
        dr.rectangle([hx + hw // 2 - 4, gy - 12, hx + hw // 2 + 4, gy],
                     fill=(60, 48, 36))
        dr.rectangle([hx + 6, gy - hh + 5, hx + 14, gy - hh + 12],
                     fill=(250, 210, 110))
    # toppled power pole leaning across the middle house
    dr.line([(x + 128, gy - 34), (x + 96, gy - 2)], fill=(40, 34, 28), width=4)
    dr.line([(x + 128, gy - 34), (x + 150, gy - 30)], fill=(40, 34, 28), width=3)
    # grounded plane silhouette
    px, py = x + w - 62, gy - 8
    dr.polygon([(px, py), (px + 44, py - 6), (px + 52, py - 2), (px + 44, py + 2),
                (px, py + 4)], fill=(20, 22, 30))
    dr.polygon([(px + 18, py - 6), (px + 26, py - 14), (px + 30, py - 6)],
               fill=(20, 22, 30))


def scene_tanker(dr, x, y, w, h):
    """Hero 2: tanker on fire in the strait at dusk, mine in the water."""
    for i in range(h):
        t = i / max(1, h - 1)
        r = int(58 + (210 - 58) * t)
        g = int(52 + (120 - 52) * t)
        b = int(48 + (70 - 48) * t)
        dr.line([(x, y + i), (x + w, y + i)], fill=(r, g, b))
    # sun low on the horizon
    dr.ellipse([x + w - 52, y + 12, x + w - 22, y + 42], fill=(240, 180, 90))
    # sea
    sy = y + h - 26
    dr.rectangle([x, sy, x + w, y + h], fill=(28, 44, 66))
    for i in range(5):
        wx = x + 10 + i * 48
        dr.arc([wx, sy + 6, wx + 34, sy + 16], 0, 180, fill=(120, 150, 180))
    # tanker silhouette
    ty = sy - 22
    dr.rectangle([x + 30, ty, x + 190, sy - 2], fill=(22, 24, 30))
    dr.rectangle([x + 150, ty - 14, x + 178, ty], fill=(22, 24, 30))
    dr.rectangle([x + 40, ty - 8, x + 60, ty], fill=(22, 24, 30))
    # fire on the deck
    for fx, fh in [(x + 88, 14), (x + 104, 20), (x + 120, 12)]:
        dr.polygon([(fx - 8, ty), (fx, ty - fh), (fx + 8, ty)],
                   fill=(240, 140, 40))
        dr.polygon([(fx - 4, ty), (fx, ty - fh // 2), (fx + 4, ty)],
                   fill=(250, 210, 90))
    # smoke (kept inside the illustration: the old ty-16..ty-22 centres
    # put the puffs 8px above the box top, where they struck through the
    # badge legend line that now sits above the heroes)
    for sx, sy2, sr in [(x + 96, ty - 8, 7), (x + 112, ty - 12, 8),
                        (x + 128, ty - 6, 6)]:
        dr.ellipse([sx - sr, sy2 - sr, sx + sr, sy2 + sr],
                   fill=(70, 66, 60))
    # sea mine, spiked circle
    mx, my = x + w - 34, sy + 14
    for ang in range(0, 360, 45):
        a = math.radians(ang)
        dr.line([(mx, my), (mx + 11 * math.cos(a), my + 11 * math.sin(a))],
                fill=(200, 200, 190), width=2)
    dr.ellipse([mx - 7, my - 7, mx + 7, my + 7], fill=(60, 60, 58))
    # price arrow, top left
    dr.line([(x + 12, y + 34), (x + 34, y + 12)], fill=(250, 210, 90), width=3)
    dr.polygon([(x + 34, y + 12), (x + 26, y + 13), (x + 33, y + 20)],
               fill=(250, 210, 90))


def scene_gaza(dr, x, y, w, h):
    """Hero 3: apartment block at night in Deir al-Balah, rescue workers."""
    dr.rectangle([x, y, x + w, y + h], fill=SKY_NIGHT)
    for sx, sy in [(x + 20, y + 12), (x + 70, y + 8), (x + 130, y + 16),
                   (x + 190, y + 10), (x + 230, y + 18)]:
        dr.ellipse([sx - 1, sy - 1, sx + 1, sy + 1], fill=(220, 220, 200))
    # crescent moon: the one clear night mark (the block alone read as a
    # plain grey slab); drawn before the building so its base tucks behind
    dr.ellipse([x + 151, y + 5, x + 169, y + 23], fill=(240, 220, 160))
    dr.ellipse([x + 156, y + 2, x + 172, y + 18], fill=SKY_NIGHT)
    # apartment block
    bx, by, bw, bh = x + 56, y + 22, 130, h - 44
    dr.rectangle([bx, by, bx + bw, by + bh], fill=(88, 82, 74))
    for row in range(2):
        for col in range(4):
            wx = bx + 12 + col * 30
            wy = by + 8 + row * 16
            lit = (row + col) % 3 != 0
            dr.rectangle([wx, wy, wx + 18, wy + 12],
                         fill=(250, 200, 90) if lit else (40, 40, 46))
    # damaged corner: broken edge + smoke
    dr.polygon([(bx + bw, by), (bx + bw, by + 34), (bx + bw - 22, by + 18)],
               fill=(52, 48, 44))
    for sx, sr in [(bx + bw - 8, 8), (bx + bw + 2, 11)]:
        dr.ellipse([sx - sr, by - 6, sx + sr, by - 6 + sr * 2],
                   fill=(120, 116, 108))
    # street + rescue workers with a stretcher
    gy = y + h - 20
    dr.rectangle([x, gy, x + w, y + h], fill=(40, 38, 36))
    for fx in (x + 16, x + 34, x + 210, x + 228):
        dr.ellipse([fx - 3, gy - 14, fx + 3, gy - 8], fill=(214, 196, 160))
        dr.rectangle([fx - 3, gy - 8, fx + 3, gy], fill=(200, 90, 60))
    dr.rectangle([x + 52, gy - 6, x + 96, gy - 2], fill=(180, 170, 150))
    # searchlight beam from the right
    dr.polygon([(x + w - 8, y + 30), (x + 150, y + h - 26), (x + 190, y + h - 26)],
               fill=(250, 240, 190))


def scene_gdp(dr, x, y, w, h):
    """Grid 4: podium + revision arrow 3.4% -> 4.3%. All marks stay inside
    the 42px illustration band: bars end at y+h-12, labels above them."""
    dr.rectangle([x, y, x + w, y + h], fill=(238, 231, 212))
    # chart bars (baseline 12px above the band bottom)
    bx0, by0 = x + 10, y + h - 12
    dr.rectangle([bx0, by0 - 10, bx0 + 26, by0], fill=(120, 118, 60))
    dr.rectangle([bx0 + 34, by0 - 17, bx0 + 60, by0], fill=(58, 74, 110))
    f = F_sans(8)
    dr.text((bx0 + 2, by0 - 21), "3.4%", font=f, fill=INK)
    dr.text((bx0 + 36, by0 - 28), "4.3%", font=f, fill=RED)
    dr.line([(bx0 + 6, by0 - 22), (bx0 + 52, by0 - 29)], fill=RED, width=2)
    dr.polygon([(bx0 + 52, by0 - 29), (bx0 + 44, by0 - 29),
                (bx0 + 52, by0 - 22)], fill=RED)
    # podium + figure
    px = x + w - 58
    dr.ellipse([px + 14, y + 6, px + 30, y + 22], fill=(214, 196, 160))
    dr.polygon([(px + 6, y + h - 22), (px + 38, y + h - 22), (px + 30, y + 22),
                (px + 14, y + 22)], fill=(27, 42, 74))
    dr.rectangle([px, y + h - 22, px + 44, y + h - 4], fill=(140, 44, 30))
    dr.rectangle([px + 8, y + h - 16, px + 36, y + h - 10],
                 fill=(246, 241, 227))


def scene_nfl(dr, x, y, w, h):
    """Grid 5: football, goalposts on the right, clock top-left (clear of
    the CONFIRMED badge that sits top-right on every card)."""
    dr.rectangle([x, y, x + w, y + h], fill=(52, 90, 58))
    for i in range(0, w, 14):
        dr.line([(x + i, y + h - 8), (x + i + 6, y + h - 8)],
                fill=(70, 110, 74), width=2)
    # clock, top-left
    f = F_sans(10)
    dr.rounded_rectangle([x + 6, y + 5, x + 50, y + 21], radius=2,
                         fill=(20, 18, 16))
    dr.text((x + 11, y + 7), "0:03", font=f, fill=(250, 210, 90))
    # goalposts, right side
    gx = x + w - 24
    dr.line([(gx, y + 6), (gx, y + h - 10)], fill=(240, 220, 140), width=3)
    dr.line([(gx, y + 6), (gx - 34, y + 6)], fill=(240, 220, 140), width=3)
    dr.line([(gx - 34, y + 6), (gx - 34, y + 16)], fill=(240, 220, 140),
            width=3)
    # football, bottom-left
    cx, cy = x + 46, y + h - 16
    dr.ellipse([cx - 24, cy - 12, cx + 24, cy + 12], fill=(120, 66, 32))
    dr.line([(cx - 11, cy), (cx + 11, cy)], fill=(246, 241, 227), width=2)
    for lx in (-7, -2, 3, 8):
        dr.line([(cx + lx, cy - 4), (cx + lx, cy + 4)], fill=(246, 241, 227),
                width=1)


def scene_refinery(dr, x, y, w, h):
    """Grid 6: refinery towers + smoke plume on the Red Sea coast."""
    dr.rectangle([x, y, x + w, y + h], fill=(214, 196, 160))
    # towers
    for tx, th in [(x + 12, 30), (x + 30, 38), (x + 52, 26)]:
        dr.rectangle([tx, y + h - 12 - th, tx + 14, y + h - 12], fill=(90, 88, 84))
        dr.rectangle([tx + 4, y + h - 12 - th - 6, tx + 10, y + h - 12 - th],
                     fill=(90, 88, 84))
    # flare stack with flame
    fx = x + w - 34
    dr.rectangle([fx, y + 8, fx + 6, y + h - 12], fill=(70, 68, 64))
    dr.polygon([(fx - 4, y + 8), (fx + 3, y + 0), (fx + 10, y + 8)],
               fill=(240, 140, 40))
    # smoke plume
    for sx, sr in [(x + 76, 8), (x + 92, 12), (x + 108, 9)]:
        dr.ellipse([sx - sr, y + 4, sx + sr, y + 4 + sr * 2], fill=(120, 116, 108))
    # sea
    dr.rectangle([x, y + h - 12, x + w, y + h], fill=(46, 110, 130))
    dr.arc([x + 10, y + h - 10, x + 40, y + h - 2], 0, 180, fill=(200, 220, 230))
    dr.arc([x + 60, y + h - 10, x + 90, y + h - 2], 0, 180, fill=(200, 220, 230))


def scene_drone(dr, x, y, w, h):
    """Grid 7: drone silhouette + debris over Kuwait skyline."""
    dr.rectangle([x, y, x + w, y + h], fill=(58, 74, 110))
    dr.ellipse([x + w - 30, y + 6, x + w - 8, y + 28], fill=(240, 220, 140))
    # skyline: Kuwait Towers (domes kept inside the box: a dome top is
    # y+24-th, so th must stay <= 24 or it pokes above the illustration
    # into the hero source line above)
    for tx, th in [(x + 10, 22), (x + 34, 24), (x + 58, 20)]:
        dr.rectangle([tx, y + h - 10 - th, tx + 12, y + h - 10], fill=(30, 34, 48))
        dr.ellipse([tx - 2, y + h - 10 - th - 8, tx + 14, y + h - 10 - th + 2],
                   fill=(30, 34, 48))
    dr.rectangle([x, y + h - 10, x + w, y + h], fill=(30, 34, 48))
    # drone
    dx, dy = x + w // 2, y + 12
    dr.ellipse([dx - 14, dy - 3, dx + 14, dy + 3], fill=(20, 22, 30))
    for rx in (dx - 18, dx + 18):
        dr.ellipse([rx - 7, dy - 2, rx + 7, dy + 2], fill=(120, 120, 110))
    # debris falling
    for i, (px, py) in enumerate([(dx - 8, dy + 12), (dx + 4, dy + 18),
                                  (dx - 2, dy + 26)]):
        dr.rectangle([px - 2, py - 2, px + 2, py + 2], fill=(240, 140, 40))


def scene_ecb(dr, x, y, w, h):
    """Grid 8: ECB twin towers Frankfurt + euro mark. The single tower read
    as a plain blue slab, and its 4th window row used to poke below the
    illustration box; now two towers of different heights, 3 + 2 window
    rows, all inside the 42px band and clear of the badge."""
    dr.rectangle([x, y, x + w, y + h], fill=(214, 204, 178))
    # main tower (left), 3 window rows inside it
    tx = x + 55
    dr.rectangle([tx, y + 8, tx + 26, y + h - 8], fill=(58, 74, 110))
    for row in range(3):
        wy = y + 13 + row * 8
        dr.rectangle([tx + 4, wy, tx + 22, wy + 4], fill=(200, 210, 230))
    dr.rectangle([tx - 6, y + h - 8, tx + 32, y + h - 4], fill=(40, 44, 58))
    # second tower (right, shorter): the twin-tower silhouette is the
    # Frankfurt HQ's unmistakable mark; top clear of the badge (ends y+17)
    tx2 = x + 93
    dr.rectangle([tx2, y + 18, tx2 + 24, y + h - 8], fill=(58, 74, 110))
    for row in range(2):
        wy = y + 22 + row * 7
        dr.rectangle([tx2 + 4, wy, tx2 + 20, wy + 4], fill=(200, 210, 230))
    dr.rectangle([tx2 - 4, y + h - 8, tx2 + 28, y + h - 4], fill=(40, 44, 58))
    # euro symbol on a gold disc
    dr.ellipse([x + 8, y + 8, x + 34, y + 34], fill=(200, 155, 60))
    f = F_serif(18)
    dr.text((x + 14, y + 10), "\u20ac", font=f, fill=NAVY)


def scene_migration(dr, x, y, w, h):
    """Grid 9: airport arrivals/departures board.

    The net figure 77,000 is NOT drawn here: it already appears in the
    headline and deck, and a third large copy stacked on top of the
    DEPARTURES row and the number disc. The two rows are 7pt, single
    spaced, starting at x+6: at 8pt DEPARTURES ran 12px into the
    CONFIRMED badge (badge starts x+83); at 7pt it ends x+80, 3px clear.
    Rows at y+4 and y+15 leave 5px between them and clear the disc.
    """
    dr.rectangle([x, y, x + w, y + h], fill=(24, 28, 38))
    f = F_sans(7)
    dr.text((x + 6, y + 4), "ARRIVALS 738,000", font=f, fill=(120, 200, 160))
    dr.text((x + 6, y + 15), "DEPARTURES 661,000", font=f,
            fill=(240, 160, 90))
    dr.line([(x + 8, y + h - 8), (x + w - 8, y + h - 8)], fill=(90, 96, 110),
            width=1)


def scene_treaty(dr, x, y, w, h):
    """Grid 10: treaty document + UK/EU flags + 10 YEARS."""
    dr.rectangle([x, y, x + w, y + h], fill=(238, 231, 212))
    # document
    dx, dy = x + 12, y + 6
    dr.rectangle([dx, dy, dx + 62, dy + h - 14], fill=(255, 255, 250),
                 outline=(140, 130, 110))
    for i in range(4):
        ly = dy + 8 + i * 7
        dr.line([(dx + 6, ly), (dx + 56, ly)], fill=(150, 142, 124), width=1)
    dr.ellipse([dx + 40, dy + h - 26, dx + 56, dy + h - 10], fill=RED)
    # flags
    dr.rectangle([x + 84, y + 6, x + 112, y + 20], fill=(27, 42, 74))
    dr.line([(x + 84, y + 6), (x + 112, y + 20)], fill=(246, 241, 227), width=2)
    dr.line([(x + 112, y + 6), (x + 84, y + 20)], fill=(246, 241, 227), width=2)
    dr.rectangle([x + 84, y + 24, x + 112, y + 38], fill=(40, 70, 160))
    for sx, sy in [(x + 98, y + 27), (x + 98, y + 35), (x + 88, y + 31),
                   (x + 108, y + 31)]:
        dr.ellipse([sx - 1, sy - 1, sx + 1, sy + 1], fill=(250, 210, 90))
    f = F_sans(8)
    # "10 YEARS" sits below the badge row, right of the flags; the old
    # 13pt "10" at y+19 with YEARS at y+32 ran YEARS to the box bottom
    # edge (and the "10" nearly touched the badge). Now 11pt, shifted
    # left and up: "10" ends y+29, YEARS y+30-38, 4px clear of the bottom.
    dr.text((x + 116, y + 18), "10", font=F_serif(11), fill=RED)
    dr.text((x + 114, y + 30), "YEARS", font=f, fill=INK)


def scene_court(dr, x, y, w, h):
    """Grid 11: Paris courthouse + a large clear gavel. The old gavel was
    a small brown smudge overlapping the 4th column; now the courthouse
    is narrowed to the left two-thirds and a big gavel stands in the
    clear right third, below the badge (ends y+17) and inside the box."""
    dr.rectangle([x, y, x + w, y + h], fill=(214, 204, 178))
    # pediment + columns (left two-thirds only)
    dr.polygon([(x + 8, y + 16), (x + 50, y + 4), (x + 92, y + 16)],
               fill=(140, 130, 110))
    for cx in (x + 14, x + 34, x + 54, x + 74):
        dr.rectangle([cx, y + 18, cx + 8, y + h - 10], fill=(246, 241, 227))
    dr.rectangle([x + 8, y + h - 10, x + 92, y + h - 6], fill=(140, 130, 110))
    # gavel, large and clear of columns and badge
    dr.rectangle([x + 102, y + 18, x + 130, y + 27], fill=(90, 60, 30))
    dr.rectangle([x + 113, y + 18, x + 117, y + 27], fill=(140, 100, 60))
    dr.line([(x + 116, y + 27), (x + 130, y + 40)], fill=(90, 60, 30),
            width=4)


def scene_ballot(dr, x, y, w, h):
    """Grid 12: ballot box + calendar 2028."""
    dr.rectangle([x, y, x + w, y + h], fill=(238, 231, 212))
    # ballot box
    bx, by = x + 14, y + 16
    dr.rectangle([bx, by, bx + 52, by + h - 22], fill=(58, 74, 110))
    dr.rectangle([bx - 4, by - 6, bx + 56, by], fill=(40, 52, 82))
    dr.rectangle([bx + 20, by - 6, bx + 32, by - 2], fill=(246, 241, 227))
    # ballot slip going in (top kept at the box edge, was y-6: it used to
    # cross the rule above the card)
    dr.polygon([(bx + 22, by - 16), (bx + 34, by - 16), (bx + 30, by - 6),
                (bx + 26, by - 6)], fill=(255, 255, 250))
    # calendar
    cx, cy = x + w - 56, y + 8
    dr.rectangle([cx, cy, cx + 46, cy + 30], fill=(255, 255, 250),
                 outline=(140, 130, 110))
    dr.rectangle([cx, cy, cx + 46, cy + 9], fill=RED)
    f = F_serif(13)
    dr.text((cx + 8, cy + 11), "2028", font=f, fill=INK)


def scene_ebola(dr, x, y, w, h):
    """Grid 13: health worker in protective gear + virus motif."""
    dr.rectangle([x, y, x + w, y + h], fill=(214, 204, 178))
    # virus motif, top right
    vx, vy = x + w - 30, y + 14
    for ang in range(0, 360, 30):
        a = math.radians(ang)
        dr.line([(vx, vy), (vx + 11 * math.cos(a), vy + 11 * math.sin(a))],
                fill=(140, 44, 30), width=1)
    dr.ellipse([vx - 7, vy - 7, vx + 7, vy + 7], fill=(140, 44, 30))
    # worker: hooded figure
    hx = x + 26
    dr.ellipse([hx, y + 6, hx + 26, y + 30], fill=(240, 240, 235))
    dr.rectangle([hx + 4, y + 12, hx + 22, y + 24], fill=(120, 180, 200))
    dr.polygon([(hx - 6, y + h - 6), (hx + 32, y + h - 6), (hx + 24, y + 30),
                (hx + 2, y + 30)], fill=(240, 240, 235))
    dr.rectangle([hx + 8, y + 34, hx + 18, y + h - 6], fill=(46, 110, 102))


HERO_SCENES = {1: scene_storm, 2: scene_tanker, 3: scene_gaza}
GRID_SCENES = {
    4: scene_gdp, 5: scene_nfl, 6: scene_refinery, 7: scene_drone,
    8: scene_ecb, 9: scene_migration, 10: scene_treaty, 11: scene_court,
    12: scene_ballot, 13: scene_ebola,
}


# ----------------------------------------------------------------- layout --
def section_masthead(dr, y):
    # navy top bar
    dr.rectangle([0, 0, PAGE_W, 24], fill=NAVY)
    f = F_sans(10)
    dr.text((MARGIN, 7), "THE WORLD IN ONE DAY", font=f, fill=GOLD)
    right = "THURSDAY 26 NOVEMBER 2026"
    dr.text((PAGE_W - MARGIN - text_w(f, right), 7), right, font=f,
            fill=(255, 255, 255))
    y = 24
    # date masthead: 44pt Playfair with 2px tracking so the letters read
    # as separate letters instead of one merged blob. The gap to the meta
    # line is measured from the real font metrics (ascent + descent + 6):
    # the old "+12" constant did not cover Playfair's descender, so the
    # 'y' of "Thursday" used to overlap the meta line.
    f_date = F_serif(44)
    date_text = "Thursday 26 November 2026"
    draw_tracked(dr, PAGE_W // 2, y + 2, date_text, f_date, INK, 2)
    asc, desc = f_date.getmetrics()
    y = y + 2 + asc + desc + 6
    # meta line (caps only: no descenders, so a 12px pitch is airy enough)
    f_meta = F_sans(10)
    meta = "45 STORIES \u00b7 10 REGIONS \u00b7 EVERY ONE DATED THURSDAY 26 NOVEMBER 2026"
    draw_centered(dr, PAGE_W // 2, y, meta, f_meta, GREY)
    y += 12
    draw_rule(dr, MARGIN, PAGE_W - MARGIN, y, fill=INK, width=2)
    y += 6
    # subhead: the three biggest stories, italic red serif, one line
    f_sub, _ = fit_size(
        "PlayfairDisplay-Italic.ttf",
        "Nor'easter darkens Thanksgiving \u00b7 Mines claimed in Hormuz, refinery hit "
        "\u00b7 Gaza strikes kill Hamas minister", CONTENT_W, 14)
    draw_centered(dr, PAGE_W // 2, y,
                  "Nor'easter darkens Thanksgiving \u00b7 Mines claimed in Hormuz, "
                  "refinery hit \u00b7 Gaza strikes kill Hamas minister", f_sub, RED)
    y += f_sub.size + 6
    draw_rule(dr, MARGIN, PAGE_W - MARGIN, y, fill=RULE, width=1)
    return y + 3


def section_numbers(dr, y):
    f_lab = F_sans(10)
    dr.text((MARGIN, y), "THE DAY IN NUMBERS", font=f_lab, fill=RED)
    y += 10
    col_w = CONTENT_W // 6
    f_num = F_serif(18)
    f_cap = F_sans(8)
    for i, (num, cap) in enumerate(NUMBERS):
        cx = MARGIN + i * col_w
        dr.text((cx, y), num, font=f_num, fill=INK)
        # every caption MUST fit one line: a wrapped second line used to
        # collide with the UTC timeline strip directly below this section
        lines = wrap_lines(f_cap, cap, col_w - 10)
        if len(lines) != 1:
            raise SystemExit("numbers caption wraps to %d lines: %r"
                             % (len(lines), cap))
        dr.text((cx, y + 22), lines[0], font=f_cap, fill=GREY)
        if i:
            draw_vrule(dr, cx - 6, y + 2, y + 38, fill=RULE, width=1)
    return y + 40


def section_timeline(dr, y):
    # one line at a full 9pt: the old string only fit by shrinking to 8pt
    f = F_sans(9)
    if text_w(f, "UTC  " + TIMELINE) > CONTENT_W:
        raise SystemExit("timeline overflows at 9pt")
    draw_centered(dr, PAGE_W // 2, y, "UTC  " + TIMELINE, f, NAVY_SOFT)
    return y + f.size + 3


def section_regions(dr, y):
    f = F_sans(9)
    total_w = 0
    parts = []
    for name, count in REGIONS:
        label = "%s %d" % (name.upper(), count)
        w = int(text_w(f, label)) + 14
        parts.append((name, label, w))
        total_w += w
    gap = (CONTENT_W - total_w) // (len(parts) - 1)
    x = MARGIN
    for name, label, w in parts:
        dr.rounded_rectangle([x, y, x + w, y + 20], radius=3,
                             fill=CHIP_COLOURS[name])
        dr.text((x + 7, y + 5), label, font=f, fill=(255, 255, 255))
        x += w + gap
    return y + 24


def section_legend(dr, y):
    """One-line badge legend under the region chips, so the reader knows
    what CONFIRMED / CLAIM mean before reaching the cards (the full
    HOW SURE box stays at the bottom). The string has no descenders, so
    a 10px slot leaves 2px of air under the ink."""
    f = F_sans(8)
    head = "BADGES: "
    rest = ("OFFICIAL = on the record \u00b7 CONFIRMED = 2+ wires agree "
            "\u00b7 REPORTED = one outlet \u00b7 CLAIM = one side\u2019s "
            "account, unverified \u2014 see HOW SURE below")
    total = text_w(f, head) + text_w(f, rest)
    if total > CONTENT_W:
        raise SystemExit("badge legend overflows: %.0f > %d"
                         % (total, CONTENT_W))
    x0 = (PAGE_W - total) // 2
    dr.text((x0, y), head, font=f, fill=RED)
    dr.text((x0 + text_w(f, head), y), rest, font=f, fill=INK)
    return y + 10


def draw_hero(dr, hero, x, y, w, h):
    # illustration band on top; text lives strictly below it
    ill_h = 70
    HERO_SCENES[hero["n"]](dr, x, y, w, ill_h)
    # story number disc, bottom-left of the illustration
    dr.ellipse([x + 6, y + ill_h - 24, x + 28, y + ill_h - 2], fill=RED)
    f_num = F_serif(13)
    n = str(hero["n"])
    dr.text((x + 17 - text_w(f_num, n) / 2, y + ill_h - 22), n, font=f_num,
            fill=(255, 255, 255))
    # status badge, top-right of the illustration
    draw_badge(dr, x + w - 66, y + 6, hero["badge"])
    ty = y + ill_h + 6
    # kicker at a full 10pt so the caps read as words, not spaced letters
    f_kick = F_sans(10)
    dr.text((x, ty), "%d \u00b7 %s \u00b7 %s" % (hero["n"], hero["region"],
                                                hero["place"]), font=f_kick,
            fill=RED)
    ty += 13
    # headline: 15pt Playfair has a 21px line box, so a 22px pitch keeps
    # line-1 descenders clear of line-2 ascenders; no stroke_width, which
    # used to fatten the strokes until the letters merged
    f_head = F_serif(15)
    lines = wrap_lines(f_head, hero["headline"], w)
    for line in lines[:3]:
        dr.text((x, ty), line, font=f_head, fill=INK)
        ty += 22
    ty += 2
    f_body = F_sans(8)
    lines = wrap_lines(f_body, hero["body"], w)
    for line in lines:
        dr.text((x, ty), line, font=f_body, fill=INK)
        ty += 11
    ty += 3
    f_src = F_sans(9)
    dr.text((x, ty), hero["source"], font=f_src, fill=GREY)
    # the 9pt source's ink runs 14px tall (ty to ty+13), not 10: the old
    # +10 understated it, so the source touched the grid illustration
    # directly below (0px gap). +16 leaves 5px of air under the ink.
    return ty + 16


def section_heroes(dr, y):
    gap = 12
    w = (CONTENT_W - 2 * gap) // 3
    bottoms = []
    for i, hero in enumerate(HEROES):
        bottoms.append(draw_hero(dr, hero, MARGIN + i * (w + gap), y, w, 0))
    h = max(bottoms) - y
    for i in range(1, 3):
        x = MARGIN + i * (w + gap) - gap // 2
        # rules end above the source line (y+h-18): the old y+h-4 ran
        # down into the source strip, 6px from the text, reading as part
        # of it; the rules separate the decks, not the sources
        draw_vrule(dr, x, y + 4, y + h - 18, fill=RULE, width=1)
    return y + h + 2


def draw_grid_card(dr, card, x, y, w, h):
    ill_h = 42
    GRID_SCENES[card["n"]](dr, x, y, w, ill_h)
    # number disc + badge on the illustration
    dr.ellipse([x + 4, y + ill_h - 20, x + 22, y + ill_h - 2], fill=RED)
    f_num = F_serif(11)
    n = str(card["n"])
    dr.text((x + 13 - text_w(f_num, n) / 2, y + ill_h - 18), n, font=f_num,
            fill=(255, 255, 255))
    draw_badge(dr, x + w - 64, y + 4, card["badge"])
    ty = y + ill_h + 2
    # kicker at a full 10pt; grid columns are only 147px wide, so the
    # kicker carries number + place only (region would not fit at 10pt)
    f_kick = F_sans(10)
    dr.text((x, ty), "%d \u00b7 %s" % (card["n"], card["place"]),
            font=f_kick, fill=RED)
    ty += 10
    # headline: 12pt Playfair has a 17px line box, so a 17px pitch ends
    # the box overlap that used to jam line-1 descenders into line-2
    # ascenders (was 14px); no stroke_width, which fattened the strokes
    f_head = F_serif(12)
    lines = wrap_lines(f_head, card["headline"], w)
    if len(lines) > 2:
        raise SystemExit("card %d headline wraps to %d lines: %s"
                         % (card["n"], len(lines), card["headline"]))
    for line in lines[:2]:
        dr.text((x, ty), line, font=f_head, fill=INK)
        ty += 17
    f_deck = F_sans(8)
    lines = wrap_lines(f_deck, card["deck"], w)
    if len(lines) > 3:
        raise SystemExit("card %d deck wraps to %d lines: %s"
                         % (card["n"], len(lines), card["deck"]))
    for line in lines[:3]:
        dr.text((x, ty), line, font=f_deck, fill=INK)
        ty += 10
    # source at a full 9pt (was 7pt: too small to read as words)
    f_src = F_sans(9)
    dr.text((x, y + h - 9), card["source"], font=f_src, fill=GREY)


def section_grid(dr, y):
    gap = 9
    w = (CONTENT_W - 4 * gap) // 5
    h = 128
    for row in range(2):
        for col in range(5):
            card = GRID[row * 5 + col]
            cx = MARGIN + col * (w + gap)
            draw_grid_card(dr, card, cx, y, w, h)
            if col:
                gx = cx - gap // 2
                draw_vrule(dr, gx, y + 2, y + h - 2, fill=RULE, width=1)
        y += h
        if row == 0:
            draw_rule(dr, MARGIN, PAGE_W - MARGIN, y, fill=RULE, width=1)
            y += 3
    return y + 2


def section_list(dr, y):
    f_head = F_sans(9)
    f_body = F_sans(8)
    f_num = F_sans(9)
    col_w = (CONTENT_W - 20) // 2
    rows = 16
    row_h = 11
    dr.text((MARGIN, y - 2), "ALSO ON THURSDAY 26 NOVEMBER",
            font=F_sans(10), fill=RED)
    y += 14
    top = y
    for idx, (head, clause) in enumerate(LIST_ITEMS):
        col = idx // rows
        row = idx % rows
        x = MARGIN + col * (col_w + 20)
        ry = top + row * row_h
        n = str(14 + idx)
        dr.text((x, ry), n + ".", font=f_num, fill=RED)
        nx = x + int(text_w(f_num, n + ". ")) + 2
        # one measured line per story; overflow is a hard failure, never a
        # silent ellipsis cut
        if (text_w(f_head, head + " \u2014 ") + text_w(f_body, clause)
                > col_w - (nx - x)):
            raise SystemExit("list %d overflows one line: %s \u2014 %s"
                             % (14 + idx, head, clause))
        dr.text((nx, ry), head, font=f_head, fill=INK)
        hx = nx + text_w(f_head, head)
        dr.text((hx, ry), " \u2014 " + clause, font=f_body, fill=(60, 56, 48))
    return top + rows * row_h + 2


def project(lon, lat, box):
    """Equirectangular projection into a map box (x, y, w, h)."""
    x, y, w, h = box
    px = x + (lon + 180.0) / 360.0 * w
    py = y + (85.0 - lat) / 170.0 * h
    return px, py


def repel(points, box, radius=7, iters=80):
    """Push numbered pin labels apart until none overlap; clamp to the box."""
    x0, y0, w, h = box
    pts = [list(p) for p in points]
    min_d = radius * 2 + 3
    for _ in range(iters):
        moved = False
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                dx = pts[j][0] - pts[i][0]
                dy = pts[j][1] - pts[i][1]
                d = math.hypot(dx, dy)
                if d < min_d and d > 0.01:
                    push = (min_d - d) / 2.0
                    ux, uy = dx / d, dy / d
                    pts[i][0] -= ux * push
                    pts[i][1] -= uy * push
                    pts[j][0] += ux * push
                    pts[j][1] += uy * push
                    moved = True
                elif d <= 0.01:
                    pts[j][1] += 2.0
                    moved = True
        for p in pts:
            p[0] = max(x0 + radius + 1, min(x0 + w - radius - 1, p[0]))
            p[1] = max(y0 + radius + 1, min(y0 + h - radius - 1, p[1]))
        if not moved:
            break
    return [(p[0], p[1]) for p in pts]


def section_map(dr, y, coast):
    map_w, map_h = 468, 84
    box = (MARGIN, y, map_w, map_h)
    dr.rectangle([MARGIN, y, MARGIN + map_w, y + map_h], fill=PAPER_DARK,
                 outline=RULE)
    # coastline strokes
    for poly in coast:
        pts = [project(lon, lat, box) for lon, lat in poly]
        pts = [(px, py) for px, py in pts
               if MARGIN - 2 <= px <= MARGIN + map_w + 2
               and y - 2 <= py <= y + map_h + 2]
        if len(pts) >= 2:
            dr.line(pts, fill=(120, 110, 92), width=1)
    # pins: true point + repelled numbered disc + leader line. Radius 9
    # (min centre distance 21, 7px of air between 14px discs): at the old
    # radius 7 the discs sat 17px apart, a 3px gap that read as touching
    # on a phone, and the numbers merged in the Europe / Middle East
    # cluster (pins 2, 3, 6, 7, 8, 10, 11) and the US cluster (1, 4, 5).
    true_pts = [project(lon, lat, box) for _, lat, lon in PINS]
    placed = repel(true_pts, box, radius=9)
    f_num = F_sans(8)
    for (n, _lat, _lon), (tx, ty), (px, py) in zip(PINS, true_pts, placed):
        if math.hypot(px - tx, py - ty) > 2:
            dr.line([(tx, ty), (px, py)], fill=GREY, width=1)
        dr.ellipse([tx - 2, ty - 2, tx + 2, ty + 2], fill=RED)
        dr.ellipse([px - 7, py - 7, px + 7, py + 7], fill=RED,
                   outline=(255, 255, 255))
        label = str(n)
        dr.text((px - text_w(f_num, label) / 2, py - 5), label, font=f_num,
                fill=(255, 255, 255))
    # label: solid map-coloured patch behind the text, so the South
    # America coastline no longer strikes through the letters (it used
    # to be drawn straight over the coast strokes)
    lab = "WHERE IT HAPPENED \u2014 PINS 1\u201313"
    f_lab = F_sans(8)
    lab_w = int(text_w(f_lab, lab))
    dr.rectangle([MARGIN + 2, y + map_h - 15, MARGIN + 4 + lab_w + 6,
                  y + map_h - 1], fill=PAPER_DARK)
    dr.text((MARGIN + 4, y + map_h - 12), lab, font=f_lab, fill=GREY)
    # HOW SURE box, right of the map
    hx = MARGIN + map_w + 12
    hw = PAGE_W - MARGIN - hx
    dr.rectangle([hx, y, hx + hw, y + map_h], fill=(255, 255, 250),
                 outline=RED)
    f_h = F_sans(9)
    dr.text((hx + 8, y + 6), "HOW SURE", font=f_h, fill=RED)
    f_b = F_sans(8)
    lines = [
        "OFFICIAL = on the record",
        "CONFIRMED = 2+ wires/outlets agree",
        "REPORTED = one outlet",
        "CLAIM = one side's account, unverified",
    ]
    ly = y + 20
    for line in lines:
        dr.text((hx + 8, ly), line, font=f_b, fill=INK)
        ly += 13
    dr.text((hx + 8, y + map_h - 14), "Badges on every card 1\u201313.",
            font=f_b, fill=GREY)
    return y + map_h + 2


def section_datecheck(dr, y):
    f_lab = F_sans(9)
    f_txt = F_sans(8)
    dr.rectangle([MARGIN, y, PAGE_W - MARGIN, y + 28], fill=(255, 255, 250),
                 outline=RED)
    lab = "DATE CHECK"
    lab_w = int(text_w(f_lab, lab)) + 12
    dr.text((MARGIN + 8, y + 4), lab, font=f_lab, fill=RED)
    # line 1 starts right of the label; the rest flows full-width on line 2
    first_w = CONTENT_W - 16 - lab_w
    words = DATE_CHECK.split()
    i, cur = 0, ""
    while i < len(words):
        trial = words[i] if not cur else cur + " " + words[i]
        if text_w(f_txt, trial) <= first_w:
            cur = trial
            i += 1
        else:
            break
    line2 = " ".join(words[i:])
    if text_w(f_txt, line2) > CONTENT_W - 16:
        raise SystemExit("DATE CHECK line 2 overflow")
    dr.text((MARGIN + 8 + lab_w, y + 4), cur, font=f_txt, fill=INK)
    dr.text((MARGIN + 8, y + 14), line2, font=f_txt, fill=INK)
    return y + 31


def section_footer(dr, y):
    f = F_sans(7)
    draw_centered(
        dr, PAGE_W // 2, y,
        "Every story happened or was first reported on Thursday 26 November 2026 (UTC). "
        "Sources: Reuters \u00b7 AP \u00b7 AFP \u00b7 BBC \u00b7 CNN \u00b7 WSJ \u00b7 FT \u00b7 ONS \u00b7 BEA \u00b7 UEFA \u00b7 Bank of Korea",
        f, GREY)
    return y + 10


def main():
    coast = read_coastline(COAST_PATH)
    img = Image.new("RGB", (PAGE_W, PAGE_H), PAPER)
    dr = ImageDraw.Draw(img)
    y = section_masthead(dr, 0)
    print("masthead ->", y)
    y = section_numbers(dr, y)
    print("numbers ->", y)
    y = section_timeline(dr, y)
    print("timeline ->", y)
    y = section_regions(dr, y)
    print("regions ->", y)
    y = section_legend(dr, y)
    print("legend ->", y)
    y = section_heroes(dr, y)
    print("heroes ->", y)
    y = section_grid(dr, y)
    print("grid ->", y)
    y = section_list(dr, y)
    print("list ->", y)
    y = section_map(dr, y, coast)
    print("map ->", y)
    y = section_datecheck(dr, y)
    print("datecheck ->", y)
    y = section_footer(dr, y)
    print("footer ->", y)
    if y > PAGE_H:
        raise SystemExit("layout overflow: final y=%d > %d" % (y, PAGE_H))
    out = os.path.join(HERE, "entry.png")
    img.save(out, optimize=True)
    size = os.path.getsize(out)
    print("saved %s  %d bytes  final y=%d  coast polylines=%d"
          % (out, size, y, len(coast)))
    if size > 1048576:
        raise SystemExit("entry.png over 1 MiB: %d bytes" % size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
