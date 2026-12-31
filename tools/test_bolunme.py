"""1.201.0: hisse bölünmesi / ters bölünme (OKX şirket olayları). Ağ yok. Çalıştır: python3 tools/test_bolunme.py
Masanın bölünmeden önce kapatması ve giriş engeli tools/test_1228.py'de."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import bolunme as B

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


now = lambda: int(time.time() * 1000)
H = 3600_000


def olay(k_from, k_to, typ, st="COMPLETED", at=None, eid="e1"):
    at = at if at is not None else now() - 600_000
    iso = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(at / 1000)) + ".000Z"
    return [{"dataStatus": "SUCCESS", "events": [{"caEventId": eid, "eventVersion": 1, "underlying": "SNXX",
             "actionType": typ, "caClass": "SPLIT", "ratioFrom": k_from, "ratioTo": k_to, "status": st,
             "plannedCutoverAt": iso, "instruments": [{"instId": "SNXX-USDT-SWAP", "state": "live"}]}]}]


def kur_olay(data, ok_=True):
    """Önbelleği doldurur; zorla okuma da aynı listeyi döndürür (ya da ok_=False: OKX'e ulaşılamıyor)."""
    B._C.clear()
    if ok_:
        ev = B._parse(data)
        B._C["SNXX"] = {"t": time.time(), "ok": True, "ev": ev}
        B._fetch = lambda c: B._parse(data)
    else:
        def hata(c):
            raise OSError("ağ yok")
        B._fetch = hata


B.watch = lambda *a, **k: None  # arka plan iş parçacığı açılmaz

# ---------- 1) modül ----------
e = B._parse(olay("8", "1", "REVERSE_STOCK_SPLIT"))[0]
chk(abs(e["k"] - 8) < 1e-9, f"1'e 8 ters bölünme: fiyat ×8 ({e['k']})")
e = B._parse(olay("1", "8", "REVERSE_STOCK_SPLIT"))[0]
chk(abs(e["k"] - 8) < 1e-9, "oran ters yazılsa da ters bölünmede fiyat artar")
e = B._parse(olay("1", "2", "STOCK_SPLIT"))[0]
chk(abs(e["k"] - 0.5) < 1e-9, f"2'ye 1 bölünme: fiyat ×0,5 ({e['k']})")
chk(not B._parse([{"events": [{"actionType": "CASH_DIVIDEND", "ratioFrom": "", "ratioTo": "", "plannedCutoverAt": "2026-12-03T01:00:00Z"}]}]),
    "temettü bölünme sayılmaz")
kur_olay(olay("8", "1", "REVERSE_STOCK_SPLIT"))
chk([e["id"] for e in B.cached("SNXX")] == ["e1"] and B.cached("NVDA") is None, "önbellek: okunmamış hisse None (yeni giriş yok)")
kur_olay(None, ok_=False)
chk(B.get("SNXX", force=True) is None and B.cached("SNXX") is None, "okunamayan takvim 'olay yok' sayılmaz")
B._C["SNXX"] = {"t": 0, "ok": True, "ev": [{"id": "x"}]}
chk(B.get("SNXX", force=True) == [{"id": "x"}] and B.cached("SNXX") == [{"id": "x"}], "okunamazsa eski liste kullanılır")
print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
