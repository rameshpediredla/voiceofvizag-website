#!/usr/bin/env python3
"""Build the publishable site into _site/.

Search engines and AI crawlers (ChatGPT, Claude, Perplexity) read the raw HTML
and do not run JavaScript, so this script writes everything they need straight
into the HTML:

  * index.html   - latest episode, episode grid and shorts filled in as plain HTML
  * episodes/<slug>/index.html - one page per episode with summary, chapters,
                   guest, related shorts and VideoObject structured data
  * videos.json  - same data plus each episode's page URL (used by the page script)
  * sitemap.xml  - home page plus every episode page
  * 404.html

Runs in the GitHub Action after update_videos.py. Standard library only.
"""
import html
import json
import pathlib
import re
import shutil
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "_site"
SITE = "https://voiceofvizag.com"
SHOW = "Real Talks with Rammy"
HOST = "Ramesh Naidu Pediredla"
YT = "https://www.youtube.com/@RealTalksRammy"
SKIP_COPY = {".git", ".github", "_site", "scripts", "__pycache__"}

PLAY = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5.5v13l11-6.5z"/></svg>'
TIME_RE = re.compile(r"^((?:\d{1,2}:)?\d{1,2}:\d{2})\s+[-–—]?\s*(.+)$")
STOP_RE = re.compile(r"^(follow real talks|connect with|instagram:|linkedin:|facebook:|x:|why telugu podcast|#)", re.I)


def e(s):
    return html.escape(str(s or ""), quote=True)


def slugify(*parts):
    s = "-".join(p for p in parts if p)
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:80].rstrip("-")


def fmt_date(iso):
    try:
        d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return f"{d.day} {d.strftime('%b %Y')}"
    except Exception:
        return ""


def kind(v):
    return v.get("type") or ("short" if re.search(r"RTR\s?SH|#\w*shorts\b", v.get("title", ""), re.I) else "episode")


def thumb(v):
    return v.get("thumb") or f"https://i.ytimg.com/vi/{v['id']}/maxresdefault.jpg"


def abs_url(u):
    return u if u.startswith("http") else f"{SITE}/{u.lstrip('/')}"


def parse_description(desc):
    """Split a YouTube description into chapters and the 'About the episode' paragraphs."""
    chapters, about, links = [], [], {}
    lines = [l.rstrip() for l in (desc or "").replace("\r", "").split("\n")]
    in_about = False
    for raw in lines:
        line = raw.strip()
        m = TIME_RE.match(line)
        if m:
            secs = 0
            for n in m.group(1).split(":"):
                secs = secs * 60 + int(n)
            chapters.append({"t": m.group(1), "s": secs, "label": m.group(2).strip()})
            continue
        low = line.lower()
        lk = re.search(r"https?://(www\.)?linkedin\.com/in/[\w\-%]+/?", line)
        if lk and "connect with" in low and "ramesh" not in lk.group(0):
            links.setdefault("guest_linkedin", lk.group(0))
        if low.startswith("about the episode"):
            in_about = True
            continue
        if not in_about:
            continue
        if STOP_RE.match(line):
            in_about = False
            continue
        if line:
            about.append(line)
    # Fallback: use any non-disclaimer prose if there was no "About the episode" block
    if not about:
        for raw in lines:
            line = raw.strip()
            if not line or TIME_RE.match(line) or STOP_RE.match(line):
                continue
            if line.lower().startswith(("disclaimer", "this video is for educational", "timestamps")):
                continue
            about.append(line)
            if len(about) >= 3:
                break
    return chapters, about, links


def lead_for(v):
    num = re.sub(r"\D", "", v.get("code", "")).lstrip("0")
    ep = f"episode {num} of " if num else "an episode of "
    who = f" talks with {v['guest']}" if v.get("guest") else " hosts the conversation"
    return (f"{v.get('topic') or v['title']} is {ep}{SHOW}, a Telugu podcast in which host "
            f"{HOST} (Rammy){who}. Published {fmt_date(v['published'])}.")


# ---------------------------------------------------------------- homepage pieces
def feature_html(v):
    chapters, _, _ = parse_description(v.get("description"))
    ch = chapters[:4]
    ch_html = ('<ul class="chapters" aria-label="Jump to a moment">' + "".join(
        f'<li><button type="button" data-play="{e(v["id"])}" data-t="{c["s"]}"><time>{e(c["t"])}</time>{e(c["label"])}</button></li>'
        for c in ch) + "</ul>") if ch else '<div style="height:24px"></div>'
    return f'''
    <button class="thumbbtn" type="button" data-play="{e(v['id'])}" aria-label="Play {e(v.get('topic'))}">
      <img src="{e(thumb(v))}" alt="{e(v.get('topic'))}{' with ' + e(v['guest']) if v.get('guest') else ''}" data-fb="{e(v['id'])}" width="1280" height="720">
      <span class="play"><span>{PLAY}</span></span>
    </button>
    <div>
      {f'<span class="code">{e(v["code"])}</span>' if v.get('code') else ''}
      <h3>{e(v.get('topic') or v['title'])}</h3>
      {f'<p class="guest">In conversation with <b>{e(v["guest"])}</b></p>' if v.get('guest') else ''}
      <p class="date">{fmt_date(v['published'])}</p>
      {ch_html}
      <div class="acts2"><button class="btn btn-gold" type="button" data-play="{e(v['id'])}">{PLAY}Watch episode</button><a class="btn btn-line" href="{e(v['url'])}">Show notes &amp; chapters</a></div>
    </div>'''


def card_html(v):
    label = (v.get("topic") or v["title"]) + (f" with {v['guest']}" if v.get("guest") else "")
    return f'''
    <article class="card">
      <button class="th" type="button" data-play="{e(v['id'])}" aria-label="Play {e(label)}"><img src="{e(thumb(v))}" alt="{e(label)}" data-fb="{e(v['id'])}" loading="lazy" width="640" height="360"><span class="play"><span>{PLAY}</span></span></button>
      <div class="bd">
        <div class="row"><b>{e(v.get('code') or 'Episode')}</b><span>{fmt_date(v['published'])}</span></div>
        <h3><a href="{e(v['url'])}">{e(v.get('topic') or v['title'])}</a></h3>
        {f'<span class="g">with {e(v["guest"])}</span>' if v.get('guest') else ''}
        <a class="more" href="{e(v['url'])}">Show notes &amp; chapters →</a>
      </div>
    </article>'''


def short_html(v, ep):
    full = (f'<a class="full" href="{e(ep["url"])}">Full episode{" · " + e(ep["code"]) if ep.get("code") else ""} →</a>' if ep else "")
    return f'''
    <article class="short">
      <button class="sthumb" type="button" data-play="{e(v['id'])}" aria-label="Play short: {e(v.get('topic'))}">
        <img src="{e(v.get('thumb') or f"https://i.ytimg.com/vi/{v['id']}/oardefault.jpg")}" alt="{e(v.get('topic') or v['title'])}" data-fb="{e(v['id'])}" loading="lazy" width="270" height="480">
        {f'<span class="badge">{e(v["code"])}</span>' if v.get('code') else ''}
        <span class="play"><span>{PLAY}</span></span>
      </button>
      <div class="sb">
        <h3>{e(v.get('topic') or v['title'])}</h3>
        {f'<span class="g">with {e(v["guest"])}</span>' if v.get('guest') else ''}
        {full}
      </div>
    </article>'''


def episode_for(short, episodes):
    g = (short.get("guest") or "").strip().lower()
    return next((ep for ep in episodes if g and (ep.get("guest") or "").strip().lower() == g), None)


# ---------------------------------------------------------------- episode page
EP_CSS = """
:root{--bg:#0A0807;--panel:#14100D;--panel-2:#1C1612;--line:#2B231C;--cream:#EFE7D8;--muted:#A89C8B;--gold:#F2B533;
--display:"Oswald","Arial Narrow",Impact,sans-serif;--script:"Mr Dafoe",cursive;--sans:"DM Sans",system-ui,-apple-system,"Segoe UI",sans-serif}
*{box-sizing:border-box;margin:0;padding:0;min-width:0}
body{background:var(--bg);color:var(--cream);font:16.5px/1.65 var(--sans);-webkit-font-smoothing:antialiased;overflow-x:clip}
a{color:inherit}img{display:block;max-width:100%}
.wrap{max-width:1100px;margin:0 auto;padding:0 28px}
:focus-visible{outline:2px solid var(--gold);outline-offset:3px;border-radius:6px}
.top{border-bottom:1px solid var(--line);background:rgba(10,8,7,.92);position:sticky;top:0;z-index:5;backdrop-filter:blur(12px)}
.top .wrap{display:flex;align-items:center;justify-content:space-between;height:68px;gap:16px}
.brand{display:flex;align-items:center;gap:12px;text-decoration:none}
.brand img{width:46px;height:auto}
.brand b{font-family:var(--display);font-weight:700;font-size:18px;letter-spacing:.04em;text-transform:uppercase;white-space:nowrap}
.brand b i{font-family:var(--script);font-weight:400;font-style:normal;text-transform:none;color:var(--gold);font-size:23px;letter-spacing:0;margin-left:4px}
.top nav{display:flex;gap:6px;align-items:center}
.top nav a{text-decoration:none;font-weight:500;font-size:15px;padding:9px 13px;color:#D9CFBF}
.top nav a:hover{color:var(--gold)}
.btn{display:inline-flex;align-items:center;gap:10px;min-height:46px;padding:0 22px;border-radius:999px;font-weight:700;font-size:15px;text-decoration:none}
.btn-gold{background:var(--gold);color:#140E06!important}
.btn-line{border:1.5px solid rgba(239,231,216,.45)}
.btn-line:hover{border-color:var(--gold)}
.btn svg{width:18px;height:18px}
.crumbs{font-size:14px;color:var(--muted);padding:26px 0 0}
.crumbs a{color:var(--muted);text-decoration:none}.crumbs a:hover{color:var(--gold)}
.ephead{padding:22px 0 30px}
.code{display:inline-block;background:var(--gold);color:#140E06;font-family:var(--display);font-weight:700;letter-spacing:.08em;font-size:16px;padding:3px 11px;border-radius:6px}
h1{font-family:var(--display);font-weight:700;text-transform:uppercase;font-size:clamp(38px,6vw,68px);line-height:1.02;margin:14px 0 10px;letter-spacing:.01em}
.guestline{font-size:20px;color:#E2D7C4}.guestline b{color:var(--gold)}
.meta{color:var(--muted);font-size:14.5px;margin-top:6px}
.lead{margin-top:22px;font-size:19px;color:var(--cream);max-width:760px}
.player{position:relative;aspect-ratio:16/9;border-radius:18px;overflow:hidden;background:#000;box-shadow:0 30px 80px rgba(0,0,0,.55),0 0 0 1px var(--line)}
.player iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
.acts{display:flex;gap:12px;flex-wrap:wrap;margin:22px 0 10px}
.cols{display:grid;grid-template-columns:1.25fr 1fr;gap:56px;padding:50px 0 70px;align-items:start}
h2{font-family:var(--display);font-weight:700;text-transform:uppercase;font-size:28px;letter-spacing:.02em;margin-bottom:16px}
.about p{color:#CFC3B1;margin-bottom:16px;font-size:17px}
.chapters{list-style:none;border-top:1px solid var(--line)}
.chapters li{border-bottom:1px solid var(--line)}
.chapters a{display:flex;gap:14px;padding:11px 2px;font-size:15.5px;color:#D6CBB9;text-decoration:none}
.chapters a:hover{color:var(--gold)}
.chapters time{font-variant-numeric:tabular-nums;color:var(--gold);font-weight:700;min-width:50px}
.box{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:22px 24px;margin-bottom:22px}
.box p{color:#CFC3B1;font-size:15.5px}.box a{color:var(--gold)}
.rel{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,230px),1fr));gap:18px}
.rel a{display:block;text-decoration:none;background:var(--panel);border:1px solid var(--line);border-radius:14px;overflow:hidden}
.rel a:hover{border-color:rgba(242,181,51,.55)}
.rel img{width:100%;aspect-ratio:16/9;object-fit:cover}
.rel span{display:block;padding:12px 14px;font-size:15px}.rel span b{display:block;color:var(--gold);font-size:13px;letter-spacing:.06em}
.shorts{display:flex;gap:14px;flex-wrap:wrap}
.shorts a{width:150px;text-decoration:none;font-size:13.5px;color:#D6CBB9}
.shorts img{width:150px;aspect-ratio:9/16;object-fit:cover;border-radius:12px;border:1px solid var(--line);margin-bottom:8px}
.more{padding:10px 0 80px}
footer{border-top:1px solid var(--line);padding:36px 0;color:var(--muted);font-size:14.5px}
footer .wrap{display:flex;justify-content:space-between;gap:20px;flex-wrap:wrap}
footer a{color:#D6CBB9;text-decoration:none;margin-right:18px}footer a:hover{color:var(--gold)}
@media (max-width:860px){.cols{grid-template-columns:1fr;gap:40px}.top nav a.hide{display:none}.brand b{display:none}}
"""


def episode_page(v, episodes, shorts):
    chapters, about, links = parse_description(v.get("description"))
    url = f"{SITE}/{v['url']}"
    topic, guest, code = v.get("topic") or v["title"], v.get("guest"), v.get("code") or ""
    options = [f"{topic} with {guest} | Telugu Podcast" if guest else "", f"{topic} | {code} Telugu Podcast".replace("  ", " "), topic]
    title = next(t for t in options if t and len(t) <= 70) if any(t and len(t) <= 70 for t in options) else topic
    lead = lead_for(v)
    desc = (" ".join(about)[:300] or lead)
    meta_desc = desc if len(desc) <= 158 else desc[:155].rsplit(" ", 1)[0] + "…"
    yt = f"https://www.youtube.com/watch?v={v['id']}"
    img = abs_url(thumb(v)) if v.get("thumb") else f"https://i.ytimg.com/vi/{v['id']}/maxresdefault.jpg"
    related_shorts = [s for s in shorts if episode_for(s, episodes) is v]
    others = [o for o in episodes if o is not v][:6]

    clips = []
    for i, c in enumerate(chapters):
        clip = {"@type": "Clip", "name": c["label"], "startOffset": c["s"], "url": f"{yt}&t={c['s']}s"}
        if i + 1 < len(chapters):
            clip["endOffset"] = chapters[i + 1]["s"]
        clips.append(clip)
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "VideoObject", "@id": url + "#video", "name": f"{v.get('topic')}{' with ' + v['guest'] if v.get('guest') else ''} | {SHOW}",
         "description": desc, "thumbnailUrl": [img], "uploadDate": v["published"], "inLanguage": "te",
         "embedUrl": f"https://www.youtube.com/embed/{v['id']}", "url": url, "sameAs": yt,
         "isPartOf": {"@id": f"{SITE}/#podcast"}, "author": {"@id": f"{SITE}/#host"},
         **({"hasPart": clips} if clips else {})},
        {"@type": "PodcastEpisode", "@id": url + "#episode", "name": v.get("topic"), "url": url,
         "episodeNumber": re.sub(r"\D", "", v.get("code", "")).lstrip("0") or None, "datePublished": v["published"],
         "description": desc, "inLanguage": "te", "partOfSeries": {"@type": "PodcastSeries", "@id": f"{SITE}/#podcast", "name": SHOW, "url": SITE + "/"},
         "associatedMedia": {"@id": url + "#video"},
         **({"actor": {"@type": "Person", "name": v["guest"], **({"sameAs": links["guest_linkedin"]} if links.get("guest_linkedin") else {})}} if v.get("guest") else {})},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": SHOW, "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "Episodes", "item": SITE + "/#episodes"},
            {"@type": "ListItem", "position": 3, "name": v.get("topic"), "item": url}]},
    ]}
    ld["@graph"][1] = {k: val for k, val in ld["@graph"][1].items() if val is not None}

    ch_html = "".join(
        f'<li><a href="{e(yt)}&amp;t={c["s"]}s" data-t="{c["s"]}"><time>{e(c["t"])}</time>{e(c["label"])}</a></li>' for c in chapters)
    guest_box = ""
    if v.get("guest"):
        lk = links.get("guest_linkedin")
        guest_box = (f'<div class="box"><h2>The guest</h2><p><b>{e(v["guest"])}</b>'
                     + (f' · <a href="{e(lk)}" target="_blank" rel="noopener">LinkedIn</a>' if lk else "")
                     + '</p></div>')
    host_box = (f'<div class="box"><h2>The host</h2><p><b>{HOST} (Rammy)</b> is a growth and marketing leader from Visakhapatnam, '
                'former CMO, and founder of Brownants Innovations. <a href="../../#host">About Rammy</a></p></div>')
    shorts_html = ("<h2 style=\"margin-top:30px\">Shorts from this episode</h2><div class=\"shorts\">" + "".join(
        f'<a href="https://www.youtube.com/shorts/{e(s["id"])}" target="_blank" rel="noopener"><img src="https://i.ytimg.com/vi/{e(s["id"])}/hqdefault.jpg" alt="{e(s.get("topic"))}" loading="lazy">{e(s.get("topic"))}</a>'
        for s in related_shorts) + "</div>") if related_shorts else ""
    others_html = ("<section class=\"more\"><div class=\"wrap\"><h2>More episodes</h2><div class=\"rel\">" + "".join(
        f'<a href="../{e(o["slug"])}/"><img src="{e(("../../" + o["thumb"]) if o.get("thumb") else "https://i.ytimg.com/vi/" + o["id"] + "/hqdefault.jpg")}" alt="{e(o.get("topic"))}" loading="lazy"><span><b>{e(o.get("code"))}</b>{e(o.get("topic"))}{" with " + e(o["guest"]) if o.get("guest") else ""}</span></a>'
        for o in others) + "</div></div></section>") if others else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(meta_desc)}">
<link rel="canonical" href="{e(url)}">
<meta property="og:type" content="video.episode">
<meta property="og:site_name" content="{SHOW}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(meta_desc)}">
<meta property="og:url" content="{e(url)}">
<meta property="og:image" content="{e(img)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#0A0807">
<link rel="icon" type="image/png" sizes="32x32" href="../../assets/icon-32.png">
<link rel="apple-touch-icon" href="../../assets/icon-192.png">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Oswald:wght@700&family=DM+Sans:opsz,wght@9..40,400;9..40,500;9..40,700&family=Mr+Dafoe&display=swap" rel="stylesheet">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<style>{EP_CSS}</style>
<script src="/assets/track.js" defer></script>
</head>
<body>
<header class="top"><div class="wrap">
  <a class="brand" href="../../"><img src="../../assets/logo.webp" alt="Real Talks with Rammy logo" width="46" height="40"><b>Real Talks<i>with Rammy</i></b></a>
  <nav aria-label="Main"><a class="hide" href="../../#episodes">Episodes</a><a class="hide" href="../../#shorts">Shorts</a><a class="hide" href="../../#host">Host</a><a class="btn btn-gold" href="{YT}?sub_confirmation=1" target="_blank" rel="noopener">Subscribe</a></nav>
</div></header>
<main>
<div class="wrap">
  <nav class="crumbs" aria-label="Breadcrumb"><a href="../../">{SHOW}</a> › <a href="../../#episodes">Episodes</a> › {e(v.get('code'))}</nav>
  <div class="ephead">
    {f'<span class="code">{e(v["code"])}</span>' if v.get('code') else ''}
    <h1>{e(v.get('topic') or v['title'])}</h1>
    {f'<p class="guestline">with <b>{e(v["guest"])}</b> · hosted by Rammy</p>' if v.get('guest') else ''}
    <p class="meta">{fmt_date(v['published'])} · Telugu podcast · <span lang="te">తెలుగు పాడ్‌కాస్ట్</span></p>
    <p class="lead">{e(lead)}</p>
  </div>
  <div class="player"><iframe id="yt" src="https://www.youtube.com/embed/{e(v['id'])}?rel=0&amp;modestbranding=1&amp;playsinline=1&amp;enablejsapi=1" title="{e(v['title'])}" loading="lazy" allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe></div>
  <div class="acts"><a class="btn btn-line" href="{e(yt)}" target="_blank" rel="noopener">Watch on YouTube</a><a class="btn btn-gold" href="{YT}?sub_confirmation=1" target="_blank" rel="noopener">Subscribe</a></div>
  <div class="cols">
    <div class="about">
      <h2>About this episode</h2>
      {''.join(f'<p>{e(p)}</p>' for p in about)}
      {shorts_html}
    </div>
    <div>
      {f'<h2>Chapters</h2><ol class="chapters">{ch_html}</ol>' if chapters else ''}
      <div style="height:26px"></div>
      {guest_box}
      {host_box}
    </div>
  </div>
</div>
{others_html}
</main>
<footer><div class="wrap"><span>© {datetime.now(timezone.utc).year} {SHOW} · A Telugu podcast from Vizag</span>
<nav><a href="../../">Home</a><a href="{YT}" target="_blank" rel="noopener">YouTube</a><a href="https://www.instagram.com/realtalksrammy/" target="_blank" rel="noopener">Instagram</a><a href="https://www.linkedin.com/company/realtalksrammy/" target="_blank" rel="noopener">LinkedIn</a></nav></div></footer>
<script>
/* Chapter links start the embedded player at that moment; without JavaScript they open YouTube. */
document.querySelectorAll('.chapters a[data-t]').forEach(a=>a.addEventListener('click',ev=>{{ev.preventDefault();const f=document.getElementById('yt');f.src='https://www.youtube.com/embed/{e(v['id'])}?rel=0&modestbranding=1&playsinline=1&enablejsapi=1&start='+a.dataset.t;f.scrollIntoView({{behavior:'smooth',block:'center'}})}}));
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- main
def main():
    videos = json.loads((ROOT / "videos.json").read_text())
    videos = [v for v in videos if v.get("id") and not v.get("hidden")]
    videos.sort(key=lambda v: v.get("published", ""), reverse=True)
    episodes = [v for v in videos if kind(v) != "short"]
    shorts = [v for v in videos if kind(v) == "short"]
    for v in episodes:
        v["slug"] = slugify(v.get("code"), v.get("topic"), v.get("guest")) or v["id"].lower()
        v["url"] = f"episodes/{v['slug']}/"

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    for item in ROOT.iterdir():
        if item.name in SKIP_COPY or item.name.startswith("."):
            continue
        (shutil.copytree if item.is_dir() else shutil.copy2)(item, OUT / item.name)

    # index.html
    page = (ROOT / "index.html").read_text()
    n = len(episodes)
    grid = "".join(card_html(v) for v in episodes)
    if n < 3:
        grid += ('<div class="soon"><img src="assets/logo-gold.webp" alt="" loading="lazy"><b>More episodes coming</b>'
                 "<span>New conversations are on the way. Subscribe so you don't miss them.</span></div>")
    fills = {
        "<!--BUILD:COUNTNUM-->": f"{n:02d}",
        "<!--BUILD:COUNT-->": f"{n} episode{'' if n == 1 else 's'}",
        "<!--BUILD:FEATURE-->": feature_html(episodes[0]) if episodes else "",
        "<!--BUILD:GRID-->": grid,
        "<!--BUILD:SHORTS-->": "".join(short_html(s, episode_for(s, episodes)) for s in shorts),
    }
    for k, val in fills.items():
        assert k in page, f"placeholder {k} missing from index.html"
        page = page.replace(k, val)
    if shorts:
        page = page.replace('id="shorts" hidden>', 'id="shorts">')
    (OUT / "index.html").write_text(page)

    # episode pages
    for v in episodes:
        d = OUT / "episodes" / v["slug"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(episode_page(v, episodes, shorts))

    # data for the page script (drop internal bookkeeping fields)
    clean = [{k: val for k, val in v.items() if not k.startswith("_")} for v in videos]
    (OUT / "videos.json").write_text(json.dumps(clean, ensure_ascii=False, indent=1) + "\n")

    # sitemap
    today = datetime.now(timezone.utc).date().isoformat()
    urls = [f"<url><loc>{SITE}/</loc><lastmod>{(episodes[0]['published'][:10] if episodes else today)}</lastmod></url>"]
    urls += [f"<url><loc>{SITE}/{v['url']}</loc><lastmod>{v['published'][:10]}</lastmod></url>" for v in episodes]
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                     '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls) + "\n</urlset>\n")

    # 404
    (OUT / "404.html").write_text(f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Page not found | {SHOW}</title><meta name="robots" content="noindex"><style>{EP_CSS}</style><script src="/assets/track.js" defer></script>
</head><body>
<main class="wrap" style="padding:120px 28px;text-align:center"><h1>Page not found</h1><p class="lead" style="margin:16px auto 30px">This page doesn't exist. Head back to the episodes.</p>
<a class="btn btn-gold" href="/">Go to {SHOW}</a></main></body></html>""")

    print(f"Built {n} episode pages and {len(shorts)} shorts into {OUT}")


if __name__ == "__main__":
    main()
