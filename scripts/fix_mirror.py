# (replacing the dead-Jetpack contacts note), links the note on other pages
# to the live form and publishes thanks.html. Kept in a separate file so
# this fixer stays focused on the mirror itself. Runs BEFORE the cleanup
# below removes the main-repo checkout it is read from.
try:
    _installer = os.path.join("main-repo", "scripts", "install_contact_form.py")
    exec(compile(open(_installer, encoding="utf-8").read(), _installer, "exec"),
         {"__name__": "__main__"})
except Exception as e:  # noqa: BLE001
    print("CONTACT FORM INSTALL FAIL: %s" % e)

# --- portfolio cards for open-source projects ------------------------------
# portfolio_cards.py adds the NetShooter (Unreal game) and Wordstat parser
# cards to the "Программы и интерфейсы" section of /portfolio/. The card
# images are published from the Yandex Disk via covers.json above, so this
# runs AFTER the covers step. Idempotent, guarded by an HTML comment marker.
try:
    _cards = os.path.join("main-repo", "scripts", "portfolio_cards.py")
    exec(compile(open(_cards, encoding="utf-8").read(), _cards, "exec"),
         {"__name__": "__main__"})
except Exception as e:  # noqa: BLE001
    print("PORTFOLIO CARDS FAIL: %s" % e)

# --- cleanup: keep main-repo checkout out of the pushed tree -------------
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
