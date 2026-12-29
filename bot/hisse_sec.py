"""Hisse seçiminin aylık otomatik yenilenmesi.

Ayda bir (arka planda, turu bekletmeden) OKX'teki hisse/fon vadelilerinden hacmi en yüksek ~45 tanesinde Futures
çekirdek kuralı son 90 günün saatlik mumlarında yürütülür (kaldirac.replay: canlı turla aynı karar kodu). Dönemin
iki yarısında da artı olanlar getiriye göre sıralanır, ilk PICK_N tanesi seçilir. Sonuç state["hsec"]'e yazılır
(herkese açık özet: yalnız piyasa testi, para / bakiye bilgisi yok). Hisse ayarında "auto" açıksa (varsayılan)
masa bu seçimi izler (settings.hisse_list); test hiç artı hisse bulamazsa elle seçilen liste geçerli kalır.
Yalnız herkese açık piyasa verisi okunur; emir vermez."""
import json
import os
import sys
import tempfile
import threading
import time

EVERY = 7 * 86400       # yenileme aralığı (haftada bir)
RETRY = 6 * 3600        # başarısız tarama sonrası bekleme
DAYS = 90
CANDS = 45
PICK_N = 8
HB = (36, 42, 48, 60)   # hisseye özel kırılım adayları (saat); stop/hedef Futures çekirdeğiyle aynı
HB_DEF = 48             # ilk test gelene kadar (1.160: 90 günde 36 sa'ya göre iki yarıda da güçlü, düşüş daha küçük)
HB_TOP = 20             # kırılım testi: hacmi en yüksek bu kadar hisse, en çok 5 pozisyon
FWD_W, FWD_CANDS, FWD_MIN = 26, 60, 20  # ileriye dönük test: hafta sayısı, aday havuzu, karar için en az işlem
TIMEOUT = 45 * 60       # sn: tarama sürecinin zaman aşımı
_TH = {"t": None, "res": None, "try": 0.0, "man": None}   # man: süren tarama elle istendiyse isteğin kimliği (bot.kurallar)
_CHILD = False          # tarama süreci mi (yalnız `python -m bot.hisse_sec tarama …`): scan test ortamını ancak orada kurar


def _core_sig():
    """Seçimin dayandığı kural: çekirdek + kademe düzeni (1.185.1: kademe değişince seçim bir kez yeniden yapılır)."""
    from . import kaldirac
    return ",".join(f"{k}={kaldirac.CORE[k]}" for k in sorted(kaldirac.CORE)) + f",lad={kaldirac.LAD_VER}"


def due(state, now=None):
    """Süresi geldiyse ya da Futures çekirdek kuralı değiştiyse (eski seçim eski kurala göre yapılmıştır) yenilenir."""
    h = state.get("hsec") if isinstance(state.get("hsec"), dict) else {}
    if h.get("ts") and h.get("core") != _core_sig():
        return True
    now, f = now or time.time(), h.get("fwd")
    if not isinstance(f, dict):
        return True  # ileriye dönük test hiç yapılmadı: kapı ölçümsüz kapalı beklemesin
    if (f.get("err") or not _fwd_same(h)) and now - max(float(f.get("ts") or 0), float(h.get("ts") or 0)) >= RETRY:
        return True  # yarım kaldı ya da şimdiki kuralı ölçmüyor
    return now - float(h.get("ts") or 0) >= EVERY


def _brk(h):
    """Kayıttaki hisse kırılımının etkin saati (ortaksa çekirdeğinki)."""
    from . import kaldirac
    return hbrk({"hsec": h}) or int(kaldirac.CORE["brk_h"])


def _fwd_same(h):
    """İleriye dönük ölçüm şimdi işlem yapılan kurala mı ait (çekirdek, kademe düzeni ve kırılım)."""
    f = h.get("fwd") or {}
    return f.get("core") == _core_sig() and f.get("brk") == _brk(h)


def fwd_ok(h, now=None):
    """İleriye dönük test artıda mı (yeni hisse girişi yalnız o zaman açık). Ölçüm yok / hatalı / az işlem / üç haftadan
    eski / başka kurala ait: hayır."""
    f = h.get("fwd") if isinstance(h, dict) else None
    try:
        return (isinstance(f, dict) and not f.get("err") and int(f["n"]) >= FWD_MIN and float(f["pnl"]) > 0
                and (now or time.time()) - float(f["ts"]) < 3 * EVERY and _fwd_same(h))
    except (KeyError, TypeError, ValueError):
        return False


def allow(state, S):
    """Yeni otomatik hisse girişi açık mı. Kapı elle seçilen listede de geçerlidir; yalnız hisse.gate ile kapatılır."""
    if ((S or {}).get("hisse") or {}).get("gate", True) is False:
        return True
    return fwd_ok(state.get("hsec"))


def tell(state, S, N):
    """Kapı açılınca / kapanınca telefona bir kez bildirir (ilk kayıt sessiz; masa kapalıyken yazılmaz)."""
    if ((S or {}).get("hisse") or {}).get("on") is not True:
        return
    now, was = allow(state, S), state.get("hgate")
    if was is now:
        return
    state["hgate"] = now
    if was is None or not N:
        return
    h = state.get("hsec") or {}
    f = h.get("fwd") or {}
    why = f.get("why") or "İleriye dönük test sonucu yok."
    if not now and not f.get("err") and (not _fwd_same(h) or time.time() - float(f.get("ts") or 0) >= 3 * EVERY):
        why = "Kural değişti ya da son ölçüm eskidi; bot yeniden ölçene kadar yeni hisse alınmaz."
    if ((S or {}).get("hisse") or {}).get("gate", True) is False:
        why = "Test kapısını sen kapattın; bot test sonucuna bakmadan alır."
    N.add("rules", "Hisse yeni girişi açıldı" if now else "Hisse yeni girişi kapandı", why, 3 if now else 4, ["white_check_mark" if now else "shield"])


def tick(state):
    """Her tur: biten taramayı kayda geçirir; süresi geldiyse yenisini arka planda başlatır."""
    if _TH["res"] is not None and _TH.get("man"):   # elle test: bot kendisi uygulamaz, öneri olarak bekler
        from . import kurallar
        res, _TH["res"], man, _TH["man"] = _TH["res"], None, _TH["man"], None
        h, f = state.get("hsec"), (res or {}).get("fwd")
        if isinstance(h, dict) and isinstance(f, dict) and not f.get("err") and _fwd_same({**h, "fwd": f}):
            h["fwd"] = f  # ölçüm öneri değildir: şimdiki kuralın yeni sonucu, seçim uygulanmasa da kapıda geçerlidir
        kurallar.proposal(state, "hsec", man, res)
    if _TH["res"] is not None:
        from . import kurallar
        old = picks(state)
        new = [x for x in (_TH["res"].get("pick") or []) if isinstance(x, str)]
        if state.get("hsec") and new != old:
            kurallar.auto_backup(state, "hsec")    # değişmeden hemen önce eski hâl yedeklenir
        first = not state.get("hsec")
        was, of = fwd_ok(state.get("hsec")), (state.get("hsec") or {}).get("fwd")
        nf = _TH["res"].get("fwd")
        if isinstance(nf, dict) and nf.get("err") and isinstance(of, dict) and not of.get("err") and time.time() - float(of.get("ts") or 0) < 2 * EVERY:
            _TH["res"]["fwd"] = of  # yeni ölçüm yarım kaldı: iki haftadan taze eski ölçüm geçerli kalır
        hb_old = hbrk(state)
        if state.get("hsec") and new == old and _TH["res"].get("hbrk", HB_DEF) != hb_old:
            kurallar.auto_backup(state, "hsec")
        state["hsec"], _TH["res"] = _TH["res"], None
        hb_new = hbrk(state)
        if hb_new != hb_old:
            kurallar.log(state, "hsec", "change", {"hbrk": hb_old}, {"hbrk": hb_new}, why=state["hsec"].get("hwhy", ""))
            print(f"Hisse kırılımı: {hb_old or 'ortak'} → {hb_new or 'ortak'} sa. {state['hsec'].get('hwhy', '')}")
        if new != old and not first:
            kurallar.log(state, "hsec", "change", {"pick": old}, {"pick": new},
                         why=f"{state['hsec'].get('days', DAYS)} günlük test: iki yarıda ve 1,5 kat ücretle artı olanlar.")
        now_ok = fwd_ok(state["hsec"])
        if now_ok != was or not isinstance(of, dict):
            print("Hisse kapısı:", "yeni giriş açık" if now_ok else "yeni giriş kapalı", "·", (state["hsec"].get("fwd") or {}).get("why", ""))
        print(f"Hisse seçimi yenilendi: {', '.join(state['hsec'].get('pick') or []) or 'artı hisse yok (elle liste geçerli)'}")
    now = time.time()
    if due(state, now) and (_TH["t"] is None or not _TH["t"].is_alive()) and now - _TH["try"] >= RETRY:
        from . import kurallar
        if kurallar.scanning("hsec"):
            return  # başka bir yenileyici tarıyor: iki ağır tarama aynı anda çalışmaz (bitince bu başlar)
        _TH["try"] = now
        _TH["t"] = threading.Thread(target=_run, args=(hbrk(state),), daemon=True)
        _TH["t"].start()


def hbrk(state):
    """Hisse kırılımı (saat) ya da None (Futures çekirdeğinin kırılımı kullanılır). Kayıt yoksa HB_DEF."""
    h = state.get("hsec") if isinstance(state.get("hsec"), dict) else {}
    if "hbrk" not in h:
        return HB_DEF
    v = h.get("hbrk")
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and 6 <= v <= 96 else None


def picks(state):
    h = state.get("hsec") if isinstance(state.get("hsec"), dict) else {}
    return [x for x in (h.get("pick") or []) if isinstance(x, str)] if isinstance(h.get("pick"), list) else []


def set_pick(state, pick, res=None):
    """Elle uygulama / yedekten geri dönüş (bot.kurallar). res: elle testin tam sonucu (varsa kayıt o olur); yoksa yalnız
    seçim değişir, seçim şimdiki çekirdek kuralla eşlenir (haftalık test gelene kadar geçerli kalsın). Hisse kaydı hiç
    yoksa (ilk test yapılmamış: OKX'teki hisse listesi bilinmiyor) dokunulmaz."""
    if isinstance(res, dict) and isinstance(res.get("r"), dict) and isinstance(res.get("pick"), list):
        state["hsec"] = res
        return True
    h = state.get("hsec")
    if not isinstance(h, dict) or not h.get("ts") or not isinstance(pick, list):
        return False
    state["hsec"] = {**h, "pick": list(pick), "core": _core_sig()}
    return True


def test_now(state, S, rid):
    """Elle test (bot.kurallar): tarama boştaysa arka planda başlatır; sonuç tick'te kayda geçirilmez, öneri olur."""
    from . import kurallar
    if (_TH["t"] is not None and _TH["t"].is_alive()) or _TH["res"] is not None or kurallar.scanning("hsec"):
        return "busy"
    _TH["man"] = rid
    _TH["t"] = threading.Thread(target=_run, args=(hbrk(state),), daemon=True)
    _TH["t"].start()
    return ""


def _run(hb=HB_DEF):
    """Tarama ayrı süreçte yapılır (öteki yenileyiciler gibi). Eskiden botun kendi sürecinde, bir iş parçacığında
    koşuyordu: (1) ~2-3 dakikalık saf hesap botun turuyla aynı işlemci kilidini paylaşıp turları yavaşlatıyordu;
    (2) geçmiş test canlı masanın o anki durumuna bağlıydı: listedeki hisseler seans bekçisine (şimdiki saat!) takılıyor,
    tarama ABD hafta sonuna / tatiline denk gelirse 90 günde hiç işlem açamayıp "artı değil" diye seçimden düşüyordu.
    Süreç, botun şu anki çekirdek kuralını (kural yenileyici değiştirmiş olabilir) girdi olarak alır."""
    from . import kurallar
    rid = _TH.get("man")  # elle test kimliği: durdurulursa sonuç yazılmaz (kurallar.put_res)
    out = None
    try:
        from . import kaldirac
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            out = f.name
        arg = json.dumps({"hb": hb, "core": dict(kaldirac.CORE)})
        r = kurallar.run_scan(_TH, [sys.executable, "-m", "bot.hisse_sec", "tarama", arg, out],
                           cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), timeout=TIMEOUT,
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout or "?").strip().splitlines()[-1][:160])
        with open(out) as f:
            res = json.load(f)
        if not isinstance(res, dict) or not isinstance(res.get("r"), dict) or not isinstance(res.get("pick"), list):
            raise RuntimeError("beklenmeyen sonuç")
        kurallar.put_res(_TH, rid, res)
    except Exception as e:
        print("Hisse seçimi taranamadı (sonra yeniden denenir):", str(e)[:160])
    finally:
        try:
            if out:
                os.unlink(out)
        except OSError:
            pass


def both_ok(v):
    """İki yarı da artı mı. v[1] iki yarının kötüsüdür (hisse_sec.scan / hisse_test.json)."""
    try:
        return isinstance(v, (list, tuple)) and len(v) >= 2 and float(v[0]) > 0 and float(v[1]) > 0
    except (TypeError, ValueError):
        return False


def pick(r, n=PICK_N):
    """İki yarıda da artı, tüm dönemde artı ve 1,5 kat ücretle de artı (doğrulayıcı) olanlar, getiriye göre: [sembol, ...].
    PICK_N'e tamamlamak için eksi / tek yarı artı sembol eklenmez."""
    ok = [s for s, v in (r or {}).items() if both_ok(v) and (not isinstance(v, (list, tuple)) or len(v) < 3 or v[2] > 0)
          and (not isinstance(v, (list, tuple)) or len(v) < 6 or v[5] > 0)]
    return sorted(ok, key=lambda s: -r[s][0])[:n]


def scan(hb=HB_DEF):
    from . import kaldirac
    ins = {x["instId"]: x for x in kaldirac._get("/api/v5/public/instruments?instType=SWAP")
           if x.get("instCategory") == "3" and x.get("state", "live") == "live" and x["instId"].endswith("-USDT-SWAP")}
    tk = {x["instId"]: float(x.get("volCcy24h") or 0) * float(x.get("last") or 0)
          for x in kaldirac._get("/api/v5/market/tickers?instType=SWAP") if x["instId"] in ins}
    if _CHILD:
        # Test ortamı (yalnız tarama sürecinde; canlı masanın değişkenlerine dokunulmaz): sınanan her sembol hissedir
        # (canlıdaki gibi "aynı yönde en çok 3 kripto" kuralına girmez), pozisyon hakkı testin kendi max_pos'udur.
        kaldirac.HISSE = {x.split("-")[0] for x in ins}
        kaldirac.HISSE_MAX = kaldirac.KRIPTO_MAX = 0
    cfg = {**kaldirac.DEFAULT, **kaldirac.CORE, "auto": True}
    if isinstance(hb, int):
        cfg["brk_h"] = hb   # hisseler canlıda kendi kırılımıyla işlem görür; seçim de onunla yapılır
    r, SS, LONG = {}, {}, {}
    order = sorted(tk, key=lambda k: -tk[k])[:FWD_CANDS]
    got = download(order)
    for n, iid in enumerate(order):
        c = iid.split("-")[0]
        if not got[iid]:
            continue
        LONG[c] = got[iid]
        s = LONG[c][-(DAYS * 24 + 300):]
        if n >= CANDS or len(s) < 600:
            continue
        if len(SS) < HB_TOP and len(s) >= DAYS * 24:
            SS[c] = s
        v = one_test(c, s, cfg)
        r[c] = [*v[:4], int(float(ins[iid].get("lever") or 0)), v[4]]
    if not r:
        raise RuntimeError("hiç hisse test edilemedi")
    out = {"ts": int(time.time()), "core": _core_sig(), "days": DAYS, "r": r, "pick": pick(r), "all": sorted(x.split("-")[0] for x in ins)}
    try:
        out.update(brk_test(SS, hb))
    except Exception as e:  # kırılım testi yapılamazsa eski seçim sürer
        out.update(hbrk=hb, hwhy=f"kırılım testi yapılamadı ({str(e)[:80]}); {hb or 'ortak'} sa sürüyor")
    try:
        # ölçülen kural = bundan sonra işlem yapacak kural: kırılım testinin az önce seçtiği saat
        out["fwd"] = forward(LONG, {**cfg, "brk_h": _brk(out)})
    except Exception as e:
        out["fwd"] = {"err": str(e)[:80] or "hata", "ts": int(time.time()), "why": f"ileriye dönük test yapılamadı ({str(e)[:80] or 'hata'})"}
    return out


def download(order, gap=0.15, tries=4):
    """Mumlar iki koldan indirilir; istekler ortak saatle en az `gap` sn arayla çıkar (~6,7 / sn; borsanın sınırı 10) ve
    başarısız sayfa birkaç kez yeniden denenir. Hisselerin onda birinden çoğu alınamazsa tarama sayılmaz (sonra yeniden)."""
    from concurrent.futures import ThreadPoolExecutor
    from . import kaldirac
    lock, last, get = threading.Lock(), [0.0], kaldirac._get

    def slow(path):
        for i in range(tries):
            with lock:
                w = last[0] + gap - time.monotonic()
                if w > 0:
                    time.sleep(w)
                last[0] = time.monotonic()
            try:
                return get(path)
            except Exception:
                if i == tries - 1:
                    raise
                time.sleep(2 * (i + 1))

    def load(iid):
        try:
            return splitfix(kaldirac.history(iid.split("-")[0], (FWD_W * 7 + DAYS) * 24 + 300, slow))
        except Exception:
            return None
    with ThreadPoolExecutor(2) as ex:
        got = dict(zip(order, ex.map(load, order)))
    lost = sum(1 for v in got.values() if v is None)
    if lost > max(1, len(order) // 10):
        raise RuntimeError(f"{lost} hissenin fiyat geçmişi alınamadı")
    return got


def splitfix(rows, k=1.6):
    """Hisse bölünmesi (iki mum arası k kattan büyük sıçrama): önceki fiyatlar yeni ölçeğe çevrilir, test sahte kâr / zarar yazmasın."""
    if not rows:
        return rows
    f, out = 1.0, [rows[-1]]
    for a, b in zip(rows[-2::-1], rows[:0:-1]):
        q = b[3] / a[3] if a[3] > 0 and b[3] > 0 else 1.0
        if max(q, 1 / q) > k:
            f *= q
        out.append((a[0], a[1] * f, a[2] * f, a[3] * f, a[4] / f))
    return out[::-1]


def one_test(c, s, cfg):
    """Tek hissede son DAYS gün: [getiri, iki yarının kötüsü, işlem, düşüş, 1,5 kat ücretle getiri]."""
    from . import kaldirac
    d = min(DAYS, (len(s) - 260) // 24)
    h, one = d // 2, {**cfg, "coins": [c]}
    full = kaldirac.replay({c: s}, one, d)
    a = kaldirac.replay({c: s[:len(s) - h * 24]}, one, d - h)
    b = kaldirac.replay({c: s}, one, h)
    hard = kaldirac.replay({c: s}, {**one, "fee_pct": one["fee_pct"] * 1.5}, d)  # doğrulayıcı: ücret 1,5 kat
    return [round(full["pnl_pct"], 1), round(min(a["pnl_pct"], b["pnl_pct"]), 1), int(full["trades"]),
            round(full["max_drawdown"], 1), round(hard["pnl_pct"], 1)]


_FW = {}  # forward'ın alt süreçlere (fork) geçen verisi


def _fw_init():
    try:  # tarama durdurulursa alt süreçler de kapansın (yoksa çıktı borusu açık kalır, bot beklemede takılır)
        import ctypes
        ctypes.CDLL(None).prctl(1, 9)
    except Exception:
        pass


def _fw_cut(s, t0):
    """t0 anında bilinen mumlar; geçmişi kısa ya da işlemi durmuşsa None."""
    x = [r for r in s if r[0] < t0][-(DAYS * 24 + 300):]
    return x if len(x) >= 600 and x[-1][0] >= t0 - 2 * 86400_000 else None


def _fw_coin(job):
    """Bir hissenin aday olduğu haftalardaki testleri: (sembol, {t0: sonuç}). Haftalar ve dört test aynı mumları paylaşır:
    göstergeler bir kez hesaplanır (girdi pencere birebir aynıysa; sonuç değişmez, süre ~10 kat kısalır)."""
    from . import kaldirac
    c, ts = job
    calc, memo = kaldirac._ind, {}

    def ind(rows, brk=20, trend=200):
        k = (rows[0][0], rows[-1][0], len(rows), brk, trend)
        if k not in memo:
            memo[k] = calc(rows, brk, trend)
        return memo[k]
    kaldirac._ind = ind
    try:
        return c, {t: one_test(c, _fw_cut(_FW["d"][c], t), _FW["cfg"]) for t in ts}
    finally:
        kaldirac._ind = calc


def _fw_tops(LONG, weeks):
    """Her hafta o anda bilinen en hacimli CANDS aday: {t0: [sembol]}."""
    out = {}
    for t in weeks:
        cut = {c: x for c, x in ((c, _fw_cut(s, t)) for c, s in LONG.items()) if x}
        out[t] = sorted(cut, key=lambda c: -sum(r[3] * r[4] for r in cut[c][-24:]))[:CANDS]
    return out


def forward(LONG, cfg, weeks=FWD_W):
    """İleriye dönük test (1.196.0): son `weeks` haftanın her birinde liste yalnız o güne kadarki veriyle seçilir ve sonraki
    hafta işletilir (en çok 5 pozisyon, seans yasağı açık). Seçimin baktığı dönem değil, görmediği dönem ölçülür.
    Aday havuzu bugünün en hacimlileridir ve kırılım saati son 90 güne bakılarak seçilir: sonuç gerçeğe göre biraz iyimserdir."""
    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor
    from . import kaldirac
    end = max(s[-1][0] for s in LONG.values() if s)
    wk = 7 * 86400_000
    _FW.update(d=LONG, cfg=cfg)
    tops = _fw_tops(LONG, [end - wk * i for i in range(weeks, 0, -1)])
    jobs = [(c, [t for t, top in tops.items() if c in top]) for c in LONG if any(c in top for top in tops.values())]
    ex = ProcessPoolExecutor(max(1, min(3, (os.cpu_count() or 2) - 1)), mp.get_context("fork"), _fw_init)
    try:  # alt süreç ölürse BrokenProcessPool: beklemede kalınmaz, seçim yine kaydedilir
        got = dict(ex.map(_fw_coin, jobs))
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    sched = [(t, pick({c: [*got[c][t][:4], 0, got[c][t][4]] for c in top})) for t, top in tops.items() if len(top) >= 15]  # erken haftalarda yeterli aday yoksa ölçülmez
    if len(sched) < 8:
        raise RuntimeError(f"yeterli hafta yok ({len(sched)})")
    o = kaldirac.replay(LONG, {**cfg, "max_pos": 5, "coins": list(LONG)}, len(sched) * 7 + 1, sched)
    n, w = int(o["trades"]), len(sched)
    f = {"ts": int(time.time()), "core": _core_sig(), "brk": int(cfg["brk_h"]), "weeks": w, "pnl": round(o["pnl_pct"], 1), "dd": round(o["max_drawdown"], 1), "n": n, "win": round(o["win_rate"])}
    f["why"] = (f"{w} haftalık ileriye dönük test {_pp(f['pnl'])} (düşüş %{f['dd']:.0f}, {n} işlem). "
                + ("Yeni hisse girişi açık." if fwd_ok({"hbrk": f["brk"], "fwd": f}) else "Yeni hisse girişi kapalı, açık pozisyonlar yönetilir."))
    return f


def _pp(v):
    return ("+" if v >= 0 else "−") + "%" + f"{abs(v):.1f}".replace(".", ",")


def brk_test(SS, hb):
    """Hisseye özel kırılım: HB adaylarını ve çekirdeğin kırılımını en hacimli hisselerde (en çok 5 pozisyon) sınar.
    Seçilen aday: iki yarıda artı, 1,5 kat ücretle artı, komşu adaylar da iki yarıda artı ve çekirdekten açıkça iyi
    (kötü yarısı en az 3 puan yüksek, toplamı düşük değil, düşüşü en çok 10 puan kötü). Yoksa None (ortak kural)."""
    from . import kaldirac as K
    if len(SS) < 5:
        return {"hbrk": hb, "hwhy": f"yeterli hisse verisi yok ({len(SS)}); {hb or 'ortak'} sa sürüyor", "hres": {}}
    h = DAYS // 2
    first = {c: s[:len(s) - h * 24] for c, s in SS.items()}
    base = {**K.DEFAULT, **K.CORE, "auto": True, "max_pos": 5, "coins": list(SS)}

    def run(b):
        cfg = {**base, "brk_h": b}
        t, a, z = K.replay(SS, cfg, DAYS), K.replay(first, cfg, DAYS - h), K.replay(SS, cfg, h)
        hd = K.replay(SS, {**cfg, "fee_pct": cfg["fee_pct"] * 1.5}, DAYS)
        return [round(t["pnl_pct"], 1), round(a["pnl_pct"], 1), round(z["pnl_pct"], 1), round(t["max_drawdown"], 1), round(hd["pnl_pct"], 1)]

    cb = int(K.CORE["brk_h"])
    R = {b: run(b) for b in sorted(set(HB) | {cb})}
    ok = lambda b: b in R and R[b][1] > 0 and R[b][2] > 0 and R[b][4] > 0

    def stable(b):
        i = HB.index(b)
        nb = [HB[j] for j in (i - 1, i + 1) if 0 <= j < len(HB)]
        return all(R[n][1] > 0 and R[n][2] > 0 for n in nb)
    c = R[cb]
    cands = sorted((b for b in HB if b != cb and ok(b) and stable(b)), key=lambda b: (-min(R[b][1], R[b][2]), -R[b][0]))
    pickb = next((b for b in cands if min(R[b][1], R[b][2]) >= min(c[1], c[2]) + 3 and R[b][0] >= c[0] and R[b][3] <= c[3] + 10), None)
    d = lambda b: f"{b} sa {_pp(R[b][0])} (yarılar {_pp(R[b][1])} / {_pp(R[b][2])}, düşüş %{R[b][3]:.0f})"
    why = (f"{DAYS} günlük test: hisse {d(pickb)}; ortak kural {d(cb)}." if pickb
           else f"{DAYS} günlük test: ortak kuraldan ({d(cb)}) açıkça iyi, sağlam bir hisse kırılımı yok; hisse ortak kuralı kullanır.")
    return {"hbrk": pickb, "hwhy": why, "hres": {str(b): v for b, v in R.items()}}


if __name__ == "__main__" and len(sys.argv) >= 4 and sys.argv[1] == "tarama":
    # ayrı süreç: python -m bot.hisse_sec tarama '{"hb": 48, "core": {...}}' <çıktı dosyası>
    from . import kaldirac as _K
    _a = json.loads(sys.argv[2])
    _core = _a.get("core") if isinstance(_a.get("core"), dict) else {}
    _K.CORE.update({k: v for k, v in _core.items() if k in _K.CORE})
    _CHILD = True
    _hb = _a.get("hb")
    with open(sys.argv[3], "w") as _f:
        json.dump(scan(_hb if isinstance(_hb, int) and not isinstance(_hb, bool) else None), _f)
