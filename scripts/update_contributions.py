#!/usr/bin/env python3
"""Regenerate the auto-updated blocks in README.md from GitHub search.

Only public repositories are counted, so private work never leaks into the
profile even when the token can see it.
"""
import html
import json
import os
import re
import subprocess
import sys
import time
from urllib.parse import quote

USER = "dante01yoon"
# Orgs that are my own, my employer's (shown in the Work section), or friends' sandboxes.
EXCLUDE_OWNERS = {
    USER, "Comfy-Org", "Comfy-Candidate-Org", "QuokkaCompany",
    "stimpacks", "stimpacks-barrack", "PPO-F-MAN", "sae-nae-gi",
}
MIN_STARS = 500
# Repos where maintainers re-landed my PRs as their own with a Co-authored-by
# trailer, so no PR of mine shows as merged even though my commits are in main.
COAUTHORED = {"BerriAI/litellm"}
WORK_REPOS = ["Comfy-Org/ComfyUI_frontend", "Comfy-Org/ComfyUI"]
README = os.path.join(os.path.dirname(__file__), "..", "README.md")


def gh(path):
    for attempt in range(5):
        r = subprocess.run(["gh", "api", path], capture_output=True, text=True)
        if r.returncode == 0:
            return json.loads(r.stdout)
        if "rate limit" in r.stderr.lower():
            time.sleep(30 * (attempt + 1))
            continue
        sys.exit(f"gh api {path} failed: {r.stderr}")
    sys.exit("rate limited too many times")


def search_count(q):
    time.sleep(2.2)  # search API: 30 req/min
    return gh(f"search/issues?q={q}&per_page=1")["total_count"]


def search_repos(q):
    repos = set()
    for page in range(1, 11):
        time.sleep(2.2)
        items = gh(f"search/issues?q={q}&per_page=100&page={page}")["items"]
        for it in items:
            repos.add(it["repository_url"].split("/repos/", 1)[1])
        if len(items) < 100:
            break
    return repos


def fmt_stars(n):
    return f"{n / 1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


def replace_block(text, name, body):
    pat = re.compile(rf"(<!-- {name}:START -->\n).*?(<!-- {name}:END -->)", re.S)
    if not pat.search(text):
        sys.exit(f"marker {name} missing in README")
    return pat.sub(lambda m: m.group(1) + body + m.group(2), text)


def badge(label, value, color, logo=None):
    esc = lambda t: quote(str(t).replace("-", "--").replace("_", "__").replace(" ", "_"), safe="")
    url = f"https://img.shields.io/badge/{esc(label)}-{esc(value)}-{color}?style=for-the-badge"
    if logo:
        url += f"&logo={logo}&logoColor=white"
    return url


def small_badge(label, value, color):
    esc = lambda t: quote(str(t).replace("-", "--").replace("_", "__").replace(" ", "_"), safe="")
    return f"https://img.shields.io/badge/{esc(label)}-{esc(value)}-{color}?style=flat-square"


def short_desc(meta):
    desc = re.sub(r"^([^\w\[]+|\[[^\]]*\]\s*)+", "", (meta.get("description") or "").strip())
    desc = re.split(r"(?<=\w{3}[.!?])\s+(?=[A-Z])", desc, maxsplit=1)[0].rstrip(".")
    if len(desc) > 80:
        desc = desc[:77].rsplit(" ", 1)[0] + "…"
    return html.escape(desc)


def card(full, stars, merged, desc, coauthored=False, width="33%"):
    owner = full.split("/")[0]
    repo_url = f"https://github.com/{full}"
    prs_url = f"{repo_url}/pulls?q=is%3Apr+author%3A{USER}+is%3Amerged"
    if coauthored:
        pr_badge = f'<img src="{small_badge("commits", "co-authored", "8957e5")}" alt="co-authored commits"/>'
    else:
        label = "merged PR" if merged == 1 else "merged PRs"
        pr_badge = f'<a href="{prs_url}"><img src="{small_badge(label, f"{merged:,}", "8957e5")}" alt="{merged} {label}"/></a>'
    return (
        f'<td align="center" valign="top" width="{width}">\n'
        f'<a href="{repo_url}"><img src="https://github.com/{owner}.png?size=120" width="56" height="56" alt="{owner}"/></a><br/>\n'
        f'<a href="{repo_url}"><b>{full}</b></a><br/>\n'
        f'<img src="{small_badge("★", fmt_stars(stars), "f5c518")}" alt="{stars} stars"/> {pr_badge}<br/>\n'
        f'<small>{desc}</small>\n'
        f'</td>'
    )


def grid(cells, cols=3):
    rows = []
    for i in range(0, len(cells), cols):
        rows.append("<tr>\n" + "\n".join(cells[i:i + cols]) + "\n</tr>")
    return "<table>\n" + "\n".join(rows) + "\n</table>\n"


def main():
    base = f"author:{USER}+is:pr+is:public"
    excl = "+".join(f"-user:{o}" for o in sorted(EXCLUDE_OWNERS))
    repos = search_repos(f"{base}+{excl}") | COAUTHORED

    rows = []
    for full in sorted(repos):
        meta = gh(f"repos/{full}")
        if meta["private"] or meta["fork"] or meta["stargazers_count"] < MIN_STARS:
            continue
        merged = search_count(f"{base}+is:merged+repo:{full}")
        coauth = full in COAUTHORED and merged == 0
        # A project counts once at least one PR has been merged there.
        if merged == 0 and not coauth:
            continue
        rows.append((meta["stargazers_count"], full, merged, short_desc(meta), coauth))
    rows.sort(key=lambda r: (-r[0], r[1]))
    oss = grid([card(f, st, m, d, c) for st, f, m, d, c in rows])

    work_cells = []
    work_merged = 0
    for full in WORK_REPOS:
        meta = gh(f"repos/{full}")
        merged = search_count(f"{base}+is:merged+repo:{full}")
        work_merged += merged
        work_cells.append(card(full, meta["stargazers_count"], merged, short_desc(meta), width="50%"))
    work = grid(work_cells, cols=2)

    oss_merged = sum(r[2] for r in rows)
    oss_stars = sum(r[0] for r in rows)
    stats = (
        '<p align="center">\n'
        f'<img src="{badge("open-source projects", len(rows), "0969da", "github")}" alt="projects"/>\n'
        f'<img src="{badge("merged OSS PRs", oss_merged, "8957e5", "git")}" alt="merged OSS PRs"/>\n'
        f'<img src="{badge("stars across projects", fmt_stars(oss_stars), "d4a017", "starship")}" alt="stars"/>\n'
        f'<img src="{badge("PRs at Comfy", f"{work_merged:,}", "1f883d", "github")}" alt="PRs at Comfy"/>\n'
        '</p>\n'
    )

    with open(README) as f:
        text = f.read()
    new = replace_block(text, "OSS", oss)
    new = replace_block(new, "WORK", work)
    new = replace_block(new, "STATS", stats)
    if new != text:
        with open(README, "w") as f:
            f.write(new)
        print("README updated")
    else:
        print("no changes")


if __name__ == "__main__":
    main()
