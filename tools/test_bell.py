"""Bildirim zili ilk boyamada yerinde durur; misafirde gizlenir."""
import os
import re
import sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
html = open(os.path.join(root, "docs/index.html"), encoding="utf-8").read()
app = open(os.path.join(root, "src/app.ts"), encoding="utf-8").read()
ok = 0


def chk(c, m):
    global ok
    if not c:
        raise SystemExit("KALDI: " + m)
    ok += 1
    print("  ok ", m)


chk("masal_bell" in html and "bellBtn" in html, "ilk boyama betiği zili hatırlar")
chk("localStorage.removeItem('masal_bell')" in html, "misafirde zil bayrağı silinir")
chk("masal_bell" in app and "nBadge" in app, "nBadge bayrağı yazar ve siler")
chk("● Canlı --:--:--" in html and "● Canlı --:--:--" in app, "Canlı saati ilk satırda yer tutar")
scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
import base64, hashlib
csp = re.search(r"script-src[^;]+", html).group(0)
for s in scripts:
    h = base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()
    chk(h in csp, "satır içi betik CSP özetinde")
print("GEÇTİ", ok)
