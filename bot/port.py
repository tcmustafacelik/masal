"""Portföy geneli günlük / haftalık düşüş freni.

Birleşik özkaynak (Spot TL→USDT + Global + Futures + Simya) gün ve hafta başındaki tabana göre
gerçekleşmiş + gerçekleşmemiş düşüşü ölçer. Sınır aşılırsa bütün masalarda YENİ giriş durur;
açık pozisyonlar kendi stop / kâr al kurallarıyla yönetilmeye devam eder.
"Hepsini durdur" (ayar stop_all) aynı yolu kullanır: sen açana kadar bütün masalarda yeni giriş ve elle alım durur.
Yatırma / çekme tabanı kaydırır (kâr-zarar sayılmaz). Sınır 0 ise o ufuk kapalıdır.
1.194.2: masanın başlangıcı sıfırlanınca (yeniden başlatma, "bugünden say") para girip çıkmış sayılmaz (_resets). Eskiden
taban o kadar kayıyordu: 23.12.2026 18:19'da Simya başlangıcı yenilenince fren yanlış devreye girdi ve bütün masalarda
yeni girişi kesti.
"""
import time
from datetime import datetime, timezone, timedelta

TZ = timezone(timedelta(hours=3))  # İstanbul
DAY_DEF = 8.0    # % günlük
WEEK_DEF = 15.0  # % haftalık
STOP_WHY = "bütün masalar durduruldu (elle)"


def _pct(S, key, default):
    r = (S or {}).get("risk") if isinstance((S or {}).get("risk"), dict) else {}
    try:
        v = float(r.get(key, default))
    except (TypeError, ValueError):
        v = default
    return 0.0 if v <= 0 else min(90.0, v)


def _usdtry(state):
    try:
        r = float(((state.get("xfer") or {}).get("usdtry")) or 0)
        if r > 0:
            return r
    except (TypeError, ValueError):
        pass
    return 0.0


_FUND = {"gspotr": "start", "levr": "funded", "memer": "start"}  # masanın yatırılmış parasının alanı
# Masanın başlangıcını para hareketi olmadan yeniden yazan olayın izi (_resets)
_MARK = {"levr": "reset", "memer": "start_ts"}


def _desk(state, key):
    return state.get(key) if isinstance(state.get(key), dict) else {}


def _desk_eq(state, key):
    """Bir masanın özkaynağa katkısı."""
    R = _desk(state, key)
    try:
        v = max(0.0, float(R.get("value" if key == "memer" else "eq") or R.get("value") or 0))
    except (TypeError, ValueError):
        v = 0.0
    try:  # 1.183.2: masadan çıkmış kâr kayıp değil: fona alınan (harvest), elle çekilen (taken; Simya'da 1.194.2)
        v += max(0.0, float(R.get("harvest") or 0)) + max(0.0, float(R.get("taken") or 0))
    except (TypeError, ValueError):
        pass
    return v


def _desk_fund(state, key):
    R = _desk(state, key)
    try:
        return float(R.get(_FUND[key]) or R.get("funded") or 0)
    except (TypeError, ValueError):
        return 0.0


def _resets(state, P):
    """Masanın başlangıcı sıfırlandıysa (yeniden başlat, "bugünden say", ilk değer) başlangıçtaki değişim yatırma / çekme
    sayılmaz: taban yalnız o masanın özkaynağındaki değişim kadar kayar, ölçülen düşüş aynı kalır."""
    old, new = P.get("mk") if isinstance(P.get("mk"), dict) else {}, {}
    for key, mark in _MARK.items():
        now = new[key] = [_desk(state, key).get(mark) or 0, round(_desk_eq(state, key), 4), round(_desk_fund(state, key), 4)]
        was = old.get(key)
        if not (isinstance(was, list) and len(was) == 3) or was[0] == now[0]:
            continue
        for tag in ("day", "week"):
            if P.get(f"{tag}_eq"):
                P[f"{tag}_eq"] = round(float(P[f"{tag}_eq"]) + now[1] - was[1], 4)
                P[f"{tag}_fund"] = round(float(P.get(f"{tag}_fund") or 0) + now[2] - was[2], 4)
    P["mk"] = new


def equity(state):
    """Birleşik özkaynak (USDT). Kur yoksa Spot katılmaz (yanlış fren olmasın)."""
    eq = 0.0
    rate = _usdtry(state)
    L = state.get("live") if isinstance(state.get("live"), dict) else {}
    if rate > 0:
        try:
            from .engine import Portfolio
            eq += float(Portfolio(L).equity()) / rate if L else 0.0
        except Exception:
            try:
                eq += float(L.get("cash") or 0) / rate
            except (TypeError, ValueError):
                pass
        try:  # 1.183.2: Spot'tan aktarılan / çekilen para (cash_gap) düşüş sayılmaz
            eq += max(0.0, float(L.get("cash_gap") or 0)) / rate
        except (TypeError, ValueError):
            pass
    for key in _FUND:
        eq += _desk_eq(state, key)
    return round(eq, 4)


def _funded(state):
    """Masalara yatırılmış taban (yatırma/çekme düşüş sanılmasın)."""
    tot = 0.0
    rate = _usdtry(state)
    L = state.get("live") if isinstance(state.get("live"), dict) else {}
    if rate > 0:
        try:
            tot += float(L.get("start_cash") or 0) / rate
        except (TypeError, ValueError):
            pass
    for key in _FUND:
        tot += _desk_fund(state, key)
    return round(tot, 4)


def _keys(now=None):
    d = datetime.fromtimestamp(now or time.time(), TZ)
    iso = d.isocalendar()
    return d.strftime("%Y-%m-%d"), f"{iso[0]}-W{iso[1]:02d}"


def tick(state, S=None, now=None):
    """Her tur: tabanı güncelle, düşüşü ölç, hold bayrağını yaz. Dönen: state['port']."""
    P = state.get("port") if isinstance(state.get("port"), dict) else {}
    stop = (S or {}).get("stop_all") is True
    if stop:  # önce yazılır: aşağıdaki hesap hata verse de durdurma geçerli olsun
        P.update(hold=True, stop=True, why=STOP_WHY)
    elif P.get("stop") or P.get("why") == STOP_WHY:
        # "Hepsini devam ettir": aşağıdaki hesap hata verse de elle durdurma kalkar (düşüş freni hesapla yeniden kurulur)
        P.update(hold=False, stop=False, why="")
    state["port"] = P
    day, week = _keys(now)
    eq, fund = equity(state), _funded(state)
    if P.get("v") != 2:  # 1.194.2: yanlış kaymış eski taban (fren takılı kalmıştı) bir kez şimdiki değerden kurulur
        P.update(v=2, day=None, week=None)
    _resets(state, P)
    if P.get("day") != day or not P.get("day_eq"):
        P["day"], P["day_eq"], P["day_fund"] = day, eq, fund
    if P.get("week") != week or not P.get("week_eq"):
        P["week"], P["week_eq"], P["week_fund"] = week, eq, fund
    # gün içi yatırma / çekme: tabanı aynı tutarla kaydır
    for tag in ("day", "week"):
        prev_f = float(P.get(f"{tag}_fund") or 0)
        if fund and prev_f and abs(fund - prev_f) >= 0.5:
            P[f"{tag}_eq"] = round(float(P.get(f"{tag}_eq") or eq) + (fund - prev_f), 4)
            P[f"{tag}_fund"] = fund
        elif fund:
            P[f"{tag}_fund"] = fund
        if float(P.get(f"{tag}_eq") or 0) <= 0:  # taban sıfırın altına inmiş: yüzde hesaplanamaz (her değer dev düşüş görünürdü)
            P[f"{tag}_eq"], P[f"{tag}_fund"] = eq, fund
    day_lim, week_lim = _pct(S, "port_day_pct", DAY_DEF), _pct(S, "port_week_pct", WEEK_DEF)
    day_dd = ((eq / P["day_eq"]) - 1) * 100 if P.get("day_eq") else 0.0
    week_dd = ((eq / P["week_eq"]) - 1) * 100 if P.get("week_eq") else 0.0
    why = ""
    if day_lim and P.get("day_eq") and day_dd <= -day_lim:
        why = f"günlük portföy düşüşü %{abs(day_dd):.1f} (sınır %{day_lim:g})".replace(".", ",")
    elif week_lim and P.get("week_eq") and week_dd <= -week_lim:
        why = f"haftalık portföy düşüşü %{abs(week_dd):.1f} (sınır %{week_lim:g})".replace(".", ",")
    if stop:
        why = STOP_WHY
    P.update(stop=stop, eq=eq, day_dd=round(day_dd, 2), week_dd=round(week_dd, 2),
             day_lim=day_lim, week_lim=week_lim, hold=bool(why), why=why)
    state["port"] = P
    return P


CALM = 600      # sn: fren bu kadar kalkık kalmadan "kalktı" denmez (düşüş sınırın iki yanında gidip gelirse bildirim yağmasın)


def tell(state, N, now=None):
    """Düşüş freni devreye girince ve kalkınca telefona bir kez bildirir ("Hepsini durdur" kullanıcının kendi işi: bildirilmez)."""
    P = _desk(state, "port")
    on, stop = P.get("hold") is True, P.get("stop") is True
    if stop or on == bool(P.get("told")):
        P.pop("calm", None)
        return
    if not on:
        now = now or time.time()
        t = P.get("calm")
        if not isinstance(t, (int, float)) or t > now:
            P["calm"] = int(now)
            return
        if now - t < CALM:
            return
    P.pop("calm", None)
    P["told"] = on
    print("Portföy freni", "devrede" if on else "kalktı")  # herkese açık günlük: yüzde / tutar yok
    if on:
        ak = P.get("alkac") or str(P.get("why") or "").startswith("Al-kaç")
        N.add("alerts", "Ortak sınır devrede" if ak else "Portföy freni devrede", f"{P.get('why')}. Bütün masalarda yeni alım durdu; açık pozisyonlar kurallarıyla sürer.",
              5, ["warning"])
    else:
        ak = P.get("alkac") or P.get("alkac_off") or str(P.get("why") or "").startswith("Al-kaç")
        P.pop("alkac_off", None)
        if ak:
            P.pop("alkac", None)
        N.add("alerts", "Ortak sınır kalktı" if ak else "Portföy freni kalktı", "Bütün masalarda yeni alım yeniden açık.", 4, ["white_check_mark"])


def hold(state):
    P = state.get("port") if isinstance(state.get("port"), dict) else {}
    return P.get("hold") is True


def stopped(state):
    """Kullanıcı "Hepsini durdur" dedi mi? (düşüş freninden ayrı: elle alımı da keser)"""
    P = state.get("port") if isinstance(state.get("port"), dict) else {}
    return P.get("stop") is True


def why(state):
    P = state.get("port") if isinstance(state.get("port"), dict) else {}
    return str(P.get("why") or "")
