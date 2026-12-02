import os, re, time, urllib.parse, xml.etree.ElementTree as ET
from pathlib import Path
import requests
from bs4 import BeautifulSoup

BASE = os.environ.get("SITE_URL", "https://ipkorotkov.online").rstrip("/")
OUT = Path("site-files")
S = requests.Session()
S.headers["User-Agent"] = "KorotkovStaticMirror/1.0 (+GitHub Actions)"
def get(url):
    r = S.get(url, timeout=40)
    r.raise_for_status()
    return r
def local_path(url):
    p = urllib.parse.urlparse(url)
    path = urllib.parse.unquote(p.path or "/")
    if path.endswith("/"): path += "index.html"
    if not Path(path).suffix: path = path.rstrip("/") + "/index.html"
    return OUT / path.lstrip("/")
def save(url, data):
    p = local_path(url)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p
def same_origin(url):
    p=urllib.parse.urlparse(url)
    b=urllib.parse.urlparse(BASE)
    return p.scheme in ("http","https") and p.netloc == b.netloc
def sitemap_urls():
    urls=[]
    roots=[BASE+"/sitemap_index.xml", BASE+"/wp-sitemap.xml"]
    seen=set()
    for root in roots:
        try:
            xml=get(root).content
            node=ET.fromstring(xml)
            locs=[e.text.strip() for e in node.iter() if e.tag.endswith("loc") and e.text]
            for loc in locs:
                if loc.endswith(".xml") and loc not in seen:
                    seen.add(loc)
                    try:
                        sub=ET.fromstring(get(loc).content)
                        urls += [e.text.strip() for e in sub.iter() if e.tag.endswith("loc") and e.text and not e.text.strip().endswith(".xml")]
                    except Exception: pass
                elif not loc.endswith(".xml"): urls.append(loc)
            if urls: break
        except Exception: pass
    return list(dict.fromkeys(u for u in urls if same_origin(u)))
def main():
    urls=sitemap_urls()
    if not urls: urls=[BASE+"/"]
    assets=set()
    for i,url in enumerate(urls,1):
        try:
            r=get(url)
            html=r.text
            save(url,html.encode(r.encoding or "utf-8"))
            soup=BeautifulSoup(html,"html.parser")
            for tag,attr in [("img","src"),("script","src"),("link","href"),("source","src"),("video","poster"),("audio","src"),("a","href")]:
                for el in soup.find_all(tag):
                    raw=el.get(attr)
                    if not raw: continue
                    full=urllib.parse.urljoin(url,raw.split("#")[0])
                    if same_origin(full):
                        path=urllib.parse.urlparse(full).path.lower()
                        if any(path.endswith(ext) for ext in (".css",".js",".png",".jpg",".jpeg",".webp",".gif",".svg",".ico",".woff",".woff2",".ttf",".otf",".pdf",".mp4",".webm",".zip")):
                            assets.add(full)
            print(f"PAGE {i}/{len(urls)} {url}")
        except Exception as e: print("PAGE ERROR",url,str(e))
    for i,url in enumerate(sorted(assets),1):
        try:
            r=get(url); save(url,r.content)
            if i%25==0: print(f"ASSET {i}/{len(assets)}")
        except Exception as e: print("ASSET ERROR",url,str(e))
    (OUT/".nojekyll").write_text("",encoding="utf-8")
    print(f"DONE pages={len(urls)} assets={len(assets)}")
if __name__=="__main__": main()
