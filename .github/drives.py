"""Shows public repositories as drives in README.md, in the order set by order.txt."""

import json
import re
import subprocess
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from string import ascii_uppercase
from textwrap import shorten

USER = "Ruben-Hav"
HIDE = {USER}  # left out unless order.txt lists them, like forks and archived repositories
ROOT = Path(__file__).resolve().parent.parent
IMAGES = f"https://raw.githubusercontent.com/{USER}/{USER}/main/drives"

QUERY = """
query {
  own: user(login: "%s") {
    repositories(first: 100, privacy: PUBLIC, isFork: false, ownerAffiliations: OWNER,
                 orderBy: {field: CREATED_AT, direction: ASC}) { nodes { ...drive } }
  }
  %s
}
fragment drive on Repository {
  name nameWithOwner description url visibility isArchived stargazerCount
  languages(first: 5, orderBy: {field: SIZE, direction: DESC}) {
    totalSize
    edges { size node { name color } }
  }
}"""

DRIVE = """<svg xmlns="http://www.w3.org/2000/svg" width="64" height="68" viewBox="0 0 64 68">
<defs>
<linearGradient id="top" x2="0" y2="1"><stop stop-color="#dfe3e8"/><stop offset="1" stop-color="#bcc3cc"/></linearGradient>
<linearGradient id="front" x2="0" y2="1"><stop stop-color="#98a1ad"/><stop offset="1" stop-color="#727c89"/></linearGradient>
</defs>
<path d="M14.5 18h35a4 4 0 0 1 3.8 2.7L60 40H4l6.7-19.3A4 4 0 0 1 14.5 18z" fill="url(#top)"/>
<rect x="3" y="38" width="58" height="18" rx="4" fill="url(#front)"/>
<rect x="10" y="46" width="24" height="2.5" rx="1.25" fill="#3d4550" opacity=".7"/>
<circle cx="52" cy="47.25" r="2.75" fill="#5ee08a"/>
</svg>
"""
PC = """<svg xmlns="http://www.w3.org/2000/svg" width="20" height="18">
<rect x="1" y="1" width="18" height="12" rx="1.5" fill="#2f9be6"/>
<path d="M5.5 17h9M10 13v4" stroke="#2f9be6" stroke-width="1.8"/>
</svg>
"""
BUTTONS = """<svg xmlns="http://www.w3.org/2000/svg" width="64" height="24" fill="none" stroke="#8b949e" stroke-width="1.2">
<path d="M1 12h10"/><rect x="27" y="7" width="10" height="10" rx="1.5"/><path d="M53 7l10 10m0-10L53 17"/>
</svg>
"""
STAR = """<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16" fill="#8b949e">
<path d="M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Zm0 2.445L6.615 5.5a.75.75 0 0 1-.564.41l-3.097.45 2.24 2.184a.75.75 0 0 1 .216.664l-.528 3.084 2.769-1.456a.75.75 0 0 1 .698 0l2.77 1.456-.53-3.084a.75.75 0 0 1 .216-.664l2.24-2.183-3.096-.45a.75.75 0 0 1-.564-.41L8 2.694Z"/>
</svg>
"""


def read_order(path):
    """The repositories in order.txt as owner/repo. A name without an owner is one of mine."""
    lines = path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []
    names = [line.split("#")[0].strip() for line in lines]
    return [name if "/" in name else f"{USER}/{name}" for name in names if name]


def fetch(order):
    """My public repositories, oldest first, and one result per line of order.txt (None if it wasn't found)."""
    listed = ""
    for i, full_name in enumerate(order):
        owner, name = map(json.dumps, full_name.split("/", 1))
        listed += f"r{i}: repository(owner: {owner}, name: {name}) {{ ...drive }}\n  "
    run = subprocess.run(["gh", "api", "graphql", "--input", "-"], capture_output=True, encoding="utf-8",
                         input=json.dumps({"query": QUERY % (USER, listed)}))
    try:
        answer = json.loads(run.stdout)
    except ValueError:
        answer = {}
    # A repository that can't be found is skipped. On any other error, stop and leave the README as it is.
    serious = [e for e in answer.get("errors", []) if e.get("type") not in ("NOT_FOUND", "FORBIDDEN")]
    data = answer.get("data") or {}
    if serious or not data.get("own"):
        raise SystemExit(f"GitHub did not answer properly: {serious or run.stderr.strip()}")
    return data["own"]["repositories"]["nodes"], [data[f"r{i}"] for i in range(len(order))]


def to_drives(mine, listed):
    """Listed repositories first, then the rest of mine, newest first."""
    mine = [r for r in mine if r["visibility"] == "PUBLIC" and r["name"] not in HIDE]
    listed = [r for r in listed if r and r["visibility"] == "PUBLIC"]

    # Mine pick a letter first, from old to new, so letters stay the same when order.txt changes.
    letters, free = {}, list(ascii_uppercase)
    for repo in mine + sorted(listed, key=lambda r: not r["nameWithOwner"].startswith(f"{USER}/")):
        if repo["nameWithOwner"] not in letters:
            letter = next((c for c in [*repo["name"].upper(), *free] if c in free), "?")
            letters[repo["nameWithOwner"]] = letter
            if letter in free:
                free.remove(letter)

    drives = {}
    for repo in listed + [r for r in reversed(mine) if not r["isArchived"]]:
        full_name, total = repo["nameWithOwner"], repo["languages"]["totalSize"]
        drives.setdefault(full_name, dict(
            letter=letters[full_name], name=full_name.removeprefix(f"{USER}/"), url=repo["url"],
            image=f"{full_name}.svg", about=repo["description"] or "", stars=repo["stargazerCount"],
            langs=[(e["node"]["name"], e["size"] / total, e["node"]["color"] or "#888888")
                   for e in repo["languages"]["edges"]] if total else []))
    return list(drives.values())


def visible(color):
    """Lift very dark language colours, or they vanish on GitHub's dark background."""
    rgb = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    if 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2] < 70:
        rgb = [round(v + (255 - v) * 0.4) for v in rgb]
    return "#%02x%02x%02x" % tuple(rgb)


def bar(langs):
    """A Windows-style storage bar, split by language. It just fits next to the icon on a phone."""
    width, parts, x = 180, "", 0.0
    for _, share, color in langs:
        parts += f'<rect x="{x:.2f}" y="4" width="{share * width:.2f}" height="12" fill="{visible(color)}"/>'
        x += share * width
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width + 2}" height="20">'
            f'<clipPath id="r"><rect y="4" width="{width}" height="12" rx="2.5"/></clipPath><g clip-path="url(#r)">'
            f'<rect y="4" width="{width}" height="12" fill="#888" opacity=".35"/>{parts}</g></svg>\n')


def picture(url, image, align):
    return f'<a href="{url}"><img src="{IMAGES}/{image}" align="{align}" alt=""></a>'


def short(count):
    """Large numbers the way GitHub writes them: 1.2k, 107k."""
    if count < 1000:
        return str(count)
    return f"{count / 1000:.{1 if count < 100_000 else 0}f}".removesuffix(".0") + "k"


def row(d):
    tags = [f"{name} {share:.0%}" for name, share, _ in d["langs"][:2] if share >= 0.01] or ["No code"]
    stars = f'&nbsp; {picture(d["url"], "star.svg", "absmiddle")} {short(d["stars"])}' if d["stars"] else ""
    return (f'<tr><td>{picture(d["url"], "drive.svg", "left")}'
            f'<b><a href="{d["url"]}">{d["name"]}</a></b> ({d["letter"]}:){stars}<br>'
            f'{picture(d["url"], d["image"], "absmiddle")} ' + " ".join(f"<kbd>{tag}</kbd>" for tag in tags)
            + f'<br>{escape(shorten(d["about"], 100, placeholder="…"), quote=False)}</td></tr>')


def table(drives, scanned):
    """The window. It can't contain blank lines, because those end the table in markdown."""
    home = f"https://github.com/{USER}?tab=repositories"
    count = f"{len(drives)} item{'' if len(drives) == 1 else 's'}"
    # GitHub shows this as "3 hours ago". Apps that don't know the tag show the text inside it.
    ago = (f'<relative-time datetime="{scanned:%Y-%m-%dT%H:%M:%SZ}">'
           f'{scanned.day} {scanned:%B %Y, %H:%M} UTC</relative-time>')
    return "\n".join([
        "<table>",
        f'<tr><th align="left" width="820">{picture(home, "buttons.svg", "right")}'
        f'{picture(home, "pc.svg", "absmiddle")} This PC / My Projects</th></tr>',
        *map(row, drives),
        f"<tr><td><sub>{count}, scanned {ago}</sub></td></tr>",
        "</table>",
    ])


def build(drives, root, scanned):
    readme, folder = root / "README.md", root / "drives"
    start, end = "<!-- drives:start -->", "<!-- drives:end -->"
    block = f"{start}\n\n{table(drives, scanned)}\n\n{end}"
    text, hits = re.subn(f"{start}.*?{end}", lambda _: block, readme.read_text(encoding="utf-8"), flags=re.S)
    if hits != 1:
        raise SystemExit(f"README.md needs exactly one {start} ... {end} block")

    images = {"drive.svg": DRIVE, "pc.svg": PC, "buttons.svg": BUTTONS, "star.svg": STAR,
              **{d["image"]: bar(d["langs"]) for d in drives}}
    for old in folder.rglob("*.svg"):
        if old.relative_to(folder).as_posix() not in images:
            old.unlink()
    for name, content in images.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(content, encoding="utf-8", newline="\n")
    readme.write_text(text, encoding="utf-8", newline="\n")


def main():
    order = read_order(ROOT / "order.txt")
    mine, listed = fetch(order)
    for full_name, repo in zip(order, listed):
        if not repo or repo["visibility"] != "PUBLIC":
            print(f"Skipped {full_name}: not found, or not public")
    drives = to_drives(mine, listed)
    build(drives, ROOT, datetime.now(timezone.utc))
    print("\n".join(f"{d['letter']}: {d['name']}" for d in drives))


if __name__ == "__main__":
    main()
