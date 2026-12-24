"""Draw the profile images and refresh the activity figures in README.md.

Counts public and private work through the GitHub search API with the `gh` command.
Only totals are written: no private repository name ever reaches the page or the log.
The token needs read access to the private repositories; without it nothing is changed.
Run: GH_TOKEN=... python3 scripts/build_profile.py
"""
import hashlib
import json
import re
import subprocess
import time
from collections import Counter
from datetime import date
from html import escape
from pathlib import Path

LOGIN = "Kabasele754"
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
THEMES = {
    "light": dict(bg="#ffffff", line="#d1d9e0", grid="#e6ebef", ink="#12263a",
                  muted="#52606d", accent="#0b6b63", soft="#eff4f3"),
    "dark": dict(bg="#0d1117", line="#30363d", grid="#21262d", ink="#e6edf3",
                 muted="#9198a1", accent="#3fb5a6", soft="#12211f"),
}


# ---------- data ----------

def search(kind, query, page=1, per_page=100):
    """One page of search results. Fails rather than return partial figures."""
    for attempt in range(4):
        run = subprocess.run(
            ["gh", "api", "-X", "GET", f"search/{kind}", "-f", f"q={query}",
             "-f", f"per_page={per_page}", "-f", f"page={page}"],
            capture_output=True, text=True)
        if run.returncode == 0:
            data = json.loads(run.stdout)
            if not data["incomplete_results"]:
                time.sleep(2.1)  # the search API allows 30 requests a minute
                return data
        time.sleep(20 * (attempt + 1))
    raise SystemExit(f"GitHub search failed for {kind}: {run.stderr.strip()}")


def search_all(kind, query):
    items, page = [], 1
    while True:
        data = search(kind, query, page)
        items += data["items"]
        if len(items) >= min(data["total_count"], 1000) or not data["items"]:
            return items
        page += 1


def last_months(today, count=12):
    index = today.year * 12 + today.month - 1
    return [f"{i // 12}-{i % 12 + 1:02d}" for i in range(index - count + 1, index + 1)]


def month_end(month):
    year, number = map(int, month.split("-"))
    first_of_next = date(year + number // 12, number % 12 + 1, 1)
    return date.fromordinal(first_of_next.toordinal() - 1).isoformat()


def count(kind, query):
    return search(kind, query, per_page=1)["total_count"]


def collect():
    if not count("issues", f"author:{LOGIN} is:pr is:private"):
        raise SystemExit("This token cannot see private repositories, so the figures were left as they are.")
    months = last_months(date.today())
    spans = [f"{m}-01..{month_end(m)}" for m in months]
    repos = search_all("repositories", f"user:{LOGIN} fork:false")
    languages = Counter(r["language"] for r in repos if r["language"])
    return dict(months=months,
                commits=[count("commits", f"author:{LOGIN} committer-date:{span}") for span in spans],
                pulls=[count("issues", f"author:{LOGIN} is:pr created:{span}") for span in spans],
                pulls_total=count("issues", f"author:{LOGIN} is:pr"),
                pulls_merged=count("issues", f"author:{LOGIN} is:pr is:merged"),
                repos=len(repos),
                languages=sorted(languages.items(), key=lambda kv: (-kv[1], kv[0]))[:6])


# ---------- drawing ----------

def text(x, y, value, size, fill, weight=400, anchor="start", extra=""):
    return (f'<text x="{x:g}" y="{y:g}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}" {extra}>{escape(str(value))}</text>')


def svg(width, height, body, style=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" font-family="{FONT}">'
            f'<style>{style}</style>{body}</svg>\n')


def card(width, height, body, t):
    frame = (f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="10" '
             f'fill="{t["bg"]}" stroke="{t["line"]}"/>')
    return svg(width, height, frame + body)


def month_name(month):
    return date.fromisoformat(month + "-01").strftime("%b")


def short(value):
    return str(value) if value < 1000 else f"{value / 1000:.1f}k"


def columns(title, subtitle, months, values, t):
    w, h, left, right, top, base = 400, 230, 22, 378, 84, 190
    step, bar, peak = (right - left) / len(values), 18, max(max(values), 1)
    out = [text(left, 34, title, 17, t["ink"], 600), text(left, 55, subtitle, 13, t["muted"]),
           f'<path d="M{left} {base + .5}H{right}" stroke="{t["line"]}"/>']
    for i, (month, value) in enumerate(zip(months, values)):
        cx = left + step * (i + .5)
        if value:
            x, height = cx - bar / 2, max((base - top) * value / peak, 3)
            y, r = base - height, min(4, height)
            out.append(f'<path fill="{t["accent"]}" d="M{x:g} {base}V{y + r:g}Q{x:g} {y:g} {x + r:g} {y:g}'
                       f'H{x + bar - r:g}Q{x + bar:g} {y:g} {x + bar:g} {y + r:g}V{base}Z"/>')
            out.append(text(cx, y - 6, short(value), 12, t["ink"], 600, "middle"))
        out.append(text(cx, base + 20, month_name(month), 11.5, t["muted"], 400, "middle"))
    return card(w, h, "".join(out), t)


def languages_card(data, t):
    left, bar_x, peak = 22, 150, data["languages"][0][1]
    out = [text(left, 34, "Main languages", 17, t["ink"], 600),
           text(left, 55, "Repositories, by main language", 13, t["muted"])]
    for i, (name, count) in enumerate(data["languages"]):
        y = 74 + i * 24
        width = 190 * count / peak
        out += [text(left, y + 12, name, 13, t["ink"]),
                f'<path fill="{t["accent"]}" d="M{bar_x} {y + 1}h{width - 4:g}q4 0 4 4v6q0 4 -4 4h-{width - 4:g}z"/>',
                text(bar_x + width + 8, y + 12.5, count, 12.5, t["ink"], 600)]
    return card(400, 230, "".join(out), t)


def summary_card(data, t):
    figures = [(sum(data["commits"]), "commits in 12 months"), (data["pulls_total"], "pull requests opened"),
               (data["pulls_merged"], "pull requests merged"), (data["repos"], "repositories")]
    out = [text(22, 34, "In numbers", 17, t["ink"], 600), text(22, 55, "Public and private work on GitHub", 13, t["muted"])]
    for i, (value, label) in enumerate(figures):
        x, y = 22 + 186 * (i % 2), 112 + 72 * (i // 2)
        out += [text(x, y, f"{value:,}", 34, t["accent"], 700), text(x, y + 22, label, 13, t["muted"])]
    return card(400, 230, "".join(out), t)


def flow_card(title, steps, t):
    """A vertical list of steps. Each step is (what happens, what does it)."""
    w, h = 264, 320
    out = [text(20, 34, title, 17, t["ink"], 600)]
    for i, (what, how) in enumerate(steps):
        y = 54 + i * 66
        if i:
            out.append(f'<path d="M{w / 2} {y - 14}v9m-4 -4l4 4l4 -4" fill="none" stroke="{t["muted"]}" stroke-width="1.5"/>')
        last = i == len(steps) - 1
        out += [f'<rect x="16" y="{y}" width="{w - 32}" height="50" rx="8" fill="{t["soft"]}" '
                f'stroke="{t["accent"] if last else t["line"]}"/>',
                text(28, y + 21, what, 14, t["ink"], 600), text(28, y + 39, how, 12.5, t["muted"])]
    return card(w, h, "".join(out), t)


FLOWS = {
    "flow-removal": ("Object removal", [
        ("360° photo", "A visitor, object or tripod in view"), ("One click", "Marks what must go"),
        ("Outline", "MobileSAM"), ("Clean photo", "LaMa fills in the background")]),
    "flow-3d": ("3D reconstruction", [
        ("360° photos", "Overlapping views of a building"), ("Camera positions", "COLMAP"),
        ("3D geometry", "Built from the matched views"), ("Textured model", "Ready to explore")]),
    "flow-products": ("Product matching", [
        ("Objects and text", "YOLO, Florence-2, PaddleOCR"), ("Similar products", "Ranked by image similarity"),
        ("Merchant check", "Every match is confirmed"), ("Live in the tour", "Visitors tap to learn or buy")]),
}


def banner(t):
    w, h, cx, cy, r = 840, 230, 690, 115, 82
    a, line = t["accent"], t["line"]
    out = [f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="12" fill="{t["soft"]}" stroke="{line}"/>',
           text(40, 88, "Achille Kabasele Kankonde", 38, t["ink"], 700, extra='letter-spacing="-.6"'),
           text(40, 124, "Computer Vision and Software Engineer", 21, a, 600),
           text(40, 164, "Object recognition, 360° photos and 3D reconstruction,", 16.5, t["muted"]),
           text(40, 188, "and the web and mobile apps around them", 16.5, t["muted"]),
           f'<g fill="none" stroke="{a}" stroke-width="1.3"><circle cx="{cx}" cy="{cy}" r="{r}" stroke-width="1.8"/>']
    for k in (-.6, -.3, 0, .3, .6):  # parallels
        rx = r * (1 - k * k) ** .5
        out.append(f'<ellipse cx="{cx}" cy="{cy + r * k:g}" rx="{rx:g}" ry="{rx * .13:g}" opacity=".45"/>')
    for i in range(4):  # meridians, turning slowly
        out.append(f'<ellipse class="m" style="animation-delay:-{i * 3}s;transform:scaleX({(.95, .6, .28, .05)[i]})" '
                   f'cx="{cx}" cy="{cy}" rx="{r}" ry="{r}" opacity=".6" vector-effect="non-scaling-stroke"/>')
    out.append('</g>')
    x0, y0, x1, y1, c = cx - 34, cy - 40, cx + 46, cy + 30, 14  # detection frame
    out.append(f'<g fill="none" stroke="{t["ink"]}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">'
               f'<path d="M{x0} {y0 + c}V{y0}H{x0 + c}M{x1 - c} {y0}H{x1}V{y0 + c}'
               f'M{x1} {y1 - c}V{y1}H{x1 - c}M{x0 + c} {y1}H{x0}V{y1 - c}"/></g>')
    style = (f'.m{{transform-origin:{cx}px {cy}px}}@media (prefers-reduced-motion:no-preference)'
             '{.m{animation:turn 12s ease-in-out infinite alternate}}'
             '@keyframes turn{from{transform:scaleX(1)}to{transform:scaleX(0)}}')
    return svg(w, h, "".join(out), style)


# ---------- output ----------

def table(data):
    rows = ["| Month | Commits | Pull requests opened |", "| :-- | --: | --: |"]
    rows += [f"| {month_name(m)} {m[:4]} | {c:,} | {p:,} |"
             for m, c, p in zip(data["months"], data["commits"], data["pulls"])]
    return "\n".join(rows)


def stamp_images(readme):
    """Give each image address a version, so apps and browsers never show an old copy."""
    def versioned(match):
        digest = hashlib.sha256((ASSETS / match[1]).read_bytes()).hexdigest()[:8]
        return f"/assets/{match[1]}?v={digest}"
    return re.sub(r"/assets/([\w-]+\.svg)(?:\?v=\w+)?", versioned, readme)


def main():
    data = collect()
    period = f'{month_name(data["months"][0])} {data["months"][0][:4]} to {month_name(data["months"][-1])} {data["months"][-1][:4]}'
    ASSETS.mkdir(exist_ok=True)
    for name, t in THEMES.items():
        images = {
            "banner": banner(t),
            "commits": columns("Commits per month", f"Public and private, {period}", data["months"], data["commits"], t),
            "pulls": columns("Pull requests per month", f"Public and private, {period}", data["months"], data["pulls"], t),
            "languages": languages_card(data, t),
            "summary": summary_card(data, t),
            **{key: flow_card(title, steps, t) for key, (title, steps) in FLOWS.items()},
        }
        for key, content in images.items():
            (ASSETS / f"{key}-{name}.svg").write_text(content, encoding="utf-8")

    readme = ROOT / "README.md"
    before, rest = readme.read_text(encoding="utf-8").split("<!-- figures:start -->")
    after = rest.split("<!-- figures:end -->")[1]
    page = f"{before}<!-- figures:start -->\n{table(data)}\n<!-- figures:end -->{after}"
    readme.write_text(stamp_images(page), encoding="utf-8")
    print(json.dumps(data))


if __name__ == "__main__":
    main()
