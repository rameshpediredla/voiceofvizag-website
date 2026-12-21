#!/usr/bin/env python3
"""Pull the latest episodes from the Real Talks with Rammy YouTube channel
and merge them into videos.json (newest first).

YouTube's public RSS feed only returns the latest 15 uploads, so this script
*adds* to videos.json instead of replacing it. Every video ever published
stays on the site. Uses only the Python standard library and needs no API key.

Each video gets a "type": "episode" (codes like RTR01) or "short" (codes like
RTRSH01, or #shorts / #TeluguShorts in the title). The site shows them in
separate sections.

Fields you add by hand to an episode in videos.json (for example "thumb",
"topic" or "guest") are kept on later runs.
"""
import json
import pathlib
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

CHANNEL_ID = "UCDgR6amVxzzv7BtNG8aNd8w"
FEED = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
OUT = pathlib.Path(__file__).resolve().parent.parent / "videos.json"
NS = {"a": "http://www.w3.org/2005/Atom",
      "yt": "http://www.youtube.com/xml/schemas/2015",
      "media": "http://search.yahoo.com/mrss/"}
UA = {"User-Agent": "Mozilla/5.0 (voiceofvizag.com episode updater)"}
# Parts of a title that describe the show rather than the episode
SHOW_BITS = re.compile(r"^(real talks with rammy|telugu podcast|podcast)$", re.I)
CODE = re.compile(r"^RTR\s?(SH)?\s?\d+$", re.I)
SHORT_TAG = re.compile(r"#\w*shorts\b", re.I)
MANUAL = ("thumb", "topic", "guest", "code", "hidden", "type")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def is_short(video_id):
    """youtube.com/shorts/<id> answers 200 for a Short and redirects for a normal video."""
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(f"https://www.youtube.com/shorts/{video_id}", headers=UA, method="HEAD")
    try:
        return opener.open(req, timeout=20).status == 200
    except urllib.error.HTTPError:
        return False
    except Exception:
        return False


def parse_title(title):
    parts = [re.sub(r"\s*#\S+", "", p).strip() for p in title.split("|")]
    parts = [p for p in parts if p]
    code = next((p.upper().replace(" ", "") for p in parts if CODE.match(p)), "")
    rest = [p for p in parts if not CODE.match(p) and not SHOW_BITS.match(p)]
    topic = rest[0] if rest else title
    guest = rest[1] if len(rest) > 1 else ""
    return topic, guest, code


def classify(title, description, code, video_id=None):
    """Return "short" or "episode". Naming comes first, YouTube's own answer last."""
    if code.upper().startswith("RTRSH") or SHORT_TAG.search(title) or SHORT_TAG.search(description[:300]):
        return "short"
    if CODE.match(code or ""):
        return "episode"
    return "short" if video_id and is_short(video_id) else "episode"


def fetch_feed():
    req = urllib.request.Request(FEED, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        root = ET.fromstring(r.read())
    items = []
    for e in root.findall("a:entry", NS):
        vid = e.findtext("yt:videoId", namespaces=NS)
        title = e.findtext("a:title", namespaces=NS) or ""
        group = e.find("media:group", NS)
        desc = group.findtext("media:description", default="", namespaces=NS) if group is not None else ""
        items.append({"id": vid, "title": title, "published": e.findtext("a:published", namespaces=NS),
                      "description": desc.strip()})
    return items


def main():
    existing = json.loads(OUT.read_text()) if OUT.exists() else []
    by_id = {v["id"]: v for v in existing}
    try:
        feed = fetch_feed()
    except Exception as err:  # keep the site working if YouTube is unreachable
        print(f"Could not read the YouTube feed: {err}", file=sys.stderr)
        return 0

    added = 0
    for item in feed:
        old = by_id.get(item["id"])
        if old is None:
            added += 1
        topic, guest, code = parse_title(item["title"])
        kind = (old or {}).get("_auto_type") if old and old.get("title") == item["title"] else None
        kind = kind or classify(item["title"], item["description"], code, item["id"])
        merged = {**item, "topic": topic, "guest": guest, "code": code, "type": kind}
        if old:
            for k in MANUAL:  # hand-edited fields win
                if k in old and old.get(f"_auto_{k}") != old[k]:
                    merged[k] = old[k]
        for k, val in (("topic", topic), ("guest", guest), ("code", code), ("type", kind)):
            merged[f"_auto_{k}"] = val
        by_id[item["id"]] = merged

    # Older videos that have dropped out of the feed still get a type.
    for v in by_id.values():
        if "type" not in v:
            topic, guest, code = parse_title(v.get("title", ""))
            v.setdefault("code", code)
            v["type"] = v["_auto_type"] = classify(v.get("title", ""), v.get("description", ""), v.get("code") or code)

    videos = sorted(by_id.values(), key=lambda v: v["published"], reverse=True)
    OUT.write_text(json.dumps(videos, ensure_ascii=False, indent=2) + "\n")
    n_short = sum(v.get("type") == "short" for v in videos)
    print(f"{len(videos) - n_short} episodes and {n_short} shorts in videos.json ({added} new)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
