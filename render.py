#!/usr/bin/env python3
"""Draw the Sacred Heart Eagles scoreboard images for a Glance Scroll sign.

Reads schedule.json and writes three 192x32 PNGs for the sign's Private Apps:

    images/title.png     eagle + school name, season records or GAME DAY
    images/scores.png    latest result for each sport in season
    images/upcoming.png  next game for each sport in season

plus preview.png, a big LED-style copy of all three for checking on a phone.

GitHub Actions runs this whenever schedule.json changes and once a night
(see .github/workflows/update-sign.yml). To try it on a computer:

    pip install pillow
    python render.py                    # as of today
    python render.py --date 2026-10-22  # pretend it's another day

DESIGN. A purple-and-gold strip that answers two questions from across the
room: "how did we do?" and "when do we play next?". Black ground, white for
live data, gold for sport codes, green/red only for W/L. Content stays inside
x 10-181 so it doesn't run into the apps that scroll past before and after.

"In season" comes from the dates: a sport is shown while it has a result in
the last ACTIVE_DAYS days or a game in the next ACTIVE_DAYS days, so fall,
winter and spring switch over on their own. Each page lists at most MAX_ROWS
sports, because three rows is all 32 pixels holds.

Fonts are X11 misc-fixed bitmap fonts (public domain), in fonts/.
"""

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent

W, H = 192, 32
X0, X1 = 10, 181            # safe zone, inclusive
ACTIVE_DAYS = 14            # two weeks also spans the basketball holiday break
MAX_ROWS = 3
DEFAULT_TZ = "America/Chicago"

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
PURPLE = (117, 33, 249)
PURPLE_DIM = (82, 23, 174)
GOLD = (255, 194, 14)
WIN = (0, 220, 70)
LOSS = (255, 40, 40)
TIE = (255, 191, 0)
LABEL = (150, 150, 150)
ERR_HEAD = (232, 176, 74)
ERR_SUB = (106, 112, 144)

DOW = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]  # date.weekday() order


# ------------------------------------------------------------------ fonts --

class Font:
    """A BDF bitmap font. bold=True smears each glyph 1px to the right (the
    classic way to embolden a pixel font); scale draws each pixel as a block."""

    def __init__(self, path, bold=False, scale=1):
        self.bold = 1 if bold else 0
        self.scale = scale
        self.glyphs = {}
        self.cap = 6
        cur = None
        rows = None
        for line in Path(path).read_text(encoding="ascii").splitlines():
            parts = line.split()
            if not parts:
                continue
            key = parts[0]
            if key == "CAP_HEIGHT":
                self.cap = int(parts[1])
            elif key == "STARTCHAR":
                cur = {}
            elif key == "ENCODING" and cur is not None:
                cur["ch"] = chr(int(parts[1]))
            elif key == "DWIDTH" and cur is not None:
                cur["adv"] = int(parts[1])
            elif key == "BBX" and cur is not None:
                cur["w"], cur["h"], cur["xoff"], cur["yoff"] = (int(p) for p in parts[1:5])
            elif key == "BITMAP" and cur is not None:
                rows = []
            elif key == "ENDCHAR" and cur is not None:
                bits = []
                for hexrow in rows:
                    n = len(hexrow) * 4
                    v = int(hexrow, 16)
                    bits.append([(v >> (n - 1 - x)) & 1 for x in range(cur["w"])])
                cur["bits"] = bits
                ink = [x for row in bits for x in range(cur["w"]) if row[x]]
                cur["ink"] = (cur["xoff"] + max(ink) + 1) if ink else 0
                self.glyphs[cur["ch"]] = cur
                cur = rows = None
            elif rows is not None:
                rows.append(key)

    @property
    def height(self):
        """Height of capital letters in pixels."""
        return self.cap * self.scale

    def _glyph(self, ch):
        return self.glyphs.get(ch) or self.glyphs["?"]

    def width(self, s):
        """Width in pixels from the first column to the last lit column."""
        if not s:
            return 0
        total = 0
        for ch in s[:-1]:
            total += (self._glyph(ch)["adv"] + self.bold) * self.scale
        last = self._glyph(s[-1])
        right = last["ink"] + self.bold if last["ink"] else last["adv"]
        return total + right * self.scale

    def draw(self, canvas, s, x, base, color):
        """Draw s with its left edge at x and the bottom of its capitals on row base."""
        k = self.scale
        for ch in s:
            g = self._glyph(ch)
            for r, row in enumerate(g["bits"]):
                up = g["yoff"] + g["h"] - 1 - r          # rows above the baseline
                top = base - (up + 1) * k + 1
                for cx, on in enumerate(row):
                    if not on:
                        continue
                    for b in range(self.bold + 1):
                        px = x + (g["xoff"] + cx + b) * k
                        canvas.block(px, top, k, color)
            x += (g["adv"] + self.bold) * k


F5 = Font(HERE / "fonts" / "5x7.bdf")
F5B = Font(HERE / "fonts" / "5x7.bdf", bold=True)
F4 = Font(HERE / "fonts" / "4x6.bdf")
F6 = Font(HERE / "fonts" / "6x10.bdf")
F7B = Font(HERE / "fonts" / "7x13B.bdf")
HERO = Font(HERE / "fonts" / "5x7.bdf", bold=True, scale=2)


# ----------------------------------------------------------------- canvas --

class Canvas:
    def __init__(self):
        self.img = Image.new("RGB", (W, H), BLACK)
        self.px = self.img.load()

    def block(self, x, y, k, color):
        for yy in range(y, y + k):
            for xx in range(x, x + k):
                if 0 <= xx < W and 0 <= yy < H:
                    self.px[xx, yy] = color

    def rect(self, x0, y0, x1, y1, color):
        for y in range(max(0, y0), min(H, y1 + 1)):
            for x in range(max(0, x0), min(W, x1 + 1)):
                self.px[x, y] = color

    def pill(self, x0, y0, x1, y1, color):
        """Filled rectangle with its four corner pixels cut off."""
        self.rect(x0, y0, x1, y1, color)
        for x, y in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
            self.px[x, y] = BLACK

    def text(self, s, x, base, font, color, align="left"):
        """Draw s and return its width. align='right' puts the last lit
        column on x; align='center' centers on x."""
        w = font.width(s)
        if align == "center":
            x -= w // 2
        elif align == "right":
            x -= w - 1
        font.draw(self, s, x, base, color)
        return w

    def fit(self, s, x, base, fonts, maxw, color, align="left"):
        """Largest font from the list that fits maxw; if none fits, cut the
        smallest with '..'. Returns the drawn width."""
        s = s.upper()
        for f in fonts:
            if f.width(s) <= maxw:
                return self.text(s, x, base, f, color, align)
        f = fonts[-1]
        cut = s
        for n in range(1, len(s) + 1):
            cut = s[: len(s) - n].rstrip(" -/") + ".."
            if f.width(cut) <= maxw:
                break
        return self.text(cut, x, base, f, color, align)

    def sprite(self, art, x, y, legend):
        rows = [r for r in art.split("\n") if r.strip()]
        for dy, row in enumerate(rows):
            for dx, ch in enumerate(row):
                col = legend.get(ch)
                if col is not None:
                    self.block(x + dx, y + dy, 1, col)

    def save(self, path):
        self.img.save(path, optimize=True)


# Bald eagle head facing right, in school colors. 24x24; nothing else may
# draw in x 10-33.
EAGLE = """
........WWWWW...........
......WWWWWWWWW.........
....WWWWWWWWWWWWW.......
...WWWWWWWWWWWWWWW......
..WWWWWWWWWWWWWWWWW.....
..WWWWWWWWWWDDDDDDWW....
.WWWWWWWWWWWWYKKYWWWW...
.WWWWWWWWWWWWWYYWWWWYYY.
.WWWWWWWWWWWWWWWWWWYYYYY
WWWWWWWWWWWWWWWWWYYYYYYY
WWWWWWWWWWWWWWWWYYYYYYYY
WWWWWWWWWWWWWWWWYYYY.YYY
WWWWWWWWWWWWWWWWWYY...YY
WWWWWWWWWWWWWWWYYYY...Y.
WWWWWWWWWWWWWWWWW.......
WWWWWWWWWWWWWWWW........
.WWWWWWWWWWWWWW.........
..WWWWWWWWWWWW..........
W.WWW.WWWWWWW...........
PW.W.WW.WWW.............
PPWPWPPWPW..............
PPPPPPPPPP..............
PPPPPPPPPPP.............
PPPPPPPPPPPP............
"""
EAGLE_LEGEND = {"W": WHITE, "Y": GOLD, "K": BLACK, "D": (90, 90, 110), "P": PURPLE}


def row_bases(n):
    """Bottom row of the capitals for n stacked rows of 6px text."""
    return {1: [18], 2: [12, 24]}.get(n, [8, 18, 28])


# ---------------------------------------------------------------- the data --

class ScheduleError(Exception):
    def __init__(self, state, detail, line=None, col=None):
        super().__init__(detail)
        self.state, self.detail, self.line, self.col = state, detail, line, col


def warn(msg):
    print("  note: " + msg)
    if os.environ.get("GITHUB_ACTIONS"):
        print("::warning file=schedule.json::" + msg)


def num(v):
    """A score: 3, 3.0 or "3" -> 3. Anything else (blank, true, "W") -> None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v)
    if isinstance(v, str) and v.strip().isdigit():
        return int(v.strip())
    return None


def text_field(v, default=""):
    if v is None or isinstance(v, (dict, list)):
        return default
    return str(v).strip().upper() or default


def clean_time(v):
    """'7:00 PM' -> '7PM', '6:30 pm' -> '6:30PM'. Anything else as typed."""
    s = text_field(v).replace(" ", "")
    return s.replace(":00PM", "PM").replace(":00AM", "AM")


def parse_date(v):
    try:
        return dt.date.fromisoformat(str(v).strip()[:10])
    except ValueError:
        return None


def load_schedule(path):
    try:
        raw = Path(path).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise ScheduleError("nofile", f"{path} not found")
    try:
        feed = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ScheduleError("badjson", f"{e.msg} at line {e.lineno}, column {e.colno}", e.lineno, e.colno)
    if not isinstance(feed, dict) or not isinstance(feed.get("games"), list):
        raise ScheduleError("badformat", 'the file must be { ..., "games": [ ... ] }')
    return feed


def parse_games(feed):
    games = []
    for i, g in enumerate(feed["games"], 1):
        if not isinstance(g, dict):
            warn(f"game #{i} isn't a {{...}} entry - skipped")
            continue
        sport = text_field(g.get("sport"))
        opp = text_field(g.get("opp"), "TBA")
        day = parse_date(g.get("date", ""))
        label = f"game #{i} ({sport or '?'} {opp})"
        if not sport:
            warn(f"{label} has no sport - skipped")
            continue
        if day is None:
            warn(f'{label}: date "{g.get("date")}" isn\'t YYYY-MM-DD - skipped')
            continue
        us, them = num(g.get("us")), num(g.get("them"))
        if (us is None) != (them is None):
            warn(f"{label} on {day} has only one score filled in - treated as not played yet")
            us = them = None
        result = text_field(g.get("result"))
        games.append({
            "i": i, "sport": sport, "day": day, "opp": opp,
            "where": text_field(g.get("where")).lower(),
            "time": clean_time(g.get("time")),
            "note": text_field(g.get("note")),
            "us": us, "them": them,
            "numbered": us is not None,
            "result": result,
            "scored": us is not None or result != "",
        })
    return games


def outcome(g):
    if g["us"] > g["them"]:
        return "W", WIN
    if g["us"] < g["them"]:
        return "L", LOSS
    return "T", TIE


def versus(g):
    """Newspaper style: '@ BAGLEY' away, plain name at home or neutral."""
    return ("@ " + g["opp"]) if g["where"] == "away" else g["opp"]


def short_date(d):
    return f"{d.month}/{d.day}"


def sports_summary(games, today):
    """Per sport: last result, next game, season record, in season or not."""
    year_start = dt.date(today.year if today.month >= 8 else today.year - 1, 8, 1)
    out = []
    for name in dict.fromkeys(g["sport"] for g in games):
        last = nxt = None
        w = l = t = 0
        for g in games:
            if g["sport"] != name:
                continue
            if g["scored"]:
                if g["day"] > today:
                    warn(f"{name} {g['opp']} on {g['day']} has a score but hasn't happened yet - ignored")
                    continue
                if last is None or (g["day"], g["i"]) > (last["day"], last["i"]):
                    last = g
                if g["day"] >= year_start and g["numbered"]:
                    r = outcome(g)[0]
                    w, l, t = w + (r == "W"), l + (r == "L"), t + (r == "T")
            elif g["day"] >= today and (nxt is None or g["day"] < nxt["day"]):
                nxt = g
            # An unscored game in the past is waiting for its score: skipped.
        recent = last is not None and (today - last["day"]).days <= ACTIVE_DAYS
        soon = nxt is not None and (nxt["day"] - today).days <= ACTIVE_DAYS
        out.append({
            "name": name, "last": last, "next": nxt, "active": recent or soon,
            "record": f"{w}-{l}" + (f"-{t}" if t else ""), "played": w + l + t,
        })
    return out


# Each error: (full-width head, sub) for SCORES/UPCOMING, then a short pair
# for TITLE's 61px right zone.
ERRORS = {
    "nofile": ("NO SCHEDULE FILE", "ADD SCHEDULE.JSON ON GITHUB", "NO FILE", "SEE GITHUB"),
    "badjson": ("SCHEDULE FILE ERROR", "FIX THE TYPO IN SCHEDULE.JSON", "FILE ERROR", "SEE GITHUB"),
    "badformat": ("SCHEDULE FILE ERROR", "CHECK THE FILE FORMAT", "FILE ERROR", "SEE GITHUB"),
    "nogames": ("NO GAMES IN FILE", "CHECK THE FILE FORMAT", "NO GAMES", "SEE GITHUB"),
}


# ---------------------------------------------------------------- the pages --

def message(c, head, sub, head_color=ERR_HEAD, sub_color=ERR_SUB):
    mid = (X0 + X1) // 2
    c.fit(head, mid, 14, [F7B, F6, F5B], X1 - X0 + 1, head_color, "center")
    c.fit(sub, mid, 25, [F5, F4], X1 - X0 + 1, sub_color, "center")


def sport_code(c, name, base):
    c.fit(name, X0, base, [F5B, F5, F4], 18, GOLD)


def draw_title(c, data):
    c.sprite(EAGLE, X0, 4, EAGLE_LEGEND)
    tx = X0 + 28
    c.fit(data["school"], tx, 10, [F5B, F5, F4], 72, GOLD)
    c.fit(data["mascot"], tx, 25, [HERO, F7B, F5B], 72, WHITE)

    zx = 120
    c.rect(zx - 5, 3, zx - 5, 28, PURPLE_DIM)
    zw = X1 - zx + 1
    if data["state"] != "ok":
        e = ERRORS[data["state"]]
        c.fit(e[2], zx, 13, [F5B, F5, F4], zw, ERR_HEAD)
        c.fit(e[3], zx, 23, [F5, F4], zw, ERR_SUB)
        return

    today = data["today"]
    lines = []
    todays = [g for g in data["games"] if g["day"] == today and not g["scored"]]
    if todays:
        lines.append(("GAME DAY", None))
        lines += [(g["sport"], g["time"] or "TODAY") for g in todays]
    else:
        active = [s for s in data["sports"] if s["active"] and s["played"] > 0]
        lines += [(s["name"], s["record"]) for s in active]
        if not active:
            lines = [("OFF", "label"), ("SEASON", "label")]

    lines = lines[:MAX_ROWS]
    for (left, right), base in zip(lines, row_bases(len(lines))):
        if right is None:
            # Black bold text on a gold pill, 1px of padding all round.
            w = F5B.width(left)
            c.pill(zx, base - 6, zx + w + 3, base + 1, GOLD)
            c.text(left, zx + 2, base, F5B, BLACK)
        elif right == "label":
            c.text(left, zx, base, F5, LABEL)
        else:
            nw = c.fit(left, zx, base, [F5B, F5], 22, GOLD)
            c.fit(right, X1, base, [F5, F4], zw - nw - 4, WHITE, "right")


def draw_scores(c, data):
    if data["state"] != "ok":
        e = ERRORS[data["state"]]
        return message(c, e[0], e[1])
    rows = [s for s in data["sports"] if s["active"] and s["last"] is not None]
    rows.sort(key=lambda s: s["last"]["day"], reverse=True)
    if not rows:
        return message(c, "NO GAMES THIS WEEK", f"GO {data['mascot']}!", GOLD, PURPLE)
    rows = rows[:MAX_ROWS]
    for s, base in zip(rows, row_bases(len(rows))):
        g = s["last"]
        sport_code(c, s["name"], base)
        sx = X0 + 30
        if g["numbered"]:
            letter, col = outcome(g)
            c.text(letter, X0 + 21, base, F5B, col)
            sw = c.fit(f"{g['us']}-{g['them']}", sx, base, [F5, F4], 40, WHITE)
            if g["note"]:
                sw += 3 + c.fit(g["note"], sx + sw + 3, base, [F4], 16, LABEL)
        else:
            # A meet: its result ("3RD OF 9") takes the W/L and score columns.
            sw = c.fit(g["result"], X0 + 21, base, [F5, F4], 50, WHITE) - 9
        date = short_date(g["day"])
        dw = c.text(date, X1, base, F4, LABEL, "right")
        ox = sx + sw + 6
        c.fit(versus(g), ox, base, [F5, F4], X1 - dw - 5 - ox, WHITE)


def draw_upcoming(c, data):
    if data["state"] != "ok":
        e = ERRORS[data["state"]]
        return message(c, e[0], e[1])
    today = data["today"]
    rows = [s for s in data["sports"] if s["active"]]
    if not rows:
        # Off season: show the next games anywhere in the file, if any.
        rows = [s for s in data["sports"] if s["next"] is not None]
        if not rows:
            return message(c, "SCHEDULE COMING SOON", f"GO {data['mascot']}!", GOLD, PURPLE)
    # Soonest game first; a sport with nothing left on its schedule goes last.
    rows.sort(key=lambda s: s["next"]["day"] if s["next"] else dt.date.max)
    rows = rows[:MAX_ROWS]
    date_w = F5.width("12/31")
    for s, base in zip(rows, row_bases(len(rows))):
        sport_code(c, s["name"], base)
        g = s["next"]
        dx = X0 + 21
        if g is None:
            w = c.text("SEASON", dx, base, F5, LABEL)
            c.text(s["record"], dx + w + 6, base, F5, WHITE)
            continue
        # Columns are packed so "LAKE OF THE WOODS" (84px) still fits in 5x7
        # next to a 7PM start: name at x 80, time from x 171, 4px between.
        if g["day"] == today:
            ox = dx + c.text("TODAY", dx, base, F5B, WIN) + 5
        else:
            c.text(DOW[g["day"].weekday()], dx, base, F5B, WHITE)
            c.text(short_date(g["day"]), dx + 20, base, F5, WHITE)
            ox = dx + 20 + date_w + 5
        right = X1
        if g["time"]:
            right = X1 - c.fit(g["time"], X1, base, [F4], 30, LABEL, "right") - 4
        c.fit(versus(g), ox, base, [F5, F4], right - ox, WHITE)


PAGES = [("title", draw_title), ("scores", draw_scores), ("upcoming", draw_upcoming)]


# ------------------------------------------------------------------ output --

def led_preview(images, path, k=5, gap=6):
    """A big copy of every page with round LED dots, for the README."""
    sheet = Image.new("RGB", (W * k, (H * k + gap) * len(images) - gap), (40, 40, 48))
    d = ImageDraw.Draw(sheet)
    for n, img in enumerate(images):
        oy = n * (H * k + gap)
        d.rectangle([0, oy, W * k - 1, oy + H * k - 1], fill=(12, 12, 14))
        px = img.load()
        for y in range(H):
            for x in range(W):
                col = px[x, y]
                if sum(col) < 20:
                    col = (24, 24, 28)
                d.ellipse([x * k + 0.5, oy + y * k + 0.5, x * k + k - 1.5, oy + y * k + k - 1.5], fill=col)
    sheet.save(path, optimize=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--schedule", default=str(HERE / "schedule.json"))
    ap.add_argument("--out", default=str(HERE / "images"))
    ap.add_argument("--preview", default=str(HERE / "preview.png"))
    ap.add_argument("--date", type=dt.date.fromisoformat, help="draw as if today were YYYY-MM-DD")
    args = ap.parse_args()

    print(f"Reading {args.schedule}")
    data = {"state": "ok", "school": "SACRED HEART", "mascot": "EAGLES"}
    tzname = DEFAULT_TZ
    try:
        feed = load_schedule(args.schedule)
        data["school"] = text_field(feed.get("school"), "SACRED HEART")
        data["mascot"] = text_field(feed.get("mascot"), "EAGLES")
        tzname = str(feed.get("timezone") or DEFAULT_TZ)
        data["games"] = parse_games(feed)
        if not data["games"]:
            raise ScheduleError("nogames", "no usable games in the file")
    except ScheduleError as e:
        data["state"] = e.state
        print(f"PROBLEM: {e.detail}")
        if os.environ.get("GITHUB_ACTIONS"):
            where = f",line={e.line},col={e.col}" if e.line else ""
            print(f"::error file=schedule.json{where}::{e.detail}")

    tz = None
    for name in (tzname, DEFAULT_TZ):
        try:
            tz = ZoneInfo(name)
            break
        except (ZoneInfoNotFoundError, ValueError):
            warn(f'time zone "{name}" not found - on Windows run "pip install tzdata"')
    if args.date:
        today = args.date
    elif tz is not None:
        today = dt.datetime.now(tz).date()
    else:
        today = dt.date.today()   # this computer's own clock
    data["today"] = today
    if data["state"] == "ok":
        data["sports"] = sports_summary(data["games"], today)
        print(f"Today is {today:%a %b} {today.day}, {today.year}. In season: "
              + (", ".join(s["name"] for s in data["sports"] if s["active"]) or "nothing"))

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    images = []
    for name, draw in PAGES:
        c = Canvas()
        draw(c, data)
        c.save(out / f"{name}.png")
        images.append(c.img)
        print(f"Wrote {out / name}.png")
    led_preview(images, args.preview)
    print(f"Wrote {args.preview}")
    return 0 if data["state"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
