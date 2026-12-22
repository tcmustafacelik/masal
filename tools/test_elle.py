"""Elle (borsa / soğuk cüzdan tarafı) işlem eşitlemesi (1.180): borsada ya da Simya cüzdanında elle alınan coin
masaya "borsadan / cüzdandan alındı" etiketiyle katılır, elle satılan coin satış olarak yazılır ve para masada kalır;
geçişteki aktarım parası, botun az önce sattığı coin ve ana coinler katılmaz. Çalıştır: python3 tools/test_elle.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import gspot as G, live as Lv, meme_gercek as M, okx

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


ts = int(time.time() * 1000)

# ---------- OKX Global (gspot) ----------
def gR(**k):
    R = {"phys": 20.0, "cash": 30.0, "start": 50.0, "eq": 50.0, "pending": {}, "log": [], "guard": {}, "positions": {},
         "trades": [], "stats": {"buys": 0, "sells": 0}, "rpnl": 0.0, "halt": ""}
    R.update(k)
    return R

G.HAND["busy"] = G._hand_busy({"jobs": [], "log": []})
G.HAND["off"] = False
R = gR()
out = G._hand_adopt(R, {"XRP": 10.0, "USDT": 20.0, "PEPE": 1000.0}, {"XRP": 2.0, "PEPE": 0.000001}, 20.0, ts)
p = R["positions"].get("XRP-USDT")
chk(p and p["lots"][0]["hand"] and abs(p["lots"][0]["cost"] - 20.0) < 1e-9, f"XRP katıldı {R['positions']}")
chk(p and p["lots"][0].get("est") and "katılma anı fiyatı" in R["trades"][-1]["reason"], "dolum yoksa maliyet katılma anı fiyatı diye yazılır")
chk("PEPE-USDT" not in R["positions"], "5 USDT altı (toz) katılmaz")
chk(abs(R["start"] - 70.0) < 1e-6 and abs(R["cash"] - 30.0) < 1e-6, f"dışarıdan geldi: başlangıç arttı, nakit aynı {R['start']} {R['cash']}")
chk(R["trades"][-1]["hand"] and "borsadan alındı" in R["trades"][-1]["reason"], "işlem satırı etiketli")
# borsa dolumu varsa maliyet o fiyattır
R = gR()
G._hand_adopt(R, {"XRP": 10.0}, {"XRP": 2.0}, 20.0, ts, [{"instId": "XRP-USDT", "side": "buy", "fillSz": "10", "fillPx": "1.8"}])
p = R["positions"].get("XRP-USDT")
chk(p and not p["lots"][0].get("est") and abs(p["lots"][0]["cost"] - 18.0) < 1e-9 and "borsa dolum fiyatı" in R["trades"][-1]["reason"],
    f"dolum fiyatı maliyet oldu {p}")
# masanın parasıyla alındı: phys 20 ama işlem hesabında 8 USDT var (12 USDT alıma gitti)
R = gR()
G._hand_adopt(R, {"ADA": 30.0}, {"ADA": 0.4}, 8.0, ts)
chk(abs(R["phys"] - 8.0) < 1e-6 and abs(R["cash"] - 18.0) < 1e-6 and abs(R["start"] - 50.0) < 1e-6, f"masanın parası kullanıldı {R}")
# elde olan coine elle ekleme: yalnız fazlası yeni kademe
R = gR(positions={"XRP-USDT": {"lots": [{"qty": 5.0, "cost": 10.0, "entry": 2.0, "ts": ts}], "ts": ts}})
G._hand_adopt(R, {"XRP": 9.0}, {"XRP": 2.0}, 20.0, ts)
L_ = R["positions"]["XRP-USDT"]["lots"]
chk(len(L_) == 2 and abs(L_[1]["qty"] - 4.0) < 1e-6 and L_[1]["hand"], f"Global: fazla 4 XRP ayrı kademe {L_}")
R = gR(positions={"XRP-USDT": {"lots": [{"qty": 5.0, "cost": 10.0, "entry": 2.0, "ts": ts}], "ts": ts}})
G._hand_adopt(R, {"XRP": 5.01}, {"XRP": 2.0}, 20.0, ts)
chk(len(R["positions"]["XRP-USDT"]["lots"]) == 1, "Global: küçük fark (ücret yuvarlaması) katılmaz")
# bitmiş / başarısız aktarım işi 7 gün kayıtta dursa da katılım açık kalır (HAND["busy"] iş listesinden hesaplanır)
G.HAND["busy"] = G._hand_busy({"jobs": [{"id": "a", "stage": "done", "ts": ts - 2 * 86400_000},
                                       {"id": "b", "stage": "failed", "ts": ts - 86400_000}], "log": []})
chk(not G.HAND["busy"], "bitmiş aktarım işi meşgul sayılmaz")
R = gR()
G._hand_adopt(R, {"XRP": 10.0, "SOL": 1.0, "USDC": 20.0}, {"XRP": 2.0, "SOL": 150.0, "USDC": 1.0}, 20.0, ts)
chk("XRP-USDT" in R["positions"], "bitmiş iş varken XRP katılır")
chk("SOL-USDT" not in R["positions"] and "USDC-USDT" not in R["positions"], "SOL ve USDC (STABLE) katılmaz")
# aktarım sürüyor: katılmaz
R = gR()
G.HAND["busy"] = G._hand_busy({"jobs": [{"id": "c", "stage": "sent", "ts": ts}], "log": []})
chk(G.HAND["busy"] and not G._hand_adopt(R, {"XRP": 10.0}, {"XRP": 2.0}, 20.0, ts) and not R["positions"], "süren aktarımda katılmaz")
G.HAND["busy"] = G._hand_busy({"jobs": [], "log": []})
# az önce bot sattı: katılmaz
R = gR(trades=[{"ts": ts - 60_000, "inst": "XRP-USDT", "side": "SAT", "pnl": 0.1}])
G._hand_adopt(R, {"XRP": 10.0}, {"XRP": 2.0}, 20.0, ts)
chk(not R["positions"], "botun az önce sattığı coin (eski bakiye) katılmaz")
# elle satış: 5 XRP (maliyet 10) satıldı, işlem hesabında USDT arttı
G._SNAP["bid"]["XRP-USDT"] = 2.2
R = gR(positions={"XRP-USDT": {"lots": [{"qty": 5.0, "cost": 10.0, "entry": 2.0, "ts": ts}], "ts": ts}})
FL = [{"instId": "XRP-USDT", "side": "sell", "fillSz": "5", "fillPx": "2.2", "ts": str(ts + 1000)}]
r = G._hand_sale(R, "XRP-USDT", R["positions"]["XRP-USDT"], 5.0, 0.0, 31.0, ts + 2000, FL)
chk(r and "XRP-USDT" not in R["positions"] and abs(R["cash"] - 41.0) < 1e-6 and abs(R["phys"] - 31.0) < 1e-6, f"elle satış kayda geçti {R}")
chk(R["trades"][-1]["hand"] and abs(R["trades"][-1]["pnl"] - 1.0) < 1e-6 and abs(R["rpnl"] - 1.0) < 1e-6, "sonuç kâr/zarara girdi")
# USDT artmadı (coin çekildi): satış sayılmaz
R = gR(positions={"XRP-USDT": {"lots": [{"qty": 5.0, "cost": 10.0, "entry": 2.0, "ts": ts}], "ts": ts}})
chk(not G._hand_sale(R, "XRP-USDT", R["positions"]["XRP-USDT"], 5.0, 0.0, 20.0, ts, FL), "USDT artmadıysa eski yol")
# 1.183.2: USDT arttı ama borsada satış dolumu yok (coin çekildi, USDT Futures'ın): satış sayılmaz
R = gR(positions={"XRP-USDT": {"lots": [{"qty": 5.0, "cost": 10.0, "entry": 2.0, "ts": ts}], "ts": ts}})
chk(not G._hand_sale(R, "XRP-USDT", R["positions"]["XRP-USDT"], 5.0, 0.0, 31.0, ts, []), "dolum kanıtı yoksa satış sayılmaz")
chk(not G._hand_sale(R, "XRP-USDT", R["positions"]["XRP-USDT"], 5.0, 0.0, 31.0, ts, None), "dolumlar okunamadıysa satış sayılmaz")
# kısmi elle satış
R = gR(positions={"XRP-USDT": {"lots": [{"qty": 10.0, "cost": 20.0, "entry": 2.0, "ts": ts}], "ts": ts}})
G._hand_sale(R, "XRP-USDT", R["positions"]["XRP-USDT"], 10.0, 6.0, 40.0, ts + 2000, [{"instId": "XRP-USDT", "side": "sell", "fillSz": "4", "fillPx": "2.2", "ts": str(ts + 1000)}])
l = R["positions"]["XRP-USDT"]["lots"][0]
chk(abs(l["qty"] - 6.0) < 1e-6 and abs(l["cost"] - 12.0) < 1e-6 and abs(R["cash"] - 38.8) < 1e-6, f"kısmi: kalan 6 {l} {R['cash']}")

# ---------- OKX TR (live) ----------
class Api:
    def __init__(s, px):
        s.px = px
    def _req(s, m, path, *a):
        if "fills" in path:
            return list(getattr(s, "fills", []) or [])
        inst = path.split("instId=")[-1]
        return [{"bidPx": str(s.px.get(inst, 0)), "last": str(s.px.get(inst, 0))}]


def lp(px, **k):
    o = Lv.LivePortfolio.__new__(Lv.LivePortfolio)
    o.s = {"cash": 1000.0, "start_cash": 2000.0, "positions": {}, "trades": [], "log": [], "last_prices": {}, "day": {"start_equity": 2000.0}}
    o.s.update(k)
    o.armed, o.cfg, o.api = True, {}, Api(px)
    o.prot = []
    o._protect = lambda ts, inst, lot: o.prot.append(inst)
    o._emit = lambda *a, **kk: None
    o._note = lambda ts, t: o.s["log"].append(t)
    return o

okx_rate = okx.rate
okx.rate = lambda q: 1.0 if q == "TRY" else 35.0
o = lp({"AVAX-TRY": 1000.0})
n = o.adopt_hand({"AVAX": 0.5, "TRY": 1000.0, "SHIB": 10.0}, free=1000.0, quote="TRY")
pos = o.s["positions"].get("AVAX-TRY")
chk(n == 1 and pos and pos["lots"][0]["hand"] and abs(pos["lots"][0]["cost"] - 500.0) < 1e-6 and o.prot == ["AVAX-TRY"], f"TR: AVAX katıldı, koruma kuruldu {o.s['positions']}")
chk(pos["lots"][0].get("est") and "katılma anı fiyatı" in o.s["trades"][-1]["reason"], "TR: dolum yoksa maliyet katılma anı fiyatı")
chk(abs(o.s["start_cash"] - 2500.0) < 1e-6 and abs(o.s["cash"] - 1000.0) < 1e-6, "TR: nakit borsadakiyle aynı: dışarıdan geldi, başlangıç arttı")
o = lp({"AVAX-TRY": 1000.0})
o.api.fills = [{"instId": "AVAX-TRY", "side": "buy", "fillSz": "0.5", "fillPx": "900"}]
o.adopt_hand({"AVAX": 0.5, "TRY": 1000.0}, free=1000.0, quote="TRY")
pos = o.s["positions"].get("AVAX-TRY")
chk(pos and not pos["lots"][0].get("est") and abs(pos["lots"][0]["cost"] - 450.0) < 1e-6, f"TR: dolum fiyatı maliyet {pos}")
chk(abs(o.s["start_cash"] - 2450.0) < 1e-6, "TR: dolum maliyeti başlangıca yazılır")
o = lp({"AVAX-TRY": 1000.0})
o.adopt_hand({"AVAX": 0.5}, free=600.0, quote="TRY")
chk(abs(o.s["cash"] - 600.0) < 1e-6 and abs(o.s["start_cash"] - 2100.0) < 1e-6, f"TR: 400 TL masanın parasıyla {o.s['cash']} {o.s['start_cash']}")
o = lp({"AVAX-TRY": 1000.0}, trades=[{"ts": ts, "inst": "AVAX-TRY", "side": "SAT"}])
chk(o.adopt_hand({"AVAX": 0.5}, free=1000.0, quote="TRY", snap_ts=ts) == 0, "TR: botun az önce sattığı coin katılmaz")
o = lp({"AVAX-TRY": 1000.0}, positions={"AVAX-TRY": {"lots": [{"qty": 0.5, "cost": 480.0, "entry": 960.0, "ts": ts}]}})
o.adopt_hand({"AVAX": 0.8}, free=1000.0, quote="USDT")
L_ = o.s["positions"]["AVAX-TRY"]["lots"]
chk(len(L_) == 2 and abs(L_[1]["qty"] - 0.3) < 1e-6 and "AVAX-USDT" not in o.s["positions"], f"TR: elle eklenen 0,3 AVAX aynı pariteye kademe {o.s['positions']}")
o = lp({}); o.cfg = {"hand_sync": False}
chk(o.adopt_hand({"AVAX": 0.5}, free=1000.0) == 0, "TR: ayar kapalıysa katılmaz")
okx.rate = okx_rate

# ---------- Simya cüzdanı (meme_gercek) ----------
M._HAND_CK.clear()
R = {"pos": {}, "trades": [], "log": [], "sol": 1.0, "solpx": 100.0, "start": 50.0, "dead": ""}
h = {"MintA": {"ui": 100.0, "raw": 100, "dec": 0}, M.USDC: {"ui": 5.0, "raw": 5, "dec": 6}, "Tiny": {"ui": 1.0, "raw": 1, "dec": 0}}
M._jup_prices = lambda ms: {}
M._hand_adopt(R, {"real": True}, {"MintA": 0.2, "Tiny": 0.1}, h, 1.2)  # SOL 0,2 düştü (20 USDT): elle alım
p = R["pos"].get("MintA")
chk(p and p["hand"] and abs(p["cost"] - 20.0) < 1e-6 and R["start"] == 50.0, f"Simya: elle alım katıldı, başlangıç aynı {R}")
chk(M.USDC not in R["pos"] and "Tiny" not in R["pos"] and "Tiny" in R.get("dust", {}), "Simya: ana coin katılmaz, küçük token toz listesinde")
R2 = {"pos": {}, "trades": [], "log": [], "sol": 1.0, "solpx": 100.0, "start": 50.0, "dead": ""}
M._HAND_CK.clear()
M._hand_adopt(R2, {"real": True}, {"MintA": 0.2}, {"MintA": {"ui": 100.0, "raw": 100, "dec": 0}}, 1.0)  # SOL düşmedi
chk(abs(R2["start"] - 70.0) < 1e-6 and R2["pos"]["MintA"]["why"] == "elle yatırıldı", "Simya: dışarıdan gelen token kâr sayılmaz")
R3 = {"pos": {}, "trades": [], "log": [], "sol": 1.0, "solpx": 100.0, "start": 50.0, "dead": ""}
M._HAND_CK.clear()
M._hand_adopt(R3, {"real": False}, {"MintA": 0.2}, {"MintA": {"ui": 100.0, "raw": 100, "dec": 0}}, 1.2)
chk(not R3["pos"], "Simya: gerçek masa kapalıyken katılmaz")
# ana coin değeri: ilk ölçümde başlangıca eklenir (kâr görünmez)
R4 = {"start": 50.0}
M._btcpx = lambda: 100000.0
v = M._bases(R4, {M.USDT: {"ui": 3.0}, M.CBBTC: {"ui": 0.0001}})
chk(abs(v - 13.0) < 1e-6 and abs(R4["start"] - 63.0) < 1e-6, f"Simya: USDT + BTC değeri masada {v} {R4}")
v = M._bases(R4, {M.USDT: {"ui": 4.0}, M.CBBTC: {"ui": 0.0001}})
chk(abs(R4["start"] - 63.0) < 1e-6, "Simya: sonraki ölçümde başlangıç değişmez")

# Simya otomatik toz çevirme (1.181.0)
calls = []
M._dust = lambda key, R, only=None, to="SOL", quiet=False: calls.append((set(only or ()), to, quiet))
R5 = {"dust": {"MintD": {"usd": 0.3}}, "pos": {}}
M._dust_auto("k", R5, {"real": True})
chk(calls and calls[-1] == ({"MintD"}, "SOL", True), f"Simya: toz SOL'a kendiliğinden çevrilir {calls}")
R5b = {"dust": {"Unk": {"usd": 0.0, "unk": True}, "Tiny": {"usd": 0.02}, "Ok": {"usd": 0.3}}, "pos": {}}
M._dust_auto("k", R5b, {"real": True})
chk(calls[-1][0] == {"Ok"}, f"Simya: fiyatı bilinmeyen ve 0,05 altı artık otomatik çevrilmez {calls[-1]}")
M._dust_auto("k", R5, {"real": True})
chk(len(calls) == 2, "Simya: 6 saat dolmadan yeniden denenmez")
R6 = {"dust": {"MintD": {"usd": 0.3}}, "pos": {}}
M._dust_auto("k", R6, {"real": True, "dust_auto": False})
M._dust_auto("k", {"dust": {}, "pos": {}}, {"real": True})
M._dust_auto("k", dict(R6), {"real": False})
chk(len(calls) == 2, "Simya: anahtar kapalı / toz yok / masa kapalı iken çevrilmez")
R7 = {"dust": {"MintD": {"usd": 0.3}}, "pos": {}, "dust_fail": {"MintD": time.time()}}
M._dust_auto("k", R7, {"real": True})
chk(len(calls) == 2 and not R7.get("dust_ts"), "Simya: çevrilemeyen artık bir gün sonra yeniden denenir")

# 1.182.0 anlık eşitleme: fiyatı bilinmeyen yeni token 30 sn sonra yeniden sorulur; "eşleştir" bekleme listesini siler
M._HAND_CK.clear()
R8 = {"pos": {}, "trades": [], "dust": {}, "start": 50.0, "sol": 1.0, "solpx": 100.0, "value": 50.0, "equity": []}
M._jup_prices = lambda ms: {}
M._hand_adopt(R8, {"real": True}, {}, {"MintN": {"ui": 10.0, "raw": 10, "dec": 0}}, 1.0)
chk("MintN" not in R8["pos"] and M.HAND_RECHECK - 31 <= time.time() - M._HAND_CK["MintN"] <= M.HAND_RECHECK - 29,
    "Simya: fiyatı henüz bilinmeyen token 30 sn sonra yeniden sorulur")
chk(R8.get("dust", {}).get("MintN", {}).get("unk"), "Simya: fiyatı bilinmeyen token toz listesinde unk")
# hand_sync kapalı: büyük token katılmaz, küçük artık yine toz listesine yazılır
M._HAND_CK.clear()
R9 = {"pos": {}, "trades": [], "dust": {}, "start": 50.0, "sol": 1.0, "solpx": 100.0}
M._jup_prices = lambda ms: {}
M._hand_adopt(R9, {"real": True, "hand_sync": False}, {"Tiny": 0.1, "MintA": 0.2},
              {"Tiny": {"ui": 1.0, "raw": 1, "dec": 0}, "MintA": {"ui": 100.0, "raw": 100, "dec": 0}}, 1.0)
chk(not R9["pos"] and "Tiny" in R9.get("dust", {}) and "MintA" not in R9.get("dust", {}),
    f"Simya: hand_sync kapalıyken toz yazılır, büyük token katılmaz {R9}")
M._Q.queue.clear(); M.request_sync()
chk(not M._HAND_CK, "Simya: eşleştir bekleyen tokenlere hemen yeniden baktırır")
from bot import run as RUN, kaldirac_gercek as KG
RUN.desk_commands({}, {"desk_cmd": [{"id": "sp1", "ts": time.time() * 1000, "desk": "spot", "act": "sync"}]})
chk(RUN._SPOT.get("now") and RUN._OKXT.get("force"), "OKX TR: eşleştir bakiyeyi ve hesabı hemen okutur")
KG._ORPH["SOL"] = time.time(); KG.request_sync()
chk(not KG._ORPH, "Futures: eşleştir elle pozisyona beklemeden baktırır")

# 1.183.2: OKX TR: coin azaldı ve nakit arttı ama borsada satış dolumu yok → "elle satıldı" sayılmaz; dolum varsa sayılır
for fills, want in (([], False), ([{"instId": "AVAX-TRY", "side": "sell", "fillSz": "0.5", "fillPx": "1000", "ts": str(ts + 5000)}], True)):
    o = lp({"AVAX-TRY": 1000.0}, positions={"AVAX-TRY": {"lots": [{"qty": 0.5, "cost": 450.0, "entry": 900.0, "ts": ts}]}},
           last_prices={"AVAX-TRY": 1000.0}, missing={"AVAX-TRY": int(time.time() * 1000) - 120_000})
    o.api.fills = fills
    o._is_unsure = lambda inst: False
    o.reconcile = lambda only=None: None
    o.cancel_items = lambda items: None
    try:
        o.check_holdings(have={"AVAX": 0.0}, base={"AVAX-TRY": 0.5}, pending={}, free=1500.0)
    except Exception as e:
        bad.append(f"check_holdings hata: {e!r}")
    sold = any("borsadan satıldı" in str(t.get("reason")) for t in o.s["trades"])
    chk(sold == want, f"TR elle satış kanıtı (dolum {'var' if fills else 'yok'}): satış {sold}")
print(f"SONUÇ {ok} / {ok + len(bad)}")
for b in bad:
    print("HATA:", b)
sys.exit(1 if bad else 0)
