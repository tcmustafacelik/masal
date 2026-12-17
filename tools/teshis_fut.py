"""Futures gerçek masası neden açmıyor: tek seferlik tanı (salt okur, emir/aktarım yok).
Depo ve günlük herkese açık: TUTAR YAZILMAZ, yalnız var/yok ve oranlar."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot import run, settings, transfer


def yn(x):
    return "var" if x else "yok"


def pct(a, b):
    return "-" if not b else f"%{a / b * 100:.0f}"


st = run.load_state()
S = settings.load()
raw_g = dict(S.get("gspot") or {})
raw_l = dict(S.get("lev") or {})
print("Ayar gspot: on", raw_g.get("on"), "· yen", raw_g.get("yen"), "· bütçe", yn(float(raw_g.get("budget") or 0) > 0))
print("Ayar lev: on", raw_l.get("on"), "· bütçe", yn(float(raw_l.get("real_budget") or 0) > 0))
settings.apply(S)
print("Etkin gspot.real:", (S.get("gspot") or {}).get("real"), "· lev.real:", (S.get("lev") or {}).get("real"))
L = st.get("levr") or {}
want = float(raw_l.get("real_budget") or 0)
print("levr: funded", yn(L.get("funded", 0) > 0), "· eq", yn(L.get("eq", 0) > 0), "· avail", yn(L.get("avail", 0) > 0),
      "· funded/bütçe", pct(L.get("funded", 0), want), "· dead", repr((L.get("dead") or "")[:40]), "· halt", bool(L.get("halt")),
      "· poz", len(L.get("pos") or {}), "· opening", len(L.get("opening") or {}), "· move_wait", bool(L.get("move_wait")))
G = st.get("gspotr") or {}
print("gspotr:", yn(G), "· cash", yn(G.get("cash", 0) > 0), "· phys", yn(G.get("phys", 0) > 0),
      "· phys/cash", pct(G.get("phys", 0), G.get("cash", 0)), "· poz", len(G.get("positions") or {}), "· pending", len(G.get("pending") or {}),
      "· ret", bool(G.get("ret")), "· budget_set", yn(G.get("budget_set")), "· funded/start", pct(G.get("funded", 0), G.get("start", 0)),
      "· halt", bool(G.get("halt")))
try:
    ex = transfer.Ex("https://www.okx.com", "OKXG")
    det = [x for x in ex.req("GET", "/api/v5/account/balance?ccy=USDT")[0].get("details", []) if x["ccy"] == "USDT"]
    a = float(det[0].get("availBal") or 0) if det else 0.0
    e = float(det[0].get("eq") or 0) if det else 0.0
    ph = float(G.get("phys", 0))
    print("Global işlem USDT: boş", yn(a > 0), "· phys/boş", pct(ph, a), "· boş − phys > 1:", a - ph > 1,
          "· eq−phys > 1:", e - ph > 1, "· levr.eq/(eq−phys)", pct(L.get("eq", 0), max(0.0, e - ph)))
    f = ex.funding("USDT")
    print("Global fon USDT: var", f > 0, "· gspot cash−phys/fon", pct(max(0.0, G.get("cash", 0) - ph), f))
except Exception as err:
    print("borsa okunamadı:", str(err)[:120])
def m(x):
    return "".join("#" if ch.isdigit() else ch for ch in str(x))
print("move_err:", m(L.get("move_err"))[:200], "· fund_try", bool(L.get("fund_try")), "· harv_try", bool(L.get("harv_try")),
      "· realized>0", L.get("realized", 0) > 0, "· harvest>0", L.get("harvest", 0) > 0, "· taken>0", L.get("taken", 0) > 0)
print("funded ≥ 1:", L.get("funded", 0) >= 1, "· funded ≥ 0.01:", L.get("funded", 0) >= 0.01)
X = st.get("xfer") or {}
print("xfer anahtarları:", sorted(X.keys())[:40])
try:
    print("Global fon / bütçe", pct(f, want), "· fon ≥ 1:", f >= 1)
except Exception:
    pass
for t, k, x in (L.get("log") or [])[-40:]:
    if "GERÇEK ENGEL" in str(x):
        continue
    print("levr log:", k, "".join("#" if ch.isdigit() else ch for ch in str(x))[:110])
for t, k, x in (G.get("log") or [])[-8:]:
    print("gspotr log:", k, "".join("#" if ch.isdigit() else ch for ch in str(x))[:110])
print("---- ek ----")
for t, k, x in (L.get("log") or []):
    s = str(x)
    if "GERÇEK ENGEL" in s or "GERÇEK RED" in s:
        continue
    print("levr log tüm:", time.strftime("%m-%d %H:%M", time.gmtime(t / 1000 if t > 1e11 else t)), k, m(s)[:110])
for e in (X.get("log") or [])[-15:]:
    print("xfer log:", m(e)[:150])
for j in (X.get("jobs") or [])[-6:]:
    print("xfer iş:", j.get("dir"), j.get("src"), j.get("stage"), m(j.get("msg"))[:80])
for nm, pre, base in (("Global", "OKXG", "https://www.okx.com"), ("TR", "OKX", "https://tr.okx.com")):
    try:
        exx = transfer.Ex(base, pre)
        d = exx.req("GET", "/api/v5/account/balance")[0].get("details", [])
        print(nm, "işlem hesabındaki varlıklar (1 USD üstü):", [x["ccy"] for x in d if float(x.get("eqUsd") or 0) > 1])
        fb = exx.req("GET", "/api/v5/asset/balances")
        print(nm, "fon hesabındaki varlıklar (sıfır olmayan):", [x["ccy"] for x in fb if float(x.get("bal") or 0) > 0])
    except Exception as err:
        print(nm, "okunamadı:", m(err)[:120])
print("---- değer eşikleri ----")
try:
    gx = transfer.Ex("https://www.okx.com", "OKXG")
    fb = {x["ccy"]: float(x.get("bal") or 0) for x in gx.req("GET", "/api/v5/asset/balances")}
    for c in ("SOL", "BABYDOGE"):
        if fb.get(c):
            px = float(gx.req("GET", f"/api/v5/market/ticker?instId={c}-USDT")[0]["last"])
            v = fb[c] * px
            print("Global fon", c, "≥1 USD:", v >= 1, "· ≥10 USD:", v >= 10, "· ≥50 USD:", v >= 50)
    tx = transfer.Ex("https://tr.okx.com", "OKX")
    tb = {x["ccy"]: float(x.get("bal") or 0) for x in tx.req("GET", "/api/v5/asset/balances")}
    print("TR fon USDT ≥1:", tb.get("USDT", 0) >= 1, "· ≥10:", tb.get("USDT", 0) >= 10, "· ≥50:", tb.get("USDT", 0) >= 50)
except Exception as err:
    print("okunamadı:", m(err)[:120])
