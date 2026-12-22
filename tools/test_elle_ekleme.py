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
def sync(R, px):
    try:
        M._sync(R, cfg, {MINT: px}, set(), None)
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
print("EKSİK", bad); print(f"SONUÇ {ok} / {ok + len(bad)}"); sys.exit(1 if bad else 0)
