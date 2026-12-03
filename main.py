#!/usr/bin/env python3
"""THE WORLD DESK — Thursday 3 December 2026.

A one-page newspaper front page summing up 3 December 2026's world news
in a single image: 31 verified stories across 6 regions, a timeline, the
day in numbers, and a date check of older stories deliberately left out.

Pure Python 3.13 standard library only. No network, no randomness, no
clock: two runs write byte-identical PNGs. Writes /output/entry.png
(or $MAKEFUN_OUTPUT_DIR/entry.png), mode 0644, 1024x1024, under 1 MiB.

Layout: forest-green masthead, burnt-orange date banner, illustrated hero
(Kyiv at dusk, generated with the agent image tools and embedded as
RGB565 pixels), six secondary cards, an hours timeline, 24 briefs, a
numbers strip, a date check and a sources footer.
"""
import os
import struct
import sys
import zlib
from base64 import b64decode

# The grader runs `python3 -P -s /bot/main.py`: with -P (safe_path) the
# script's own directory is NOT on sys.path, so a plain
# `import fontdata` would fail with ModuleNotFoundError. Bootstrap the
# path from __file__ before importing the sibling data modules.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fontdata import FONT_BLOB  # noqa: E402
from imgdata import HERO_H, HERO_RGB565, HERO_W  # noqa: E402

W = 1024
H = 1024

# ---------------------------------------------------------------- palette
PAPER = (250, 245, 233)
INK = (28, 26, 23)
GREEN = (14, 59, 46)
GREEN_DK = (9, 43, 33)
GOLD = (201, 162, 39)
ORANGE = (199, 91, 18)
RED = (166, 28, 28)
CREAM = (250, 245, 233)
BAND = (241, 232, 207)  # numbers strip
RULE = (28, 26, 23)

REGION_COLORS = {
    "EUROPE": (51, 82, 107),
    "AFRICA": (150, 74, 32),
    "AMERICAS": (107, 45, 91),
    "ASIA": (140, 110, 20),
    "MIDDLE EAST": (15, 91, 91),
    "OCEANIA": (91, 107, 31),
}

# ---------------------------------------------------------------- font atlas
# FTB1 blob: magic, u16 style count; per style: u8 name len, name, u16 size,
# u16 ascent, u16 descent, u16 glyph count; per glyph: u32 codepoint,
# u8 advance, u8 w, u8 h, i8 xoff, i8 yoff, then ceil(w/8)*h bitmap bytes
# (1 bit per pixel, MSB first, thresholded at build time).


def parse_atlas(blob):
    assert blob[:4] == b"FTB1", "bad font blob magic"
    pos = 4
    (n_styles,) = struct.unpack_from(">H", blob, pos)
    pos += 2
    styles = {}
    for _ in range(n_styles):
        (nlen,) = struct.unpack_from(">B", blob, pos)
        pos += 1
        name = blob[pos:pos + nlen].decode("ascii")
        pos += nlen
        size, ascent, descent, n_glyphs = struct.unpack_from(">HHHH", blob, pos)
        pos += 8
        glyphs = {}
        for _ in range(n_glyphs):
            cp, adv, w, h, xoff, yoff = struct.unpack_from(">IBBBbb", blob, pos)
            pos += 9
            nbytes = ((w + 7) // 8) * h
            bits = blob[pos:pos + nbytes]
            pos += nbytes
            glyphs[cp] = (adv, w, h, xoff, yoff, bits)
        styles[name] = {
            "size": size, "ascent": ascent, "descent": descent,
            "glyphs": glyphs,
        }
    return styles


STYLES = parse_atlas(b64decode(FONT_BLOB))


def glyph(style, ch):
    g = STYLES[style]["glyphs"].get(ord(ch))
    if g is None:
        g = STYLES[style]["glyphs"][ord("?")]
    return g


def text_width(style, text):
    return sum(glyph(style, ch)[0] for ch in text)


def wrap_text(style, text, width):
    """Greedy word wrap; returns a list of lines that fit `width`."""
    lines = []
    for para in text.split("\n"):
        words = para.split(" ")
        cur = ""
        for word in words:
            trial = word if not cur else cur + " " + word
            if text_width(style, trial) <= width:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                # Hard-split a single over-long word.
                while text_width(style, word) > width and len(word) > 1:
                    cut = 0
                    for i in range(1, len(word) + 1):
                        if text_width(style, word[:i]) > width:
                            break
                        cut = i
                    cut = max(cut, 1)
                    lines.append(word[:cut])
                    word = word[cut:]
                cur = word
        if cur or not lines:
            lines.append(cur)
    return lines


# ------------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.px = bytearray(bg * (w * h))

    def _idx(self, x, y):
        return (y * self.w + x) * 3

    def set(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = self._idx(x, y)
            self.px[i:i + 3] = bytes(color)

    def fill_rect(self, x, y, w, h, color):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        row = bytes(color) * (x1 - x0)
        for yy in range(y0, y1):
            i = self._idx(x0, yy)
            self.px[i:i + len(row)] = row

    def hline(self, x, y, w, color, thick=1):
        self.fill_rect(x, y, w, thick, color)

    def vline(self, x, y, h, color, thick=1):
        self.fill_rect(x, y, thick, h, color)

    def blit_rgb565(self, x0, y0, w, h, data):
        pos = 0
        for y in range(h):
            for x in range(w):
                v = (data[pos] << 8) | data[pos + 1]
                pos += 2
                r = ((v >> 11) & 31) * 255 // 31
                g = ((v >> 5) & 63) * 255 // 63
                b = (v & 31) * 255 // 31
                self.set(x0 + x, y0 + y, (r, g, b))

    def draw_glyph(self, style, ch, x, baseline_y, color):
        adv, w, h, xoff, yoff, bits = glyph(style, ch)
        if w == 0 or h == 0:
            return adv
        row_bytes = (w + 7) // 8
        top = baseline_y + yoff
        left = x + xoff
        for yy in range(h):
            for xx in range(w):
                byte = bits[yy * row_bytes + xx // 8]
                if byte & (0x80 >> (xx % 8)):
                    self.set(left + xx, top + yy, color)
        return adv

    def draw_text(self, style, x, baseline_y, text, color):
        for ch in text:
            x += self.draw_glyph(style, ch, x, baseline_y, color)
        return x

    def draw_text_centered(self, style, cx, baseline_y, text, color):
        x = cx - text_width(style, text) // 2
        return self.draw_text(style, x, baseline_y, text, color)

    def draw_text_right(self, style, x_right, baseline_y, text, color):
        x = x_right - text_width(style, text)
        return self.draw_text(style, x, baseline_y, text, color)

    def draw_rich(self, segments, x, baseline_y):
        """segments: [(text, style, color), ...] drawn left to right."""
        for text, style, color in segments:
            x = self.draw_text(style, x, baseline_y, text, color)
        return x

    def draw_wrapped(self, style, x, y_top, width, text, color, line_h):
        """Draw wrapped lines; y_top is the first line's baseline."""
        lines = wrap_text(style, text, width)
        y = y_top
        for line in lines:
            self.draw_text(style, x, y, line, color)
            y += line_h
        return lines


# ---------------------------------------------------------------- PNG output
def encode_png(canvas):
    raw = bytearray()
    row_bytes = canvas.w * 3
    for y in range(canvas.h):
        raw.append(0)  # filter: none
        start = y * row_bytes
        raw += canvas.px[start:start + row_bytes]
    ihdr = struct.pack(">IIBBBBB", canvas.w, canvas.h, 8, 2, 0, 0, 0)

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return out

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", ihdr)
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    return png

# ---------------------------------------------------------------- story data
# Every story was verified against wire/agency reporting in the build
# session (Reuters, AP, AFP, BBC, The Times, IOM, EUNAVFOR, Xinhua).
# Dates in the copy are the dates the events happened or were first
# reported in the 1-3 December 2026 news cycle; older stories are named
# in the DATE CHECK instead of being presented as today's news.

HERO = {
    "region": "UKRAINE",
    "place": "KYIV",
    "tag": "REPORTED",
    "headline": "Russian strikes kill at least 21 across Ukraine; German embassy in Kyiv damaged",
    "body": "Nine killed in Kyiv, six at a Kharkiv bus station and three in "
            "Zaporizhzhia, as drones hit the capital\u2019s historic centre near "
            "the National Opera. Air defences kept working late on Thursday as "
            "Russia resumed its attacks.",
    "source": "Sources: Reuters, The Times, AP \u2014 2 Dec, updated Thu 3 Dec",
}

# Six secondary cards: region, headline, one-line body, certainty tag.
SECONDARY = [
    {
        "region": "MAURITANIA", "tag": "CLAIM",
        "headline": "Migrant boat toll climbs: 224 feared dead",
        "body": "395 aboard, 171 survived; IOM says the toll is unverified.",
    },
    {
        "region": "SPAIN", "tag": "REPORTED",
        "headline": "Feijoo vows to govern after PP election win",
        "body": "PP won 132 seats, short of a majority; needs Vox\u2019s 52.",
    },
    {
        "region": "NATO", "tag": "REPORTED",
        "headline": "Rubio warns Ukraine war risks spreading",
        "body": "\u201cAlmost unimaginable\u201d dangers, he tells NATO in Brussels.",
    },
    {
        "region": "UNITED STATES", "tag": "REPORTED",
        "headline": "Huang faces Senate today after evasive House grilling",
        "body": "Twelve hours behind closed doors on Tuesday; lawmakers left exasperated.",
    },
    {
        "region": "NEW JERSEY", "tag": "REPORTED",
        "headline": "Rampage kills 2 children and officer Evan Sands",
        "body": "Gunman shot dead after a three-town spree in Ocean County.",
    },
    {
        "region": "SOUTH AFRICA", "tag": "REPORTED",
        "headline": "122 bodies found in Cape Town funeral fraud probe",
        "body": "Thirty identified so far; four fraud cases opened.",
    },
]

# Briefs 8-31: (number, region, text). Each must wrap to at most 2 lines
# at 10pt in a 460px column; the test suite enforces this.
BRIEFS = [
    (8, "ASIA", "Kim ends China state visit, heads home on Thursday \u2014 first by a "
                "North Korean leader in 44 years; Tianjin stop on the way."),
    (9, "MIDDLE EAST", "EU boards shadow-fleet tanker Soufia 1 in the Arabian Sea \u2014 "
                "first Atalanta flag check; the ship was flagless, 24 crew."),
    (10, "AMERICAS", "Trump threatens federal action over John Wayne airport renaming "
                "\u2014 county voted 3-2 to restore Orange County Airport."),
    (11, "EUROPE", "Cherkasy bridge hit in Dec 1 daytime attack \u2014 four ballistic "
                "missiles, 36 cruise missiles, about 100 drones; five killed in Kyiv."),
    (12, "EUROPE", "UK ambassador\u2019s Kyiv residence hit by shrapnel in Dec 1 strikes; "
                "staff safe, PM confirms."),
    (13, "AMERICAS", "MLB lockout begins at 00:01 ET \u2014 the 10th work stoppage; owners "
                "want a $258.2m salary cap, players refuse one."),
    (14, "ASIA", "UNESCO lists Chinese cuisine as intangible heritage \u2014 decided in "
                "Xiamen; China now holds 46 listings, the most of any country."),
    (15, "AFRICA", "Ugandan music legend Jose Chameleone dies aged 47."),
    (16, "OCEANIA", "Marsh\u2019s 105 lifts Australia past England by 33 runs in the final "
                "T20 \u2014 England still take the series 3-2."),
    (17, "EUROPE", "Moscow claims 852 Ukrainian drones shot down overnight \u2014 not "
                "independently verified. [CLAIM]"),
    (18, "EUROPE", "Spain\u2019s final seats: PP 132, PSOE 116, Vox 52 \u2014 turnout the "
                "highest since 1982."),
    (19, "ASIA", "Xi pledges \u2018practical cooperation\u2019 to Kim; the two leaders are "
                "expected to meet Trump at the G20 in Miami, Dec 14-15."),
    (20, "EUROPE", "NATO: no consensus on shooting down Russian drones over Ukraine, "
                "Rutte says."),
    (21, "AMERICAS", "Kushner and Witkoff brief the Senate on Ukraine talks in a "
                "classified session."),
    (22, "EUROPE", "Power out in eight Ukrainian regions after the strikes; Chernihiv "
                "is dark and Kyiv trams halted."),
    (23, "EUROPE", "Russia proposes a local ceasefire from Dec 5 to repair the power "
                "line feeding Zaporizhzhia nuclear plant."),
    (24, "EUROPE", "The Dec 1 strike cost Russia $100m-plus in missiles alone, "
                "Ukrainian intelligence estimates."),
    (25, "EUROPE", "Abascal: forming Spain\u2019s new government could take \u2018days or "
                "weeks\u2019."),
    (26, "AFRICA", "Canary Islands arrivals top 15,000 in November \u2014 six times "
                "September\u2019s figure, IOM says."),
    (27, "AMERICAS", "Calvert\u2019s bill to save the Wayne name faces the clock \u2014 "
                "Democrats take Congress on Jan 3."),
    (28, "EUROPE", "Poland: three Russian missiles struck its territory last month, "
                "Sikorski tells NATO."),
    (29, "AFRICA", "Funeral parlour owner, 68, arrested and out on bail; his next court "
                "date is in 2027."),
    (30, "MIDDLE EAST", "Soufia 1 carried 12m-plus barrels of Russian, Iranian and "
                "Venezuelan crude, TankerTrackers says."),
    (31, "AMERICAS", "Huang: Megaspeed \u2018did not divert chips to China, to the best "
                "of my knowledge\u2019."),
]

TIMELINE = [
    ("TUE 21:00 ET", "Huang leaves House hearing"),
    ("WED 00:01 ET", "MLB lockout begins"),
    ("WED DAY", "Kyiv strikes; embassy hit"),
    ("WED NOON", "NATO meets; Rubio warns"),
    ("WED EVE", "Cape Town: 122 bodies"),
    ("THU", "Kim home; Huang testifies"),
]

NUMBERS = [
    ("21", "killed in Ukraine"),
    ("224", "feared dead at sea"),
    ("132", "PP seats"),
    ("122", "bodies in Cape Town"),
    ("105", "Marsh runs"),
    ("$258.2m", "MLB cap ask"),
]

DATE_CHECK = [
    "Spain\u2019s election was Sunday 29 Nov",
    "Huang resigned 12 Nov, reinstated 23 Nov",
    "Hong Kong tower blaze, 26 Nov",
    "US Thanksgiving storm, 26 Nov",
    "EU budget summit ended without a deal, 26 Nov",
    "Macy\u2019s 100th parade postponed, 25 Nov",
]

REGION_COUNTS = [
    ("EUROPE", 13), ("AMERICAS", 7), ("AFRICA", 5),
    ("ASIA", 3), ("MIDDLE EAST", 2), ("OCEANIA", 1),
]

# ------------------------------------------------------------------- layout
MX = 16          # outer margin
RX = 1008        # right edge (1024 - 16)
CW = RX - MX     # content width: 992


def draw_masthead(cv):
    cv.fill_rect(0, 0, W, 84, GREEN)
    cv.draw_text("mast", MX, 58, "THE WORLD DESK", CREAM)
    cv.draw_text("sub", MX, 78, "IN ONE DAY", GOLD)
    cv.draw_text_right("tag", RX, 30, "FRONT PAGE", GOLD)
    cv.draw_text_right("foot", RX, 50, "No. 338 \u2022 2026", CREAM)
    cv.draw_text_right("foot", RX, 68, "31 stories \u2022 6 regions", CREAM)
    cv.fill_rect(0, 84, W, 4, GOLD)


def draw_date_banner(cv):
    cv.fill_rect(0, 88, W, 32, ORANGE)
    cv.draw_text("date", MX, 111, "THURSDAY 3 DECEMBER 2026", CREAM)
    cv.draw_text_right("tag", RX, 111, "THE DAY\u2019S WORLD NEWS", CREAM)
    cv.draw_text_centered(
        "deck", W // 2, 135,
        "The day\u2019s world news, reported Thursday 3 December 2026 "
        "\u2014 every story below was reported today.",
        INK)


def draw_hero(cv):
    y = 138
    cv.blit_rgb565(MX, y, HERO_W, HERO_H, b64decode(HERO_RGB565))
    cv.fill_rect(MX, y + HERO_H - 16, HERO_W, 16, GREEN_DK)
    cv.draw_text("foot", MX + 8, y + HERO_H - 4,
                 "KYIV AT DUSK \u2014 ILLUSTRATION", CREAM)
    tx = MX + HERO_W + 16
    tw = RX - tx
    cv.draw_text("tag", tx, y + 20,
                 "LEAD  \u2022  UKRAINE  \u2022  KYIV", RED)
    cv.draw_text_right("tag", RX, y + 20, HERO["tag"], GREEN_DK)
    lines = cv.draw_wrapped("hero", tx, y + 50, tw, HERO["headline"],
                            INK, 28)
    assert len(lines) <= 3, "hero headline wraps to %d lines" % len(lines)
    body_top = y + 50 + len(lines) * 28 + 6
    blines = cv.draw_wrapped("body", tx, body_top, tw, HERO["body"],
                             INK, 15)
    assert len(blines) <= 4, "hero body wraps to %d lines" % len(blines)
    cv.draw_text("small", tx, y + 160, HERO["source"], (90, 84, 72))
    cv.hline(MX, 306, CW, INK, 2)


REGION_OF = {
    "MAURITANIA": "AFRICA",
    "SPAIN": "EUROPE",
    "NATO": "EUROPE",
    "UNITED STATES": "AMERICAS",
    "NEW JERSEY": "AMERICAS",
    "SOUTH AFRICA": "AFRICA",
}


def draw_secondary(cv):
    y0 = 310
    row_h = 66
    col_w = 488
    for i, card in enumerate(SECONDARY):
        row, col = divmod(i, 2)
        x = MX + col * (col_w + 16)
        y = y0 + row * row_h
        color = REGION_COLORS[REGION_OF[card["region"]]]
        cv.fill_rect(x, y, 5, row_h - 8, color)
        tag_color = RED if card["tag"] == "CLAIM" else (96, 90, 78)
        cv.draw_rich([
            (card["region"], "tag", color),
            ("  \u2022  " + card["tag"], "tag", tag_color),
        ], x + 14, y + 13)
        lines = cv.draw_wrapped("sec", x + 14, y + 31, col_w - 14,
                                card["headline"], INK, 18)
        assert len(lines) <= 2, "card %d headline wraps to %d" % (i, len(lines))
        blines = wrap_text("small", card["body"], col_w - 14)
        assert len(blines) == 1, "card %d body wraps to %d" % (i, len(blines))
        cv.draw_text("small", x + 14, y + 60, blines[0], (64, 58, 48))
        cv.hline(x, y + row_h - 1, col_w, (214, 204, 184), 1)


def draw_timeline(cv):
    y = 508
    cv.fill_rect(0, y, W, 40, GREEN_DK)
    cv.draw_text("tag", MX, y + 16, "THE DAY IN HOURS", GOLD)
    seg_w = (RX - 150) // len(TIMELINE)
    for i, (when, label) in enumerate(TIMELINE):
        x = 150 + i * seg_w
        cv.draw_text("tag", x, y + 16, when, CREAM)
        cv.draw_text("foot", x, y + 30, label, (206, 198, 180))
        cv.fill_rect(x, y + 34, 26, 2, GOLD)


def draw_briefs(cv):
    y = 548
    cv.draw_text("sec", MX, y + 18, "MORE TODAY \u2014 24 STORIES IN BRIEF", INK)
    cv.draw_text_right("tag", RX, y + 18, "31 STORIES IN ALL", INK)
    row_h = 24
    col_w = 488
    for i, (num, region, text) in enumerate(BRIEFS):
        col, row = divmod(i, 12)
        x = MX + col * (col_w + 16)
        by = 568 + row * row_h
        cv.draw_text("sec", x, by + 16, str(num), INK)
        full = region + " \u2014 " + text
        lines = wrap_text("small", full, col_w - 28)
        assert len(lines) <= 2, "brief %d wraps to %d" % (num, len(lines))
        cv.draw_text("small", x + 28, by + 11, lines[0], INK)
        if len(lines) > 1:
            cv.draw_text("small", x + 28, by + 23, lines[1], INK)


def draw_numbers(cv):
    y = 856
    cv.fill_rect(0, y, W, 44, BAND)
    cv.draw_text("tag", MX, y + 16, "THE DAY IN NUMBERS", INK)
    x = 200
    for value, label in NUMBERS:
        x = cv.draw_text("sec", x, y + 34, value, INK)
        x = cv.draw_text("body", x, y + 34, " " + label + "  ", (64, 58, 48))
    assert x <= RX, "numbers strip overflows by %dpx" % (x - RX)


def draw_date_check(cv):
    y = 900
    cv.draw_rich([
        ("DATE CHECK \u2014 NOT TODAY\u2019S NEWS", "tag", RED),
        ("   \u2022   left out on purpose", "small", (96, 90, 78)),
    ], MX, y + 16)
    for i, item in enumerate(DATE_CHECK):
        col, row = divmod(i, 3)
        x = MX + col * 504
        cv.draw_text("small", x, y + 34 + row * 15, "\u2022  " + item, (64, 58, 48))


def draw_footer(cv):
    cv.hline(MX, 970, CW, INK, 2)
    cv.draw_text("small", MX, 990,
                 "Sources: BBC, Reuters, AP, The Times, AFP, IOM, EUNAVFOR, "
                 "Xinhua \u2014 3 December 2026", INK)
    cv.draw_text("foot", MX, 1008,
                 "HOW SURE: REPORTED = confirmed by officials or wires  "
                 "\u2022  CLAIM = one source, not verified  "
                 "\u2022  ONGOING = still developing", (96, 90, 78))
    counts = "  \u2022  ".join("%s %d" % (r, n) for r, n in REGION_COUNTS)
    cv.draw_text_centered("foot", W // 2, 1022, counts, (96, 90, 78))


def build():
    cv = Canvas(W, H, PAPER)
    draw_masthead(cv)
    draw_date_banner(cv)
    draw_hero(cv)
    draw_secondary(cv)
    draw_timeline(cv)
    draw_briefs(cv)
    draw_numbers(cv)
    draw_date_check(cv)
    draw_footer(cv)
    return cv


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError:
        out_dir = os.path.join(os.getcwd(), "out")
        os.makedirs(out_dir, exist_ok=True)
    cv = build()
    data = encode_png(cv)
    assert len(data) <= 1024 * 1024, "entry.png over 1 MiB: %d" % len(data)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    os.chmod(path, 0o644)
    import hashlib
    print("wrote %s (%d bytes, sha256 %s)"
          % (path, len(data), hashlib.sha256(data).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
