#!/usr/bin/env python3
"""
Ενημερώνει το data/feeds.json με:
  • immaf  — επίσημα νέα της IMMAF (Παγκόσμια Ομοσπονδία MMA)
  • greece — νέα, events και αποτελέσματα MMA στην Ελλάδα

Πηγή: δημόσια RSS feeds του Google News (το immaf.org μπλοκάρει άμεση ανάγνωση).
Μόνο standard library — τρέχει με `python scripts/update_feeds.py`.
Το τρέχει αυτόματα το .github/workflows/deploy.yml κάθε 6 ώρες.
"""
import json, re, sys, html, datetime as dt
import urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "feeds.json"
UA = "Mozilla/5.0 (compatible; site-feed-updater/1.0)"

FEEDS = {
    "immaf": {
        "q": "site:immaf.org when:120d",
        "hl": "en-US", "gl": "US",
        "limit": 9,
        "block_sources": [],
        "require": [],
    },
    "greece": {
        "q": '(MMA OR ΜΜΑ OR "μικτών πολεμικών τεχνών") '
             '(Πανελλήνιο OR πρωτάθλημα OR gala OR "Cage Survivor" OR Ομοσπονδία OR αγώνες OR αθλητές OR μετάλλιο) '
             '-Τραμπ -Γουάιτ when:120d',
        "hl": "el", "gl": "GR",
        "limit": 12,
        # πηγές που φέρνουν ξένα / άσχετα αποτελέσματα στα ελληνικά
        "block_sources": ["vietnam.vn", "pcmag", "philenews"],
        # τουλάχιστον μία λέξη-κλειδί MMA στον τίτλο
        "require": ["mma", "μμα", "μικτ", "cage", "pankration", "παγκράτ"],
        # θέματα εκτός Ελλάδας / εκτός αθλητικής επικαιρότητας
        "exclude_title": ["ιαπωνία", "τεχνητή νοημοσύνη", "ρομπότ", "βιετνάμ"],
    },
}


def fetch(q, hl, gl):
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(q)
           + f"&hl={hl}&gl={gl}&ceid={gl}:{hl.split('-')[0]}")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return ET.fromstring(r.read())


def clean_title(title, source):
    # Το Google News προσθέτει " - Πηγή" στο τέλος του τίτλου
    if source and title.endswith(" - " + source):
        title = title[: -(len(source) + 3)]
    return html.unescape(re.sub(r"\s+", " ", title)).strip()


def build(cfg):
    root = fetch(cfg["q"], cfg["hl"], cfg["gl"])
    seen, items = set(), []
    for it in root.iter("item"):
        src_el = it.find("source")
        source = (src_el.text or "").strip() if src_el is not None else ""
        source_url = src_el.get("url", "") if src_el is not None else ""
        title = clean_title(it.findtext("title", ""), source)
        if not title:
            continue
        low = (title + " " + source + " " + source_url).lower()
        if any(b in low for b in cfg["block_sources"]):
            continue
        if cfg["require"] and not any(k in title.lower() for k in cfg["require"]):
            continue
        if any(k in title.lower() for k in cfg.get("exclude_title", [])):
            continue
        key = re.sub(r"\W+", "", title.lower())[:60]
        if key in seen:
            continue
        seen.add(key)
        try:
            date = parsedate_to_datetime(it.findtext("pubDate")).astimezone(dt.timezone.utc)
        except Exception:
            continue
        items.append({
            "title": title,
            "url": it.findtext("link", ""),
            "source": source,
            "date": date.strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
    items.sort(key=lambda x: x["date"], reverse=True)
    return items[: cfg["limit"]]


def main():
    previous = {}
    if OUT.exists():
        try:
            previous = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:
            pass
    data = {"updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    ok = False
    for name, cfg in FEEDS.items():
        try:
            data[name] = build(cfg)
            ok = ok or bool(data[name])
            print(f"{name}: {len(data[name])} άρθρα")
        except Exception as e:  # κρατάμε τα προηγούμενα αν αποτύχει η λήψη
            data[name] = previous.get(name, [])
            print(f"{name}: σφάλμα ({e}) — κρατήθηκαν τα προηγούμενα", file=sys.stderr)
    if not ok:
        sys.exit("Καμία ροή δεν ενημερώθηκε — το αρχείο δεν άλλαξε.")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Αποθηκεύτηκε:", OUT)


if __name__ == "__main__":
    main()
