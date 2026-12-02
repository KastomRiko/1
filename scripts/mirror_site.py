import os, re, urllib.parse, xml.etree.ElementTree as ET
from pathlib import Path
import requests
from bs4 import BeautifulSoup

BASE = os.environ.get("SITE_URL", "https://ipkorotkov.online").rstrip("/")
OUT = Path(os.environ.get("OUTPUT_DIR", "site-files"))
S = requests.Session()
S.headers["User-Agent"] = "KorotkovStaticMirror/1.1 (+GitHub Actions)"
EXTS = (".css", ".js", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".ico",
        ".woff", ".woff2", ".ttf", ".otf", ".pdf", ".mp4", ".webm", ".zip")

def get(url):
    r = S.get(url, timeout=45)
    r.raise_for_status()
    return r

def local_path(url):
    p = urllib.parse.urlparse(url)
    path = urllib.parse.unquote(p.path or "/")
    if path.endswith("/") or not Path(path).suffix:
        path = path.rstrip("/") + "/index.html"
    return OUT / path.lstrip("/")

def save(url, data):
    p = local_path(url)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)

def same_origin(url):
    p, b = urllib.parse.urlparse(url), urllib.parse.urlparse(BASE)
    return p.scheme in ("http", "https") and p.netloc == b.netloc

def clean_url(base, raw):
    if not raw:
        return None
    raw = raw.strip()
    if raw.startswith(("data:", "javascript:", "mailto:", "tel:", "#")):
        return None
    full = urllib.parse.urljoin(base, raw.split("#")[0])
    return full if same_origin(full) else None

def sitemap_urls():
    urls, seen = [], set()
    for root in (BASE + "/sitemap_index.xml", BASE + "/wp-sitemap.xml"):
        try:
            root_xml = ET.fromstring(get(root).content)
            locs = [e.text.strip() for e in root_xml.iter()
                    if e.tag.endswith("loc") and e.text]
            for loc in locs:
                if loc.endswith(".xml") and loc not in seen:
                    seen.add(loc)
                    try:
                        sub = ET.fromstring(get(loc).content)
                        urls.extend(e.text.strip() for e in sub.iter()
                                    if e.tag.endswith("loc") and e.text
                                    and not e.text.strip().endswith(".xml"))
                        save(loc, get(loc).content)
                    except Exception as exc:
                        print("SITEMAP ERROR", loc, str(exc))
                elif not loc.endswith(".xml"):
                    urls.append(loc)
            if urls:
                break
        except Exception as exc:
            print("SITEMAP ROOT ERROR", root, str(exc))
    return list(dict.fromkeys(u for u in urls if same_origin(u)))

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    urls = sitemap_urls() or [BASE + "/"]
    assets, css_queue = set(), set()
    for i, url in enumerate(urls, 1):
        try:
            response = get(url)
            html = response.text
            save(url, response.content)
            soup = BeautifulSoup(html, "html.parser")
            for tag, attr in (("img", "src"), ("script", "src"), ("link", "href"),
                              ("source", "src"), ("video", "poster"), ("audio", "src"),
                              ("a", "href")):
                for el in soup.find_all(tag):
                    full = clean_url(url, el.get(attr))
                    if full and urllib.parse.urlparse(full).path.lower().endswith(EXTS):
                        assets.add(full)
                        if full.lower().endswith(".css"):
                            css_queue.add(full)
            for el in soup.find_all(style=True):
                for raw in re.findall(r"url\((?:['\"]?)(.*?)['\"]?\)", el.get("style", ""), re.I):
                    full = clean_url(url, raw)
                    if full:
                        assets.add(full)
            print(f"PAGE {i}/{len(urls)} {url}")
        except Exception as exc:
            print("PAGE ERROR", url, str(exc))

    # Download CSS and discover nested url(...) and @import resources.
    visited_css = set()
    while css_queue:
        css_url = css_queue.pop()
        if css_url in visited_css:
            continue
        visited_css.add(css_url)
        try:
            response = get(css_url)
            save(css_url, response.content)
            css = response.text
            refs = re.findall(r"url\(\s*['\"]?([^'\"\)]+)", css, re.I)
            refs += re.findall(r"@import\s+(?:url\()?['\"]([^'\" ]+)", css, re.I)
            for raw in refs:
                full = clean_url(css_url, raw)
                if full:
                    assets.add(full)
                    if full.lower().endswith(".css"):
                        css_queue.add(full)
        except Exception as exc:
            print("CSS ERROR", css_url, str(exc))

    for i, url in enumerate(sorted(assets), 1):
        if url in visited_css:
            continue
        try:
            save(url, get(url).content)
            if i % 25 == 0:
                print(f"ASSET {i}/{len(assets)}")
        except Exception as exc:
            print("ASSET ERROR", url, str(exc))

    for path in ("/robots.txt", "/favicon.ico"):
        try:
            save(BASE + path, get(BASE + path).content)
        except Exception as exc:
            print("OPTIONAL FILE", path, str(exc))
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    print(f"DONE pages={len(urls)} assets={len(assets)} css={len(visited_css)}")

if __name__ == "__main__":
    main()
