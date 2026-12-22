"""1.185.1: Kurallar ekranındaki elle testler durdurulabilir; geçişte sıradaki / süren elle testler bir kez durur, eski
kademeyle çıkmış öneri geçersiz sayılır; Futures kuralı ve hisse seçimi yeni kademeyle bir kez yeniden sınanır. Ağ yok.
Çalıştır: python3 tools/test_durdur.py"""
import os, sys, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import kurallar as KR, kural_yen, hisse_sec, global_yen, spot_yen, kaldirac

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


def temiz():
    for m in (kural_yen, hisse_sec, global_yen, spot_yen):
        m._TH.update(t=None, res=None, man=None, stop=False, proc=None)


# 1) durdurulabilir alt süreç: süren elle test kapanır, sonuç yazılmaz
temiz()
th = global_yen._TH
th["man"] = "r1"
out = {}


def kos():
    rid = th.get("man")
    try:
        r = KR.run_scan(th, [sys.executable, "-c", "import time; time.sleep(30)"], timeout=60)
        KR.put_res(th, rid, {"x": 1})
        out["r"] = r.returncode
    except Exception as e:
        out["e"] = str(e)


t = threading.Thread(target=kos)
t.start()
for _ in range(50):
    if th.get("proc") is not None:
        break
    time.sleep(0.05)
k = KR._k({})
k["q"]["gyen"] = {"id": "r1", "ts": int(time.time()), "n": 1, "st": int(time.time())}
t0 = time.time()
chk(KR._stop_one(k, "gyen"), "süren elle test durdu")
t.join(10)
chk(not t.is_alive() and time.time() - t0 < 5, "alt süreç hemen kapandı")
chk("durduruldu" in out.get("e", ""), f"tarama durduruldu diye biter {out}")
chk(th["res"] is None and th["man"] is None and "gyen" not in k["q"], "sonuç yazılmadı, sıradan düştü")
chk(k["msg"]["gyen"]["tone"] == "info" and "durduruldu" in k["msg"]["gyen"]["txt"], "ekranda 'durduruldu' yazısı (gri)")

# 2) geç gelen sonuç: durdurulan elle testin sonucu otomatik sonuç sanılmaz
temiz()
th = kural_yen._TH
th["man"] = None
KR.put_res(th, "eski", {"pick": 1})
chk(th["res"] is None, "elle testin kimliği tutmuyorsa sonuç yazılmaz")
KR.put_res(th, None, {"pick": 1})
chk(th["res"] == {"pick": 1}, "otomatik tarama sonucu yazılır")
th["res"], th["stop"] = None, True
KR.put_res(th, None, {"pick": 1})
chk(th["res"] is None, "durdurulmuş taramanın sonucu yazılmaz")

# 3) sıradaki (henüz başlamamış) test sıradan çıkar; otomatik test ve takvimi etkilenmez
temiz()
k = KR._k({})
k["q"]["syen"] = {"id": "r2", "ts": int(time.time()), "n": 0}
spot_yen._TH["t"] = "otomatik"   # otomatik tarama sürüyor (elle değil)
chk(KR._stop_one(k, "syen") and "syen" not in k["q"], "sıradaki test sıradan çıktı")
chk(spot_yen._TH["t"] == "otomatik" and not spot_yen._TH.get("stop"), "süren otomatik taramaya dokunulmadı")
temiz()

# 4) istek yolu: "hepsini durdur" (kural_req act stop who all)
st = {}
k = KR._k(st)
k["stop_v"] = KR.STOP_ONCE
for w in ("gyen", "hsec", "syen"):
    k["q"][w] = {"id": "q" + w, "ts": int(time.time()), "n": 0}
S = {"kural_req": [{"id": "s1", "ts": int(time.time() * 1000), "act": "stop", "who": "all"}]}
KR.step(st, S)
chk(not k["q"], f"hepsini durdur: sıra boşaldı {k['q']}")
KR.step(st, S)
chk(k["done"].count("s1") == 1, "istek bir kez işlenir")

# 5) tek seferlik geçiş: sıradaki elle testler ve eski öneri düşer, ikinci kez çalışmaz
st = {}
k = KR._k(st)
k["q"]["gyen"] = {"id": "a", "ts": int(time.time()), "n": 1, "st": int(time.time())}
k["q"]["syen"] = {"id": "b", "ts": int(time.time()), "n": 0}
k["pend"]["kyen"] = {"id": "p", "t": int(time.time()), "new": {"brk_h": 48, "sl_atr": 7.0, "tp_atr": 24.0}}
KR.step(st, {})
chk(not k["q"] and not k["pend"] and k["stop_v"] == KR.STOP_ONCE, "geçişte elle testler durdu, eski öneri düştü")
k["q"]["gyen"] = {"id": "c", "ts": int(time.time()), "n": 0}
KR._stop_once(k)
chk("gyen" in k["q"], "geçiş yeniden başlamada tekrar etmez")
temiz()

# 6) yeni kademeyle bir kez yeniden sınama
chk(f"lad={kaldirac.LAD_VER}" in hisse_sec._core_sig(), "hisse seçimi imzası kademe sürümünü içerir")
eski = {"hsec": {"ts": int(time.time()), "core": ",".join(f"{a}={kaldirac.CORE[a]}" for a in sorted(kaldirac.CORE))}}
chk(hisse_sec.due(eski), "eski imzalı hisse seçimi yeniden yapılır")
chk(kural_yen.due({"kyen": {"ts": int(time.time())}}), "eski kademeyle yapılmış Futures taraması yeniden sınanır")
chk(not kural_yen.due({"kyen": {"ts": int(time.time()), "lad": kaldirac.LAD_VER}}), "yeni kademeyle yapılmışsa hafta dolmadan sınanmaz")

print("EKSİK", bad) if bad else None
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
