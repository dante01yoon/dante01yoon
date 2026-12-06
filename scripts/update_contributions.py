#!/usr/bin/env python3
"""Regenerate the auto-updated blocks in README.md from GitHub search.

Only public repositories are counted, so private work never leaks into the
profile even when the token can see it.
"""
import json
import os
import re
import subprocess
import sys
import time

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


def main():
    base = f"author:{USER}+is:pr+is:public"
    excl = "+".join(f"-user:{o}" for o in sorted(EXCLUDE_OWNERS))
    repos = search_repos(f"{base}+{excl}") | COAUTHORED

    rows = []
    for full in sorted(repos):
        meta = gh(f"repos/{full}")
        if meta["private"] or meta["fork"] or meta["stargazers_count"] < MIN_STARS:
            continue
        # A project counts once at least one PR has been merged there.
        if full not in COAUTHORED and search_count(f"{base}+is:merged+repo:{full}") == 0:
            continue
        desc = re.sub(r"^([^\w\[]+|\[[^\]]*\]\s*)+", "", (meta.get("description") or "").strip())
        desc = re.split(r"(?<=\w{3}[.!?])\s+(?=[A-Z])", desc, maxsplit=1)[0].rstrip(".")
        if len(desc) > 100:
            desc = desc[:97].rsplit(" ", 1)[0] + "…"
        desc = desc.replace("|", "\\|")
        rows.append((meta["stargazers_count"], full, desc))
    rows.sort(key=lambda r: -r[0])

    lines = ["| Project | ⭐ | About |", "|---|---:|---|"]
    for stars, full, desc in rows:
        lines.append(f"| [{full}](https://github.com/{full}) | {fmt_stars(stars)} | {desc} |")
    oss = "\n".join(lines) + "\n"

    with open(README) as f:
        text = f.read()
    new = replace_block(text, "OSS", oss)
    if new != text:
        with open(README, "w") as f:
            f.write(new)
        print("README updated")
    else:
        print("no changes")


if __name__ == "__main__":
    main()
