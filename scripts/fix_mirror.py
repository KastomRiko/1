subprocess.run(["rm", "-rf", "main-repo"], check=False)
subprocess.run(["git", "rm", "-r", "--cached", "main-repo"], check=False,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print("main-repo cleanup done")

# --- final asset audit ----------------------------------------------------
missing = set()
for f in html_files:
    if not os.path.isfile(f):
        continue
    with open(f, encoding="utf-8", errors="replace") as fh:
        s = fh.read()
    refs = re.findall(r'(?:src|href)=[\"\']([^\"\']+)[\"\']', s)
    refs += RE_CSS_URL.findall(s)
    for u in refs:
        u = urllib.parse.unquote(u)
        if not u.startswith(BASE):
            continue
        path = u[len(BASE):].split("#")[0].split("?")[0]
        if not path or path.endswith("/") or path.endswith((".html", ".htm")):
            continue
        local = path.lstrip("/")
        if not (
            os.path.isfile(local)
            or os.path.isfile(os.path.join(local, "index.html"))
        ):
            missing.add(path)

print("=== REMAINING MISSING LOCAL ASSETS (%d) ===" % len(missing))
for p in sorted(missing):
    print("  %s" % p)
print("done.")
