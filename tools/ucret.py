"""Aktarım yollarının gerçek ücreti (yalnız okur; emir, çevirme, aktarım yapmaz). GitHub › Actions › Anahtar kontrolü › "ucret".
Depo ve günlük herkese açık: yalnız borsanın ilan ettiği ücretler ve sabit örnek tutarlar yazılır; bakiye, adres, hesap oranı yazılmaz."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot import transfer  # noqa: E402

ORNEK = (5, 10, 25, 50, 100, 500)  # USDT


def aglar(ex, ad, ccy):
    try:
        for c in sorted(ex.req("GET", f"/api/v5/asset/currencies?ccy={ccy}"), key=lambda x: float(x.get("fee") or x.get("minFee") or 9e9)):
            print(f"  {ad} {c['chain']}: ücret {c.get('fee') or c.get('minFee')} · en az {c.get('minWd')} · en az yatırma {c.get('minDep')} · "
                  f"çekim {'açık' if c.get('canWd') else 'KAPALI'} · yatırma {'açık' if c.get('canDep') else 'KAPALI'}")
    except Exception as e:
        print(f"  {ad} {ccy}: okunamadı ({str(e)[:80]})")


ILAN = {"SOL-USDT": (.001, .0008), "USDT-TRY": (.0022, .001), "SOL-TRY": (.0022, .001)}  # başlangıç düzeyi (31.12.2026)


def oran(ex, ad, inst):
    """İlan edilen oran; hesabın kendi oranı yalnız okunabiliyor mu diye sorulur, yazılmaz."""
    t, m = ILAN[inst]
    try:
        ex.req("GET", f"/api/v5/account/trade-fee?instType=SPOT&instId={inst}")
        son = "hesap oranı okunuyor"
    except Exception as e:
        son = f"hesap oranı okunamadı ({str(e)[:60]})"
    print(f"  {ad} {inst}: ilan edilen piyasa %{t * 100:.3f} · limit %{m * 100:.3f} · {son}")
    return t, m


def defter(ex, inst):
    b = ex.req("GET", f"/api/v5/market/books?instId={inst}&sz=50")[0]
    return [[(float(p), float(q)) for p, q, *_ in b[k]] for k in ("asks", "bids")]


def yuru(satir, usd):
    """usd'lik piyasa emrinin aldığı / sattığı coin ve ortalama fiyat."""
    kal = usd
    q = 0.0
    for p, s in satir:
        al = min(kal, p * s)
        q += al / p
        kal -= al
        if kal <= 1e-9:
            break
    return q


def cevir(ex, yon, ccy, sz):
    return ex.req("POST", "/api/v5/asset/convert/estimate-quote", {"baseCcy": "SOL", "quoteCcy": "USDT", "side": yon, "rfqSz": f"{sz:.6f}", "rfqSzCcy": ccy})[0]


def dogrudan(g, tr, tg):
    """TL ↔ SOL: bugünkü yol (TR'de USDT, Global'de SOL) ile TR'de doğrudan SOL-TRY arasındaki fark."""
    try:
        d = {i: ILAN[i][0] for i in ("USDT-TRY", "SOL-TRY")}
        for _ in range(3):
            (ua, ub), (sa, sb), (ga, gb) = defter(tr, "USDT-TRY"), defter(tr, "SOL-TRY"), defter(g, "SOL-USDT")
            print(f"  makas: USDT-TRY %{(ua[0][0] / ub[0][0] - 1) * 100:.3f} · SOL-TRY %{(sa[0][0] / sb[0][0] - 1) * 100:.3f}")
            for u in (10, 50, 200):
                tl = u * ub[0][0]
                a1 = yuru(ga, yuru(ua, tl) * (1 - d["USDT-TRY"])) * (1 - tg)
                a2 = yuru(sa, tl) * (1 - d["SOL-TRY"])
                sol = u / gb[0][0]
                b1 = sat(ub, sat(gb, sol) * (1 - tg)) * (1 - d["USDT-TRY"])
                b2 = sat(sb, sol) * (1 - d["SOL-TRY"])
                print(f"  {u} USDT: TL → SOL doğrudan %{(a2 / a1 - 1) * 100:+.3f} · SOL → TL doğrudan %{(b2 / b1 - 1) * 100:+.3f} (artı: doğrudan daha ucuz)")
            time.sleep(4)
    except Exception as e:
        print("  doğrudan SOL-TRY ölçülemedi:", str(e)[:100])


def dolum(tr, inst="USDT-TRY", sure=170):
    """Limit emir ne kadar sürede dolar? Emir makasın içine, karşı tarafın bir adım önüne konmuş sayılır (sıranın başı);
    o andan sonra oradan geçen işlem hacmiyle karşılaştırılır. Araya daha iyi emir girerse o andan sonrası sayılmaz."""
    try:
        i = tr.req("GET", f"/api/v5/public/instruments?instType=SPOT&instId={inst}")[0]
        tk = float(i["tickSz"])
        print(f"  {inst}: adım {i['tickSz']} · miktar adımı {i['lotSz']} · en az {i['minSz']}")
        T, K, t0 = {}, [], time.time()
        while time.time() - t0 < sure:
            a, b = defter(tr, inst)
            K.append((time.time(), a[0][0], b[0][0]))
            for x in tr.req("GET", f"/api/v5/market/trades?instId={inst}&limit=500"):
                T[x["tradeId"]] = (int(x["ts"]) / 1000, x["side"], float(x["px"]), float(x["sz"]))
            time.sleep(1.2)
        L = sorted(T.values())
        for yon in ("al", "sat"):
            for u in (20, 100, 500, 1000):
                son = []
                for w in (15, 30, 45, 60):
                    n = top = 0
                    for an, ask, bid in K:
                        if an > K[-1][0] - w:
                            break
                        top += 1
                        px = ask - tk if yon == "al" else bid + tk
                        bit = next((t for t, a2, b2 in K if an < t <= an + w and (b2 > px + tk / 2 if yon == "al" else a2 < px - tk / 2)), an + w)
                        v = sum(z for ts, sd, p, z in L if an < ts <= bit and ((sd == "sell") if yon == "al" else (sd == "buy")))
                        n += v >= u
                    son.append(f"{w} sn %{100 * n / max(1, top):.0f}")
                print(f"  {yon} {u} USDT: dolma " + " · ".join(son) + f" ({top}+ örnek)")
        mk = sorted((a / b - 1) * 100 for _, a, b in K)
        print(f"  makas ortanca %{mk[len(mk) // 2]:.3f} · işlem akışı dakikada {sum(x[3] for x in L) / max(1, (L[-1][0] - L[0][0]) / 60):.0f} USDT, {len(L) / max(1, (L[-1][0] - L[0][0]) / 60):.1f} işlem")
    except Exception as e:
        print("  dolum ölçülemedi:", str(e)[:100])


def sat(satir, q):
    """q coinlik piyasa satışının getirisi."""
    top = 0.0
    for p, s in satir:
        v = min(q, s)
        top += v * p
        q -= v
        if q <= 1e-12:
            break
    return top


def main():
    C = transfer._clients()
    g, tr = C["g"], C["tr"]
    print("Çekim ağları")
    for ccy in ("USDT", "SOL", "USDC"):
        aglar(g, "Global", ccy)
    aglar(tr, "TR", "USDT")
    print("İşlem ücreti")
    t, m = oran(g, "Global", "SOL-USDT")
    oran(tr, "TR", "USDT-TRY")
    oran(tr, "TR", "SOL-TRY")
    dogrudan(g, tr, t)
    print("Limit emrin dolması (OKX TR)")
    dolum(tr)
    for tur in range(2):
        a, b = defter(g, "SOL-USDT")
        mid = (a[0][0] + b[0][0]) / 2
        print(f"SOL-USDT orta {mid:.3f} · makas %{(a[0][0] / b[0][0] - 1) * 100:.4f}")
        for u in ORNEK:
            s = f"  {u} USDT: piyasa al %{(1 - yuru(a, u) * (1 - t) * mid / u) * 100:.3f} sat %{(1 - u * (1 - t) / (yuru(b, u) * mid)) * 100:.3f}"
            for yon, ccy, sz in (("buy", "USDT", u), ("sell", "SOL", u / mid)):
                try:
                    e = cevir(g, yon, ccy, sz)
                    bs, qs = float(e["baseSz"]), float(e["quoteSz"])
                    s += f" · Convert {yon} %{((1 - bs * mid / qs) if yon == 'buy' else (1 - qs / (bs * mid))) * 100:.3f}"
                except Exception as e:
                    s += f" · Convert {yon} yok ({str(e)[:70]})"
                time.sleep(.15)
            print(s)
        time.sleep(8)


main()
