"""Kalıcı net kâr/zarar defteri: masa ve strateji başına, 300 satırlık ekran geçmişinden bağımsız.

Her kapanan satış / kapanış bir kez yazılır (parmak izi: masa + zaman + sembol + kâr). Eski kayıttan
yüklenince eksik alanlar sıfırdan başlar; mevcut işlem listesi bir kez taranıp tohumlanır (çift sayılmaz).
"""
DESKS = ("spot", "global", "fut", "hisse", "simya", "trend_tr", "trend_gl")  # 1.210.1: trend avcısının Spot (TL) ve Global (USDT) satışları ayrı; toplanmaz
KEEP_SEEN = 4000  # parmak izi tavanı: bellek şişmesin; toplamlar silinmez


def _blank():
    return {"pnl": 0.0, "n": 0, "win": 0, "gp": 0.0, "gl": 0.0, "fee": 0.0}


def empty():
    return {"v": 1, "d": {k: _blank() for k in DESKS}, "seen": [], "seeded": False}


def box(state):
    P = state.get("pnl")
    if not isinstance(P, dict) or not isinstance(P.get("d"), dict):
        P = empty()
        state["pnl"] = P
    for k in DESKS:
        row = P["d"].get(k)
        if not isinstance(row, dict):
            P["d"][k] = _blank()
        else:
            for f, z in _blank().items():
                row.setdefault(f, z)
    if not isinstance(P.get("seen"), list):
        P["seen"] = []
    P.setdefault("seeded", False)
    if "tsp" not in P:  # 1.210.1: eski ortak "trend" kaydı birim ayırmıyordu; listede duran satışlar kendi satırına bir kez yeniden yazılır
        P["tsp"] = True
        P["seen"] = [x for x in P["seen"] if not str(x).startswith("trend|")]
    return P


def _fp(desk, t):
    return f"{desk}|{int(t.get('ts') or 0)}|{t.get('sym0') or t.get('sym') or t.get('inst') or ''}|{t.get('side') or ''}|{round(float(t.get('pnl') or 0), 4)}"


def add(state, desk, trade):
    """Tek kapanmış işlemi deftere yazar. Aynı parmak izi ikinci kez sayılmaz."""
    if desk not in DESKS or not isinstance(trade, dict):
        return False
    side = str(trade.get("side") or "")
    if side not in ("SAT", "UZUN", "KISA", "KAPAT"):
        return False
    try:
        pnl = float(trade.get("pnl") or 0)
        fee = float(trade.get("fee") or 0)
    except (TypeError, ValueError):
        return False
    P = box(state)
    fp = _fp(desk, trade)
    seen = P["seen"]
    if fp in seen:
        return False
    if desk in ("fut", "hisse") and _fp("fut" if desk == "hisse" else "hisse", trade) in seen:
        return False  # 1.210.1: aynı kapanış; sembolün hisse sayılıp sayılmaması sonradan değişse de iki masaya yazılmaz
    seen.append(fp)
    if len(seen) > KEEP_SEEN:
        # 1.210.3: masa başına son 600 iz kalır (listeler en çok 300 işlem): az işlem yapan masanın izi, çok işlem yapan yüzünden
        # düşüp listede duran satışı ikinci kez saydırmasın
        say, kal = {}, []
        for x in reversed(seen):
            k = x.split("|", 1)[0]
            say[k] = say.get(k, 0) + 1
            if say[k] <= 600:
                kal.append(x)
        P["seen"] = kal[::-1]
    row = P["d"][desk]
    row["pnl"] = round(row["pnl"] + pnl, 4)
    row["n"] = int(row["n"]) + 1
    row["win"] = int(row["win"]) + (1 if pnl > 0 else 0)
    row["fee"] = round(row["fee"] + abs(fee), 4)
    if pnl >= 0:
        row["gp"] = round(row["gp"] + pnl, 4)
    else:
        row["gl"] = round(row["gl"] + pnl, 4)
    return True


def _fix_names(state, P):
    """1.206.0: 1.205.1'de adı sonradan düzelen Simya satışları (sym0 yazılmadan) deftere ikinci kez girdi. Aynı satışın hem eski
    ("Ffyv…") hem yeni adla izi varsa ikincisi bir kez geri alınır; sonra işlem hep eski iziyle tanınır."""
    R = state.get("memer") if isinstance(state.get("memer"), dict) else {}
    todo = [t for t in R.get("trades") or [] if t.get("side") == "SAT" and t.get("mint") and "sym0" not in t]
    if not todo:
        return
    seen, row = set(P["seen"]), P["d"]["simya"]
    for t in todo:
        for old in (t["mint"][:4] + "…", t["mint"][:4]):
            if t.get("sym") == old or _fp("simya", {**t, "sym0": old}) not in seen:
                continue
            fp = _fp("simya", t)
            if fp in seen:
                v, fee = float(t.get("pnl") or 0), abs(float(t.get("fee") or 0))
                P["seen"].remove(fp)
                seen.discard(fp)
                row["pnl"], row["fee"] = round(row["pnl"] - v, 4), round(row["fee"] - fee, 4)
                row["n"], row["win"] = max(0, int(row["n"]) - 1), max(0, int(row["win"]) - (1 if v > 0 else 0))
                k = "gp" if v >= 0 else "gl"
                row[k] = round(row[k] - v, 4)
            t["sym0"] = old
            break


def _is_trend(t):
    r = str(t.get("reason") or "")
    return r.startswith("Trend avcısı") or bool(t.get("trend"))


def _hisse_syms(state):
    h = state.get("hsec") if isinstance(state.get("hsec"), dict) else {}
    out = set(h.get("all") or [])
    try:
        from . import kaldirac_gercek
        out |= set(kaldirac_gercek.HISSE or [])
    except Exception:
        pass
    try:
        from . import kaldirac
        out |= set(kaldirac.HISSE or [])
    except Exception:
        pass
    return out


def ingest(state):
    """Tur sonunda mevcut işlem listelerini tarar: kancası olmayan / eski kayıtlar da deftere girer."""
    P = box(state)
    _fix_names(state, P)
    hs = _hisse_syms(state)
    live = state.get("live") if isinstance(state.get("live"), dict) else {}
    for t in live.get("trades") or []:
        if t.get("side") == "SAT":
            add(state, "trend_tr" if _is_trend(t) else "spot", t)
    for key, desk in (("gspot", "global"), ("gspotr", "global")):
        if key == "gspot" and isinstance(state.get("gspotr"), dict):
            continue  # 1.183.2: gerçek masa varken deneme (aday) masasının işlemleri gerçek deftere yazılmaz
        G = state.get(key) if isinstance(state.get(key), dict) else {}
        for t in G.get("trades") or []:
            if t.get("side") == "SAT":
                add(state, "trend_gl" if _is_trend(t) else desk, t)
    R = state.get("levr") if isinstance(state.get("levr"), dict) else {}
    for t in R.get("trades") or []:
        add(state, "hisse" if t.get("sym") in hs else "fut", t)
    L = state.get("lev") if isinstance(state.get("lev"), dict) else {}
    if not isinstance(state.get("levr"), dict):  # 1.183.2: gerçek masa hiç yoksa (boş liste yetmez: geçmiş silinmiş olabilir)
        for t in L.get("trades") or []:
            add(state, "hisse" if t.get("sym") in hs else "fut", t)
    for key in ("memer", "meme"):
        M = state.get(key) if isinstance(state.get(key), dict) else {}
        if key == "meme" and isinstance(state.get("memer"), dict):
            continue  # gerçek masa varsa sinyal masasının sanal satışları yazılmaz (1.210.1: listesi boşken de)
        for t in M.get("trades") or []:
            if t.get("side") == "SAT":
                add(state, "simya", t)
    P["seeded"] = True
    return P


def public(state):
    """Özet: yalnız sayılar (para birimi masanın kendi birimi; Spot TL, diğerleri USDT)."""
    P = ingest(state) if isinstance(state, dict) else empty()
    out = {}
    for k in DESKS:
        r = P["d"][k]
        n = int(r["n"])
        out[k] = {"pnl": round(float(r["pnl"]), 2), "n": n, "win": int(r["win"]),
                  "wr": round(r["win"] / n * 100, 1) if n else None,
                  "gp": round(float(r["gp"]), 2), "gl": round(float(r["gl"]), 2),
                  "exp": round(float(r["pnl"]) / n, 4) if n else None,
                  "fee": round(float(r["fee"]), 2)}
    a, b = out["trend_tr"], out["trend_gl"]
    n, w = a["n"] + b["n"], a["win"] + b["win"]
    out["trend"] = {"n": n, "win": w, "wr": round(w / n * 100, 1) if n else None}  # tutar iki satırda (TL ve USDT); uygulama kurla toplar
    n, w = sum(out[k]["n"] for k in DESKS), sum(out[k]["win"] for k in DESKS)
    out["all"] = {"n": n, "win": w, "wr": round(w / n * 100, 1) if n else None}
    return out
