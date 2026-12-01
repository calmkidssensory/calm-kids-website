#!/usr/bin/env python3
"""
add_etsy_videos.py -- put the Etsy "page being colored" videos on the website.

For every book listed in etsy-videos.json:
  * two videos go on the right of that book's "Related reading" section
    (text left, videos side by side; phones stack videos first, then text)
  * the third video (the "sample") goes on coloring-samples.html ("Page coloring samples")

Usage
  python add_etsy_videos.py --ingest SLUG --title "Book Title" NAME=a.mp4 NAME=b.mp4 NAME=c.mp4 [--apply]
      First two files -> related reading, third -> samples page. Makes small web (with the video's music)
      versions + posters in videos/etsy/ and records the book in etsy-videos.json.
      NAME is the short subject label (kittens, owls, sled ...). A bare path uses the file stem.
  python add_etsy_videos.py --replace-related SLUG NAME=new.mp4 [--slot 2] [--apply]
      Vivid pencil runs: encode ONE new video and put it in slot 1 or 2 (default 2) of that book's related-reading
      pair, keeping the other video and the samples-page video. The replaced video's files stay on disk.
  python add_etsy_videos.py [--apply]
      Rebuilds every book page + coloring-samples.html + nav/sitemap links from etsy-videos.json.

Dry run unless --apply. Idempotent. Run it AFTER add_related_reading.py if you ever re-run
that script (that script also preserves the videos now, but this is the safe order).
Needs ffmpeg for --ingest.
"""
import re, sys, json, subprocess, html
from pathlib import Path

HERE = Path(__file__).parent
APPLY = "--apply" in sys.argv
MANIFEST = HERE / "etsy-videos.json"
OUT = HERE / "videos" / "etsy"
SITE = "https://calmkidssensory.com"

def load():
    return json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}

def save(m):
    if APPLY:
        MANIFEST.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

# ---------------------------------------------------------------- ingest
def ingest(argv):
    args = [a for a in argv if a != "--apply"]
    slug = args[args.index("--ingest") + 1]
    title = args[args.index("--title") + 1]
    files = [a for a in args if a.lower().endswith(".mp4")]
    if len(files) != 3:
        sys.exit("need exactly 3 .mp4 files: two for related reading, one for the samples page")
    names = []
    for f in files:
        name, _, path = f.partition("=") if "=" in f else (None, None, f)
        names.append((name or re.sub(r"^(post_|tiktok_)", "", Path(path).stem), path))
    m = load()
    m[slug] = {"title": title, "related": [n for n, _ in names[:2]], "sample": names[2][0]}
    print(f"{slug}: related={m[slug]['related']} sample={m[slug]['sample']}")
    if APPLY:
        OUT.mkdir(parents=True, exist_ok=True)
        for n, path in names:
            base = OUT / f"{slug}-{n}"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-vf", "scale=540:960",
                            "-c:v", "libx264", "-crf", "27", "-preset", "slow", "-c:a", "aac", "-b:a", "64k", "-ac", "1", "-movflags", "+faststart",
                            str(base) + ".mp4"], check=True)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "24", "-i", path, "-frames:v", "1",
                            "-vf", "scale=540:960", "-q:v", "4", str(base) + ".jpg"], check=True)
    save(m)

def replace_related(argv):
    args = [a for a in argv if a != "--apply"]
    slug = args[args.index("--replace-related") + 1]
    slot = int(args[args.index("--slot") + 1]) if "--slot" in args else 2
    f = [a for a in args if a.lower().endswith(".mp4")]
    if len(f) != 1 or slot not in (1, 2):
        sys.exit("need exactly one NAME=file.mp4 and --slot 1 or 2")
    name, _, path = f[0].partition("=") if "=" in f[0] else (None, None, f[0])
    name = name or re.sub(r"^(post_|tiktok_)", "", Path(path).stem)
    m = load()
    if slug not in m:
        sys.exit(f"{slug} is not in etsy-videos.json; ingest the book's three Etsy videos first")
    old = m[slug]["related"][slot - 1]
    m[slug]["related"][slot - 1] = name
    print(f"{slug}: slot {slot} {old} -> {name}; related={m[slug]['related']} sample={m[slug]['sample']}")
    if APPLY:
        OUT.mkdir(parents=True, exist_ok=True)
        base = OUT / f"{slug}-{name}"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-vf", "scale=540:960",
                        "-c:v", "libx264", "-crf", "27", "-preset", "slow", "-c:a", "aac", "-b:a", "64k", "-ac", "1", "-movflags", "+faststart",
                        str(base) + ".mp4"], check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "24", "-i", path, "-frames:v", "1",
                        "-vf", "scale=540:960", "-q:v", "4", str(base) + ".jpg"], check=True)
    save(m)
    return m

# ---------------------------------------------------------------- book pages
def harvest_labels(s):
    """Map video file stem (slug-name) -> existing aria-label, so a rebuild keeps hand-written alt text."""
    out = {}
    for tag in re.findall(r"<video\s[^>]*>", s):
        a = re.search(r'aria-label="([^"]*)"', tag)
        v = re.search(r'videos/etsy/([^"/]+)\.jpg', tag)
        if a and v: out[v.group(1)] = a.group(1)
    return out

def vid_fig(slug, name, title, rel, labels=None):
    alt = (labels or {}).get(f"{slug}-{name}") or html.escape(f"{title}: {name} page being colored with soft pencils")
    return (f'        <figure class="related-video">\n'
            f'          <video controls preload="none" playsinline poster="{rel}videos/etsy/{slug}-{name}.jpg" aria-label="{alt}">\n'
            f'            <source src="{rel}videos/etsy/{slug}-{name}.mp4" type="video/mp4" />\n'
            f'          </video>\n'
            f'        </figure>')

def update_book(slug, b):
    p = HERE / "books" / f"{slug}.html"
    if not p.exists():
        print(f"  ! books/{slug}.html missing"); return False
    s = p.read_text(encoding="utf-8")
    m = re.search(r"  <!-- RELATED-READING:START -->\n(.*?)  <!-- RELATED-READING:END -->\n", s, re.S)
    if not m:
        print(f"  ! {slug}: no RELATED-READING markers"); return False
    body = m.group(1)
    labels = harvest_labels(body)
    t = re.search(r'<div class="related-text">\n(.*?)\n\s*</div>\n\s*<div class="related-videos">', body, re.S)
    if t:
        text = t.group(1)
    else:
        t = re.search(r'<div class="wrap related-reading">\n(.*)\n  </div>\n?$', body, re.S)
        text = t.group(1)
    def _ind(l):
        l = l.strip()
        if not l: return ""
        return ("          " if l.startswith("<li") else "        ") + l
    text = "\n".join(_ind(l) for l in text.split("\n"))
    figs = "\n".join(vid_fig(slug, n, b["title"], "../", labels) for n in b["related"])
    cap = f'Two {html.escape(b["title"])} pages, colored with soft pencils.'
    new = ('  <!-- RELATED-READING:START -->\n  <div class="wrap related-reading">\n    <div class="related-split">\n'
           '      <div class="related-text">\n' + text + '\n      </div>\n      <div class="related-videos">\n' + figs +
           f'\n        <p class="related-videos-caption">{cap}</p>\n      </div>\n    </div>\n  </div>\n'
           '  <!-- RELATED-READING:END -->\n')
    s2 = s[:m.start()] + new + s[m.end():]
    if s2 != s:
        print(f"  books/{slug}.html: related reading videos updated")
        if APPLY: p.write_text(s2, encoding="utf-8")
    else:
        print(f"  books/{slug}.html: up to date")
    return True

# ---------------------------------------------------------------- samples page
PAGE_HEAD = '''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Page Coloring Samples &mdash; Calm Kids Sensory</title>
<meta name="description" content="Watch single pages from our coloring books being colored with soft pencils, a quiet look at how a finished page can look." />
<link rel="canonical" href="https://calmkidssensory.com/coloring-samples.html" />
<link rel="icon" type="image/png" href="images/logo.png" />
<link rel="stylesheet" href="css/site.css?v=20261201d" />
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "CollectionPage",
  "name": "Page Coloring Samples",
  "url": "https://calmkidssensory.com/coloring-samples.html",
  "description": "Single coloring pages being colored with soft pencils.",
  "isPartOf": { "@type": "WebSite", "name": "Calm Kids Sensory", "url": "https://calmkidssensory.com/" }
}
</script>
</head>
<body>

<header class="site-header compact">
  <div class="header-inner wrap" style="text-align:left; max-width: 1080px;">
    <a class="back-link" href="index.html">&larr; Back to Calm Kids Sensory</a>
    <p class="brand-mark"><a href="index.html">Calm Kids Sensory</a></p>
    <p class="brand-sub">PikMe Publishing</p>
  </div>
</header>

<section id="samples">
  <div class="wrap">
    <div class="section-heading" data-reveal>
      <h2>Page Coloring Samples</h2>
      <p>One page at a time, colored slowly with soft pencils. A quiet look at how a finished page can look. For full previews of each book, see <a href="videos.html">Videos &amp; Page Previews</a>.</p>
    </div>
    <div class="video-grid samples-grid">
'''
PAGE_TAIL = '''    </div>
  </div>
</section>

<footer class="site-footer" id="footer">
  <div class="wrap">
    <img src="images/logo.png" alt="Calm Kids Sensory logo" class="footer-logo" />
    <p class="footer-brand">Calm Kids Sensory &middot; PikMe Publishing</p>
    <p>Serene, low-stimulation coloring books for kids and the grown-ups who care for them.</p>

    <div class="footer-connect">
      <p class="connect-title">Connect With Us</p>
      <div class="connect-buttons">
        <a class="connect-btn" href="https://www.youtube.com/@calmkidssensory" target="_blank" rel="noopener noreferrer"><svg class="ci" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="currentColor"><path fill-rule="evenodd" d="M6 5h12a4 4 0 0 1 4 4v6a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V9a4 4 0 0 1 4-4zm4 4v6l5-3z"/></svg><span>YouTube</span></a>
        <a class="connect-btn" href="https://www.tiktok.com/@calmkidssensory" target="_blank" rel="noopener noreferrer"><svg class="ci" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4v10.5a3.5 3.5 0 1 1-3.5-3.5"/><path d="M14 4c.4 2.3 1.9 3.8 4.5 4"/></svg><span>TikTok</span></a>
        <a class="connect-btn" href="https://www.instagram.com/calmkidssensory" target="_blank" rel="noopener noreferrer"><svg class="ci" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3.5" y="3.5" width="17" height="17" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17" cy="7" r=".6" fill="currentColor"/></svg><span>Instagram</span></a>
        <a class="connect-btn" href="https://www.pinterest.com/CalmKidsSensory" target="_blank" rel="noopener noreferrer"><svg class="ci" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M10.6 17.5l1.6-6.6"/><path d="M9.6 12c-.7-2.6.9-4.7 3.1-4.7 2 0 3.1 1.4 3.1 2.9 0 2.1-1.2 3.6-2.8 3.6-.9 0-1.5-.5-1.7-1.2"/></svg><span>Pinterest</span></a>
        <a class="connect-btn" href="https://www.facebook.com/122111529909438323" target="_blank" rel="noopener noreferrer"><svg class="ci" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="currentColor"><path d="M13.5 21v-7.5h2.5l.4-3h-2.9V8.6c0-.9.3-1.4 1.5-1.4h1.5V4.5a20 20 0 0 0-2.2-.1c-2.2 0-3.7 1.3-3.7 3.800v2.200H8.100v3h2.500V21z"/></svg><span>Facebook</span></a>
        <a class="connect-btn" href="https://calmkidssensory.etsy.com" target="_blank" rel="noopener noreferrer"><svg class="ci" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M16.500 5H8.500v14h8"/><path d="M8.500 12h5.500"/></svg><span>Etsy</span></a>
        <a class="connect-btn" aria-label="Amazon Author Page" href="https://www.amazon.com/author/calmkidssensory" target="_blank" rel="noopener noreferrer"><svg class="ci" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 16.500c4.200 3 10 3 14 0"/><path d="M16.800 14.800l2.300 1.500-.7 2.600"/><circle cx="11.500" cy="9.500" r="3.200"/><path d="M14.700 6.500v6"/></svg><span>Amazon</span></a>
        <a class="connect-btn" aria-label="Gumroad Store" href="https://calmexplorer.gumroad.com" target="_blank" rel="noopener noreferrer"><svg class="ci" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 8.500h14l-1 11.500H6z"/><path d="M9 8.500a3 3 0 0 1 6 0"/></svg><span>Gumroad</span></a>
      </div>
    </div>

    <div class="footer-links">
      <a href="index.html#footer" style="color:var(--sage-text); font-weight:600; font-size:0.9rem; text-decoration:underline;">Back to Calm Kids Sensory</a>
    </div>

    <p class="footer-copy">&copy; 2026 Calm Kids Sensory / PikMe Publishing. All rights reserved.</p>
  </div>
</footer>

<script src="js/reveal.js" defer></script>
</body>
</html>
'''

def sample_card(slug, b, labels=None):
    n = b["sample"]; title = html.escape(b["title"])
    alt = (labels or {}).get(f"{slug}-{n}") or html.escape(f"{b['title']}: {n} page being colored with soft pencils")
    return (f'      <div class="video-card sample-card">\n'
            f'        <div class="video-frame">\n'
            f'          <video controls preload="none" playsinline poster="videos/etsy/{slug}-{n}.jpg" aria-label="{alt}">\n'
            f'            <source src="videos/etsy/{slug}-{n}.mp4" type="video/mp4" />\n'
            f'          </video>\n'
            f'        </div>\n'
            f'        <div class="video-body">\n'
            f'          <h3>{title}</h3>\n'
            f'          <p>A {html.escape(n)} page from this book, colored with soft pencils.</p>\n'
            f'          <a class="btn-video-cta" href="books/{slug}.html">See the Book</a>\n'
            f'        </div>\n'
            f'      </div>\n')

def write_samples(m):
    p = HERE / "coloring-samples.html"
    old = p.read_text(encoding="utf-8") if p.exists() else ""
    labels = harvest_labels(old)
    page = PAGE_HEAD + "".join(sample_card(s, b, labels) for s, b in m.items()) + PAGE_TAIL
    print("  coloring-samples.html:", "updated" if old != page else "up to date", f"({len(m)} samples)")
    if APPLY and old != page: p.write_text(page, encoding="utf-8")

def link_site():
    # nav link on the home page, sitemap entry
    idx = HERE / "index.html"; s = idx.read_text(encoding="utf-8")
    if "coloring-samples.html" not in s:
        s = s.replace('<a href="videos.html">Videos</a>', '<a href="videos.html">Videos</a>\n      <a href="coloring-samples.html">Coloring Samples</a>', 1)
        print("  index.html: nav link added")
        if APPLY: idx.write_text(s, encoding="utf-8")
    sm = HERE / "sitemap.xml"; t = sm.read_text(encoding="utf-8")
    if "coloring-samples.html" not in t:
        t = t.replace("</urlset>", f"  <url>\n    <loc>{SITE}/coloring-samples.html</loc>\n  </url>\n</urlset>", 1)
        print("  sitemap.xml: entry added")
        if APPLY: sm.write_text(t, encoding="utf-8")

def main():
    if "--replace-related" in sys.argv:
        m = replace_related(sys.argv)
        if not APPLY:
            print("(dry run: manifest not written; re-run with --apply)"); return
        update_book(sys.argv[sys.argv.index("--replace-related") + 1], m[sys.argv[sys.argv.index("--replace-related") + 1]])
        write_samples(m); link_site(); print("done"); return
    if "--ingest" in sys.argv:
        ingest(sys.argv)
    m = load() if not ("--ingest" in sys.argv and not APPLY) else {**load()}
    if "--ingest" in sys.argv and not APPLY:
        print("(dry run: manifest not written; re-run with --apply)"); return
    for slug, b in m.items():
        update_book(slug, b)
    write_samples(m)
    link_site()
    print("done" if APPLY else "dry run only; add --apply to write")

if __name__ == "__main__":
    main()
