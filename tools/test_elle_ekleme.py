"""Simya: masanın tokeninden cüzdanda kayıttakinden belirgin fazla varsa (kullanıcı aynı tokenden elle aldı) fazlası
masanın kârı sayılmaz; maliyeti şimdiki değeriyle katılır (1.183.1, FROGBOY olayı). python3 tools/test_elle_ekleme.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme_gercek as M

ok, bad = 0, []
def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c: bad.append(n)

MINT = "FROGmint1111111111111111111111111111111111"
H = {}
M._solpx = lambda: 60.0
M._sol = lambda a: 0.1
M._holdings = lambda a: dict(H)
M._jup_prices = lambda ms: {}
M._bases = lambda R, h: None
M._hand_adopt = lambda *a, **k: None
M._value = lambda R, prices: 0.0
now = int(time.time() * 1000)

def desk(buy_ago_ms, raw=1000):
    R = M._new(cfg)
    R.update({"addr": "x", "sol": 0.1, "solpx": 60.0, "start": 10.0, "trades": [], "log": [], "dust": {}})
    R["pos"] = {MINT: {"sym": "FROGBOY", "ts": now - buy_ago_ms, "buy_ts": now - buy_ago_ms, "sol_in": 0.0157,
                           "cost": 0.94, "raw": raw, "ui": 1.0, "px": 0.94, "val": 0.94}}
    return R
cfg = {"real": True, "max_hold_h": 4, "trail_from": 30, "sl_pct": 15}
def sync(R, px, held=()):
    try:
        M._sync(R, cfg, {MINT: px}, set(held), None)
    except Exception as e:
        bad.append(f"_sync hata: {e!r}")

# 1) alımdan 3 dk sonra kullanıcı aynı tokenden ~5 USDT elle aldı: cüzdanda 6,4 kat token
R = desk(180_000); H.clear(); H[MINT] = {"raw": 6400, "ui": 6.4}
sync(R, 0.94)
p = R["pos"][MINT]
chk(abs(p["cost"] - 0.94 * 6.4) < 0.01, f"maliyet elle eklenenle birlikte: {p['cost']}")
chk(p["raw"] == 6400 and abs(R["start"] - (10 + 0.94 * 5.4)) < 0.02, f"miktar alındı, başlangıç arttı {p['raw']} {R['start']}")
chk(any(t.get("reason", "").startswith("elle eklendi") for t in R["trades"]), "elle ekleme satırı yazıldı")

# 2) olağan alım: cüzdanda teklifin %3 fazlası (fiyat lehe döndü) -> elle ekleme değil
R = desk(60_000); H[MINT] = {"raw": 1030, "ui": 1.03}
sync(R, 0.94)
chk(abs(R["pos"][MINT]["cost"] - 0.94) < 1e-9 and not R["trades"], "küçük fark elle ekleme sayılmadı")

# 3) yerleşme süresi geçmiş: fazla ilk okumada katılmaz, ikincide katılır
R = desk(3_600_000); H[MINT] = {"raw": 3000, "ui": 3.0}
sync(R, 0.94)
chk(R["pos"][MINT]["raw"] == 1000 and abs(R["pos"][MINT]["cost"] - 0.94) < 1e-9, "tek okumada katılmadı")
sync(R, 0.94)
chk(R["pos"][MINT]["raw"] == 3000 and abs(R["pos"][MINT]["cost"] - 0.94 * 3) < 0.01, f"ikinci okumada katıldı {R['pos'][MINT]}")

# 4) son 15 dk'da satış olduysa (gecikmeli RPC eski büyük bakiye) fazla katılmaz
R = desk(3_600_000, raw=500); R["trades"].append({"ts": now - 60_000, "mint": MINT, "side": "SAT"})
H[MINT] = {"raw": 1000, "ui": 1.0}
sync(R, 0.94); sync(R, 0.94)
chk(R["pos"][MINT]["raw"] == 500 and abs(R["pos"][MINT]["cost"] - 0.94) < 1e-9, "satış sonrası eski bakiye elle ekleme sayılmadı")

# 5) fiyat bilinmiyorsa fazla alınmaz (sonra yeniden bakılır)
R = desk(180_000); H[MINT] = {"raw": 6400, "ui": 6.4}
sync(R, 0)
chk(R["pos"][MINT]["raw"] == 1000 and abs(R["pos"][MINT]["cost"] - 0.94) < 1e-9, "fiyatsız fazla alınmadı")
# 6) cüzdanın kendi SOL'uyla elle alındıysa (SOL düştü) başlangıç artmaz, maliyet yine katılır
R = desk(180_000); R["sol"] = 0.2; H[MINT] = {"raw": 6400, "ui": 6.4}
sync(R, 0.94)
chk(abs(R["start"] - 10.0) < 1e-9 and abs(R["pos"][MINT]["cost"] - 0.94 * 6.4) < 0.01, f"SOL'la alım: başlangıç aynı {R['start']}")

# 7) 1.210.4: uygulamadan ekleme yapıldıktan hemen sonra cüzdan okuması eski (küçük) bakiyeyi verirse: zarar sanılıp satılmaz,
#    sonraki doğru okuma da "elle eklendi" sayılıp maliyeti ikinci kez katmaz
src = open(M.__file__, encoding="utf-8").read()
i = src.index("def _value(R, prices):")
ns = {}
exec(src[i:src.index("def _impact_of", i)], M.__dict__, ns)
eski, M._value = M._value, ns["_value"]
sat = []
eski_sell, M._sell = M._sell, lambda key, R, m, why, *a, **k: sat.append(why)
def ekle(ago):
    R = desk(3_600_000, raw=2000)
    R["pos"][MINT].update({"cost": 1.88, "ui": 2.0, "val": 1.88, "adds": 1, "buy_ts": now - ago, "add_ts": now - ago})
    return R
R = ekle(1000); H[MINT] = {"raw": 1000, "ui": 1.0}
sync(R, 0.94, {MINT})
p = R["pos"][MINT]
chk(not sat and not p.get("closing"), f"ekleme sonrası eski bakiye satış başlattı: {sat} {p.get('closing')}")
chk(p["raw"] == 2000 and abs(p["val"] - 1.88) < 0.01, f"eski bakiye kayda yazıldı {p['raw']} {p['val']}")
H[MINT] = {"raw": 2000, "ui": 2.0}
sync(R, 0.94, {MINT})
chk(abs(R["pos"][MINT]["cost"] - 1.88) < 1e-9 and not R["trades"] and R["start"] == 10.0, "doğru okuma elle ekleme sayıldı")
# fiyat gerçekten düştüyse koruma ekleme sonrası da çalışır (eski bakiye okunsa bile)
R = ekle(1000); H[MINT] = {"raw": 1000, "ui": 1.0}
sync(R, 0.5, {MINT})
chk(bool(sat) or bool(R["pos"].get(MINT, {}).get("closing")), "gerçek düşüşte zarar kes çalışmadı")
# bir dakika sonra hâlâ azsa cüzdan doğrudur (ücretli token)
R = ekle(120_000); H[MINT] = {"raw": 1700, "ui": 1.7}
sync(R, 0.94, {MINT})
chk(R["pos"][MINT]["raw"] == 1700, "bir dakika sonra cüzdandaki miktar alınmadı")
M._value, M._sell = eski, eski_sell
print("EKSİK", bad); print(f"SONUÇ {ok} / {ok + len(bad)}"); sys.exit(1 if bad else 0)
