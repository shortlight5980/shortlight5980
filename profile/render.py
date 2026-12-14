"""Generate self-contained SVGs for shortlight5980's GitHub profile."""

import argparse
import json
import os
from datetime import date, timedelta
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree


LOGIN = "shortlight5980"
ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
FONT = "Consolas, 'Liberation Mono', 'DejaVu Sans Mono', monospace"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
THEMES = {
    "dark": {
        "bg": "#151b22", "ink": "#e6edf3", "muted": "#98aaba", "rule": "#536373",
        "accent": "#65e5c7", "key": "#ffbe81", "value": "#bddaff", "sub": "#93c1ff",
        "face": ["#305456", "#45958c", "#60b6a4", "#7cceaf", "#9de1c5", "#c5f7dd", "#f1fff1"],
        "levels": ["#29343f", "#166556", "#1c9879", "#40ce99", "#97f7bf"],
        "star": "#ffe190", "flame": "#ff935b", "hull": "#fff1da", "glass": "#58cafb"
    },
    "light": {
        "bg": "#f6f8fa", "ink": "#1f2937", "muted": "#516478", "rule": "#a1b0be",
        "accent": "#047465", "key": "#a44914", "value": "#223d61", "sub": "#2261a5",
        "face": ["#93c6bd", "#4a968d", "#297e78", "#156663", "#104c4f", "#103c42", "#0b2c33"],
        "levels": ["#e0e6eb", "#99e8c8", "#54c9a5", "#219174", "#07574e"],
        "star": "#bf6415", "flame": "#f37528", "hull": "#fff1da", "glass": "#1294c7"
    },
}


class Contributions(HTMLParser):
    """Read the same public calendar as a signed-out profile visitor."""

    def __init__(self):
        super().__init__()
        self.cells = {}
        self.days = {}
        self.tip = None
        self.header = False
        self.reported = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "h2" and a.get("id") == "js-contribution-activity-description":
            self.header = True
        elif tag == "td" and "data-date" in a and "data-level" in a:
            self.cells[a["id"]] = (date.fromisoformat(a["data-date"]), int(a["data-level"]))
        elif tag == "tool-tip":
            self.tip = self.cells.get(a.get("for"))

    def handle_data(self, data):
        if not data.strip():
            return
        number = data.split()[0].replace(",", "")
        if self.header and number.isdecimal():
            self.reported = int(number)
        if self.tip:
            day, level = self.tip
            self.days[day] = (0 if number == "No" else int(number), level)

    def handle_endtag(self, tag):
        if tag == "h2":
            self.header = False
        elif tag == "tool-tip":
            self.tip = None

    def verified(self):
        if len(self.days) < 350 or len(self.days) != len(self.cells):
            raise ValueError("Incomplete contribution calendar")
        if (max(self.days) - min(self.days)).days + 1 != len(self.days):
            raise ValueError("Non-contiguous calendar")
        if self.reported != sum(n for n, _ in self.days.values()):
            raise ValueError("Calendar totals differ from GitHub")
        if any(level not in range(5) or (count > 0) != (level > 0)
               for count, level in self.days.values()):
            raise ValueError("Unexpected contribution level")
        return dict(sorted(self.days.items()))


def download(url):
    headers = {"User-Agent": "shortlight5980-profile", "Accept-Language": "en-US"}
    if url.startswith("https://api.github.com/") and os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    with urlopen(Request(url, headers=headers), timeout=25) as response:
        return response.read().decode("utf-8")


def read_data(offline):
    if offline:
        user = json.loads((offline / "user.json").read_text("utf-8"))
        repos = json.loads((offline / "repos.json").read_text("utf-8"))
        html = (offline / "calendar.html").read_text("utf-8")
    else:
        base = f"https://api.github.com/users/{LOGIN}"
        user = json.loads(download(base))
        repos = []
        for page in range(1, 2 + user["public_repos"] // 100):
            repos.extend(json.loads(download(f"{base}/repos?type=owner&per_page=100&page={page}")))
        html = download(f"https://github.com/users/{LOGIN}/contributions")
    repos = [r for r in repos if r["private"] is False]
    if user["login"] != LOGIN or len(repos) != user["public_repos"]:
        raise ValueError("Unexpected user or incomplete repository list")
    parser = Contributions()
    parser.feed(html)
    days = parser.verified()
    return user, repos, days


def title_svg(title, w, h, theme, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)}">\n'
            f'<title>{escape(title)}</title>\n'
            f'<rect width="{w}" height="{h}" rx="8" fill="{theme["bg"]}"/>\n'
            f'<g font-family="{FONT}">\n' + "\n".join(body) + "\n</g>\n</svg>\n")


def text(x, y, s, color, size=20, weight=400, align="start", width=None):
    fit = f' textLength="{width:.1f}" lengthAdjust="spacingAndGlyphs"' if width else ""
    return (f'<text x="{x:g}" y="{y:g}" font-weight="{weight}" text-anchor="{align}" '
            f'font-size="{size}" fill="{color}"{fit}>{escape(str(s))}</text>')


def line(x1, x2, y, color, dots=False):
    if x1 >= x2:
        return ""
    dash = ' stroke-dasharray=".1 8.9" stroke-linecap="round" stroke-width="2.6"' if dots else ' stroke-width="1.5"'
    return f'<path d="M{x1:g} {y:g}H{x2:g}" stroke="{color}"{dash}/>'


def portrait(theme, dark, x, y, side):
    rows = (ROOT / "profile" / "portrait.txt").read_text("utf-8").splitlines()
    pitch = side / 96
    parts = [f'<g transform="translate({x} {y})" font-size="{pitch * 1.66:.3f}" font-weight="700">']
    # Each run carries its own x positions so a system font substitution cannot skew the eyes.
    for v, row in enumerate(rows):
        tones = [[] for _ in theme["face"]]
        for u, raw in enumerate(row):
            if raw == " ":
                continue
            n = int(raw, 16)
            if not dark:
                n = 15 - n
            glyph = ".:;-~+=ixXowO8#@"[n] if dark else ":-;=+ixvXowO8#@@"[n]
            tone = (0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 4, 5, 5, 6, 6)[n]
            tones[tone].append((u, glyph))
        for color, group in zip(theme["face"], tones):
            if group:
                positions = " ".join(f"{pitch*u:.2f}" for u, _ in group)
                glyphs = "".join(g for _, g in group)
                parts.append(f'<text x="{positions}" y="{(v+.84)*side/len(rows):.2f}" fill="{color}">{glyphs}</text>')
    parts.append("</g>")
    return "\n".join(parts)


def uptime(created, today):
    # Anchor months at the account creation day (October 17).
    years = today.year - created.year - ((today.month, today.day) < (created.month, created.day))
    months = (today.month - created.month - (today.day < created.day)) % 12
    anchor = today.replace(day=created.day)
    if anchor > today:
        anchor = (today.replace(day=1) - timedelta(days=1)).replace(day=created.day)
    return f"{years}y {months}m {(today - anchor).days}d"


def profile(theme, dark, mobile, user, repos, days):
    w, h = (504, 704) if mobile else (1000, 450)
    left, right = (22, 482) if mobile else (418, 972)
    shift = 254 if mobile else 0
    body = [portrait(theme, dark, 134, 14, 236) if mobile else portrait(theme, dark, 26, 43, 364)]
    ink, key, val, accent, rule = (theme[k] for k in ("ink", "key", "value", "accent", "rule"))
    size = 21 if mobile else 20
    char = size * .6

    def heading(y, label, top=False):
        y += shift
        if top:
            name = LOGIN + "@github"
            end = left + len(name) * 14.2
            body.append(text(left, y, name, accent, 24, 700, width=end-left))
            body.append(line(end+16, right-9, y-7, rule))
            body.append(f'<path d="M{right-4} {y-11}v8" stroke="{accent}" stroke-width="5"/>')
        else:
            body.append(text(left, y, "-", theme["sub"], size, 700))
            body.append(text(left+22, y, label, ink, size, 700))
            body.append(line(left+37+len(label)*char, right, y-6, rule))

    def row(y, label, value, start=left+21, end=right):
        y += shift
        lw = (len(label)+1)*char
        vw = min(len(str(value))*char, end-start-lw-27)
        body.append(text(start, y, label+":", key, size, 500, width=lw))
        body.append(line(start+lw+12, end-vw-9, y-3, rule, True))
        body.append(text(end, y, value, val, size, 500, "end", vw))

    created = date.fromisoformat(user["created_at"][:10])
    heading(40, "", True)
    row(71, "Name", user["name"] or LOGIN)
    row(99, "Created", created.isoformat())
    row(127, "Uptime", uptime(created, max(days)))
    row(169, "Lang" if mobile else "Languages", "JavaScript, TypeScript, C++")
    row(197, "Web", "Astro, HTML, CSS")
    row(225, "Focus", "AI tools, extensions")
    heading(268, "Projects")
    row(297, "Generative UI", "QuickWidget")
    row(325, "Canvas", "DrawTrainData")
    row(353, "Windows", "MaoDesk")
    heading(394, "GitHub Stats")
    split = (left+right)//2+8
    row(424, "Repos", len(repos), end=split-21)
    row(424, "Stars", sum(r["stargazers_count"] for r in repos), start=split+21)
    body.append(f'<path d="M{split} {401+shift}v26" stroke="{rule}" stroke-width="1.5"/>')
    return title_svg(f"{LOGIN}@github / {len(repos)} public repos", w, h, theme, body)


def shuttle(theme, track, delay):
    # A small courier ship banks between rows, passing through each week's busiest day.
    route = ";".join(f"{x:.2f} {y:.2f}" for x, y in track)
    palette = {"X": "#223445", "W": theme["hull"], "B": theme["glass"], "O": "#ff8053",
               "Y": "#ffe386", "R": "#df5038"}
    pixels = [
        "    XXXX          ",
        "     XOOXX        ",
        "      XROOXXXX    ",
        "    XXXWWWWBBXX   ",
        "  YOXOWWWWXBBWXX  ",
        "YYYOXOWWWWWWWWWXX ",
        "  YOXORRRRRRRRXX  ",
        "    XXXRRRXXXX    ",
        "     XOOXX        ",
        "    XXXX          ",
    ]
    svg = []
    for i in range(7, 0, -1):
        size = 7 - .65*i
        svg.append(f'<rect x="{-size/2:.2f}" y="{-size/2:.2f}" width="{size:.2f}" height="{size:.2f}" '
                   f'fill="{theme["star"] if i < 4 else theme["flame"]}" opacity="{1-i*.115:.2f}">'
                   f'<animateTransform attributeName="transform" type="translate" values="{route}" '
                   f'dur="{len(track)*.36:.2f}s" begin="-{delay-.25-i*.13:.2f}s" repeatCount="indefinite"/></rect>')
    svg.extend([f'<g transform="translate({track[len(track)//2][0]} {track[len(track)//2][1]})">',
           f'<animateTransform attributeName="transform" type="translate" values="{route}" '
           f'dur="{len(track)*.36:.2f}s" begin="-{delay}s" repeatCount="indefinite"/>',
           '<g transform="translate(-18 -10) scale(2)" shape-rendering="crispEdges">'])
    for k, color in palette.items():
        path = "".join(f"M{x} {y}h1v1h-1z" for y, row in enumerate(pixels) for x, c in enumerate(row) if c == k)
        flicker = '<animate attributeName="opacity" values="1;.28;1" dur=".32s" repeatCount="indefinite"/>' if k=="Y" else ""
        svg.append(f'<path fill="{color}" d="{path}">{flicker}</path>')
    svg.append("</g></g>")
    return "\n".join(svg)


def calendar(theme, mobile, days):
    w, h = (504, 431) if mobile else (1000, 229)
    first = min(days) - timedelta(days=(min(days).weekday()+1) % 7)
    weeks = (max(days)-first).days // 7 + 1
    spans = [(0, weeks)] if not mobile else [(0, weeks//2), (weeks//2, weeks)]
    total = sum(c for c, _ in days.values())
    active = sum(c>0 for c, _ in days.values())
    title = f"{total:,} contributions in the last year"
    body = ['<style>@media (prefers-reduced-motion:reduce){.motion{display:none}}</style>',
            text(21, 33, title, theme["ink"], 21, 700)]
    if not mobile:
        body.append(text(w-22, 33, f"{active} active days", theme["accent"], 18, 600, "end"))
    for index, (lo, hi) in enumerate(spans):
        top = 73+index*164
        left = 53 if mobile else 66
        step = (w-left-17) / max(b-a for a,b in spans)
        side = step-3
        track = [(left-27, top+3.5*step)]
        body.append(f'<clipPath id="strip{index}"><rect x="{left-3}" y="{top-5}" width="{w-left-12}" height="{7*step+8:g}"/></clipPath>')
        month_x = -100
        for dow, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
            body.append(text(14 if mobile else 19, top+(dow+.5)*step+4, name, theme["muted"], 15 if mobile else 16))
        for week in range(lo, hi):
            x = left + (week-lo)*step
            sunday = first + timedelta(weeks=week)
            if (week == lo or sunday.day <= 7) and x-month_x>44 and x < w-43:
                body.append(text(x,top-10,MONTHS[sunday.month-1],theme["muted"],16))
                month_x = x
            busiest, target = 0, 3
            for dow in range(7):
                day = sunday + timedelta(days=dow)
                if day not in days:
                    continue
                n, level = days[day]
                if n > busiest:
                    busiest, target = n, dow
                y = top+dow*step
                color = theme["levels"][level]
                body.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{side:.2f}" height="{side:.2f}" rx="2.8" fill="{color}"><title>{day}: {n}</title></rect>')
            if not busiest:
                target = (3, 3, 2, 2, 3, 4, 4, 3)[week%8]
            track.append((x+side/2, top+target*step+side/2))
        track.append((w+25,track[-1][1]))
        body.extend([f'<g class="motion" clip-path="url(#strip{index})">',shuttle(theme,track,13 if not mobile else 4+index*4),"</g>"])
    y = h-15
    if mobile:
        body.append(text(20,y,f"{active} active days",theme["accent"],18,600))
    else:
        body.append(text(20,y,f"{min(days)} / {max(days)}",theme["muted"],16))
    body.append(text(w-208,y,"Less",theme["muted"],16))
    for n,c in enumerate(theme["levels"]):
        body.append(f'<rect x="{w-161+n*19}" y="{y-13}" width="15" height="15" rx="3" fill="{c}"/>')
    body.append(text(w-21,y,"More",theme["muted"],16,400,"end"))
    return title_svg(title,w,h,theme,body)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", type=Path, help="Directory containing user.json, repos.json and calendar.html")
    args = parser.parse_args()
    user, repos, days = read_data(args.offline)
    files = {}
    for name, theme in THEMES.items():
        for mobile in [False, True]:
            variant = f'{"mobile-" if mobile else ""}{name}.svg'
            files["profile-"+variant] = profile(theme, name=="dark", mobile, user, repos, days)
            files["calendar-"+variant] = calendar(theme, mobile, days)
    for svg in files.values():
        ElementTree.fromstring(svg)
    ASSETS.mkdir(exist_ok=True)
    for filename, svg in files.items():
        (ASSETS / filename).write_text(svg, encoding="utf-8", newline="\n")
    print(f"{LOGIN} | {len(repos)} repos | {sum(n for n, _ in days.values())} contributions | {max(days)}")


if __name__ == "__main__":
    main()
