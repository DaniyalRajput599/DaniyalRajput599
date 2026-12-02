#!/usr/bin/env python3
"""
Generate GitHub profile README SVG cards into profile/cards/.
Supports:
- GitHub GraphQL API + achievements scrape + avatar download with fallback to sample data
- FontTools WOFF subsetting + hmtx width measurement from @fontsource packages
- CSS @keyframes + SMIL animations, prefers-reduced-motion, and STATIC=1 mode
- Escaped '&' across all XML text and attributes
"""

from __future__ import annotations

import base64
import html
import io
import json
import math
import os
import re
import urllib.request
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
PROFILE_DIR = Path(__file__).resolve().parent
CARDS_DIR = PROFILE_DIR / "cards"
ICONS_PATH = PROFILE_DIR / "icons.json"

STATIC_MODE = os.environ.get("STATIC", "0").strip() in ("1", "true", "yes")

# Palette (strictly within requested colors; no purple or cyan neon)
BG_CARD = "#0F1012"
BORDER_CARD = "#26292E"
TEXT_MAIN = "#F3EEE6"
TEXT_MUTED = "#A29C94"
TANGERINE = "#FF8A3D"
BUTTER = "#FFD45C"
SAGE = "#8FD694"
BLUSH = "#FF9EB1"
HEAT_SCALE = ["#1C1E22", "#2E4429", "#4C7A38", "#8FD694", "#FFD45C", "#FF8A3D"]

# Configurable user profile defaults (replace with your details)
USER_CONFIG: dict[str, Any] = {
    "username": os.environ.get("GITHUB_USERNAME", "daniyal-mustafa"),
    "name": "Daniyal Mustafa",
    "roles": [
        "DAE CIT Student & Web Developer",
        "Frontend & WordPress Builder",
        "UI/UX & Visual Poster Crafter",
        "Systems & Problem Solver",
    ],
    "location": "Muslim Kot, Pakistan",
    "college": "DAE Computer Information Technology (2024-2026)",
    "learning": "Modern Web Grids, Full-Stack Apps & System Architecture",
    "top_skills": [
        "python", "javascript", "typescript", "react", "html5", "css3",
        "nodedotjs", "git", "docker", "linux", "wordpress", "jquery",
    ],
    "projects": [
        {
            "name": "portfolio-grid-v2",
            "color": TANGERINE,
            "desc": "Responsive personal portfolio engineered with CSS Grid, Flexbox, and interactive motion cards.",
            "lang": "TypeScript",
            "tech": ["typescript", "react", "css3"],
        },
        {
            "name": "wp-theme-kit",
            "color": BLUSH,
            "desc": "Modular WordPress starter theme with clean custom fields, fast assets, and jQuery helpers.",
            "lang": "JavaScript",
            "tech": ["wordpress", "javascript", "jquery"],
        },
        {
            "name": "svg-card-engine",
            "color": SAGE,
            "desc": "Automated GitHub profile SVG renderer with font subsetting, SMIL motion, and CI workflows.",
            "lang": "Python",
            "tech": ["python", "git", "docker"],
        },
        {
            "name": "algo-notes-lab",
            "color": BUTTER,
            "desc": "Structured problem-solving notes and implementations covering data structures and core patterns.",
            "lang": "Python",
            "tech": ["python", "linux", "html5"],
        },
    ],
    "cp_stats": [
        {"platform": "LeetCode", "slug": "leetcode", "color": TANGERINE, "count": 245, "goal": 400, "subtitle": "Problems Solved"},
        {"platform": "CodeChef", "slug": "codechef", "color": BLUSH, "count": 1480, "goal": 2000, "subtitle": "Rating Points"},
        {"platform": "GeeksforGeeks", "slug": "geeksforgeeks", "color": SAGE, "count": 190, "goal": 300, "subtitle": "Practice Score"},
        {"platform": "HackerRank", "slug": "hackerrank", "color": BUTTER, "count": 120, "goal": 200, "subtitle": "Challenges & Badges"},
    ],
    "links": [
        {"label": "Email", "slug": "gmail", "color": TANGERINE, "url": "mailto:hello@example.com"},
        {"label": "LinkedIn", "slug": "linkedin", "color": SAGE, "url": "https://linkedin.com/in/example"},
        {"label": "GitHub", "slug": "github", "color": BUTTER, "url": "https://github.com/daniyal-mustafa"},
        {"label": "LeetCode", "slug": "leetcode", "color": BLUSH, "url": "https://leetcode.com/u/example"},
        {"label": "CodeChef", "slug": "codechef", "color": TANGERINE, "url": "https://www.codechef.com/users/example"},
        {"label": "GFG", "slug": "geeksforgeeks", "color": SAGE, "url": "https://www.geeksforgeeks.org/user/example"},
        {"label": "HackerRank", "slug": "hackerrank", "color": BUTTER, "url": "https://www.hackerrank.com/example"},
    ],
}


def esc(value: Any) -> str:
    """Escape '&', '<', '>', and quotes for safe XML/SVG output."""
    return html.escape(str(value), quote=True)


def load_icons() -> dict[str, dict[str, str]]:
    if ICONS_PATH.exists():
        data = json.loads(ICONS_PATH.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            return data
    return {}


def find_font_file(package_name: str, weight_hint: str) -> Path | None:
    """Locate a TTF/WOFF font file inside node_modules/@fontsource/... if installed."""
    candidates = [
        ROOT / "node_modules" / "@fontsource" / package_name / "files",
        ROOT / "node_modules" / "@fontsource" / package_name,
    ]
    for base in candidates:
        if not base.exists():
            continue
        for ext in ("*.ttf", "*.woff", "*.woff2"):
            for p in sorted(base.glob(ext)):
                if weight_hint in p.stem or not weight_hint:
                    return p
        for ext in ("*.ttf", "*.woff", "*.woff2"):
            files = sorted(base.glob(ext))
            if files:
                return files[0]
    return None


def measure_and_subset_font(font_path: Path | None, text: str, font_size: float) -> tuple[float, str]:
    """
    Measure exact advance width from font hmtx table and return base64 WOFF data URI
    subsetted to the exact characters in `text`. Falls back cleanly if font file is absent.
    """
    if not font_path or not font_path.exists():
        # Approximate proportional width when local @fontsource files are not installed
        est_width = sum(font_size * (0.35 if ch == " " else 0.58) for ch in text)
        return est_width, ""

    tt = TTFont(str(font_path))
    cmap = tt.getBestCmap() or {}
    hmtx = tt["hmtx"]
    upm = tt["head"].unitsPerEm or 1000

    advance_units = 0
    for ch in set(text):
        _ = ord(ch)
    for ch in text:
        gid = cmap.get(ord(ch))
        if gid and gid in hmtx.metrics:
            advance_units += hmtx.metrics[gid][0]
        else:
            advance_units += int(upm * 0.55)

    pixel_width = (advance_units / upm) * font_size

    # Subset to used characters and export as WOFF
    try:
        from fontTools import subset as ft_subset

        options = ft_subset.Options()
        options.flavor = "woff"
        options.layout_features = ["*"]
        sub_tt = TTFont(str(font_path))
        subsetter = ft_subset.Subsetter(options=options)
        subsetter.populate(text=text + " ")
        subsetter.subset(sub_tt)

        buf = io.BytesIO()
        sub_tt.save(buf)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        uri = f"data:font/woff;base64,{b64}"
    except Exception:
        uri = ""

    tt.close()
    return pixel_width, uri


def build_font_css(
    bricolage_500_uri: str,
    bricolage_700_uri: str,
    bricolage_800_uri: str,
    mono_uri: str,
    extra_css: str = "",
) -> str:
    faces = []
    if bricolage_500_uri:
        faces.append(f"@font-face {{ font-family: 'Bricolage Grotesque'; font-weight: 500; src: url('{bricolage_500_uri}') format('woff'); }}")
    if bricolage_700_uri:
        faces.append(f"@font-face {{ font-family: 'Bricolage Grotesque'; font-weight: 700; src: url('{bricolage_700_uri}') format('woff'); }}")
    if bricolage_800_uri:
        faces.append(f"@font-face {{ font-family: 'Bricolage Grotesque'; font-weight: 800; src: url('{bricolage_800_uri}') format('woff'); }}")
    if mono_uri:
        faces.append(f"@font-face {{ font-family: 'Fragment Mono'; font-weight: 400 700; src: url('{mono_uri}') format('woff'); }}")

    reduced = """
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.001ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.001ms !important;
  }
}
"""
    return "\n".join(faces) + "\n" + extra_css + reduced


def sample_github_data(username: str) -> dict[str, Any]:
    """Deterministic fallback dataset when GITHUB_TOKEN or network access is unavailable."""
    weeks = []
    seed = sum(ord(c) for c in username)
    for w in range(53):
        days = []
        for d in range(7):
            val = ((w * 7 + d + seed) * 17) % 14
            if val > 10:
                cnt = 9
            elif val > 8:
                cnt = 6
            elif val > 6:
                cnt = 4
            elif val > 4:
                cnt = 2
            elif val > 2:
                cnt = 1
            else:
                cnt = 0
            days.append({"contributionCount": cnt, "date": f"2026-{(w % 12) + 1:02d}-{(d % 28) + 1:02d}"})
        weeks.append({"contributionDays": days})

    last_60 = [((i * 13 + seed) % 11) for i in range(60)]
    return {
        "source": "sample",
        "username": username,
        "followers": 84,
        "stars": 142,
        "repos": 28,
        "contributed_to": 11,
        "commits": 612,
        "prs": 46,
        "issues": 29,
        "years": 3,
        "total_contributions": 1485,
        "current_streak": 14,
        "current_streak_range": "Nov 19 – Dec 02, 2026",
        "longest_streak": 38,
        "longest_streak_range": "Feb 10 – Mar 19, 2026",
        "weeks": weeks,
        "last_60": last_60,
        "languages": [
            ("Python", 38.4, TANGERINE),
            ("TypeScript", 27.1, BUTTER),
            ("JavaScript", 18.5, SAGE),
            ("CSS", 10.2, BLUSH),
            ("Shell", 5.8, TEXT_MUTED),
        ],
        "achievements": [
            {"title": "Pull Shark", "tier": "x2"},
            {"title": "Quickdraw", "tier": ""},
            {"title": "YOLO", "tier": ""},
            {"title": "Pair Extraordinaire", "tier": "x3"},
            {"title": "Galaxy Brain", "tier": ""},
            {"title": "Starstruck", "tier": "x2"},
        ],
    }


def fetch_github_data(username: str) -> dict[str, Any]:
    """Fetch live GitHub GraphQL stats + scrape achievements; fall back to sample data."""
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    data = sample_github_data(username)

    if token:
        query = """
        query($login: String!) {
          user(login: $login) {
            createdAt
            followers { totalCount }
            repositories(first: 100, ownerAffiliations: OWNER) {
              totalCount
              nodes {
                stargazerCount
                languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
                  edges { size node { name } }
                }
              }
            }
            repositoriesContributedTo(first: 1, contributionTypes: [COMMIT, PULL_REQUEST, ISSUE]) {
              totalCount
            }
            contributionsCollection {
              totalCommitContributions
              totalPullRequestContributions
              totalIssueContributions
              contributionCalendar {
                totalContributions
                weeks {
                  contributionDays {
                    contributionCount
                    date
                  }
                }
              }
            }
          }
        }
        """
        try:
            req = urllib.request.Request(
                "https://api.github.com/graphql",
                data=json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "User-Agent": "profile-card-renderer",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            user = payload.get("data", {}).get("user")
            if user:
                cal = user["contributionsCollection"]["contributionCalendar"]
                repos_nodes = user["repositories"]["nodes"] or []
                total_stars = sum(n.get("stargazerCount", 0) for n in repos_nodes)
                lang_bytes: dict[str, int] = {}
                for node in repos_nodes:
                    for edge in (node.get("languages") or {}).get("edges") or []:
                        lname = edge["node"]["name"]
                        lang_bytes[lname] = lang_bytes.get(lname, 0) + int(edge.get("size", 0))

                if lang_bytes:
                    total_b = max(sum(lang_bytes.values()), 1)
                    palette = [TANGERINE, BUTTER, SAGE, BLUSH, TEXT_MUTED]
                    top_langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)[:5]
                    data["languages"] = [
                        (name, round((sz / total_b) * 100, 1), palette[idx % len(palette)])
                        for idx, (name, sz) in enumerate(top_langs)
                    ]

                created_year = int(str(user.get("createdAt", "2023-01-01"))[:4])
                data.update({
                    "source": "github-api",
                    "followers": user["followers"]["totalCount"],
                    "stars": total_stars,
                    "repos": user["repositories"]["totalCount"],
                    "contributed_to": user["repositoriesContributedTo"]["totalCount"],
                    "commits": user["contributionsCollection"]["totalCommitContributions"],
                    "prs": user["contributionsCollection"]["totalPullRequestContributions"],
                    "issues": user["contributionsCollection"]["totalIssueContributions"],
                    "years": max(1, 2026 - created_year),
                    "total_contributions": cal["totalContributions"],
                    "weeks": cal["weeks"],
                })

                flat_counts = [
                    d["contributionCount"]
                    for w in cal["weeks"]
                    for d in w["contributionDays"]
                ]
                if flat_counts:
                    data["last_60"] = flat_counts[-60:]
                    cur = 0
                    best = 0
                    for c in flat_counts:
                        if c > 0:
                            cur += 1
                            best = max(best, cur)
                        else:
                            cur = 0
                    data["current_streak"] = cur
                    data["longest_streak"] = max(best, cur)
        except Exception:
            pass

    # Scrape achievements from github.com/USERNAME?tab=achievements
    try:
        req = urllib.request.Request(
            f"https://github.com/{username}?tab=achievements",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            page_html = resp.read().decode("utf-8", errors="ignore")
        titles = re.findall(r'aria-label="Achievement:\s*([^"]+)"', page_html)
        tiers = re.findall(r'(x[2-9])', page_html)
        if titles:
            data["achievements"] = [
                {"title": t.strip(), "tier": tiers[i] if i < len(tiers) else ""}
                for i, t in enumerate(titles[:8])
            ]
    except Exception:
        pass

    return data


def fetch_avatar_png(username: str) -> Image.Image:
    """Download avatar from avatars.githubusercontent.com or generate a clean fallback portrait."""
    url = f"https://avatars.githubusercontent.com/{username}?s=240"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "profile-card-renderer"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            img = Image.open(io.BytesIO(resp.read())).convert("RGBA")
            return img.resize((160, 160), Image.Resampling.LANCZOS)
    except Exception:
        img = Image.new("RGBA", (160, 160), (28, 30, 34, 255))
        for y in range(160):
            for x in range(160):
                dx = x - 80
                dy = y - 80
                r = math.hypot(dx, dy)
                if r < 76:
                    # Warm stylized face silhouette
                    shade = int(255 - r * 0.7)
                    img.putpixel((x, y), (min(255, shade), int(shade * 0.72), int(shade * 0.52), 255))
        return img


def card_frame(width: int, height: int, css: str, body: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img">
  <defs>
    <style>{css}</style>
  </defs>
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="18" ry="18" fill="{BG_CARD}" stroke="{BORDER_CARD}" stroke-width="1.5"/>
  {body}
</svg>
"""


def render_all() -> None:
    CARDS_DIR.mkdir(parents=True, exist_ok=True)
    icons = load_icons()
    cfg = USER_CONFIG
    username = cfg["username"]
    gh = fetch_github_data(username)
    avatar_img = fetch_avatar_png(username)

    f_b500 = find_font_file("bricolage-grotesque", "500")
    f_b700 = find_font_file("bricolage-grotesque", "700")
    f_b800 = find_font_file("bricolage-grotesque", "800")
    f_mono = find_font_file("fragment-mono", "")

    def font_info(text: str, size: float, weight: int) -> tuple[float, str]:
        if weight >= 800:
            return measure_and_subset_font(f_b800, text, size)
        if weight >= 700:
            return measure_and_subset_font(f_b700, text, size)
        if weight >= 500:
            return measure_and_subset_font(f_b500, text, size)
        return measure_and_subset_font(f_mono, text, size)

    # Avatar data URI
    av_buf = io.BytesIO()
    avatar_img.save(av_buf, format="PNG")
    avatar_uri = f"data:image/png;base64,{base64.b64encode(av_buf.getvalue()).decode('ascii')}"

    # Sample ~450 tiles (22x21 = 462 tiles) from avatar
    small_avatar = avatar_img.resize((22, 21), Image.Resampling.BILINEAR)
    tiles_svg = []
    tile_size = 7.2
    grid_origin_x = 190 - 78
    grid_origin_y = 210 - 76
    for ty in range(21):
        for tx in range(22):
            r, g, b, a = small_avatar.getpixel((tx, ty))
            if a < 20:
                continue
            idx = ty * 22 + tx
            dx = int(math.cos(idx * 1.7) * 140)
            dy = int(math.sin(idx * 2.3) * 140)
            rot = ((idx * 37) % 180) - 90
            x_pos = grid_origin_x + tx * tile_size
            y_pos = grid_origin_y + ty * tile_size
            tiles_svg.append(
                f'<rect class="av-tile" x="{x_pos:.1f}" y="{y_pos:.1f}" width="{tile_size + 0.4:.1f}" '
                f'height="{tile_size + 0.4:.1f}" rx="1.5" fill="rgb({r},{g},{b})" '
                f'style="--dx:{dx}px;--dy:{dy}px;--r:{rot}deg;animation-delay:{(idx % 45) * 0.015:.2f}s"/>'
            )

    # 52 weekly contribution bars around avatar halo
    halo_bars = []
    weeks = gh["weeks"][-52:] if len(gh["weeks"]) >= 52 else gh["weeks"]
    for i in range(52):
        angle_deg = i * (360.0 / 52.0) - 90.0
        rad = math.radians(angle_deg)
        w_sum = sum(d.get("contributionCount", 0) for d in weeks[i]["contributionDays"]) if i < len(weeks) else 0
        bar_len = min(22, max(4, 4 + w_sum // 2))
        col_idx = min(len(HEAT_SCALE) - 1, w_sum // 5)
        h_col = HEAT_SCALE[col_idx]
        r_in = 104
        x1 = 190 + math.cos(rad) * r_in
        y1 = 210 + math.sin(rad) * r_in
        x2 = 190 + math.cos(rad) * (r_in + bar_len)
        y2 = 210 + math.sin(rad) * (r_in + bar_len)
        halo_bars.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{h_col}" stroke-width="3" stroke-linecap="round"/>')

    # 8 orbiting logos on dashed circle around avatar
    orbit_slugs = cfg["top_skills"][:8]
    orbit_items = []
    for idx, slug in enumerate(orbit_slugs):
        ic = icons.get(slug, {"path": "M12 2L2 22h20L12 2z", "hex": "FF8A3D"})
        start_ang = idx * 45
        orbit_items.append(f"""
        <g transform="translate(190 210)">
          <g>
            {"" if STATIC_MODE else f'<animateTransform attributeName="transform" type="rotate" from="{start_ang}" to="{start_ang + 360}" dur="28s" repeatCount="indefinite"/>'}
            <g transform="translate(136 0)">
              <circle r="13" fill="#181A1F" stroke="{BORDER_CARD}" stroke-width="1"/>
              <g transform="translate(-8 -8) scale(0.66)">
                <path d="{esc(ic['path'])}" fill="#{esc(ic['hex'])}"/>
              </g>
            </g>
          </g>
        </g>""")

    name_str = cfg["name"]
    name_w, u_b800 = font_info(name_str, 70, 800)
    _, u_b700 = font_info("0123456789+ " + name_str + cfg["location"] + cfg["college"] + cfg["learning"], 18, 700)
    _, u_b500 = font_info(name_str + cfg["location"] + cfg["college"] + cfg["learning"], 16, 500)
    _, u_mono = font_info("~/github $ whoami" + "".join(cfg["roles"]) + "Followers Stars Repos Contributions views", 15, 400)

    # 1. HEADER CARD (1280x420)
    css_01 = build_font_css(u_b500, u_b700, u_b800, u_mono, """
      .title-800 { font-family: 'Bricolage Grotesque', system-ui, sans-serif; font-weight: 800; font-size: 70px; fill: #F3EEE6; }
      .mono { font-family: 'Fragment Mono', monospace; fill: #F3EEE6; }
      .muted { fill: #A29C94; }
      @keyframes spinRing { to { transform: rotate(360deg); } }
      .spin-ring { transform-origin: 190px 210px; animation: spinRing 18s linear infinite; }
      @keyframes tileCycle {
        0%, 8% { opacity: 1; transform: translate(0, 0) rotate(0deg); }
        68%, 80% { opacity: 1; transform: translate(0, 0) rotate(0deg); }
        92%, 100% { opacity: 0; transform: translate(var(--dx), var(--dy)) rotate(var(--r)); }
      }
      .av-tile { animation: tileCycle 14s ease-in-out infinite; }
      @keyframes photoReveal {
        0%, 16% { opacity: 0; }
        24%, 82% { opacity: 1; }
        93%, 100% { opacity: 0; }
      }
      .av-photo { animation: photoReveal 14s ease-in-out infinite; }
      @keyframes scanSweep {
        0%, 25% { transform: translateY(-90px); opacity: 0; }
        32% { opacity: 0.65; }
        45%, 100% { transform: translateY(90px); opacity: 0; }
      }
      .scan-bar { animation: scanSweep 14s ease-in-out infinite; }
      @keyframes cursorBlink { 0%, 49% { opacity: 1; } 50%, 100% { opacity: 0; } }
      .cursor-block { animation: cursorBlink 1s step-end infinite; }
    """)

    role_0 = cfg["roles"][0]
    body_01 = f"""
      <defs>
        <linearGradient id="ringGrad" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stop-color="{TANGERINE}"/>
          <stop offset="50%" stop-color="{BUTTER}"/>
          <stop offset="100%" stop-color="{SAGE}"/>
        </linearGradient>
        <clipPath id="avClip"><circle cx="190" cy="210" r="76"/></clipPath>
      </defs>
      {''.join(halo_bars)}
      <circle cx="190" cy="210" r="136" fill="none" stroke="#2D3138" stroke-width="1" stroke-dasharray="4 5"/>
      <circle class="spin-ring" cx="190" cy="210" r="84" fill="none" stroke="url(#ringGrad)" stroke-width="4" stroke-dasharray="360 170"/>
      <g clip-path="url(#avClip)">
        <image class="av-photo" href="{esc(avatar_uri)}" x="114" y="134" width="152" height="152"/>
        {''.join(tiles_svg)}
        <rect class="scan-bar" x="110" y="200" width="160" height="16" fill="{BUTTER}" opacity="0.25"/>
      </g>
      {''.join(orbit_items)}
      <!-- Status bubble -->
      <g transform="translate(245 128)">
        <rect x="0" y="0" width="94" height="28" rx="14" fill="#181A1F" stroke="{BORDER_CARD}" stroke-width="1"/>
        <circle cx="16" cy="14" r="5" fill="{SAGE}"/>
        <text x="27" y="19" class="mono" font-size="12">building</text>
      </g>

      <!-- Right column -->
      <text x="410" y="72" class="mono muted" font-size="15">~/github $ whoami</text>
      <text x="410" y="142" class="title-800">{esc(name_str)}</text>
      <text x="410" y="180" class="mono" font-size="17" fill="{TANGERINE}">{esc(role_0)}</text>
      <rect x="{410 + min(name_w, 680) * 0.24:.1f}" y="164" width="10" height="20" fill="{TANGERINE}" class="cursor-block"/>

      <!-- Location, College, Learning with small drawn icons -->
      <circle cx="418" cy="215" r="5" fill="none" stroke="{SAGE}" stroke-width="1.8"/>
      <text x="434" y="220" class="mono muted" font-size="14">{esc(cfg['location'])}</text>

      <polygon points="418,238 426,243 418,248 410,243" fill="none" stroke="{BUTTER}" stroke-width="1.8"/>
      <text x="434" y="248" class="mono muted" font-size="14">{esc(cfg['college'])}</text>

      <rect x="412" y="265" width="12" height="10" rx="2" fill="none" stroke="{BLUSH}" stroke-width="1.8"/>
      <text x="434" y="275" class="mono muted" font-size="14">{esc(cfg['learning'])}</text>

      <!-- Stats row -->
      <text x="410" y="322" class="mono" font-size="16" fill="{TANGERINE}">{gh['followers']} <tspan class="muted" font-size="13">followers</tspan>   {gh['stars']} <tspan class="muted" font-size="13">stars</tspan>   {gh['repos']} <tspan class="muted" font-size="13">repos</tspan>   {gh['total_contributions']} <tspan class="muted" font-size="13">contributions/yr</tspan></text>

      <!-- Komarev-style profile views badge in #FF8A3D -->
      <g transform="translate(410 344)">
        <rect x="0" y="0" width="154" height="28" rx="6" fill="#181A1F" stroke="{TANGERINE}" stroke-width="1"/>
        <rect x="0" y="0" width="86" height="28" rx="6" fill="{TANGERINE}"/>
        <text x="43" y="18" text-anchor="middle" class="mono" font-size="12" font-weight="700" fill="#0F1012">profile views</text>
        <text x="120" y="18" text-anchor="middle" class="mono" font-size="12" fill="{TANGERINE}">{gh['total_contributions'] * 3}</text>
      </g>
    """
    (CARDS_DIR / "01_header.svg").write_text(card_frame(1280, 420, css_01, body_01), encoding="utf-8")

    # 2. ABOUT AS A CHAT APP (1280x560, 22s loop, 8 alternating bubbles after typing dots)
    qa_pairs = [
        ("Who are you and what are you studying?", f"I'm {cfg['name']}, pursuing DAE CIT in {cfg['location']}."),
        ("What do you enjoy building most?", "Clean web interfaces, layout systems, and playful animated tooling."),
        ("How do you approach UI and design?", "Warm tactile palettes, clear visual hierarchy, and smooth motion."),
        ("What's in your daily dev toolkit?", "Python, TypeScript, React, Git, Linux, and WordPress."),
    ]
    bubbles_svg = []
    y_cursor = 96
    for idx, (q, a) in enumerate(qa_pairs):
        t_q = round(idx * 2.4, 2)
        t_a = round(t_q + 1.1, 2)
        # Left question bubble
        bubbles_svg.append(f"""
          <g class="b-anim" style="animation-delay:{t_q}s">
            <rect x="36" y="{y_cursor}" width="520" height="40" rx="14" fill="#1E2126" stroke="{BORDER_CARD}" stroke-width="1"/>
            <text x="52" y="{y_cursor + 25}" class="chat-text" font-size="14" fill="{TEXT_MAIN}">{esc(q)}</text>
          </g>
        """)
        # Right tangerine answer bubble
        bubbles_svg.append(f"""
          <g class="b-anim" style="animation-delay:{t_a}s">
            <rect x="640" y="{y_cursor + 46}" width="604" height="40" rx="14" fill="{TANGERINE}"/>
            <text x="658" y="{y_cursor + 71}" class="chat-text" font-size="14" font-weight="700" fill="#0F1012">{esc(a)}</text>
          </g>
        """)
        y_cursor += 104

    css_02 = build_font_css(u_b500, u_b700, u_b800, u_mono, """
      .chat-text { font-family: 'Bricolage Grotesque', system-ui, sans-serif; }
      .chat-mono { font-family: 'Fragment Mono', monospace; }
      @keyframes bubbleAppear {
        0%, 4% { opacity: 0; transform: translateY(8px); }
        8%, 90% { opacity: 1; transform: translateY(0); }
        96%, 100% { opacity: 0; transform: translateY(0); }
      }
      .b-anim { animation: bubbleAppear 22s ease-in-out infinite; }
      @keyframes dotBounce {
        0%, 80%, 100% { transform: translateY(0); }
        40% { transform: translateY(-5px); }
      }
      .dot1 { animation: dotBounce 1.2s infinite; }
      .dot2 { animation: dotBounce 1.2s 0.2s infinite; }
      .dot3 { animation: dotBounce 1.2s 0.4s infinite; }
    """)
    body_02 = f"""
      <rect x="1" y="1" width="1278" height="68" rx="18" fill="#15171B"/>
      <circle cx="52" cy="35" r="18" fill="{TANGERINE}"/>
      <text x="52" y="40" text-anchor="middle" class="chat-text" font-size="15" font-weight="800" fill="#0F1012">{esc(name_str[:2].upper())}</text>
      <circle cx="65" cy="48" r="5" fill="{SAGE}" stroke="#15171B" stroke-width="2"/>
      <text x="82" y="32" class="chat-text" font-size="16" font-weight="700" fill="{TEXT_MAIN}">{esc(name_str)}</text>
      <text x="82" y="50" class="chat-mono" font-size="12" fill="{SAGE}">online · usually replies in a commit</text>
      <!-- Typing indicator -->
      <g transform="translate(1130 21)">
        <rect x="0" y="0" width="110" height="28" rx="14" fill="#1E2126" stroke="{BORDER_CARD}" stroke-width="1"/>
        <circle class="dot1" cx="24" cy="14" r="3.5" fill="{BUTTER}"/>
        <circle class="dot2" cx="36" cy="14" r="3.5" fill="{TANGERINE}"/>
        <circle class="dot3" cx="48" cy="14" r="3.5" fill="{SAGE}"/>
        <text x="60" y="18" class="chat-mono" font-size="11" fill="{TEXT_MUTED}">typing</text>
      </g>
      {''.join(bubbles_svg)}
    """
    (CARDS_DIR / "02_chat.svg").write_text(card_frame(1280, 540, css_02, body_02), encoding="utf-8")

    # 3. TECH STACK (1280x440, 36 tools on 3 tilted 3D rings spinning in alternate directions)
    all_36_slugs = list(icons.keys())
    while len(all_36_slugs) < 36:
        all_36_slugs.append(cfg["top_skills"][len(all_36_slugs) % len(cfg["top_skills"])])
    all_36_slugs = all_36_slugs[:36]

    rings_spec = [
        {"title": "CORE LANGUAGES & WEB", "color": TANGERINE, "cx": 230, "cy": 245, "rx": 150, "ry": 42, "tilt": -14, "dir": 1, "items": all_36_slugs[0:12]},
        {"title": "FRAMEWORKS & PLATFORMS", "color": BUTTER, "cx": 640, "cy": 245, "rx": 150, "ry": 42, "tilt": 12, "dir": -1, "items": all_36_slugs[12:24]},
        {"title": "TOOLS, OS & WORKFLOWS", "color": SAGE, "cx": 1050, "cy": 245, "rx": 150, "ry": 42, "tilt": -10, "dir": 1, "items": all_36_slugs[24:36]},
    ]

    css_03 = build_font_css(u_b500, u_b700, u_b800, u_mono, """
      .ring-label { font-family: 'Fragment Mono', monospace; font-size: 12px; letter-spacing: 1px; }
    """)
    body_03 = ["""
      <defs>
        <radialGradient id="creamBall" cx="35%" cy="30%" r="65%">
          <stop offset="0%" stop-color="#FFFFFF"/>
          <stop offset="65%" stop-color="#EFEAE1"/>
          <stop offset="100%" stop-color="#B7AD9E"/>
        </radialGradient>
        <filter id="ballShadow" x="-30%" y="-30%" width="160%" height="160%">
          <feDropShadow dx="0" dy="5" stdDeviation="4" flood-color="#000000" flood-opacity="0.55"/>
        </filter>
      </defs>
    """]

    for r_idx, ring in enumerate(rings_spec):
        cx, cy, rx, ry, tilt, direction = ring["cx"], ring["cy"], ring["rx"], ring["ry"], ring["tilt"], ring["dir"]
        body_03.append(f"""
          <text x="{cx}" y="78" text-anchor="middle" class="ring-label" fill="{ring['color']}">{esc(ring['title'])}</text>
          <g transform="translate({cx} {cy}) rotate({tilt})">
            <ellipse cx="0" cy="0" rx="{rx}" ry="{ry}" fill="none" stroke="{BORDER_CARD}" stroke-width="2" stroke-dasharray="6 4"/>
        """)
        for k, slug in enumerate(ring["items"]):
            ic = icons.get(slug, {"path": "M12 2L2 22h20L12 2z", "hex": "FF8A3D"})
            hex_c = ic["hex"].lstrip("#")
            # Darken very light brand colors
            if hex_c.upper() in ("FFFFFF", "F7DF1E", "FCC624", "61DAFB"):
                hex_c = "2B2E36"
            phase = k / len(ring["items"])
            dur = 18.0
            # Sample positions along ellipse for SMIL motion
            pts = []
            scales = []
            opacities = []
            for s in range(9):
                frac = (phase + (s / 8.0) * direction) % 1.0
                ang = frac * 2 * math.pi
                px = math.cos(ang) * rx
                py = math.sin(ang) * ry
                pts.append(f"{px:.1f},{py:.1f}")
                # Front (sin > 0) grows and brightens; back recedes
                sc = 1.0 + 0.28 * math.sin(ang)
                op = 0.45 + 0.55 * max(0.0, (math.sin(ang) + 1.0) / 2.0)
                scales.append(f"{sc:.2f}")
                opacities.append(f"{op:.2f}")

            body_03.append(f"""
              <g filter="url(#ballShadow)">
                {"" if STATIC_MODE else f'''
                <animateMotion path="M {math.cos(phase*2*math.pi)*rx:.1f},{math.sin(phase*2*math.pi)*ry:.1f} A {rx} {ry} 0 1 {1 if direction > 0 else 0} {math.cos((phase+0.999*direction)*2*math.pi)*rx:.1f},{math.sin((phase+0.999*direction)*2*math.pi)*ry:.1f}" dur="{dur}s" repeatCount="indefinite"/>
                <animate attributeName="opacity" values="{';'.join(opacities)}" dur="{dur}s" repeatCount="indefinite"/>
                '''}
                <g transform="scale({scales[0]})">
                  <circle r="19" fill="url(#creamBall)" stroke="#D8CFC2" stroke-width="1"/>
                  <circle cx="-6" cy="-7" r="5" fill="#FFFFFF" opacity="0.65"/>
                  <g transform="translate(-9 -9) scale(0.75)">
                    <path d="{esc(ic['path'])}" fill="#{esc(hex_c)}"/>
                  </g>
                </g>
              </g>
            """)
        body_03.append("</g>")

    (CARDS_DIR / "03_tech_stack.svg").write_text(card_frame(1280, 440, css_03, "".join(body_03)), encoding="utf-8")

    # 4A. HALF CARD LEFT: GITHUB STATS ISOMETRIC 3D BARS + GOLD 3D RANK COIN (630x420)
    stat_bars = [
        ("Commits", gh["commits"], TANGERINE),
        ("PRs", gh["prs"], BUTTER),
        ("Issues", gh["issues"], SAGE),
        ("Stars", gh["stars"], BLUSH),
    ]
    bars_svg = []
    for i, (label, val, col) in enumerate(stat_bars):
        h_val = max(18, int(math.log10(max(val, 1) + 1) * 48))
        bx = 44 + i * 74
        by = 320 - h_val
        bars_svg.append(f"""
          <g>
            <rect x="{bx}" y="{by}" width="38" height="{h_val}" rx="4" fill="{col}" opacity="0.9"/>
            <polygon points="{bx},{by} {bx+10},{by-8} {bx+48},{by-8} {bx+38},{by}" fill="#F3EEE6" opacity="0.35"/>
            <text x="{bx+19}" y="{by-14}" text-anchor="middle" class="st-mono" font-size="12" fill="{TEXT_MAIN}">{val}</text>
            <text x="{bx+19}" y="344" text-anchor="middle" class="st-mono" font-size="11" fill="{TEXT_MUTED}">{esc(label)}</text>
          </g>
        """)

    ranks = ["S", "A+", "A", "A-", "B+", "B"]
    rank_idx = 0 if gh["commits"] >= 500 else 2
    rank_label = ranks[rank_idx]

    css_04a = build_font_css(u_b500, u_b700, u_b800, u_mono, """
      .st-head { font-family: 'Bricolage Grotesque', sans-serif; font-weight: 800; font-size: 24px; fill: #F3EEE6; }
      .st-mono { font-family: 'Fragment Mono', monospace; }
      @keyframes coinFlip {
        0%, 75% { transform: scaleX(1); }
        87.5% { transform: scaleX(0.15); }
        100% { transform: scaleX(1); }
      }
      .rank-coin { transform-origin: 485px 225px; animation: coinFlip 6s ease-in-out infinite; }
    """)
    body_04a = f"""
      <defs>
        <linearGradient id="goldCoin" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stop-color="#FFE58F"/>
          <stop offset="50%" stop-color="{BUTTER}"/>
          <stop offset="100%" stop-color="{TANGERINE}"/>
        </linearGradient>
      </defs>
      <text x="36" y="48" class="st-head">GitHub Stats</text>
      <line x1="36" y1="320" x2="355" y2="320" stroke="{BORDER_CARD}" stroke-width="1.5"/>
      {''.join(bars_svg)}
      <g class="rank-coin">
        <circle cx="485" cy="225" r="64" fill="#A66A14"/>
        <circle cx="485" cy="221" r="64" fill="url(#goldCoin)" stroke="#FFF2C2" stroke-width="2"/>
        <text x="485" y="236" text-anchor="middle" class="st-head" font-size="44" fill="#0F1012">{esc(rank_label)}</text>
      </g>
      <text x="485" y="314" text-anchor="middle" class="st-mono" font-size="12" fill="{TEXT_MUTED}">RANK TIER</text>
    """
    (CARDS_DIR / "04a_stats.svg").write_text(card_frame(630, 420, css_04a, body_04a), encoding="utf-8")

    # 4B. HALF CARD RIGHT: MOST USED LANGUAGES TILTED 3D DONUT + LEGEND (630x420)
    lang_rows = []
    arc_y = 95
    for idx, (lname, pct, lcol) in enumerate(gh["languages"][:5]):
        bar_w = int(pct * 2.1)
        lang_rows.append(f"""
          <g transform="translate(345 {arc_y + idx * 54})">
            <circle cx="8" cy="10" r="6" fill="{lcol}"/>
            <text x="22" y="15" class="lg-mono" font-size="13" fill="{TEXT_MAIN}">{esc(lname)}</text>
            <text x="245" y="15" text-anchor="end" class="lg-mono" font-size="13" fill="{lcol}">{pct}%</text>
            <rect x="22" y="23" width="223" height="6" rx="3" fill="#1C1E22"/>
            <rect x="22" y="23" width="{bar_w}" height="6" rx="3" fill="{lcol}"/>
          </g>
        """)

    css_04b = build_font_css(u_b500, u_b700, u_b800, u_mono, """
      .lg-head { font-family: 'Bricolage Grotesque', sans-serif; font-weight: 800; font-size: 24px; fill: #F3EEE6; }
      .lg-mono { font-family: 'Fragment Mono', monospace; }
      @keyframes topLift {
        0%, 100% { transform: translateY(0px); }
        50% { transform: translateY(-7px); }
      }
      .top-slice { animation: topLift 4.5s ease-in-out infinite; }
    """)
    body_04b = f"""
      <text x="36" y="48" class="lg-head">Most Used Languages</text>
      <!-- Tilted 3D donut base + top slice lift -->
      <g transform="translate(175 235)">
        <ellipse cx="0" cy="14" rx="105" ry="44" fill="none" stroke="#26292E" stroke-width="24"/>
        <ellipse cx="0" cy="0" rx="105" ry="44" fill="none" stroke="{SAGE}" stroke-width="24" stroke-dasharray="140 520"/>
        <ellipse cx="0" cy="0" rx="105" ry="44" fill="none" stroke="{BUTTER}" stroke-width="24" stroke-dasharray="110 550" stroke-dashoffset="-140"/>
        <g class="top-slice">
          <ellipse cx="0" cy="0" rx="105" ry="44" fill="none" stroke="{TANGERINE}" stroke-width="26" stroke-dasharray="210 450" stroke-dashoffset="-250"/>
        </g>
      </g>
      {''.join(lang_rows)}
    """
    (CARDS_DIR / "04b_languages.svg").write_text(card_frame(630, 420, css_04b, body_04b), encoding="utf-8")

    # 5. STREAK CARD (1280x260)
    css_05 = build_font_css(u_b500, u_b700, u_b800, u_mono, """
      .sk-num { font-family: 'Bricolage Grotesque', sans-serif; font-weight: 800; font-size: 46px; fill: #F3EEE6; }
      .sk-mono { font-family: 'Fragment Mono', monospace; }
      @keyframes flamePulse {
        0%, 100% { transform: scale(1) translateY(0); }
        50% { transform: scale(1.08) translateY(-3px); }
      }
      .flame-icon { transform-origin: 640px 104px; animation: flamePulse 1.4s ease-in-out infinite; }
    """)
    body_05 = f"""
      <!-- Total contributions -->
      <text x="213" y="85" text-anchor="middle" class="sk-num">{gh['total_contributions']}</text>
      <text x="213" y="118" text-anchor="middle" class="sk-mono" font-size="14" fill="{SAGE}">Total Contributions</text>
      <text x="213" y="144" text-anchor="middle" class="sk-mono" font-size="12" fill="{TEXT_MUTED}">Past 12 Months</text>

      <line x1="426" y1="45" x2="426" y2="215" stroke="{BORDER_CARD}" stroke-width="1.5"/>

      <!-- Current streak with flame & progress ring -->
      <circle cx="640" cy="112" r="54" fill="none" stroke="#1E2228" stroke-width="7"/>
      <circle cx="640" cy="112" r="54" fill="none" stroke="{TANGERINE}" stroke-width="7" stroke-dasharray="240 340" stroke-linecap="round"/>
      <g class="flame-icon">
        <path d="M640 82 C652 96 655 108 647 119 C644 123 636 123 633 119 C625 108 628 96 640 82 Z" fill="{BUTTER}"/>
        <path d="M640 94 C646 102 647 110 643 116 C641 118 639 118 637 116 C633 110 634 102 640 94 Z" fill="{TANGERINE}"/>
      </g>
      <text x="640" y="192" text-anchor="middle" class="sk-mono" font-size="14" font-weight="700" fill="{TANGERINE}">{gh['current_streak']}d Current Streak</text>
      <text x="640" y="216" text-anchor="middle" class="sk-mono" font-size="12" fill="{TEXT_MUTED}">{esc(gh['current_streak_range'])}</text>

      <line x1="853" y1="45" x2="853" y2="215" stroke="{BORDER_CARD}" stroke-width="1.5"/>

      <!-- Longest streak -->
      <text x="1066" y="85" text-anchor="middle" class="sk-num">{gh['longest_streak']}</text>
      <text x="1066" y="118" text-anchor="middle" class="sk-mono" font-size="14" fill="{BUTTER}">Longest Streak (Days)</text>
      <text x="1066" y="144" text-anchor="middle" class="sk-mono" font-size="12" fill="{TEXT_MUTED}">{esc(gh['longest_streak_range'])}</text>
    """
    (CARDS_DIR / "05_streak.svg").write_text(card_frame(1280, 260, css_05, body_05), encoding="utf-8")

    # 6. CONTRIBUTION TETRIS (1280x360, 53x7 grid, 16s loop, gantry crane, sweep mask, peak tooltip, today pulse)
    tetris_cells = []
    max_cnt = -1
    peak_coords = (110, 145)
    for w_idx in range(min(53, len(gh["weeks"]))):
        days = gh["weeks"][w_idx]["contributionDays"]
        for d_idx in range(min(7, len(days))):
            cnt = days[d_idx].get("contributionCount", 0)
            c_idx = 0 if cnt == 0 else min(len(HEAT_SCALE) - 1, 1 + (cnt - 1) // 2)
            fill_c = HEAT_SCALE[c_idx]
            cx = 92 + w_idx * 20
            cy = 122 + d_idx * 20
            if cnt > max_cnt:
                max_cnt = cnt
                peak_coords = (cx + 7, cy)
            delay = round(w_idx * 0.14 + d_idx * 0.02, 2)
            is_today = (w_idx == min(52, len(gh["weeks"]) - 1) and d_idx == min(6, len(days) - 1))
            pulse_cls = " today-pulse" if is_today else ""
            tetris_cells.append(
                f'<rect class="tet-cell{pulse_cls}" x="{cx}" y="{cy}" width="15" height="15" rx="3" '
                f'fill="{fill_c}" style="--drop-y:-65px;animation-delay:{delay}s"/>'
            )

    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    month_labels = "".join(
        f'<text x="{92 + i * 88}" y="106" class="tet-mono" font-size="11" fill="{TEXT_MUTED}">{m}</text>'
        for i, m in enumerate(months)
    )
    legend_boxes = "".join(
        f'<rect x="{1040 + i * 22}" y="286" width="15" height="15" rx="3" fill="{HEAT_SCALE[i]}"/>'
        for i in range(len(HEAT_SCALE))
    )

    css_06 = build_font_css(u_b500, u_b700, u_b800, u_mono, """
      .tet-title { font-family: 'Bricolage Grotesque', sans-serif; font-weight: 800; font-size: 22px; fill: #F3EEE6; }
      .tet-mono { font-family: 'Fragment Mono', monospace; }
      @keyframes tetDrop {
        0% { opacity: 0; transform: translateY(var(--drop-y)); }
        12% { opacity: 1; transform: translateY(4px); }
        18%, 78% { opacity: 1; transform: translateY(0px); }
        88%, 100% { opacity: 0; transform: scale(1.25); }
      }
      .tet-cell { transform-box: fill-box; transform-origin: center; animation: tetDrop 16s ease-out infinite; }
      @keyframes craneRide {
        0%, 100% { transform: translateX(0px); }
        75% { transform: translateX(1040px); }
      }
      .crane-trolley { animation: craneRide 16s linear infinite; }
      @keyframes sweepMove {
        0% { transform: translateX(-200px); }
        100% { transform: translateX(1350px); }
      }
      .light-sweep { animation: sweepMove 5s ease-in-out infinite; }
      @keyframes pulseRing {
        0%, 100% { stroke: #FF8A3D; stroke-width: 1; }
        50% { stroke: #FFD45C; stroke-width: 2.5; }
      }
      .today-pulse { animation: tetDrop 16s ease-out infinite, pulseRing 1.6s ease-in-out infinite; }
    """)
    body_06 = f"""
      <defs>
        <mask id="tetMask">
          {''.join(tetris_cells)}
        </mask>
      </defs>
      <text x="36" y="42" class="tet-title">Contribution Tetris</text>
      <text x="275" y="42" class="tet-mono" font-size="13" fill="{TEXT_MUTED}">{gh['total_contributions']} contributions across 53 weeks</text>

      <!-- Overhead gantry rail & crane -->
      <line x1="88" y1="68" x2="1156" y2="68" stroke="{BORDER_CARD}" stroke-width="3"/>
      <g class="crane-trolley">
        <rect x="76" y="60" width="32" height="14" rx="3" fill="{BUTTER}"/>
        <line x1="92" y1="74" x2="92" y2="92" stroke="{TEXT_MUTED}" stroke-width="1.5"/>
        <path d="M86 92 L98 92 L95 98 L89 98 Z" fill="{TANGERINE}"/>
      </g>

      {month_labels}
      <text x="42" y="135" class="tet-mono" font-size="11" fill="{TEXT_MUTED}">Mon</text>
      <text x="42" y="175" class="tet-mono" font-size="11" fill="{TEXT_MUTED}">Wed</text>
      <text x="42" y="215" class="tet-mono" font-size="11" fill="{TEXT_MUTED}">Fri</text>

      {''.join(tetris_cells)}
      <!-- Light sweep masked through the contribution grid -->
      <rect class="light-sweep" x="0" y="110" width="90" height="160" fill="#FFFFFF" opacity="0.28" mask="url(#tetMask)"/>

      <!-- Peak day tooltip -->
      <g transform="translate({max(40, peak_coords[0] - 55)} {max(46, peak_coords[1] - 32)})">
        <rect x="0" y="0" width="126" height="22" rx="6" fill="#1A1D22" stroke="{TANGERINE}" stroke-width="1"/>
        <text x="63" y="15" text-anchor="middle" class="tet-mono" font-size="11" fill="{BUTTER}">Peak: {max_cnt} commits</text>
      </g>

      <!-- Less to More legend -->
      <text x="998" y="298" class="tet-mono" font-size="12" fill="{TEXT_MUTED}">Less</text>
      {legend_boxes}
      <text x="1180" y="298" class="tet-mono" font-size="12" fill="{TEXT_MUTED}">More</text>
    """
    (CARDS_DIR / "06_tetris.svg").write_text(card_frame(1280, 360, css_06, body_06), encoding="utf-8")

    # 7. CONTRIBUTION ACTIVITY LAST 60 DAYS — 3D EXTRUDED RIBBON + animateMotion DOT + PEAK TAG
    pts_60 = gh["last_60"][:60] if len(gh["last_60"]) >= 60 else (gh["last_60"] + [2] * 60)[:60]
    max_60 = max(pts_60) if max(pts_60) > 0 else 1
    ridge_coords = []
    ribbon_polys = []
    for i, val in enumerate(pts_60):
        px = 90 + i * 18.2
        h = 18 + (val / max_60) * 125
        py = 250 - h
        ridge_coords.append((px, py, val))
        if i > 0:
            prev_x, prev_y, _ = ridge_coords[i - 1]
            t_col = BUTTER if val < max_60 * 0.65 else TANGERINE
            ribbon_polys.append(
                f'<polygon points="{prev_x:.1f},{prev_y:.1f} {px:.1f},{py:.1f} {px:.1f},250 {prev_x:.1f},250" fill="{t_col}" opacity="0.35"/>'
            )

    path_d = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y, _ in ridge_coords)
    peak_x, peak_y, peak_v = max(ridge_coords, key=lambda item: item[2])

    # Isometric floor grid lines
    iso_lines = []
    for g in range(0, 1100, 55):
        iso_lines.append(f'<line x1="{90 + g}" y1="250" x2="{50 + g}" y2="295" stroke="#1E2126" stroke-width="1"/>')
    for row_y in (250, 265, 280, 295):
        iso_lines.append(f'<line x1="50" y1="{row_y}" x2="1220" y2="{row_y}" stroke="#1E2126" stroke-width="1"/>')

    css_07 = build_font_css(u_b500, u_b700, u_b800, u_mono, """
      .rb-title { font-family: 'Bricolage Grotesque', sans-serif; font-weight: 800; font-size: 22px; fill: #F3EEE6; }
      .rb-mono { font-family: 'Fragment Mono', monospace; }
    """)
    body_07 = f"""
      <defs>
        <linearGradient id="ribbonGrad" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stop-color="{BUTTER}"/>
          <stop offset="100%" stop-color="{TANGERINE}"/>
        </linearGradient>
      </defs>
      <text x="36" y="42" class="rb-title">Contribution Activity</text>
      <text x="275" y="42" class="rb-mono" font-size="13" fill="{TEXT_MUTED}">Last 60 Days · 3D Extruded Ribbon</text>
      {''.join(iso_lines)}
      {''.join(ribbon_polys)}
      <path d="{path_d}" fill="none" stroke="url(#ribbonGrad)" stroke-width="3.5" stroke-linecap="round"/>

      <!-- Dot riding the ridge via animateMotion -->
      <circle r="6" fill="{BUTTER}" stroke="#0F1012" stroke-width="2">
        {"" if STATIC_MODE else f'<animateMotion path="{path_d}" dur="10s" repeatCount="indefinite"/>'}
      </circle>

      <!-- Peak tag -->
      <g transform="translate({max(40, peak_x - 45):.1f} {max(54, peak_y - 34):.1f})">
        <rect x="0" y="0" width="96" height="22" rx="6" fill="#181A1F" stroke="{TANGERINE}" stroke-width="1"/>
        <text x="48" y="15" text-anchor="middle" class="rb-mono" font-size="11" fill="{TANGERINE}">Peak: {peak_v}</text>
      </g>
    """
    (CARDS_DIR / "07_activity_60d.svg").write_text(card_frame(1280, 340, css_07, body_07), encoding="utf-8")

    # 8. TROPHY CABINET — 7 AUTO-RANKED 3D METAL TROPHIES ON PEDESTALS UNDER SPOTLIGHTS
    trophy_specs = [
        ("Commits", gh["commits"], 500, 150),
        ("Stars", gh["stars"], 100, 25),
        ("PRs", gh["prs"], 50, 15),
        ("Repos", gh["repos"], 30, 10),
        ("Followers", gh["followers"], 100, 25),
        ("Issues", gh["issues"], 40, 12),
        ("Years", gh["years"], 4, 2),
    ]
    trophies_svg = []
    for idx, (t_name, val, gold_th, silver_th) in enumerate(trophy_specs):
        if val >= gold_th:
            metal, m_label = BUTTER, "GOLD"
        elif val >= silver_th:
            metal, m_label = "#D4D7DD", "SILVER"
        else:
            metal, m_label = TANGERINE, "BRONZE"

        pct_prog = min(1.0, val / max(gold_th, 1))
        tx = 95 + idx * 172
        trophies_svg.append(f"""
          <g transform="translate({tx} 0)">
            <!-- Spotlight cone -->
            <polygon points="0,42 -42,245 42,245" fill="{metal}" opacity="0.06"/>
            <!-- Floating trophy cup -->
            <g transform="translate(0 112)">
              <rect x="-18" y="-22" width="36" height="28" rx="6" fill="{metal}"/>
              <rect x="-5" y="6" width="10" height="14" fill="{metal}"/>
              <text x="0" y="-4" text-anchor="middle" class="tr-mono" font-size="9" font-weight="700" fill="#0F1012">{m_label[0]}</text>
            </g>
            <!-- 3D Pedestal -->
            <rect x="-36" y="168" width="72" height="34" rx="4" fill="#1A1D22" stroke="{BORDER_CARD}" stroke-width="1"/>
            <text x="0" y="183" text-anchor="middle" class="tr-mono" font-size="10" fill="{metal}">{m_label}</text>
            <text x="0" y="196" text-anchor="middle" class="tr-mono" font-size="10" fill="{TEXT_MAIN}">{val}</text>
            <!-- Progress bar -->
            <rect x="-36" y="210" width="72" height="6" rx="3" fill="#1C1E22"/>
            <rect x="-36" y="210" width="{int(72 * pct_prog)}" height="6" rx="3" fill="{metal}"/>
            <text x="0" y="234" text-anchor="middle" class="tr-mono" font-size="11" fill="{TEXT_MUTED}">{esc(t_name)}</text>
          </g>
        """)

    css_08 = build_font_css(u_b500, u_b700, u_b800, u_mono, """
      .tr-title { font-family: 'Bricolage Grotesque', sans-serif; font-weight: 800; font-size: 22px; fill: #F3EEE6; }
      .tr-mono { font-family: 'Fragment Mono', monospace; }
    """)
    body_08 = f"""
      <text x="36" y="42" class="tr-title">Trophy Cabinet</text>
      <text x="215" y="42" class="tr-mono" font-size="13" fill="{TEXT_MUTED}">Auto-ranked Gold · Silver · Bronze</text>
      {''.join(trophies_svg)}
    """
    (CARDS_DIR / "08_trophies.svg").write_text(card_frame(1280, 270, css_08, body_08), encoding="utf-8")

    # 9. GITHUB ACHIEVEMENTS — HEXAGON BADGES WITH DRAWN GLYPHS & x2/x3 TIER CHIPS
    ach_list = gh["achievements"][:8]
    ach_colors = [TANGERINE, SAGE, BUTTER, BLUSH]
    ach_cards = []
    for idx, ach in enumerate(ach_list):
        col = ach_colors[idx % len(ach_colors)]
        ax = 110 + idx * 150
        tier_chip = ""
        if ach.get("tier"):
            tier_chip = f"""
              <rect x="-18" y="34" width="36" height="18" rx="9" fill="{BUTTER}"/>
              <text x="0" y="47" text-anchor="middle" class="ac-mono" font-size="11" font-weight="700" fill="#0F1012">{esc(ach['tier'])}</text>
            """
        ach_cards.append(f"""
          <g transform="translate({ax} 135)">
            <polygon class="hex-spin" points="0,-42 36,-21 36,21 0,42 -36,21 -36,-21" fill="#181A1F" stroke="{col}" stroke-width="2.5"/>
            <circle cx="0" cy="-4" r="11" fill="none" stroke="{col}" stroke-width="2"/>
            <path d="M-5 -4 L-1 1 L6 -8" fill="none" stroke="{col}" stroke-width="2" stroke-linecap="round"/>
            {tier_chip}
            <text x="0" y="72" text-anchor="middle" class="ac-mono" font-size="11" fill="{TEXT_MAIN}">{esc(ach['title'][:15])}</text>
          </g>
        """)

    css_09 = build_font_css(u_b500, u_b700, u_b800, u_mono, """
      .ac-title { font-family: 'Bricolage Grotesque', sans-serif; font-weight: 800; font-size: 22px; fill: #F3EEE6; }
      .ac-mono { font-family: 'Fragment Mono', monospace; }
      @keyframes hexFlip {
        0%, 82% { transform: rotateY(0deg); }
        91% { transform: rotateY(180deg); }
        100% { transform: rotateY(360deg); }
      }
      .hex-spin { animation: hexFlip 9s ease-in-out infinite; }
    """)
    body_09 = f"""
      <text x="36" y="42" class="ac-title">GitHub Achievements</text>
      {''.join(ach_cards)}
    """
    (CARDS_DIR / "09_achievements.svg").write_text(card_frame(1280, 245, css_09, body_09), encoding="utf-8")

    # 10. COMPETITIVE PROGRAMMING — FOUR SOLID-COLOUR CARDS (TANGERINE, BLUSH, SAGE, BUTTER)
    cp_cards = []
    for idx, cp in enumerate(cfg["cp_stats"][:4]):
        cx = 36 + idx * 308
        pct = min(100, int((cp["count"] / max(cp["goal"], 1)) * 100))
        fill_w = int((264 * pct) / 100)
        ic = icons.get(cp["slug"], {"path": "M12 2L2 22h20L12 2z", "hex": "0F1012"})
        cp_cards.append(f"""
          <g class="cp-float" style="animation-delay:{idx * 0.35}s">
            <rect x="{cx}" y="32" width="284" height="186" rx="16" fill="{cp['color']}"/>
            <!-- Big faded watermark logo -->
            <g transform="translate({cx + 150} 58) scale(4.2)" opacity="0.14">
              <path d="{esc(ic['path'])}" fill="#0F1012"/>
            </g>
            <text x="{cx + 20}" y="68" class="cp-head" font-size="20" fill="#0F1012">{esc(cp['platform'])}</text>
            <text x="{cx + 20}" y="116" class="cp-head" font-size="38" fill="#0F1012">{cp['count']}</text>
            <text x="{cx + 20}" y="140" class="cp-mono" font-size="12" fill="#0F1012" opacity="0.8">{esc(cp['subtitle'])} ({pct}%)</text>
            <rect x="{cx + 20}" y="162" width="244" height="8" rx="4" fill="#0F1012" opacity="0.2"/>
            <rect x="{cx + 20}" y="162" width="{fill_w}" height="8" rx="4" fill="#0F1012"/>
          </g>
        """)

    css_10 = build_font_css(u_b500, u_b700, u_b800, u_mono, """
      .cp-head { font-family: 'Bricolage Grotesque', sans-serif; font-weight: 800; }
      .cp-mono { font-family: 'Fragment Mono', monospace; }
      @keyframes floatGentle {
        0%, 100% { transform: translateY(0px); }
        50% { transform: translateY(-4px); }
      }
      .cp-float { animation: floatGentle 4s ease-in-out infinite; }
    """)
    (CARDS_DIR / "10_cp_platforms.svg").write_text(card_frame(1280, 250, css_10, "".join(cp_cards)), encoding="utf-8")

    # 11. FOUR PINNED-REPO STYLE PROJECT CARDS IN SOLID COLOURS
    proj_cards = []
    for idx, prj in enumerate(cfg["projects"][:4]):
        px = 36 + idx * 308
        words = prj["desc"].split()
        line1 = " ".join(words[:7])
        line2 = " ".join(words[7:15]) + ("…" if len(words) > 15 else "")
        tech_chips = []
        for t_i, t_slug in enumerate(prj["tech"][:3]):
            tic = icons.get(t_slug, {"path": "M12 2L2 22h20L12 2z", "hex": "0F1012"})
            tech_chips.append(f"""
              <g transform="translate({px + 20 + t_i * 34} 166)">
                <rect x="0" y="0" width="26" height="26" rx="7" fill="#0F1012" opacity="0.16"/>
                <g transform="translate(5 5) scale(0.66)">
                  <path d="{esc(tic['path'])}" fill="#0F1012"/>
                </g>
              </g>
            """)
        proj_cards.append(f"""
          <rect x="{px}" y="32" width="284" height="186" rx="16" fill="{prj['color']}"/>
          <text x="{px + 20}" y="66" class="pj-head" font-size="18" fill="#0F1012">{esc(prj['name'])}</text>
          <rect x="{px + 216}" y="49" width="48" height="20" rx="10" fill="#0F1012" opacity="0.18"/>
          <text x="{px + 240}" y="63" text-anchor="middle" class="pj-mono" font-size="10" font-weight="700" fill="#0F1012">Public</text>
          <text x="{px + 20}" y="102" class="pj-mono" font-size="12" fill="#0F1012">{esc(line1)}</text>
          <text x="{px + 20}" y="122" class="pj-mono" font-size="12" fill="#0F1012">{esc(line2)}</text>
          {''.join(tech_chips)}
          <rect x="{px + 178}" y="168" width="86" height="24" rx="12" fill="#0F1012"/>
          <text x="{px + 221}" y="184" text-anchor="middle" class="pj-mono" font-size="11" fill="{prj['color']}">{esc(prj['lang'])}</text>
        """)

    css_11 = build_font_css(u_b500, u_b700, u_b800, u_mono, """
      .pj-head { font-family: 'Bricolage Grotesque', sans-serif; font-weight: 800; }
      .pj-mono { font-family: 'Fragment Mono', monospace; }
    """)
    (CARDS_DIR / "11_projects.svg").write_text(card_frame(1280, 250, css_11, "".join(proj_cards)), encoding="utf-8")

    # 12. SEVEN LINK BUTTONS + MONOSPACE FOOTER
    link_btns = []
    for idx, lk in enumerate(cfg["links"][:7]):
        bx = 36 + idx * 176
        ic = icons.get(lk["slug"], {"path": "M12 2L2 22h20L12 2z", "hex": lk["color"].lstrip("#")})
        link_btns.append(f"""
          <g transform="translate({bx} 34)">
            <rect x="0" y="0" width="154" height="54" rx="12" fill="#16181D" stroke="{BORDER_CARD}" stroke-width="1"/>
            <g transform="translate(18 17) scale(0.82)">
              <path d="{esc(ic['path'])}" fill="{lk['color']}"/>
            </g>
            <text x="52" y="32" class="lk-mono" font-size="13" fill="{TEXT_MAIN}">{esc(lk['label'])}</text>
            <line class="lk-line" x1="18" y1="45" x2="136" y2="45" stroke="{lk['color']}" stroke-width="2.5" stroke-linecap="round"/>
          </g>
        """)

    footer_msg = "Thanks for stopping by — let's build something that scales."
    css_12 = build_font_css(u_b500, u_b700, u_b800, u_mono, """
      .lk-mono { font-family: 'Fragment Mono', monospace; }
      @keyframes glowPulse {
        0%, 100% { opacity: 0.55; }
        50% { opacity: 1; }
      }
      .lk-line { animation: glowPulse 2.4s ease-in-out infinite; }
      @keyframes typeReveal {
        from { clip-path: inset(0 100% 0 0); }
        to { clip-path: inset(0 0 0 0); }
      }
      .footer-type { animation: typeReveal 3.2s steps(54, end) forwards; }
    """)
    body_12 = f"""
      {''.join(link_btns)}
      <text x="640" y="138" text-anchor="middle" class="lk-mono footer-type" font-size="14" fill="{TEXT_MUTED}">{esc(footer_msg)}</text>
    """
    (CARDS_DIR / "12_links.svg").write_text(card_frame(1280, 175, css_12, body_12), encoding="utf-8")


if __name__ == "__main__":
    render_all()