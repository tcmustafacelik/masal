"""Hız: gzip + açık bağlantı, değişmeyen kayıt/ayar dosyasının yeniden çözülmemesi.
Zaman ölçülmez: bağlantı sayısı, çözme sayısı ve içerik doğrulanır.
Çalıştır: python3 tools/test_hiz.py"""
import gzip
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


# ---------- yerel sunucu: gzip + keep-alive ----------
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    reqs = 0
    conns = 0
    close_first = False
    status = 200
    payload = {"code": "0", "data": [{"instId": "BTC-USDT", "last": "1"}]}
    huge = False

    def setup(self):
        H.conns += 1
        super().setup()

    def log_message(self, *a):
        pass

    def do_GET(self):
        H.reqs += 1
        if H.status != 200:
            body = b'{"msg":"no"}'
            self.send_response(H.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        raw = (b"x" * 5000) if H.huge else json.dumps(H.payload).encode()
        gz = gzip.compress(raw)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(gz)))
        if H.close_first and H.reqs == 1:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(gz)


httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{httpd.server_address[1]}"

from bot import httpcache

H.reqs = H.conns = 0
a = httpcache.get_json(BASE + "/a")
b = httpcache.get_json(BASE + "/b")
chk(a["data"][0]["instId"] == "BTC-USDT" and b["code"] == "0", f"gzip JSON çözülür {a} {b}")
chk(H.reqs == 2, f"iki istek ({H.reqs})")
chk(H.conns == 1, f"ikinci istek aynı bağlantıyı kullanır (bağlantı {H.conns})")

H.close_first = True
H.reqs = H.conns = 0
# önceki keep-alive bağlantısını bırak: yeni sunucu durumu için thread-local sıfırlanır
httpcache._TLS.c = {}
c1 = httpcache.get_json(BASE + "/c")
c2 = httpcache.get_json(BASE + "/d")
chk(c1["code"] == "0" and c2["code"] == "0", "kapanan bağlantıdan sonra yeniden okunur")
chk(H.conns >= 2, f"kapanan bağlantı yenilenir ({H.conns})")
H.close_first = False

H.status = 429
try:
    httpcache.get_json(BASE + "/e")
    chk(False, "429 hata vermeli")
except Exception as e:
    chk(getattr(e, "code", None) == 429, f"429 kodu korunur ({e})")
H.status = 200

H.huge = True
try:
    httpcache.get_bytes(BASE + "/h", limit=100)
    chk(False, "limit aşılınca hata vermeli")
except ValueError as e:
    chk("büyük" in str(e), f"limit ({e})")
H.huge = False

# ---------- kayıt: dosya değişmediyse yeniden çözülmez ----------
from bot import run, vault

td = tempfile.mkdtemp()
run.STATE_FILE = os.path.join(td, "state.json")
run._STATE["key"], run._STATE["st"] = None, None
os.environ["MASAL_VERI_SIFRE"] = "hiz-test-sifre"
vault._SEAL.clear()
vault._OPEN.clear()

st = {"created": 1, "live": {"cash": 12.5, "positions": {}}, "updated": 1}
run.save_state(st)
run._STATE["key"], run._STATE["st"] = None, None  # diskten ilk okuma: önbellek boşken çözülür
n = {"u": 0}
orig = vault.unseal


def counted(box, pw=None):
    n["u"] += 1
    return orig(box, pw)


vault.unseal = counted
a = run.load_state()
u1 = n["u"]
chk(a.get("live", {}).get("cash") == 12.5, f"kayıt çözülür ({a.get('live')})")
chk(u1 >= 1, f"ilk okuma çözer ({u1})")
a["_saved"] = True
b = run.load_state()
chk(n["u"] == u1, f"aynı dosya yeniden çözülmez ({n['u']} vs {u1})")
chk("_saved" not in b, "önceki turun _saved bayrağı yüklemede silinir")
chk(b.get("live", {}).get("cash") == 12.5, "önbellekten aynı nakit")

# dosya dışarıdan değişince yeniden okunur
raw = json.loads(open(run.STATE_FILE, encoding="utf-8").read())
raw["updated"] = 99
open(run.STATE_FILE, "w", encoding="utf-8").write(json.dumps(raw))
c = run.load_state()
chk(c.get("updated") == 99, f"dosya değişince yeniden okunur ({c.get('updated')})")
chk(n["u"] > u1, "dosya değişince yeniden çözülür")
vault.unseal = orig

# ---------- ayar: dosya değişmediyse kutu yeniden açılmaz ----------
from bot import settings

settings.PATH = os.path.join(td, "ayarlar.json")
settings._FILE["key"], settings._FILE["data"] = None, None
settings._GOOD.clear()
box = vault.seal({"paused": False, "budget": 2000, "strategy": "grid", "quote": "USDT"}, z=True)
open(settings.PATH, "w", encoding="utf-8").write(json.dumps({"lang": "tr", "sec": box}))
n2 = {"u": 0}


def counted2(box, pw=None):
    n2["u"] += 1
    return orig(box, pw)


vault.unseal = counted2
s1 = settings.load()
u2 = n2["u"]
chk(s1.get("budget") == 2000 or float(s1.get("budget") or 0) > 0, f"ayar okunur ({s1.get('budget')})")
chk(u2 >= 1, f"ilk ayar okuması çözer ({u2})")
s2 = settings.load()
chk(n2["u"] == u2, f"aynı ayar dosyası yeniden çözülmez ({n2['u']} vs {u2})")
chk(s2.get("strategy") == s1.get("strategy"), "ikinci okuma aynı strateji")

open(settings.PATH, "w", encoding="utf-8").write(json.dumps({
    "lang": "tr", "sec": vault.seal({"paused": True, "budget": 2000, "strategy": "grid", "quote": "USDT"}, z=True)}))
s3 = settings.load()
chk(n2["u"] > u2, "ayar dosyası değişince yeniden çözülür")
chk(s3.get("paused") is True, f"yeni ayar uygulanır ({s3.get('paused')})")
vault.unseal = orig

httpd.shutdown()

print(f"{ok} geçti, {len(bad)} kaldı")
for x in bad:
    print(" -", x)
sys.exit(1 if bad else 0)
