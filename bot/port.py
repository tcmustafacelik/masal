"""Portföy geneli günlük / haftalık düşüş freni.

Birleşik özkaynak (Spot TL→USDT + Global + Futures + Simya) gün ve hafta başındaki tabana göre
gerçekleşmiş + gerçekleşmemiş düşüşü ölçer. Sınır aşılırsa bütün masalarda YENİ giriş durur;
açık pozisyonlar kendi stop / kâr al kurallarıyla yönetilmeye devam eder.
"Hepsini durdur" (ayar stop_all) aynı yolu kullanır: sen açana kadar bütün masalarda yeni giriş ve elle alım durur.
Yatırma / çekme tabanı kaydırır (kâr-zarar sayılmaz). Sınır 0 ise o ufuk kapalıdır.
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
    for key, field in (("gspotr", "eq"), ("levr", "eq"), ("memer", "value")):
        R = state.get(key) if isinstance(state.get(key), dict) else {}
        try:
            v = float(R.get(field) or R.get("value") or 0)
        except (TypeError, ValueError):
            v = 0.0
        if v > 0:
            eq += v
    FR = state.get("levr") if isinstance(state.get("levr"), dict) else {}
    try:  # 1.183.2: Futures'tan fona alınan kâr (harvest) ve elle çekilen kâr (taken) masadan çıktı ama kayıp değil
        eq += max(0.0, float(FR.get("harvest") or 0)) + max(0.0, float(FR.get("taken") or 0))
    except (TypeError, ValueError):
        pass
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
    for key, field in (("gspotr", "start"), ("levr", "funded"), ("memer", "start")):
        R = state.get(key) if isinstance(state.get(key), dict) else {}
        try:
            tot += float(R.get(field) or R.get("funded") or 0)
        except (TypeError, ValueError):
            pass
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
    day_lim, week_lim = _pct(S, "port_day_pct", DAY_DEF), _pct(S, "port_week_pct", WEEK_DEF)
    day_dd = ((eq / P["day_eq"]) - 1) * 100 if P.get("day_eq") else 0.0
    week_dd = ((eq / P["week_eq"]) - 1) * 100 if P.get("week_eq") else 0.0
    why = ""
    if day_lim and P.get("day_eq") and day_dd <= -day_lim:
        why = f"günlük portföy düşüşü %{abs(day_dd):.1f} (sınır %{day_lim:g})"
    elif week_lim and P.get("week_eq") and week_dd <= -week_lim:
        why = f"haftalık portföy düşüşü %{abs(week_dd):.1f} (sınır %{week_lim:g})"
    if stop:
        why = STOP_WHY
    P.update(stop=stop, eq=eq, day_dd=round(day_dd, 2), week_dd=round(week_dd, 2),
             day_lim=day_lim, week_lim=week_lim, hold=bool(why), why=why)
    state["port"] = P
    return P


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
