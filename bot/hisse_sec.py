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
TIMEOUT = 40 * 60       # sn: tarama sürecinin zaman aşımı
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
    return (now or time.time()) - float(h.get("ts") or 0) >= EVERY


def tick(state):
    """Her tur: biten taramayı kayda geçirir; süresi geldiyse yenisini arka planda başlatır."""
    if _TH["res"] is not None and _TH.get("man"):   # elle test: bot kendisi uygulamaz, öneri olarak bekler
        from . import kurallar
        res, _TH["res"], man, _TH["man"] = _TH["res"], None, _TH["man"], None
        kurallar.proposal(state, "hsec", man, res)
    if _TH["res"] is not None:
        from . import kurallar
        old = picks(state)
        new = [x for x in (_TH["res"].get("pick") or []) if isinstance(x, str)]
        if state.get("hsec") and new != old:
            kurallar.auto_backup(state, "hsec")    # değişmeden hemen önce eski hâl yedeklenir
        first = not state.get("hsec")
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
    r, SS = {}, {}
    for iid in sorted(tk, key=lambda k: -tk[k])[:CANDS]:
        c = iid.split("-")[0]
        try:
            s = kaldirac.history(c, DAYS * 24 + 300)
        except Exception:
            continue
        if len(s) < 600:
            continue
        if len(SS) < HB_TOP and len(s) >= DAYS * 24:
            SS[c] = s
        d = min(DAYS, (len(s) - 260) // 24)
        h = d // 2
        one = {**cfg, "coins": [c]}
        full = kaldirac.replay({c: s}, one, d)
        a = kaldirac.replay({c: s[:len(s) - h * 24]}, one, d - h)
        b = kaldirac.replay({c: s}, one, h)
        hard = kaldirac.replay({c: s}, {**one, "fee_pct": one["fee_pct"] * 1.5}, d)  # doğrulayıcı: ücret 1,5 kat
        r[c] = [round(full["pnl_pct"], 1), round(min(a["pnl_pct"], b["pnl_pct"]), 1), int(full["trades"]),
                round(full["max_drawdown"], 1), int(float(ins[iid].get("lever") or 0)),
                round(hard["pnl_pct"], 1)]
        time.sleep(0.2)
    if not r:
        raise RuntimeError("hiç hisse test edilemedi")
    out = {"ts": int(time.time()), "core": _core_sig(), "days": DAYS, "r": r, "pick": pick(r), "all": sorted(x.split("-")[0] for x in ins)}
    try:
        out.update(brk_test(SS, hb))
    except Exception as e:  # kırılım testi yapılamazsa eski seçim sürer
        out.update(hbrk=hb, hwhy=f"kırılım testi yapılamadı ({str(e)[:80]}); {hb or 'ortak'} sa sürüyor")
    return out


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
    _K._seans = lambda c: None   # seans bekçisi şimdiki saate bakar: geçmiş mumlara uygulanmaz (test saatten bağımsız)
    _CHILD = True
    _hb = _a.get("hb")
    with open(sys.argv[3], "w") as _f:
        json.dump(scan(_hb if isinstance(_hb, int) and not isinstance(_hb, bool) else None), _f)
