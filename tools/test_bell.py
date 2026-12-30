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
chk("nKnown" in app and "if (!nKnown)" in app, "konu bilinmeden zil gizlenmez")
chk("nTopic = typeof tp === 'object' ? await unseal" in app and "nKnown = true;" in app, "konu çözülünce durum bilinir")
chk("catch (e) { return; }" in app, "ayar okunamazsa hatırlanan zil kalır")
chk("masal_live" in html and "masal_live" in app, "son canlı saat ilk boyamada hatırlanır")
chk('id="reload"' in html and "cok" in html.split('id="reload"')[0][-80:], "bulut ilk boyamada eşitlenmiş görünür")
chk("if(!quiet&&S)" in app, "ilk yüklemede bulut dönmez")
chk("!syncOk && !syncBad" in app, "ilk eşitlemede bulut kırmızıya dönmez")
scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
import base64, hashlib
csp = re.search(r"script-src[^;]+", html).group(0)
for s in scripts:
    h = base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()
    chk(h in csp, "satır içi betik CSP özetinde")

# Gerçek load(): özet gelince nMerge zili gizlememeli
import json
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

if sync_playwright:
    docs = os.path.join(root, "docs")

    class H(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=docs, **k)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    now = int(__import__("time").time())
    summary = {
        "updated": now * 1000,
        "bot_ver": "test",
        "strategies": {"live": {"locked": True, "name": "Gerçek hesap", "live": True, "armed": True, "paused": False, "pnl_pct": 0,
                                "notifs": [{"t": now * 1000, "title": "Masal", "message": "deneme"}]}},
        "settings": {"notify": {"enabled": True, "topic": "masal-test-bell"}},
    }
    backtest = {"updated": now * 1000}

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 800})
        page.add_init_script("""
          localStorage.setItem('masal_pw', 'test-pw');
          localStorage.setItem('masal_bell', '1');
          window.__bellHidden = 0;
          const watch = () => {
            const b = document.getElementById('bellBtn');
            if (b && b.hidden) window.__bellHidden++;
          };
          new MutationObserver(watch).observe(document.documentElement, {subtree: true, attributes: true, attributeFilter: ['hidden']});
          document.addEventListener('DOMContentLoaded', watch);
        """)

        def route(route):
            url = route.request.url
            if "summary.json" in url:
                route.fulfill(status=200, content_type="application/json", body=json.dumps(summary))
            elif "backtest.json" in url:
                route.fulfill(status=200, content_type="application/json", body=json.dumps(backtest))
            elif "ayarlar.json" in url:
                route.fulfill(status=200, content_type="application/json", body=json.dumps({"notify": {"enabled": True, "topic": "masal-test-bell"}}))
            else:
                route.continue_()

        page.route("**/*", route)
        page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        hidden = page.evaluate("() => window.__bellHidden")
        flag = page.evaluate("() => localStorage.getItem('masal_bell')")
        shown = page.evaluate("() => !document.getElementById('bellBtn').hidden")
        chk(hidden == 0 and shown and flag == "1", f"yükleme boyunca zil gizlenmedi ({hidden}, {shown}, {flag})")
        page.evaluate("document.getElementById('bellBtn').click()")
        page.wait_for_timeout(200)
        chk(page.evaluate("() => !document.getElementById('qsh').hidden && document.getElementById('qTitle').textContent === 'Bildirimler'"), "erken dokunuş bildirimleri açar")
        chk(page.evaluate("() => !document.getElementById('bellBtn').hidden && localStorage.getItem('masal_bell') === '1'"), "erken dokunuş zili gizlemez")
        page2 = browser.new_page(viewport={"width": 390, "height": 800})
        page2.add_init_script("localStorage.setItem('masal_pw','test-pw'); localStorage.setItem('masal_bell','1');")
        bare = dict(summary)
        bare["settings"] = {}
        page2.route("**/*", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(bare)) if "summary.json" in route.request.url else route.fulfill(status=200, content_type="application/json", body=json.dumps(backtest)) if "backtest.json" in route.request.url else route.abort() if "ayarlar.json" in route.request.url else route.continue_())
        page2.goto(f"http://127.0.0.1:{port}/index.html", wait_until="domcontentloaded")
        page2.wait_for_timeout(2000)
        chk(page2.evaluate("() => !document.getElementById('bellBtn').hidden && localStorage.getItem('masal_bell') === '1'"), "ayar okunamazsa zil yerinde kalır")
        browser.close()
    srv.shutdown()
else:
    print("  atlandı  tarayıcı testi: playwright yok")

print("GEÇTİ", ok)
