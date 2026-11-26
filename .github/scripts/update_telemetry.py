#!/usr/bin/env python3
"""Generate dark and light SVG telemetry cards from Manikanth8910's public GitHub data."""

from __future__ import annotations

import html
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "Manikanth8910")
EXCLUDED_REPOS = {USERNAME.lower()}
GRAPHQL_URL = "https://api.github.com/graphql"

THEMES = {
    "dark": {
        "bg": "#0d1117",
        "card": "#161b22",
        "border": "#30363d",
        "divider": "#21262d",
        "title": "#f0f6fc",
        "text": "#c9d1d9",
        "muted": "#8b949e",
        "accent": "#58a6ff",
        "accent2": "#3fb950",
        "accent3": "#a371f7",
        "track": "#21262d",
    },
    "light": {
        "bg": "#ffffff",
        "card": "#f6f8fa",
        "border": "#d0d7de",
        "divider": "#d8dee4",
        "title": "#1f2328",
        "text": "#24292f",
        "muted": "#59636e",
        "accent": "#0969da",
        "accent2": "#1a7f37",
        "accent3": "#8250df",
        "track": "#eaeef2",
    },
}

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalRepositoryContributions
      contributionCalendar { totalContributions }
    }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      nodes {
        name
        pushedAt
        stargazerCount
        forkCount
        languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
  }
}
"""


def fetch_github_stats(token: str) -> dict:
    payload = json.dumps({"query": QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-profile-telemetry",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if data.get("errors"):
        raise RuntimeError(f"GraphQL errors: {data['errors']}")
    return data["data"]["user"]


def summarize_stats(user: dict) -> dict:
    repos = [
        r
        for r in user["repositories"]["nodes"]
        if r["name"].lower() not in EXCLUDED_REPOS
    ]
    lang_totals: dict[str, dict] = {}
    for repo in repos:
        for edge in repo.get("languages", {}).get("edges", []):
            name = edge["node"]["name"]
            color = edge["node"].get("color") or "#8b949e"
            size = int(edge["size"])
            if name not in lang_totals:
                lang_totals[name] = {"name": name, "color": color, "size": 0}
            lang_totals[name]["size"] += size

    total_bytes = sum(v["size"] for v in lang_totals.values()) or 1
    sorted_langs = sorted(lang_totals.values(), key=lambda x: x["size"], reverse=True)

    top_langs = sorted_langs[:5]
    other_size = sum(v["size"] for v in sorted_langs[5:])
    if other_size > 0:
        top_langs.append({"name": "Other", "color": "#8b949e", "size": other_size})

    for item in top_langs:
        item["pct"] = (item["size"] / total_bytes) * 100.0

    latest_repo = max(repos, key=lambda r: r.get("pushedAt") or "", default=None)
    latest_name = latest_repo["name"] if latest_repo else "—"
    if len(latest_name) > 22:
        latest_name = latest_name[:21] + "…"

    cc = user["contributionsCollection"]
    created = user["createdAt"][:10]
    created_dt = datetime.fromisoformat(created)
    member_since = created_dt.strftime("%b %Y")

    return {
        "public_repos": len(repos),
        "contributions": int(cc["contributionCalendar"]["totalContributions"]),
        "commits": int(cc["totalCommitContributions"]),
        "stars": sum(int(r.get("stargazerCount", 0)) for r in repos),
        "latest_repo": latest_name,
        "member_since": member_since,
        "languages": top_langs,
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }


def render_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    langs = stats["languages"]

    # Build stacked horizontal bar inside x=456..816 (width=360)
    bar_x = 456
    bar_y = 68
    bar_w = 360
    bar_h = 10

    bar_segments = []
    cur_x = float(bar_x)
    for i, lang in enumerate(langs):
        seg_w = (lang["pct"] / 100.0) * bar_w
        if i == len(langs) - 1:
            seg_w = max(0.0, (bar_x + bar_w) - cur_x)
        if seg_w > 0.5:
            bar_segments.append(
                f'<rect x="{cur_x:.2f}" y="{bar_y}" width="{seg_w:.2f}" height="{bar_h}" '
                f'fill="{html.escape(lang["color"])}" />'
            )
            cur_x += seg_w

    # Language rows (up to 6) in two neat columns or single clean list
    lang_rows = []
    row_start_y = 104
    row_step = 20
    for idx, lang in enumerate(langs[:5]):
        ry = row_start_y + idx * row_step
        name = html.escape(lang["name"])
        pct_str = f'{lang["pct"]:.1f}%'
        color = html.escape(lang["color"])
        # Mini progress bar
        mini_w = max(4.0, (lang["pct"] / 100.0) * 140.0)
        lang_rows.append(
            f'<circle cx="462" cy="{ry - 4}" r="4.5" fill="{color}" />'
            f'<text x="475" y="{ry}" font-size="12.5" font-weight="600" fill="{t["text"]}">{name}</text>'
            f'<rect x="612" y="{ry - 8}" width="140" height="6" rx="3" fill="{t["track"]}" />'
            f'<rect x="612" y="{ry - 8}" width="{mini_w:.1f}" height="6" rx="3" fill="{color}" />'
            f'<text x="816" y="{ry}" font-size="12" text-anchor="end" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" fill="{t["muted"]}">{pct_str}</text>'
        )

    latest_repo_esc = html.escape(stats["latest_repo"])
    member_since_esc = html.escape(stats["member_since"])
    updated_esc = html.escape(stats["updated_utc"])

    metrics = [
        ("Public Repositories", str(stats["public_repos"]), t["accent"]),
        ("Yearly Contributions", str(stats["contributions"]), t["accent2"]),
        ("Public Commits (1Y)", str(stats["commits"]), t["accent3"]),
        ("Latest Active Repo", latest_repo_esc, t["text"]),
        ("Building Since", member_since_esc, t["text"]),
    ]

    metric_rows = []
    for idx, (label, val, val_color) in enumerate(metrics):
        my = 76 + idx * 26
        metric_rows.append(
            f'<text x="34" y="{my}" font-size="12.5" fill="{t["muted"]}">{html.escape(label)}</text>'
            f'<text x="394" y="{my}" font-size="13" font-weight="600" text-anchor="end" '
            f'font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" '
            f'fill="{val_color}">{val}</text>'
        )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="850" height="232" viewBox="0 0 850 232" role="img" aria-label="GitHub Telemetry and Language Mix for {USERNAME}">
  <defs>
    <clipPath id="lang-bar-clip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" />
    </clipPath>
  </defs>

  <rect x="1" y="1" width="848" height="230" rx="12" fill="{t["card"]}" stroke="{t["border"]}" stroke-width="1.5" />

  <!-- Vertical divider -->
  <line x1="425" y1="22" x2="425" y2="196" stroke="{t["divider"]}" stroke-width="1" />

  <!-- Left header -->
  <circle cx="38" cy="36" r="4" fill="{t["accent2"]}" />
  <text x="50" y="40" font-size="11.5" font-weight="700" letter-spacing="1.2" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" fill="{t["title"]}">GITHUB TELEMETRY</text>
  <text x="394" y="40" font-size="11" text-anchor="end" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" fill="{t["muted"]}">@{USERNAME}</text>
  <line x1="34" y1="52" x2="394" y2="52" stroke="{t["divider"]}" stroke-width="1" />

  <g font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif">
    {"".join(metric_rows)}
  </g>

  <!-- Right header -->
  <circle cx="460" cy="36" r="4" fill="{t["accent"]}" />
  <text x="472" y="40" font-size="11.5" font-weight="700" letter-spacing="1.2" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" fill="{t["title"]}">PUBLIC LANGUAGE MIX</text>
  <text x="816" y="40" font-size="11" text-anchor="end" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" fill="{t["muted"]}">by code bytes</text>
  <line x1="456" y1="52" x2="816" y2="52" stroke="{t["divider"]}" stroke-width="1" />

  <!-- Stacked bar -->
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" fill="{t["track"]}" />
  <g clip-path="url(#lang-bar-clip)">
    {"".join(bar_segments)}
  </g>

  <g font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif">
    {"".join(lang_rows)}
  </g>

  <!-- Footer -->
  <line x1="34" y1="204" x2="816" y2="204" stroke="{t["divider"]}" stroke-width="1" />
  <text x="34" y="220" font-size="10.5" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" fill="{t["muted"]}">source: github.com/{USERNAME} (public owned non-fork repositories)</text>
  <text x="816" y="220" font-size="10.5" text-anchor="end" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" fill="{t["muted"]}">synced {updated_esc}</text>
</svg>
"""
    return svg


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("Missing GITHUB_TOKEN or GH_TOKEN environment variable", file=sys.stderr)
        return 1

    try:
        user = fetch_github_stats(token)
    except (urllib.error.URLError, RuntimeError) as exc:
        print(f"Failed to fetch GitHub telemetry: {exc}", file=sys.stderr)
        return 1

    stats = summarize_stats(user)
    out_dir = Path(__file__).resolve().parents[2] / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)

    for theme_name in ("dark", "light"):
        out_path = out_dir / f"telemetry-{theme_name}.svg"
        out_path.write_text(render_svg(stats, theme_name), encoding="utf-8")
        print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
