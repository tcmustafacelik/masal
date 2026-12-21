"""Simya masası çevrimdışı testi: üç kademeli kâr alma (ağ yok, emir yok, cüzdan yok).  Çalıştır:  python3 tools/test_simya.py

Kademeler (varsayılan): +%25'te %25 · +%35'te (ara kademe) %15 · +%50'de %25 → toplam %65 satılır, kalan %35 iz süren
stopla tavansız sürer. Kanıtlananlar:
  1. ayar: varsayılanlar bot / ayarlar / uygulama üçünde aynı; bozuk değer varsayılana döner; sıralama ve %100 sınırı
  2. hesap: want_sold her kârda doğru toplamı verir (kademe sınırının hemen altı / tam üstü), Kâr al kuralıyla çakışmaz
  3. deneme masası (meme.step): fiyat basamak basamak çıkınca her kademe bir kez ve doğru oranla satılır; bir turda
     birkaç kademe aşılırsa tek satışta toplamı satılır; kademe adları ("1./2./3. kademe") ekrandaki adlarla aynı
  4. gerçek masa (meme_gercek._sell): deneme masasının gönderdiği oranlar cüzdanda da %25 → %40 → %65 satılmış eder
  5. ekran: uygulamanın kâr hedefleri (docs/meme.js mmTargets) bot hesabıyla birebir aynı; ayar satırları ve
     İngilizce karşılıklar üç kademeye göre
"""
import json
import os
import re
import subprocess
import sys
import threading
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
for k in ("OKX_API_KEY", "MEME_SOL_KEY", "MEME_SOL_SEED"):
    os.environ.pop(k, None)

from bot import meme, settings  # noqa: E402
from bot import meme_gercek as gercek  # noqa: E402

N_OK = [0]
FAIL = []


def ok(cond, name):
    if cond:
        N_OK[0] += 1
        print("  ✓", name)
    else:
        FAIL.append(name)
        print("  ✗ BAŞARISIZ:", name)


def near(a, b, eps=1e-6):
    return abs(a - b) <= eps


D = meme.DEFAULT
STEPS = [(25.0, 25.0), (35.0, 40.0), (50.0, 65.0)]

# ---------------------------------------------------------------- 1. ayar
print("1. Ayar")
ok((D["tp1_pct"], D["tp1_part"], D["tp3_pct"], D["tp3_part"], D["tp2_pct"], D["tp2_part"]) == (25, 25, 35, 15, 50, 25),
   "bot varsayılanı: 1. kademe %25/%25 · ara kademe %35/%15 · son kademe %50/%25")
SM = settings.DEFAULTS["meme"]
ok(all(SM[k] == D[k] for k in ("ladder_on", "be_pct", "tp1_pct", "tp1_part", "tp2_pct", "tp2_part", "tp3_pct", "tp3_part")),
   "ayarlar.json varsayılanı botla aynı (tp3 dahil)")
ok(all(k in settings.MEME_GUARD_NUM for k in ("tp1_pct", "tp1_part", "tp2_pct", "tp2_part", "tp3_pct", "tp3_part")),
   "ayar koruması üç kademenin hepsini denetler")
mts = open(os.path.join(ROOT, "src/meme.ts"), encoding="utf-8").read()
ok(re.search(r"tp1_pct: 25, tp1_part: 25, tp2_pct: 50, tp2_part: 25, tp3_pct: 35, tp3_part: 15", mts) is not None,
   "uygulama varsayılanı (src/meme.ts) botla aynı")
L = meme.ladder_of(dict(D))
ok(L["on"] and L["be"] == 15 and L["steps"] == STEPS, "ladder_of: üç kademe, birikimli toplam %25 → %40 → %65")
ok(meme.ladder_of({**D, "ladder_on": False})["steps"] == [], "kademeli kâr kapalı → kademe yok")
ok(meme.ladder_of({**D, "tp3_pct": "x", "tp3_part": None})["steps"] == STEPS, "bozuk ara kademe değeri → varsayılan (%35/%15)")
ok(meme.ladder_of({**D, "tp3_pct": True})["steps"] == STEPS, "ara kademe true/false gelirse sayı sayılmaz → varsayılan")
ok(meme.ladder_of({**D, "tp3_pct": 0, "tp3_part": 500})["steps"] == STEPS, "aralık dışı ara kademe → varsayılan")
ok(meme.ladder_of({**D, "tp3_pct": 80})["steps"] == [(25.0, 25.0), (50.0, 50.0), (80.0, 65.0)],
   "ara kademe son kademeden büyük girilirse bot kâra göre sıralar")
ok(meme.ladder_of({**D, "tp1_part": 60, "tp3_part": 30, "tp2_part": 40})["steps"] == [(25.0, 60.0), (35.0, 90.0), (50.0, 100.0)],
   "kademelerin toplamı %100'ü geçmez")
ok(meme.ladder_of({k: v for k, v in D.items() if not k.startswith("tp3")})["steps"] == STEPS,
   "eski ayar dosyası (tp3 yok) → ara kademe varsayılanla gelir")

# ---------------------------------------------------------------- 2. hesap
print("2. Satılmış olması gereken pay (want_sold)")
C = dict(D)
for g, w in [(0, 0), (14.9, 0), (24.99, 0), (25, 25), (30, 25), (34.99, 25), (35, 40), (45, 40), (49.99, 40), (50, 65),
             (80, 65), (99.9, 65), (100, 65), (500, 65)]:
    ok(near(meme.want_sold(C, g), w), f"+%{g} kârda toplam %{w} satılmış olmalı")
ok(near(meme.want_sold({**C, "ladder_on": False}, 50), 0) and near(meme.want_sold({**C, "ladder_on": False}, 100), 50),
   "kademe kapalı → yalnız Kâr al kuralı (%100'de %50)")
ok(near(meme.want_sold({**C, "tp_part": 80}, 100), 80), "Kâr al kuralı kademe toplamından büyükse onunki geçerli (%80)")
ok(near(meme.want_sold({**C, "tp_pct": 30}, 30), 50) and near(meme.want_sold({**C, "tp_pct": 30}, 35), 50),
   "Kâr al kuralı ara kademeden önce gelirse ara kademe ikinci kez satmaz")
ok(near(meme.sold_of(C, {"sold": 40}), 40) and near(meme.sold_of(C, {"part": True}), 50) and near(meme.sold_of(C, {}), 0),
   "sold_of: kayıtlı pay / eski kayıt (yalnız part) / hiç satılmamış")

# ---------------------------------------------------------------- 3. deneme masası
print("3. Deneme masası (meme.step)")


class _Alive:
    @staticmethod
    def is_alive():
        return True


meme._THREAD["t"] = _Alive()  # arka plan veri işi başlamasın (ağ yok)
MINT = "So1aNaTestMint1111111111111111111111111111"
S = {"meme": {"on": True, "slip_pct": 0, "fee_pct": 0, "max_hold_h": 9999}}
_ts = [int(time.time() * 1000)]


def tick(state, price, liq=50000.0):
    _ts[0] += 60_000
    with meme._LOCK:
        meme._SNAP.clear()
        meme._SNAP.update(ts=_ts[0], pairs={MINT: {"priceUsd": price, "liquidity": {"usd": liq}}}, cands=[], rug={}, err="", man={})
    meme.step(state, S)
    return state["meme"]


def fresh(**extra):
    cfg = {**D, **S["meme"]}
    M = meme.new_state(cfg)
    M["positions"][MINT] = {"sym": "TOK", "ts": _ts[0], "entry": 1.0, "now": 1.0, "peak": 1.0, "qty": 100.0, "cost": 100.0,
                            "liq0": 50000.0, "why": "test", **extra}
    return {"meme": M}


def sells(M):
    return [t for t in M["trades"] if t["side"] == "SAT"]


def sell_ev(M):
    return [e for e in M.get("ev", []) if e[0] == "sell"]


st = fresh()
M = tick(st, 1.20)
p = M["positions"][MINT]
ok(not sells(M) and p.get("be"), "+%20: satış yok, stop alışa çekildi (başa baş)")
M = tick(st, 1.25)
ok(len(sells(M)) == 1 and near(p["qty"], 75) and near(p["sold"], 25), "+%25: 1. kademe → ilk tutarın %25'i satıldı, %75 kaldı")
ok("1. kademe" in sells(M)[-1]["reason"] and "sonraki kademeyi bekliyor" in sells(M)[-1]["reason"], "satış notu: 1. kademe, sonraki bekleniyor")
ok(near(sell_ev(M)[-1][3], 0.25), "gerçek masaya giden oran: elde kalanın %25'i")
M = tick(st, 1.30)
ok(len(sells(M)) == 1, "+%30: ara kademenin altı → yeni satış yok")
M = tick(st, 1.25)
ok(len(sells(M)) == 1, "+%25'e geri döndü → 1. kademe ikinci kez satılmaz")
M = tick(st, 1.35)
ok(len(sells(M)) == 2 and near(p["qty"], 60) and near(p["sold"], 40), "+%35: ara kademe → ilk tutarın %15'i daha satıldı, %60 kaldı")
ok("2. kademe" in sells(M)[-1]["reason"] and "sonraki kademeyi bekliyor" in sells(M)[-1]["reason"], "satış notu: 2. kademe (ekrandaki ad)")
ok(near(sell_ev(M)[-1][3], 15 / 75), "gerçek masaya giden oran: elde kalanın %20'si (=ilk tutarın %15'i)")
ok(near(sells(M)[-1]["usd"], 15 * 1.35), "ara kademe satış tutarı doğru")
M = tick(st, 1.49)
ok(len(sells(M)) == 2, "+%49: son kademenin altı → satış yok")
M = tick(st, 1.50)
ok(len(sells(M)) == 3 and near(p["qty"], 35) and near(p["sold"], 65), "+%50: son kademe → %25 daha, toplam %65 satıldı, %35 kaldı")
ok("3. kademe" in sells(M)[-1]["reason"] and "iz süren stopla" in sells(M)[-1]["reason"], "satış notu: 3. kademe, kalanı iz süren stopla")
ok(near(sell_ev(M)[-1][3], 25 / 60), "gerçek masaya giden oran: elde kalanın 25/60'ı")
M = tick(st, 2.0)
ok(len(sells(M)) == 3 and MINT in M["positions"], "+%100: Kâr al kuralı (%50) kademelerle zaten aşıldı → ikinci satış yok, kalan tutulur")
M = tick(st, 2.0 * (1 - 0.26))
ok(MINT not in M["positions"] and len(sells(M)) == 4 and "iz süren stop" in sells(M)[-1]["reason"],
   "kalan %35: zirveden geri çekilince iz süren stopla tamamı satıldı")
ok(near(M["cash"] - meme.new_state({**D, **S["meme"]})["cash"], sum(t["usd"] for t in sells(M))),
   "kasa: başlangıç + satış tutarları (ücretsiz, kaymasız)")
got = sum(t["usd"] for t in sells(M))
ok(near(got, 25 * 1.25 + 15 * 1.35 + 25 * 1.50 + 35 * 1.48, 1e-6), "dört satışın toplamı fiyatlarla birebir")

st = fresh()
M = tick(st, 1.20)
M = tick(st, 1.55)
p = M["positions"][MINT]
ok(len(sells(M)) == 1 and near(p["sold"], 65) and near(p["qty"], 35), "bir turda +%20 → +%55: üç kademe tek satışta (%65)")
ok("3. kademe" in sells(M)[-1]["reason"] and near(sell_ev(M)[-1][3], 0.65), "tek satış: 3. kademe notu, oran %65")

st = fresh()
M = tick(st, 1.36)
p = M["positions"][MINT]
ok(len(sells(M)) == 1 and near(p["sold"], 40) and "2. kademe" in sells(M)[-1]["reason"], "doğrudan +%36: 1. ve ara kademe birlikte (%40)")
M = tick(st, 1.10)
ok(MINT not in M["positions"] and "iz süren stop" in sells(M)[-1]["reason"],
   "zirve +%36 (iz süren stop eşiği %30 aşıldı), +%10'a düşüş → kalan %60 iz süren stopla satıldı")

st = fresh()
M = tick(st, 1.28)
p = M["positions"][MINT]
ok(len(sells(M)) == 1 and near(p["sold"], 25), "+%28 (ara kademenin altı, iz süren stop eşiğinin altı): yalnız 1. kademe")
M = tick(st, 1.10)
ok(len(sells(M)) == 1 and MINT in M["positions"], "+%10'a geri çekilme: başa baş stopunun üstünde, satış yok")
M = tick(st, 1.0)
ok(MINT not in M["positions"] and "başa baş" in sells(M)[-1]["reason"] and near(sells(M)[-1]["usd"], 75),
   "alışa döndü → başa baş stopuyla kalan %75 satıldı")

st = fresh(sold=50, part=True)  # 1.162 öncesi iki kademeli kayıt: %25+%25 satılmış
M = tick(st, 1.40)
ok(not sells(M), "eski kayıt (%50 satılmış), +%40: ara kademe toplamı (%40) zaten aşılmış → satış yok")
M = tick(st, 1.50)
p = M["positions"][MINT]
ok(len(sells(M)) == 1 and near(p["sold"], 65) and near(sell_ev(M)[-1][3], 15 / 50),
   "eski kayıt, +%50: yeni toplam %65'e tamamlanır (elde kalanın %30'u satılır)")

st = fresh()
S["meme"]["ladder_on"] = False
M = tick(st, 1.60)
ok(not sells(M), "kademe kapalı, +%60: satış yok")
M = tick(st, 2.0)
ok(len(sells(M)) == 1 and near(M["positions"][MINT]["sold"], 50), "kademe kapalı, +%100: yalnız Kâr al kuralı (%50)")
S["meme"]["ladder_on"] = True

S["meme"].update(tp1_pct=20, tp1_part=10, tp3_pct=30, tp3_part=10, tp2_pct=40, tp2_part=10)
st = fresh()
for px in (1.201, 1.301, 1.401):  # tam 1.2 kayan noktada %19,999… olur; gerçek fiyatta önemsiz, testte sınırın hemen üstü
    M = tick(st, px)
ok([round(t["usd"], 6) for t in sells(M)] == [round(10 * 1.201, 6), round(10 * 1.301, 6), round(10 * 1.401, 6)]
   and near(M["positions"][MINT]["sold"], 30), "elle ayar (%20/%30/%40, her biri %10): üç satış, toplam %30")
for k in ("tp1_pct", "tp1_part", "tp3_pct", "tp3_part", "tp2_pct", "tp2_part"):
    S["meme"].pop(k)

# ---------------------------------------------------------------- 4. gerçek masa
print("4. Gerçek masa (meme_gercek._sell, zincire istek yok)")
hold = {"raw": 1_000_000, "dec": 6, "ui": 1.0}
gercek._holdings = lambda a: {MINT: dict(hold)}
gercek._swap = lambda key, addr, m, out, amt: {"transaction": "x", "requestId": "r", "outAmount": str(amt)}
gercek._sol = lambda a: 1.0
gercek.close_empty = lambda *a: 0
gercek.time.sleep = lambda s: None
SOLD = []


def _exe(key, o):
    amt = int(o["outAmount"])
    SOLD.append(amt)
    hold["raw"] -= amt
    return {"status": "Success", "outputAmountResult": amt * 100}  # 1 token-birimi = 100 lamport (oran önemsiz)


gercek._execute = _exe
R = gercek._new({"max_pos": 5, "real": True, "sl_pct": 15, "tp_pct": 100})
R.update(addr="A", solpx=100.0, sol=1.0, start=100.0)
R["pos"][MINT] = {"sym": "TOK", "ts": int(time.time() * 1000) - 3600_000, "sol_in": 1.0, "cost": 100.0, "raw": 1_000_000,
                  "ui": 1.0, "px": 150.0, "val": 150.0, "why": "test"}
gp = R["pos"][MINT]
for frac, sold, left in [(0.25, 25, 750_000), (15 / 75, 40, 600_000), (25 / 60, 65, 350_000)]:
    gercek._sell(b"k", R, MINT, "kâr al", {}, frac)
    ok(near(gp["sold"], sold, 0.01) and gp["raw"] == left and hold["raw"] == left,
       f"oran {frac:.3f} → cüzdanda toplam %{sold} satılmış, {left} birim kaldı")
ok(near(gp["cost"], 35.0, 1e-6) and gp.get("part"), "kalan maliyet ilk tutarın %35'i")
ok(SOLD == [250_000, 150_000, 250_000], "satılan miktarlar: %25 · %15 · %25 (ilk tutara göre)")
gercek._sell(b"k", R, MINT, "iz süren stop", {}, 1.0)
ok(MINT not in R["pos"] and SOLD[-1] == 350_000, "iz süren stop: kalan %35 tek satışta, kayıt kapandı")
ok(len([t for t in R["trades"] if t["side"] == "SAT"]) == 4, "dört gerçek satış satırı yazıldı")

# ---------------------------------------------------------------- 5. ekran
print("5. Ekran (uygulama hesabı ve yazıları)")
mjs = open(os.path.join(ROOT, "docs/meme.js"), encoding="utf-8").read()
i_tok = mjs.find("i-coins')}Elde tokenler")
i_tr = mjs.find("i-list')}İşlemler")
i_ag = mjs.find("i-spark')}Ajanlar")
ok(0 <= i_tok < i_tr < i_ag, "Simya sekmesi sırası: Elde tokenler → İşlemler → Ajanlar")
i = mjs.index("function mmTargets(v)")
j, depth = mjs.index("{", i), 0
for k in range(j, len(mjs)):
    depth += {"{": 1, "}": -1}.get(mjs[k], 0)
    if depth == 0:
        break
fn = mjs[i:k + 1]
CASES = [dict(D), {**D, "ladder_on": False}, {**D, "tp3_pct": 80}, {**D, "tp3_pct": "x"}, {**D, "tp_part": 80},
         {**D, "tp1_part": 60, "tp3_part": 30, "tp2_part": 40}, {**D, "tp1_pct": 20, "tp3_pct": 30, "tp2_pct": 40},
         {**D, "tp_pct": 30}]  # son durum: Kâr al kuralı ara kademeden önce (aşağıda ayrıca)
js = fn + "\nconsole.log(JSON.stringify(" + json.dumps(CASES) + ".map(mmTargets)));"
try:
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30, check=True).stdout)
except Exception as e:  # node yoksa bu bölüm atlanmaz: başarısız sayılır
    out = None
    print("  node çalışmadı:", e)
ok(out is not None and out[0] == [[25, 25], [35, 40], [50, 65]], "uygulama çubuğu varsayılan: %25→%25 · %35→%40 · %50→%65")
for c, tg in zip(CASES[:-1], out or []):
    good = all(near(meme.want_sold(c, g), tot) and (g <= 1 or meme.want_sold(c, g - 0.01) < tot - 0.01) for g, tot in tg)
    hi = max((g for g, _ in tg), default=0)
    good = good and near(meme.want_sold(c, hi + 1000), max((t for _, t in tg), default=0))
    ok(good, "uygulama hedefleri = bot hesabı · " + ", ".join(f"{k}={c[k]}" for k in c if c[k] != D.get(k)) or "varsayılan")

# Bilinen ekran farkı (yalnız Kâr al %'si ara kademeden küçük ayarlanırsa): çubuk %35'te "%40" çizgisi gösterir, oysa
# %30'da zaten %50 satılmıştır; bot o çizgide satmaz (doğru davranış). Varsayılan ayarda (Kâr al %100) bu durum olmaz.
tg = (out or [[]])[-1]
ok(tg == [[25, 25], [30, 50], [35, 40], [50, 65]] and near(meme.want_sold(CASES[-1], 35), 50) and near(meme.want_sold(CASES[-1], 50), 65),
   "Kâr al %30 iken: bot %35'te ek satış yapmaz (zaten %50 satılmış), %50'de %65'e tamamlar")

app = open(os.path.join(ROOT, "src/app.ts"), encoding="utf-8").read()
rows = re.findall(r"\['meme\.(tp\d_(?:pct|part))','([^']+)'", app)
ok(rows == [("tp1_pct", "1. kademe kârı"), ("tp1_part", "1. kademede satılan"), ("tp3_pct", "2. kademe kârı"),
            ("tp3_part", "2. kademede satılan"), ("tp2_pct", "3. kademe kârı"), ("tp2_part", "3. kademede satılan")],
   "Ayarlar › Kademeli kâr alma: altı satır sırayla 1., 2. (ara), 3. kademe")
ok("üç kademede satılır" in app and "iki kademede" not in app, "ayar açıklaması 'üç kademe' diyor")
ok("tp3_part" in re.search(r"'Kademeli kâr alma':\(\)=>\{.*", app).group(0), "ayar özeti satırı ara kademeyi de gösteriyor")
appjs = open(os.path.join(ROOT, "docs/app.js"), encoding="utf-8").read()
ok("'meme.tp3_pct', '2. kademe kârı'" in appjs and "'meme.tp2_pct', '3. kademe kârı'" in appjs, "derlenmiş uygulama (docs/app.js) güncel")

EN = json.load(open(os.path.join(ROOT, "docs/en.json"), encoding="utf-8"))
TOK = re.compile(r"[+−-]?%?\d[\d.,:]*%?|\b[A-Z][A-Z0-9]{1,11}\b", re.ASCII)


def en_of(s):
    """Uygulamanın tx() kalıp araması (src/app.ts): sayılar {0}, {1}…; sıra sayılıysa önce '#ord' karşılığı."""
    core = " ".join(s.split())
    if core in EN:
        return EN[core]
    vals, n = [], [0]

    def sub(m):
        vals.append(m.group(0))
        n[0] += 1
        return "{%d}" % (n[0] - 1)
    key = TOK.sub(sub, core)
    e = EN.get(key + "#ord") if any(re.fullmatch(r"\d+\.", v) for v in vals) else None
    return e if e is not None else EN.get(key)


for s in ["1. kademe kârı", "2. kademe kârı", "3. kademe kârı", "1. kademede satılan", "2. kademede satılan", "3. kademede satılan",
          "Ara satış: 3. kademeye varamadan dönen yükselişte kâr alınır", "Bu kârda son satış",
          "Kademelerin toplamı %100'ü geçiyor; fazlası sayılmaz", "2. kademeden büyük olmalı; bot küçük olanı önce uygular",
          "Açık: kâr erken korunur; stop alışa çekilir, üç kademede satılır, kalan iz süren stopla sürer · kapalı: yalnız Simya › Kâr al kuralı",
          "Stop alışa +%15 · +%25 kârda %25 · +%35 kârda %15 · +%50 kârda %25"]:
    ok(en_of(s) is not None, "İngilizce karşılığı var: " + s[:60])
ok(en_of("Stop alışa +%15 · +%25 kârda %25 · +%35 kârda %15 · +%50 kârda %25").count("{") == 7,
   "özet satırının İngilizcesi yedi değerin hepsini taşıyor")

print()
if FAIL:
    print("EKSİK", FAIL)
print(f"SONUÇ {N_OK[0]} / {N_OK[0] + len(FAIL)}")
sys.exit(1 if FAIL else 0)
