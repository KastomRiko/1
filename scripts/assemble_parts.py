#!/usr/bin/env python3
"""Assemble feed and sitemap files on gh-pages from parts stored in main.

Reads main-repo/parts/*.txt and writes the concatenated results:
  feed_A + feed_B + feed_C          -> feed/dzen.xml and feed/dzen (identical)
  sitemap_1 + sitemap_2 + sitemap_3 -> post-sitemap.xml
Prints resulting sizes for the run log. Idempotent: re-running just rewrites
the same content.
"""
import pathlib

BASE = pathlib.Path("main-repo/parts")


def read(name: str) -> str:
    return (BASE / name).read_text(encoding="utf-8")


feed = read("feed_A.txt") + read("feed_B.txt") + read("feed_C.txt")
for target in ("feed/dzen.xml", "feed/dzen"):
    path = pathlib.Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(feed, encoding="utf-8")
    print("wrote", target, len(feed))

sitemap = read("sitemap_1.txt") + read("sitemap_2.txt") + read("sitemap_3.txt")
pathlib.Path("post-sitemap.xml").write_text(sitemap, encoding="utf-8")
print("wrote post-sitemap.xml", len(sitemap))
