#!/usr/bin/env python3
"""Build the Rural Housing Research Library concept into _site/.

Reads one data file (src/data/publications.json), renders the page templates in
src/templates, copies the stylesheet and scripts from src/static, copies the
self-hosted fonts and search library from node_modules, and writes a small
search index for the in-browser search.

    npm ci && pip install -r requirements.txt && python build.py
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
OUT = ROOT / "_site"
NODE = ROOT / "node_modules"

# Where the site lives once published. Only the 404 page needs it, because
# GitHub Pages serves that page at any missing address.
SITE_BASE = os.environ.get("SITE_BASE", "/hac-research-library/")
REPO_URL = "https://github.com/Sirocco-Labs/hac-research-library"
CONTACT_EMAIL = "hello@siroccolabs.com"
HAC = "https://ruralhome.org"
LARGE_FILE_KB = 5 * 1024  # warn before downloads of 5 MB or more
PER_PAGE = 12

VENDOR = {
    "assets/fonts/oswald-latin-wght-normal.woff2": "@fontsource-variable/oswald/files/oswald-latin-wght-normal.woff2",
    "assets/fonts/montserrat-latin-wght-normal.woff2": "@fontsource-variable/montserrat/files/montserrat-latin-wght-normal.woff2",
    "assets/fonts/montserrat-latin-wght-italic.woff2": "@fontsource-variable/montserrat/files/montserrat-latin-wght-italic.woff2",
    "assets/fonts/LICENSE-Oswald.txt": "@fontsource-variable/oswald/LICENSE",
    "assets/fonts/LICENSE-Montserrat.txt": "@fontsource-variable/montserrat/LICENSE",
    "assets/js/vendor/minisearch.js": "minisearch/dist/umd/index.js",
    "assets/js/vendor/LICENSE-MiniSearch.txt": "minisearch/LICENSE.txt",
}

NAV = [
    ("library", "Library", "library/"),
    ("topics", "Topics", "topics/"),
    ("try", "Try it", "try-it/"),
    ("accessibility", "Accessibility", "accessibility/"),
    ("about", "About", "about/"),
]
LANGUAGES = {"en": "English", "es": "Español"}
ERAS = {"2020s": "2020 to 2026", "2010s": "2010 to 2019", "2000s": "2000 to 2009"}
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


def slugify(text: str) -> str:
    text = text.lower().replace("’", "").replace("'", "")
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def date_text(iso: str) -> str:
    y, m, d = (int(x) for x in iso.split("-"))
    return f"{MONTHS[m - 1]} {d}, {y}"


def size_text(kb: int) -> str:
    return f"{kb / 1024:.1f} MB" if kb >= 1024 else f"{kb} KB"


def sort_title(title: str) -> str:
    t = title.lower().lstrip("“\"'")
    return re.sub(r"^(a|an|the) ", "", t)


def load():
    data = json.loads((SRC / "data" / "publications.json").read_text(encoding="utf-8"))
    types, topics, auds = data["types"], data["topics"], data["audiences"]
    pubs = sorted(data["publications"], key=lambda p: (p["date"], p["id"]), reverse=True)
    by_id = {p["id"]: p for p in pubs}
    topic_slug = {k: slugify(v) for k, v in topics.items()}
    optional = {"pdf": None, "pdf_kb": None, "pdf_label": None, "lang": "en", "pair": None,
                "es_version": False, "place": None}
    for p in pubs:
        for key, default in optional.items():
            p.setdefault(key, default)
    for p in pubs:
        year = int(p["date"][:4])
        p.update(
            url=f"library/{p['slug']}/",
            hac_url=f"{HAC}/{p['hac_slug']}/",
            pdf_url=HAC + p["pdf"] if p["pdf"] else None,
            year=year,
            era="2020s" if year >= 2020 else "2010s" if year >= 2010 else "2000s",
            date_text=date_text(p["date"]),
            month_day=f"{MONTHS[int(p['date'][5:7]) - 1]} {int(p['date'][8:10])}",
            type_label=types[p["type"]][0],
            topic_list=[{"key": t, "label": topics[t], "slug": topic_slug[t]} for t in p["topics"]],
            topic_text=", ".join(topics[t] for t in p["topics"]),
            aud_text=", ".join(auds[a] for a in p["audiences"]),
            size=size_text(p["pdf_kb"]) if p["pdf_kb"] else "",
            file_chip=f"PDF, {size_text(p['pdf_kb'])}" if p["pdf_kb"] else "",
            large=bool(p["pdf_kb"] and p["pdf_kb"] >= LARGE_FILE_KB),
            sort_title=sort_title(p["title"]),
        )
        p["pair_pub"] = by_id.get(p["pair"]) if p["pair"] else None
    for p in pubs:  # related: most shared topics, then same type, then newest
        scored = []
        for q in pubs:
            if q is p or q is p["pair_pub"]:
                continue
            shared = len(set(p["topics"]) & set(q["topics"]))
            if shared:
                scored.append((shared * 2 + (q["type"] == p["type"]), q["date"], q))
        scored.sort(key=lambda s: (s[0], s[1]), reverse=True)
        p["related"] = [s[2] for s in scored[:3]]
    return types, topics, auds, pubs, topic_slug


def facet_groups(types, topics, auds, pubs):
    def count(fn):
        c = {}
        for p in pubs:
            for v in fn(p):
                c[v] = c.get(v, 0) + 1
        return c
    tc, oc, ac = count(lambda p: [p["type"]]), count(lambda p: p["topics"]), count(lambda p: p["audiences"])
    lc, ec = count(lambda p: [p["lang"]]), count(lambda p: [p["era"]])
    topic_order = sorted(topics, key=lambda k: (-oc.get(k, 0), topics[k]))
    return [
        {"key": "type", "label": "Type", "show": 99,
         "options": [{"value": k, "label": v[1], "count": tc.get(k, 0)} for k, v in types.items()]},
        {"key": "topic", "label": "Topic", "show": 8,
         "options": [{"value": k, "label": topics[k], "count": oc.get(k, 0)} for k in topic_order]},
        {"key": "aud", "label": "Written for", "show": 99,
         "options": [{"value": k, "label": v, "count": ac.get(k, 0)} for k, v in auds.items()]},
        {"key": "era", "label": "Published", "show": 99,
         "options": [{"value": k, "label": v, "count": ec.get(k, 0)} for k, v in ERAS.items()]},
        {"key": "lang", "label": "Language", "show": 99,
         "options": [{"value": k, "label": v, "count": lc.get(k, 0), "lang": k} for k, v in LANGUAGES.items()]},
    ]


def search_index(types, topics, auds, pubs):
    docs = [{
        "id": p["id"], "url": p["url"], "title": p["title"], "summary": p["summary"],
        "type": p["type"], "topics": p["topics"], "aud": p["audiences"], "lang": p["lang"],
        "era": p["era"], "date": p["date"], "dateText": p["date_text"], "file": p["file_chip"],
        "sortTitle": p["sort_title"], "topicText": p["topic_text"], "typeText": types[p["type"]][1],
        "place": p["place"] or "", "year": str(p["year"]),
    } for p in pubs]
    meta = {"types": types, "topics": topics, "audiences": auds, "languages": LANGUAGES, "eras": ERAS}
    return json.dumps({"meta": meta, "docs": docs}, ensure_ascii=False, separators=(",", ":"))


def main() -> int:
    missing = [src for src in VENDOR.values() if not (NODE / src).exists()]
    if missing:
        print("Missing packages. Run `npm ci` first. Not found:\n  " + "\n  ".join(missing), file=sys.stderr)
        return 1
    types, topics, auds, pubs, topic_slug = load()

    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(SRC / "static", OUT / "assets")
    for dest, src in VENDOR.items():
        (OUT / dest).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(NODE / src, OUT / dest)
    (OUT / "search-index.json").write_text(search_index(types, topics, auds, pubs), encoding="utf-8")

    h = hashlib.sha1()
    for f in sorted((SRC / "static").rglob("*")):
        if f.is_file():
            h.update(f.read_bytes())
    h.update((OUT / "search-index.json").read_bytes())

    env = Environment(loader=FileSystemLoader(SRC / "templates"), autoescape=select_autoescape(["html", "svg"]),
                      undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)
    topic_counts = {k: sum(k in p["topics"] for p in pubs) for k in topics}
    by_id = {p["id"]: p for p in pubs}
    years = sorted({p["year"] for p in pubs}, reverse=True)
    common = dict(
        nav=NAV, types=types, topics=topics, auds=auds, topic_slug=topic_slug, topic_counts=topic_counts,
        total=len(pubs), first_year=min(years), last_year=max(years), version=h.hexdigest()[:10],
        email=CONTACT_EMAIL, repo=REPO_URL, per_page=PER_PAGE, by_id=by_id,
        type_counts={k: sum(p["type"] == k for p in pubs) for k in types},
        aud_counts={k: sum(k in p["audiences"] for p in pubs) for k in auds},
    )

    def render(template: str, dest: str, page: str | None, **ctx):
        ctx.setdefault("title", "")
        ctx.setdefault("description", f"Search {len(pubs)} Housing Assistance Council publications on rural "
                                      "housing. A concept by Sirocco Labs, not an official HAC website.")
        depth = dest.count("/")
        root = SITE_BASE if dest == "404.html" else "../" * depth
        html = env.get_template(template).render(root=root, home=root or "./", page=page, **common, **ctx)
        out = OUT / dest
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html, encoding="utf-8")

    render("home.html", "index.html", "home", newest=pubs[:4],
           topic_list=sorted(topics, key=lambda k: (-topic_counts[k], topics[k]))[:10])
    render("library.html", "library/index.html", "library", first=pubs[:PER_PAGE],
           groups=facet_groups(types, topics, auds, pubs))
    render("all.html", "library/all/index.html", "library", years=years,
           by_year={y: [p for p in pubs if p["year"] == y] for y in years})
    for p in pubs:
        render("publication.html", f"library/{p['slug']}/index.html", "library", p=p,
               title=p["title"], description=p["summary"])
    render("topics.html", "topics/index.html", "topics",
           topic_order=sorted(topics, key=lambda k: topics[k]))
    for key, label in topics.items():
        render("topic.html", f"topics/{topic_slug[key]}/index.html", "topics", key=key, label=label,
               items=[p for p in pubs if key in p["topics"]], title=label,
               description=f"HAC publications about {label.lower()}.")
    render("tour.html", "try-it/index.html", "try", title="Try it",
           description="Six short tasks that show what this research library does.")
    render("accessibility.html", "accessibility/index.html", "accessibility", title="Accessibility",
           description="How this concept meets WCAG 2.2 AA, how we tested it and how to report a problem.")
    render("about.html", "about/index.html", "about", title="About this concept",
           description="What this concept is, what is real, and how it would work in WordPress.")
    render("404.html", "404.html", None, title="Page not found", description="This page doesn't exist.")

    pages = sum(1 for _ in OUT.rglob("*.html"))
    print(f"Built {pages} pages for {len(pubs)} publications into {OUT.relative_to(ROOT)}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
