"""Küçük bakiyeler: listeleme (dakikada bir, Kasalar ekranında) ve seçilenleri tek dokunuşla çevirme.

Uygulamadan istek: ayarlar.json → "dust": [{id, ts, ex: tr|g, ccys: [...]}]
  tr: OKX TR'deki seçilen artıklar seçilen hedefe (TRY, USDT, BTC, SOL; olmazsa TRY/USDT) çevrilir (OKX Convert)
  g:  OKX Global'deki seçilen artıklar seçilen hedefe (USDT, USDC, BTC, SOL; olmazsa USDT/USDC) çevrilir
  m:  Simya cüzdanındaki (Solana) masa dışı token artıkları SOL, USDT, USDC ya da sarılı BTC'ye (Jupiter, meme_gercek)
Botun açık coinleri ve nakit (TRY/USDT/USDC/EUR) listelenmez, çevrilmez. Tek istekte en fazla MAX coin.
"""
import threading
import time

from . import transfer

MAX = 100
SMALL = 5.0  # $; bunun altındaki bakiyeler "küçük" sayılır
CASH = {"TRY", "USDT", "USDC", "EUR", "USD"}
_SEEN = set()
_OUT = []  # arka plan işinin sonuçları: ana turda kayda ve bildirime aktarılır (durum her turda diskten okunur)
_HELD = {"tr": set(), "g": set()}  # botların elindeki coinler: listelenmez, çevrilmez (g: Global spot gerçek masası)


def _assets(ex):
    """İşlem + fon hesabındaki coinler: {ccy: (miktar, usd)}"""
    out = {}
    for d in ex.req("GET", "/api/v5/account/balance")[0].get("details", []):
        q = float(d.get("eq") or 0)
        if q > 0:
            a = out.get(d["ccy"], (0.0, 0.0))
            out[d["ccy"]] = (a[0] + q, a[1] + float(d.get("eqUsd") or 0))
    fund = ex.req("GET", "/api/v5/asset/balances")
    if fund:
        try:
            px = {t["instId"].split("-")[0]: float(t["last"]) for t in ex.req("GET", "/api/v5/market/tickers?instType=SPOT")
                  if t["instId"].endswith("-USDT")}
        except Exception:
            px = {}
        for d in fund:
            q = float(d.get("bal") or 0)
            if q > 0:
                a = out.get(d["ccy"], (0.0, 0.0))
                out[d["ccy"]] = (a[0] + q, a[1] + q * px.get(d["ccy"], 0))
    return out


def scan(C):
    """Kasalar ekranı için küçük bakiye listesi."""
    res = {}
    for k, skip in (("tr", CASH | _HELD["tr"]), ("g", CASH | _HELD["g"])):
        if not C[k].ok:
            continue
        try:
            res[k] = sorted(({"ccy": c, "amt": round(a, 8), "usd": round(u, 2)} for c, (a, u) in _assets(C[k]).items()
                             if c not in skip and 0 < u < SMALL), key=lambda x: -x["usd"])[:30]
        except Exception as e:
            print("Küçük bakiye listesi", k, e)
    return res


def _tr_err(e):
    """Borsa hatasını kısa Türkçe sebebe çevirir."""
    t = str(e)
    for code, msg in (("52917", "borsanın en az çevirme tutarının altında"),
                      ("59121", "OKX bu coinler için kolay çevirmeyi şu an kabul etmedi (borsa sebep belirtmedi; birkaç saat sonra tekrar dene)"),
                      ("51008", "bakiye yetersiz"), ("51001", "bu coin için çevirme yok"), ("52914", "bu çift çevrilemiyor"),
                      ("52912", "fiyat teklifi alınamadı"), ("50011", "çok sık istek; biraz sonra tekrar dene"),
                      ("58350", "bakiye yetersiz"), ("bakiye yok", "bakiye yok (zaten çevrilmiş olabilir)")):
        if code in t:
            return msg
    return "borsa reddetti" + (f" (kod {t.split(':')[0]})" if ":" in t else "")


def _convert(ex, ccy, quotes):
    # para fon hesabındaysa işlem hesabına alınır (Convert işlem hesabından yapılır)
    try:
        f = ex.funding(ccy, total=True)
        if f > 0:
            ex.move(ccy, f, transfer.FUNDING, transfer.TRADING)
    except Exception:
        pass
    amt = ex.trading(ccy)
    if amt <= 0:
        raise RuntimeError("bakiye yok")
    last = None
    for q in quotes:
        try:
            e = ex.req("POST", "/api/v5/asset/convert/estimate-quote",
                       {"baseCcy": ccy, "quoteCcy": q, "side": "sell", "rfqSz": f"{amt:f}", "rfqSzCcy": ccy})[0]
            ex.req("POST", "/api/v5/asset/convert/trade", {"quoteId": e["quoteId"], "baseCcy": ccy, "quoteCcy": q, "side": "sell",
                                                           "sz": f"{amt:f}", "szCcy": ccy, "clTReqId": f"d{int(time.time() * 1000)}"})
            return q
        except RuntimeError as err:
            last = err
    raise last or RuntimeError("çevrilemedi")


def _run(req, X):
    note = lambda _x, text: _OUT.append(["note", text])
    k = req.get("ex")
    ccys = [str(c) for c in (req.get("ccys") or [])][:MAX]
    name = {"tr": "OKX TR", "g": "OKX Global"}.get(k, k)
    try:
        if k in ("tr", "g"):
            ex = transfer._clients()[k]
            want = str(req.get("to") or ("TRY" if k == "tr" else "USDT"))
            ok, bad, todo = [], [], []
            # İstek ayar dosyasından gelir: listede ne yazarsa yazsın yalnız gerçekten KÜÇÜK bakiye çevrilir (borsadaki
            # güncel değerle; fiyat oynaması için 2 kat pay). Eskiden yalnız uygulamanın listesi küçükleri gösteriyor,
            # bot denetlemiyordu: isteğe yazılan herhangi bir coinin TAMAMI (masa dışındaki büyük bakiye dahil) çevrilirdi.
            val = _assets(ex)  # okunamazsa hata yükselir: hiçbir şey çevrilmez
            for c in ccys:
                if c in CASH or (k == "tr" and c in _HELD["tr"]) or (k == "g" and c in _HELD["g"]):
                    bad.append(f"{c} (korunuyor)")
                elif not 0 < val.get(c, (0.0, 0.0))[1] < SMALL * 2:
                    bad.append(f"{c} (küçük bakiye değil)")
                else:
                    todo.append(c)
            # 1) OKX "küçük varlıkları dönüştür" (kolay çevir): en küçük tutar sınırı yok
            try:
                lst = ex.req("GET", "/api/v5/trade/easy-convert-currency-list")[0]
                tos = lst.get("toCcy") or []
                # hedef kolay çevirmede yoksa (ör. SOL) kolay çevirme atlanır: hepsi aşağıda seçilen hedefe fiyat teklifiyle gider
                to = want if want in tos else None
                easy = [c for c in todo if c in {d["fromCcy"] for d in lst.get("fromData") or []}] if to else []
                for i in range(0, len(easy), 5):
                    part = easy[i:i + 5]
                    try:
                        ex.req("POST", "/api/v5/trade/easy-convert", {"fromCcy": part, "toCcy": to})
                        ok += [f"{c}→{to}" for c in part]
                    except Exception as e:
                        for c in part:
                            bad.append(f"{c} ({_tr_err(e)})")
                    time.sleep(0.3)
                todo = [c for c in todo if c not in easy]
            except Exception as e:
                print("Kolay çevir kullanılamadı:", e)
            # 2) kalanlar: OKX Convert (fiyat teklifiyle)
            for c in todo:
                try:
                    alt = [x for x in (("TRY", "USDT") if k == "tr" else ("USDT", "USDC")) if x != want]
                    to2 = _convert(ex, c, (want, *alt))
                    ok.append(f"{c}→{to2}")
                    time.sleep(0.25)  # borsa istek sınırına takılmasın
                except Exception as e:
                    bad.append(f"{c} ({_tr_err(e)})")
            why = {}
            for b in bad:
                why.setdefault(b.split(" (", 1)[-1].rstrip(")"), []).append(b.split(" (")[0])
            # kısa ve tam cümle: bildirimde yarıda kesilmesin (çevrilenler + olmayanların sayısı ve kısa sebebi)
            tos_ = sorted({x.split("→")[1] for x in ok})
            names = [x.split("→")[0] for x in ok]
            msg = (f"{len(ok)} coin {'/'.join(tos_)}'ye çevrildi: {', '.join(names[:6])}{'…' if len(names) > 6 else ''}" if ok else "Çevrilen coin yok")
            if bad:
                def short(r):
                    r = r.lower()
                    if "korunuyor" in r:
                        return "masada, korunuyor"
                    if "kolay çevir" in r or "kabul etmedi" in r:
                        return "OKX şu an kabul etmedi"
                    if "reddetti" in r:
                        return "borsa reddetti"
                    w = r.split(" (")[0].split(";")[0].split()
                    out = ""
                    for x in w:  # kelime ortasında kesilmez
                        if len(out) + len(x) > 30:
                            break
                        out = (out + " " + x).strip()
                    return out
                msg += f" · {len(bad)} coin çevrilemedi (" + ", ".join(f"{len(v)}: {short(k_)}" for k_, v in list(why.items())[:2]) + ")"
            note(X, f"{name}: " + msg)
            _OUT.append(["push", f"{name} · küçük bakiyeler", msg])
        _OUT.append(["refresh"])  # liste hemen yenilensin
    except Exception as e:
        note(X, f"{name} küçük bakiye çevirme: {str(e)[:120]}")


def step(state, S, N=None):
    X = state.setdefault("xfer", {"jobs": [], "seen": [], "log": [], "g_base": 0})
    while _OUT:
        o = _OUT.pop(0)
        if o[0] == "note":
            transfer._note(X, o[1])
        elif o[0] == "push" and N:
            N.add("money", o[1], o[2][:300], 3, ["recycle"])
        elif o[0] == "refresh":
            X["dust_at"] = 0
    L = state.get("live") or {}
    # eldeki coinler + sonucu beklenen emirlerin coinleri (dolmuş ama henüz kayda geçmemiş küçük alım "artık" sanılmasın)
    G = state.get("gspotr") or {}
    _HELD["tr"] = {i.split("-")[0] for i in (L.get("positions") or {})} | {
        str(u.get("inst") or "").split("-")[0] for u in (L.get("unsure") or []) if isinstance(u, dict)}
    _HELD["g"] = {i.split("-")[0] for i in [*(G.get("positions") or {}), *(G.get("pending") or {})]}
    seen_l = list(X.get("dust_seen") or [])
    seen = set(seen_l)
    for r in S.get("dust") or []:
        if not isinstance(r, dict):
            continue  # bozuk kayıt turu düşürmesin
        rid = str(r.get("id") or "")
        try:
            old = time.time() * 1000 - float(r.get("ts") or 0) > 3600_000
        except (TypeError, ValueError):
            old = True
        if not rid or rid in seen or rid in _SEEN or old:
            continue
        _SEEN.add(rid)
        seen.add(rid)
        seen_l.append(rid)
        X["dust_seen"] = seen_l[-50:]
        if r.get("ex") == "m":  # Simya cüzdanı: Jupiter ile (anahtar Simya masasında), sonuç Simya kaydına yazılır
            from . import meme_gercek
            meme_gercek.request_dust(r.get("ccys"), r.get("to") or "SOL")
            transfer._note(X, f"Simya küçük bakiyeleri {str(r.get('to') or 'SOL')}'ye çevriliyor")
            continue
        _TH["t"] = threading.Thread(target=_run, args=(r, X), daemon=True)
        _TH["t"].start()


_TH = {}


def quiesce(timeout=30):
    """Yeniden başlamadan önce: süren çevirme işi bitsin (yarıda kesilip sonucu kayıtsız kalmasın)."""
    th = _TH.get("t")
    if th and th.is_alive():
        th.join(timeout)
