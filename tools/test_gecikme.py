"""1.210.5: cüzdan / borsa listesi alım ya da satıştan sonra bir süre ESKİ miktarı verirse yanlış stop, fazla satış, çift maliyet
ve sahte yatırma olmaz (Simya `_sync`, `_sell`, `_buy`; Futures `_sync`). Kurgu rakamlar. python3 tools/test_gecikme.py"""
import copy, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from bot import kaldirac_gercek as K, meme_gercek as M

ok, bad = 0, []
def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c: bad.append(n)

now = lambda: int(time.time() * 1000)
MINT = "TestMint11111111111111111111111111111111111"
H, SOLB, PX, sent, FAIL = {}, [0.05], [1.0], [], []
uyku = time.sleep
M.time.sleep = lambda s: None
M._solpx = lambda: 100.0
M._sol_ok = lambda a, p: SOLB[0]
M._sol = lambda a: SOLB[0]
M._holdings = lambda a: copy.deepcopy(H)
M._bases = lambda R, h: None
M._flow_check = lambda *a: None
M._hand_adopt = lambda *a: None
M._jup_prices = lambda ms: {}
M._still = lambda a, m: False
M.close_empty = lambda *a: None
def swap(k, a, i, o, amt):
    sent.append((i == MINT, int(amt)))
    return {"priceImpact": 0, "outAmount": int(amt / 1000 * PX[0] / 100 * 1e9) if i == MINT else int(amt / 1e9 * 100 / PX[0] * 1000)}
def execute(k, o):
    if FAIL: raise OSError("yanıt yok")
    return {"outputAmountResult": o["outAmount"], "signature": "s"}
M._swap, M._execute = swap, execute
cfg = {**M.DEFAULT, "real": True, "max_hold_h": 4, "trail_from": 30, "sl_pct": 15, "max_slip": 3, "max_loss": 0, "max_pos": 5, "tp_pct": 100, "size_pct": 30}
def W(raw):
    H.clear()
    if raw: H[MINT] = {"raw": raw, "ui": raw / 1000}
def desk(raw, cost, ago=3_600_000, **k):
    sent.clear(); t = now() - ago
    R = M._new(cfg)
    R.update({"addr": "A", "sol": SOLB[0], "solpx": 100.0, "start": 20.0, "dead": "", "trades": [], "base1": 1})
    R["pos"] = {MINT: {"sym": "X", "ts": t, "buy_ts": t, "sol_in": .1, "cost": cost, "raw": raw, "ui": raw / 1000, "px": 1, "val": raw / 1000 * PX[0], "why": "", **k}}
    return R
S = lambda R: M._sync(R, cfg, {MINT: PX[0]}, {MINT}, None)
P = lambda R: R["pos"].get(MINT) or {}
yeni = lambda: {"add_ts": now(), "buy_ts": now(), "adds": 1}

# 1) kısmi satıştan sonra satış öncesi miktar okunursa: maliyet şişmez, sonra yanlış stop satışı olmaz
PX[0] = 1.5; R = desk(10000, 10.0, 120_000); W(10000)
M._sell(None, R, MINT, "kâr al", cfg, .5); S(R); W(5000); S(R)
chk(P(R).get("cost") == 5.0 and R["start"] == 20.0 and len(sent) == 1, f"kısmi satış sonrası eski okuma {P(R)} {sent}")
# 2) ekleme gecikirken tam satış: görünen kısım satılır, maliyeti orantılı; kalan kayıtta ve satışı sürer
PX[0] = 1.0; R = desk(20000, 20.0, **yeni()); W(10000)
M._sell(None, R, MINT, "masa kapatıldı", cfg)
chk(sent == [(True, 10000)] and R["trades"][-1]["pnl"] == 0 and P(R).get("raw") == 10000 and P(R).get("closing"), f"gecikmede tam satış {R['trades']} {P(R)}")
W(10000); P(R)["add_ts"] = 1; S(R)
chk(MINT not in R["pos"] and sent == [(True, 10000)] * 2 and R["trades"][-1]["pnl"] == 0, f"kalan sonraki eşitlemede satılır {sent}")
# 2b) kalan hiç gelmezse (ücretli token) maliyeti zarar yazılır, sessizce kaybolmaz
R = desk(20000, 20.0, **yeni()); W(18000); M._sell(None, R, MINT, "zarar kes", cfg); W(0); P(R)["add_ts"] = 1; S(R); S(R)
chk(MINT not in R["pos"] and abs(sum(t["pnl"] for t in R["trades"]) + 2) < .01, f"gelmeyen kalan zarar yazılır {R['trades']}")
# 2c) gecikmede kısmi satış istenen miktarı aşmaz
R = desk(20000, 20.0, **yeni()); W(10000); M._sell(None, R, MINT, "kâr al", cfg, .25)
chk(sent == [(True, 5000)] and P(R)["raw"] == 15000 and P(R)["cost"] == 15.0, f"gecikmede kısmi satış {sent} {P(R)}")
# 3) yanıtı kaybolan ekleme: para masanın kendi SOL'u; başlangıç artmaz (sahte yatırma / sahte zarar yok)
SOLB[0] = .15; R = desk(10000, 10.0); SOLB[0] = .05; W(20000); S(R); S(R)
chk(R["start"] == 20.0 and P(R)["cost"] == 20.0, f"yanıtsız ekleme {R['start']} {P(R)['cost']}")
SOLB[0] = .05; R = desk(10000, 10.0); R["buy_pend"] = {MINT: now()}; W(20000); S(R); S(R)
chk(R["start"] == 20.0 and P(R)["cost"] == 20.0 and not R["buy_pend"], "yanıtsız ekleme (SOL önceden okunmuş)")
# dışarıdan gelen token hâlâ yatırmadır
R = desk(10000, 10.0); W(20000); S(R); S(R)
chk(R["start"] == 30.0 and P(R)["cost"] == 20.0, "dışarıdan gelen token başlangıca eklenir")
# 4) elle eşitleme kapalı: kullanıcının fazlası hiç satılmaz
cfg["hand_sync"] = False; R = desk(10000, 10.0); W(50000); S(R); M._sell(None, R, MINT, "kâr al", cfg, .5); W(45000); S(R); MINT in R["pos"] and M._sell(None, R, MINT, "kâr al", cfg)
chk(sum(a for _, a in sent) == 10000, f"yalnız masanın payı satılır {sent}"); cfg.pop("hand_sync")
# 5) cüzdanda artık varken yeni alım
SOLB[0] = .5; R = desk(1, 1.0); R["pos"] = {}; W(100)
M._buy(None, R, ["buy", MINT, "X", "deneme"], {**cfg, "_paper": None})
r0 = P(R).get("raw") or 0; st0 = R["start"]; c0 = P(R).get("cost"); S(R); W(r0 + 100); S(R)
chk(r0 > 1000 and P(R).get("cost") == c0 and R["start"] == st0, f"artıklı yeni alım {r0} {c0} {P(R)}")
# 6) koruma bekleyen satış denemesi varken ve %10,5'lik eklemede de çalışır
for ek in ({"sell_try": {"ts": now(), "sol0": .05, "reason": "x"}}, {"tp_due": .25, "tp_due_ts": now()}):
    R = desk(20000, 20.0, **yeni(), **ek); W(10000); S(R); chk(P(R)["cost"] == 20.0 and P(R)["raw"] == 20000, f"bekleyen satışla gecikme {list(ek)}")
R = desk(11050, 11.05, **yeni()); W(10000); S(R); W(11050); S(R); chk(P(R)["cost"] == 11.05, "%10,5 ekleme")

# 8) satış gitmeden "kalan" işaretlenmez; sonra yanıtsız gerçekleşen tam satış gerçek sonucuyla yazılır
SOLB[0] = .05; R = desk(20000, 20.0, **yeni()); W(10000); FAIL.append(1)
try: M._sell(None, R, MINT, "zarar kes", cfg)
except OSError: pass
FAIL.clear(); chk(not P(R).get("rest") and P(R).get("sell_try"), "başarısız satışta kalan işareti")
W(0); P(R)["add_ts"] = 1; SOLB[0] = .25; S(R); S(R)
chk(MINT not in R["pos"] and abs(R["trades"][-1]["pnl"]) < .01, f"yanıtsız tam satış {R['trades']}")
# 8b) yanıtsız satış yalnız görünen yarıyı sattıysa o yarının sonucu yazılır, kalan doğru maliyetle sürer
SOLB[0] = .05; R = desk(20000, 20.0, **yeni()); W(10000); FAIL.append(1)
try: M._sell(None, R, MINT, "zarar kes", cfg)
except OSError: pass
FAIL.clear(); W(10000); P(R)["add_ts"] = 1; SOLB[0] = .15; S(R)
chk(P(R).get("cost") == 10.0 and P(R)["raw"] == 10000 and len(R["trades"]) == 1 and abs(R["trades"][0]["pnl"]) < .01, f"yanıtsız yarım satış {P(R)} {R['trades']}")
# 9) kademe satışından hemen sonra kullanıcı cüzdanın SOL'uyla ekleme yaparsa hemen katılır, başlangıç artmaz
SOLB[0] = .15; R = desk(5000, 5.0, 120_000); R["trades"] = [{"ts": now() - 60000, "mint": MINT, "side": "SAT", "pnl": 0, "usd": 1}]; SOLB[0] = .05; W(15000); S(R)
chk(P(R)["cost"] == 15.0 and R["start"] == 20.0 and P(R)["raw"] == 15000, f"satış sonrası gerçek ekleme {P(R)} {R['start']}")
# 10) botun bekleyen alım işareti katılınca silinir (tam satıştan sonra token yeniden sahiplenilmez)
SOLB[0] = .15; R = desk(10000, 10.0); R["buy_pend"] = {MINT: now()}; SOLB[0] = .05; W(20000); S(R); S(R)
chk(not R["buy_pend"], "bekleyen alım işareti kaldı")
SOLB[0] = .05
# 11) kesintili token (%15): ilk dakikadaki zarar kes eldekinin hepsini satar, hayalet kalan bırakmaz, zarar tam yazılır
R = desk(10000, 10.0, 30_000, ui=0.0, add_ts=now()); W(8500); M._sell(None, R, MINT, "zarar kes", cfg)
chk(MINT not in R["pos"] and sent == [(True, 8500)] and R["trades"][-1]["pnl"] == -1.5, f"kesintili token {sent} {R['trades']} {P(R)}")
# 12) kesin başarısız satıştan sonra ilk kez görülen az miktar satış sayılmaz
R = desk(10000, 10.0, 30_000, ui=0.0, add_ts=1, sell_try={"ts": now(), "sol0": .05, "reason": "zarar kes"}); W(8500); S(R)
chk(not R["trades"] and P(R).get("cost") == 10.0 and P(R)["raw"] == 8500, f"olmayan satış {R['trades']} {P(R)}")
# 13) gelmeyen kalan bir dakika sonra kayıttan düşer; bu sürede elle eklenen satılmaz
R = desk(3000, 3.0, 90_000, ui=0.0, add_ts=1, closing="zarar kes", rest=True); W(0); S(R); S(R)
chk(MINT not in R["pos"] and R["trades"][-1]["pnl"] == -3, "kalan kayıttan düşmedi")
SOLB[0] = .5; R = desk(3000, 3.0, 90_000, ui=0.0, add_ts=1, closing="zarar kes", rest=True)
M._buy(None, R, ["buy", MINT, "X", "elle", {"usd": 10, "id": "a1"}], cfg)
chk(P(R).get("adds") == 1 and not P(R).get("closing") and not P(R).get("rest"), f"ekleme eski satış işaretini siler {P(R)}")
SOLB[0] = .05
# 7) Futures: ekleme / kademe satışından hemen sonra eski liste; sonra gerçek değişiklik yine görülür
class Desk:
    n = 1.0
    def balance(s): return 90.0, 90.0
    def positions(s): return {"BTC": {"pos": str(s.n), "avgPx": "100", "markPx": "90", "last": "90", "upl": "-10", "margin": "30", "mgnMode": "isolated"}}
    def funding(s, c): return 0.0
    def specs(s): return {"BTC-USDT-SWAP": {"lotSz": 1.0, "minSz": 1.0, "ctVal": 1.0}}
    def __getattr__(s, k): return lambda *a, **kw: True
C = {"real": True, "real_budget": 100.0, "max_loss": 70, "daily_loss_pct": 50, "coins": ["BTC"], "_harvest": False, "auto": True}
def vadeli(ct, live, **k):
    r, d = K._new({}), Desk(); d.ex, d.n = d, live
    r.update(funded=100.0, eq=90.0, day=K._day(), day_eq=100.0, day_pl=0.0, sync=1, realized=0.0, pl_prev=-10.0, trades=[{"ts": 1, "pnl": 0}],
             pos={"BTC": {"side": 1, "ts": 1, "entry": 100.0, "now": 90.0, "qty": ct, "contracts": ct, "margin": 30.0, "stop": 80.0, "tp": 130.0, "upl": -10.0, "stop_chk": time.time(), **k}})
    K._sync(d, r, C); return r
r = vadeli(2.0, 1.0, add_ts=now()); chk(r["pos"]["BTC"]["contracts"] == 2.0 and r["realized"] == 0 and len(r["trades"]) == 1, "eklemeden hemen sonra küçülme sayılmaz")
r = vadeli(2.0, 1.0, add_ts=now() - 20000); chk(r["pos"]["BTC"]["contracts"] == 1.0 and len(r["trades"]) == 2, "gerçek küçülme sonra görülür")
r = vadeli(1.0, 2.0, red_ok=now()); chk(r["pos"]["BTC"]["contracts"] == 1.0, "kademe satışından hemen sonra ekleme sayılmaz")
r = vadeli(1.0, 2.0, red_ok=now() - 20000); chk(r["pos"]["BTC"]["contracts"] == 2.0, "gerçek ekleme sonra görülür")
M.time.sleep = uyku
print("KALDI", bad); print(f"SONUÇ {ok} / {ok + len(bad)}"); sys.exit(1 if bad else 0)
