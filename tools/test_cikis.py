"""1.192.6: elle çıkan para uyarısı (OKX TR, OKX Global, KASA); Masal'ın kendi aktarımı uyarı üretmez. python3 tools/test_cikis.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import money as M

ok, bad = 0, []
def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c: bad.append(n)
class N:
    def __init__(s): s.q = []
    def add(s, cat, t, b, p=3, tags=None): s.q.append((cat, t, b, p))
now = int(time.time() * 1000); note = lambda L, t: None
J = {"id": "isim1", "wdId": "77", "dir": "g2k"}
def G(rows, st=None, times=1):
    st = st or {"xfer": {"jobs": [J]}, "money": {"seen": [], "init": True, "gwseen": []}}; n = N()
    for _ in range(times): M.gwscan(st, {}, n, note, rows)
    return n.q, st
row = lambda k, wd, cid="", amt=15.0, ts=now: (f"gwd:{k}", "USDT", amt, ts, wd, cid)
q, st = G([row(1, "1")], times=3)
chk(len(q) == 1 and "Sen yapmadıysan" in q[0][2] and q[0][3] == 5 and q[0][0] == "alerts", "elle Global çekimi bir kez uyarır")
chk(not G([row(2, "77")])[0], "Masal'ın çekimi (çekim kimliği) uyarmaz")
chk(not G([row(3, "5", "isim1")])[0], "yanıtı gelmemiş Masal çekimi (kendi kimliğimiz) uyarmaz")
chk(len(G([row(4, "", "")])[0]) == 1, "kimliksiz çekim Masal'ın sayılmaz")
chk(not G([row(5, "9", ts=now - 9 * 3600_000)], {"money": {"seen": [], "init": True}})[0], "ilk açılışta eski çekimler bildirilmez")
chk(not G(None)[0], "okunamazsa sessiz")

def K(seq):
    st, n = {"xfer": {}}, N()
    for i, (u, e) in enumerate(seq):
        st["xfer"]["kasa"] = {"usdt": u, "eth": e, "ts": i + 1}
        M.kscan(st, {}, n, note); M.kscan(st, {}, n, note)
    return n.q
chk(len(K([(20, .01), (5, .01), (5, .01), (5, .01)])) == 1, "KASA'dan çıkış bir kez uyarır")
chk("15 USDT" in K([(20, .01), (5, .01), (5, .01)])[0][1], "tutar doğru")
chk(not K([(20, .01), (5, .01), (20, .01), (20, .01)]), "anlık eski bakiye uyarı üretmez")
chk(not K([(20, .01), (35, .01), (35, .0095), (35, .009)]), "para gelmesi ve ağ ücreti uyarmaz")
chk(len(K([(20, .01), (20, .001), (20, .001)])) == 1, "ETH çıkışı uyarır")

def T(ev):
    st, n = {"xfer": {"jobs": [J]}, "money": {"seen": [], "init": True, "bal": {}}}, N()
    M.scan(st, {"armed": True}, n, note, ([ev], None, None)); return n.q
chk("Sen yapmadıysan" in T(("wd:1", "cekme", "USDT", 9.0, now, {"wd": "1", "cid": ""}))[0][2], "OKX TR elle çekim uyarısı")
chk("Sen yapmadıysan" not in T(("wd:77", "cekme", "USDT", 9.0, now, {"wd": "77", "cid": ""}))[0][2], "OKX TR Masal aktarımı uyarısız")
chk("Sen yapmadıysan" in T(("bill:1", "cekme", "TRY", 900.0, now))[0][2], "bankaya TL çekimi uyarısı")
chk("Sen yapmadıysan" not in T(("dep:1", "yatirma", "TRY", 900.0, now, {}))[0][2], "yatırma uyarısız")
print(f"{ok} geçti, {len(bad)} kaldı", bad)
sys.exit(1 if bad else 0)
