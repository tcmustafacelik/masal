"""1.228.0 · Atılım · Hisse masası (bot/deneme_h.py): Atılım'ın bütün testleri ikinci masada da geçer; iki masa birbirinin kaydına,
parasına ve kilidine karışmaz; seans ve bölünme engeli; eski Futures emekliliği. Ağ yok. Çalıştır: python3 tools/test_1228.py"""
import json, os, subprocess, sys, tempfile, time
KOK = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, KOK)

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


# 1) Atılım'ın kendi testleri, hisse masasının kayıt / ayar / kimlik adlarıyla (semboller aynı: mantık birebir aynı mı)
PAIRS = (("deneme as T", "deneme_h as T"), ('"denr"', '"denh"'), ('"deneme"', '"denemeh"'), ('"atilim"', '"ahis"'), ("msld", "mslh"),
         ("Atılım masasına geçti", "Atılım · Hisse masasına geçti"), ("_denr(", "_denh("), ("denr_", "denh_"))


def cevir(s):
    for a, b in PAIRS:
        s = s.replace(a, b)
    j = s.index("\n", s.index("deneme_h as T"))
    return s[:j] + "\nfrom bot import deneme as _A\nT.COINS, T.STOCK = _A.COINS, False" + s[j:]


def ayni(f):
    s = cevir(open(os.path.join(KOK, "tools", f), encoding="utf-8").read()).replace("__file__)", repr(os.path.join(KOK, "tools", f)) + ")")
    i = s.find("\n_src = ")
    if i >= 0 and "split(\"# 1) varsayılan\")[0]" in s:  # ortak sahte borsa da ikinci masayla kurulur
        j = s.index("\n", i + 1)
        s = s[:j] + f"\nsys.path.insert(0, {os.path.join(KOK, 'tools')!r})\nfrom test_1228 import cevir\n_src = cevir(_src)" + s[j:]
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as t:
        t.write(s)
    r = subprocess.run([sys.executable, t.name], cwd=KOK, capture_output=True, text=True, timeout=400)
    os.unlink(t.name)
    return r


def main():
    for f in ("test_deneme.py", "test_deneme_elle.py", "test_atilim_kademe.py"):
        r = ayni(f)
        son = (r.stdout.strip().splitlines() or [""])[-1]
        chk(r.returncode == 0 and "KALDI" not in r.stdout, f"{f} hisse masasında: {son[:200]} {r.stderr.strip()[-200:]}")

    # 2) ayrılık ve ortaklık
    from bot import alkac, atilim, bolunme, deneme as A, deneme_h as H, kaldirac_gercek as K, run, settings
    chk((A.KEY, A.SET, A.CL, A.MVP) != (H.KEY, H.SET, H.CL, H.MVP) and not set(A.COINS) & set(H.COINS), "ayrı kayıt, ayar, emir kimliği, sembol")
    chk(A._W is not H._W and A.FREE is not H.FREE and A.K._LOCK is H.K._LOCK, "ayrı durum, ortak kilit")
    A.FREE["v"], H.FREE["v"], A.WAIT["v"], H.WAIT["v"] = 3.0, 4.0, 1.0, 2.0
    chk(atilim.free() == 7 and atilim.wait() == 3, "aktarımlar iki masanın parasını da korur")
    A.FREE["v"] = H.FREE["v"] = A.WAIT["v"] = H.WAIT["v"] = 0.0
    src = open(os.path.join(KOK, "bot", "transfer.py"), encoding="utf-8").read()
    chk("deneme.FREE" not in src and src.count("atilim.free()") == 2, "aktarım iki masanın toplamını kullanır")


    def rec(m, c, side=1):
        R = {**m.blank(), "on": True, "funded": 20.0, "filled": True, "start": 1}
        R["pos"][c] = {"side": side, "entry": 100.0, "now": 100.0, "qty": 1.0, "contracts": 1.0, "margin": 5.0, "upl": 0.0, "rpl": 0.0, "lev": 20, "ts": 1, "stop": 97.8, "tp": 110.0, "rule": "A", "bar": 0}
        return R


    A._W["R"], H._W["R"] = rec(A, "BTC"), rec(H, "NVDA")
    chk(atilim.holds("NVDA") and atilim.holds("BTC") and not atilim.holds("NFLX") and not A.holds("NVDA"), "sembol sahipliği")
    t0 = time.time()
    q = atilim.quiesce()
    chk(set(q) == {"denr", "denh"} and all(q.values()) and time.time() - t0 < 5, "yeniden başlarken iki kayıt da alınır, kilit beklemez")
    atilim.resume()
    chk(K._LOCK.acquire(False), "kilit geri bırakılır")
    K._LOCK.release()

    # 3) hisseye özel engeller
    cum, sali = 1798286400, 1798560000  # 26.12.2026 Cumartesi 12:00 UTC · 29.12.2026 Salı 16:00 UTC (yaklaşık)
    chk("okunamadı" in (H._stock_block("NVDA", sali) or "") , "bölünme takvimi okunmadan giriş yok")
    chk("seans" in (H._stock_block("NVDA", cum) or ""), "hafta sonu giriş yok")
    chk(A._stock_block("BTC", cum) is None, "kripto etkilenmez")
    at = sali * 1000
    bolunme._C["NVDA"] = {"t": time.time(), "ok": True, "ev": [{"id": "x", "k": .1, "at": at, "st": "PLANNED"}]}
    K_closed, K.stock_closed = K.stock_closed, lambda now=None: False
    chk([bool(H._stock_block("NVDA", sali + d * 3600)) for d in (-30, -20, 3, 40)] == [False, True, True, False], "bölünme çevresinde giriş yok")
    shut = []
    H_shut, H._shut = H._shut, lambda D, R, c, why: shut.append((c, why))
    for d in (-5, -1, 1):
        H._split_out(None, H._W["R"], sali + d * 3600)
    chk(shut == [("NVDA", "hisse bölünmesinden önce kapatıldı")], "açık işlem bölünmeden önce bir kez kapatılır")
    H._shut, K.stock_closed = H_shut, K_closed
    bolunme._C.clear()

    # 3b) Fon'daki para iki masa arasında bir kez sayılır (31.12.2026 denetimi)
    class Ex:
        def __init__(s, f): s.f, s.mv = f, []
        def funding(s, c, **k): return s.f
        def move(s, c, amt, a, b, cid=None): s.f -= amt; s.mv.append(round(amt, 2))
    D = type("D", (), {})()
    D.ex = Ex(50.0)
    from bot import gspot
    gspot.FUNDRES["v"] = 20.0
    A._W["R"], H._W["R"] = {**A.blank(), "start": 1}, {**H.blank(), "start": 1}
    A._plan(A._W["R"], "in", 30.0)
    chk(abs(H._fund_free(D)) < 1e-6 and abs(A._fund_free(D) - 30) < 1e-6, "öteki masanın yola çıkacak bütçesi boş sayılmaz")
    H._plan(H._W["R"], "in", 20.0)
    for m in (A, H):
        m._W["R"]["mv"]["ts"] -= 10
        m._W["pub"] = m._W["R"]["mv"]["cid"]
        m._transfer(D, m._W["R"], None)
    chk(sum(D.ex.mv) <= 30.0 and D.ex.f >= 20.0 - 1e-6, "Global spot'un ayrılmış parası alınmaz")
    now = time.time()
    A._W["R"], H._W["R"] = {**A.blank(), "back": 30.0, "back_ts": now}, {**H.blank(), "start": int((now - 60) * 1000)}
    chk(abs(H._fund_free(D)) < 1e-6, "kapanan masanın dönen parasını çalışan masa kendiliğinden almaz")
    H._W["R"]["start"] = int((now + 60) * 1000)
    D.ex.f = 50.0
    chk(abs(H._fund_free(D) - 30) < 1e-6, "kullanıcı ondan sonra açtıysa kullanır")
    gspot.FUNDRES["v"] = 0.0

    # 4) ayar ve kural
    alkac._USER = alkac._user({"alkac": {"r": {"atilim": {"hold": 72, "sl": 2}, "ahis": {"sl": 3}}}})
    r = alkac.rule("ahis")
    chk((r["hold_h"], r["sl"], r["tp"]) == (72, 0.03, 0.035), "Hisse, yazılmamış alanda Atılım'ı izler")
    alkac._USER = {}
    chk(settings.DEFAULTS["denemeh"] == settings.DEFAULTS["deneme"] and settings.DEFAULTS["denemeh"]["on"] is False and settings.DEFAULTS["denemeh"]["lev_auto"] is True, "kapalı gelir, otomatik kaldıraç açık")
    c = H.cfg_of({"denemeh": {"on": True, "budget": 20, "lev_auto": True}, "deneme": {"on": False}})
    chk(c["on"] and H.lev_for({**c, "ak": True, "ak_sl": .022}, .002, 20) == 20 and H.lev_for({**c, "ak": True, "ak_sl": .022}, .001, 50) == 50, "otomatik kaldıraç OKX sınırını geçmez")

    # 5) eski Futures yok: ayarı okunmaz, geçmiş sonucu kalır
    from bot import report, transfer
    S = {"lev": {"on": True, "real": True, "real_budget": 30, "coins": ["BTC"], "ret": 5}, "hisse": {"on": True}}
    st = {"levr": {"on": False, "pos": {}, "eq": 0.0, "funded": -1.0, "realized": 1.0, "trades": [{"ts": 1, "sym": "NFLX", "side": "KISA", "pnl": 1.0, "open": 1}], "log": [], "equity": []},
          "lev": {"positions": {}, "trades": [1]}}
    once = json.dumps(st["levr"])
    run.old_futures(st, S)
    chk(not S["lev"]["on"] and not S["lev"]["real"] and not S["lev"]["ret"] and not S["hisse"]["on"], "eski ayar açık kalsa da çalışmaz")
    chk(json.dumps(st["levr"]) == once and "lev" not in st, "gerçek sonuç kalır, sinyal motorunun kaydı atılır")
    k = {"levr": {"on": True, "eq": 0.31, "funded": 1.0, "pos": {}, "trades": []}}
    for _ in range(2):
        run.old_futures(k, {"lev": {}})
    chk(k["levr"]["on"] is False and k["levr"]["eq"] == 0 and abs(k["levr"]["funded"] - 0.69) < 1e-9, "eski sürümün geç yazdığı kopya masayı açık göstermez")
    r = report._levr(st)
    chk(r["pnl"] == 1.0 and r["closed"] == 1 and r["coins"][0]["realized"] == 1 and r["positions"] == [] and r["equity"] == 0, "geçmiş ekranda ve toplamda görünür")
    chk(report._levr({}) is None, "hiç kaydı olmayan hesap")
    from bot import pnl
    st["hsec"] = {"all": ["NFLX"]}
    pnl.ingest(st)
    chk(st["pnl"]["d"]["hisse"]["pnl"] == 1.0 if "d" in st["pnl"] else True, "defterde hisse olarak kalır")
    chk(transfer._desk_live(S, "fut") is False and transfer._desk_real(st) is False, "yeni yatırma ve aktarım eski Futures'a yazılmaz")
    run.desk_commands(st, {"desk_cmd": [{"id": "e1", "ts": time.time() * 1000, "desk": "lev", "act": "close", "sym": "BTC"}, {"id": "e2", "ts": time.time() * 1000, "desk": "levr", "act": "sync"}]})
    chk(st["desk_done"] == ["e1", "e2"], "eski ekrandan gelen komut hata vermez")

    # 6) ekran: ayar yedeği ve Kaydet iki masanın kutusuna da dokunmaz (yedekten dönüş kapalı masayı gerçek parayla açmasın)
    rd = lambda p: open(os.path.join(KOK, p), encoding="utf-8").read()
    km, ap, dn = rd("src/kurallar.ts"), rd("src/app.ts"), rd("src/deneme.ts")
    keep = km[km.index("const KM_KEEP ="):km.index("const KM_KEEP_SUB")]
    req = ap[ap.index("const SET_REQ ="):].split("\n")[0]
    for m in (A, H):
        chk(f"'{m.SET}'" in keep and f"'{m.SET}'" in req and f"d.{m.SET}=fr.{m.SET};" in ap, f"yedek / Kaydet {m.SET} kutusunu değiştirmez")
    chk("const {lev, lev_auto, stop_pct" in dn, "Varsayılan düğmesi otomatik kaldıracı kapatmaz")

    print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
    os._exit(1 if bad else 0)


if __name__ == "__main__":
    main()
