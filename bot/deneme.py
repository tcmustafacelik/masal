"""Atılım masası (eski adı Deneme; kodda anahtarlar deneme/denr) (GERÇEK): bir videoda anlatılan giriş fikirlerinin bizim yorumumuz, OKX Global vadelide, ayrı ve sınırlı parayla.

Videonun kesin kuralları bilinmiyor; buradaki tanımlar geçmiş fiyatlarda sınandı ve ZARAR ETTİ:
1 Nisan – 24 Aralık 2026, 7 kripto + petrol, ücret + kayma + fonlama dahil: kırılım −%16, fonlama −%21, VWAP −%32, 40 ayarın
40'ı ekside. Masa, kaybetmesi göze alınan ayrı bir tutarla denemek içindir. Kapalı ve bütçesiz gelir.

  Kırılım  15 dk kapanışı son 24 saatin zirvesini / dibini aşar, hacim önceki 24 saat ortalamasının en az 6 katı
  VWAP     fiyat 12 mum günlük VWAP'ın bir yanında kaldıktan sonra öbür yanına kapanır, hacim en az 2 kat
  Fonlama  art arda 3 aynı işaretli fonlamadan sonra işaret döner; yeni işaretin tersine girilir
Çıkış: zarar durdur 4 ATR (15 dk) borsada; hedef 8 ATR (VWAP'ta iz süren stop); gerekçe bozulursa ya da 24 saat dolunca kapanır.

Para ayrımı:
  - Açılınca bütçe kadar USDT Global fon hesabından işlem hesabına geçer (o çalışmada bir kez); zarar edince yeniden doldurulmaz.
    Masa kapatılınca yalnız yeni giriş durur: açık işlemler kendi stopu, kademesi, hedefi ve süresiyle biter, boşalan para
    parça parça fon hesabına döner (1.259.0). Zarar sınırında işlemler kapanır, kalan paranın tamamı fon hesabına döner.
  - Kasalar'dan masanın yalnız BOŞ parası gönderilebilir (pull): bütçe o kadar düşer, açık işlemlere dokunulmaz.
  - Yalıtılmış (izole) teminat: bir işlem kendi teminatından fazlasını kaybedemez; teminat kasanın 1/5'i.
  - Aynı işlem hesabını kullanan Futures bu parayı ve pozisyonları görmez (share); aktarımlar boş parasını almaz (FREE).
  - Portföy freninin hesabına girmez (port.equity bu kaydı okumaz): zararı öteki masaları durdurmaz. Fren ya da "Hepsini durdur"
    devredeyken bu masa da yeni işlem açmaz.
  - Aynı coinde Futures ile birlikte pozisyon tutulmaz: OKX o pozisyonları tek pozisyonda birleştirir, kaldıraç da coin başınadır.
Borsaya dokunan bütün işler Futures masasıyla aynı kilit (kaldirac_gercek._LOCK) altında yürür: iki masa birbirinin ara durumunu görmez."""
import copy
import json
import math
import os
import threading
import time

from concurrent.futures import ThreadPoolExecutor

from . import desk_time
from . import config, genis, haber, httpcache, mum, transfer
from . import kaldirac_gercek as K

DEFAULT = {"on": False, "budget": 0.0, "lev": 3, "brk": True, "vwap": False, "fund": False, "stop_pct": 50, "start": 0, "lev_auto": True}
LEVS = (1, 2, 3, 5, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100)  # coin'in OKX sınırı daha düşükse o kullanılır (DOGE, HYPE 50x; ZEC 75x; 100x üstü yok)
HI = 20                # bunun üstünde stop kaldıraca göre daralır (lad_sl): olağan stop tasfiyenin gerisinde kalırdı
COINS = ("BTC", "ETH", "SOL", "HYPE", "XRP", "ZEC", "DOGE", "CL", "BZ")  # sınanan evren (CL, BZ: petrol)
GEN = "k"              # geniş listenin türü (genis.py): radarda görünür, elle açılır; bot ilk alkac.ek kadarında kendisi de açar
OIL = ("CL", "BZ")     # petrolde fonlama kuralı sınanmadı
MIN_BUDGET = 15.0      # USDT, 3x için. 1x'te aynı teminatın üçte biri kadar işlem açılır; en küçük bütçe kaldıraçla büyür (min_budget)


def min_budget(lev):
    """En küçük bütçe: 3x'te 15, daha düşük kaldıraçta aynı işlem büyüklüğü için daha çok teminat."""
    try:
        lv = max(1, int(lev or 3))
    except (TypeError, ValueError):
        lv = 3
    return max(MIN_BUDGET, round(MIN_BUDGET * 3 / lv, 2))
SLOT = 5               # ayar okunamazsa eski sınır (güvenli yedek)
def _slots():
    """Bu masanın ayarlanabilir pozisyon sınırı; mevcut pozisyonları kapatmaz."""
    try:
        from . import alkac
        return max(1, min(50, int(alkac.rule(AKD).get("coins") or SLOT)))
    except Exception:
        return SLOT
Q = 900_000            # ms: 15 dk
PEN = {15: 96, 5: 288}  # karar mumu (alkac.dk, dakika) -> kanal: kaç mum (24 saat)
HOLD = 96              # mum: en çok 24 saat
S_ATR = 4.0            # zarar durdur mesafesi (ATR)
FAR_ATR = 40.0         # iz süren stopta borsaya yazılan uzak hedef (emir hedefsiz bağlanamıyor)
FRESH = 90             # sn: mum kapanışından sonra giriş için en geç süre (bayat sinyale girilmez); 5 dk mumda 60
SYNC = 10
CL = "msld"            # açma emirlerinin kimlik öneki (Futures: mslf)
TITLE = "Atılım"
# Aynı kod ikinci masayı da çalıştırır (bot/deneme_h.py: Atılım · Hisse). Masaya özel adlar yalnız bunlardır:
KEY = "denr"           # durum kaydı
SET = "deneme"         # ayar kutusu ve elle komutların masa adı
AKD = "atilim"         # Al-kaç kuralı
AK = True              # çıkış her zaman Al-kaç kuralıyla; False yalnız testlerde (4 ATR'lik ilk tanımın sınanması)
MVP = "dn"             # para aktarımının kimlik öneki
STOCK = False          # hisse: ABD borsası kapalıyken (hafta sonu / tatil) ve bölünme çevresinde yeni işlem açılmaz
CA_PRE, CA_OUT, CA_POST = 24 * 3600, 2 * 3600, 30 * 3600  # sn: bölünmeden önce giriş yok · açık işlem kapanır · sonra eski düzeydeki mumlar çıkana kadar giriş yok
RULE = {"B": "kırılım", "A": "VWAP", "C": "fonlama dönüşü", "M": "elle"}
_KEEP = ("pulls", "back", "back_ts", "back_key", "lack", "lost", "lost_key")  # dönen paranın kaydı: masa kapalıyken de yazılır
# 1.223.0 kademeli kâr alma (Mustafa'nın isteği; Simya'nın mantığı): yalnız kaldıraç LAD_LEV ve üstünde. Oranlar teminata göre kâr:
# fiyatın gitmesi gereken yol = oran / kaldıraç (çok yüksek kaldıraçta ücretin altında kalmasın diye en az LAD_MIN).
LAD_LEV = 10
LAD = ((0.40, 0.25), (0.70, 0.40), (1.00, 0.65))  # (teminata göre kâr, ilk miktarın satılmış olması gereken toplam oranı)
LAD_MIN = (0.003, 0.004, 0.0055)
LAD_STOP = 2           # stop bu kademeden sonra kâra çekilir ve iz sürer: 1.224.0'daki erken çekme (+%15) ve yakın kademeler 2.374 geçmiş sinyalde sonucu bozuyordu
LAD_FEE = 0.0012       # iz süren stop en az girişin bu kadar kâr tarafında (gidiş-dönüş ücret + kayma payı)
LAD_TR = 0.18          # stop zirvedeki değerin %18 altından izler (kâr 3 katı aşınca %25, 10 katı aşınca %35)
LAD_FAR = 2.0          # üç kademe bitince borsadaki hedef bu kâra (teminata göre) çekilir: kalanı iz süren stop yönetir
LEV_K = 3.0            # otomatik kaldıraç: stop en az bu kadar ATR (15 dk) uzakta kalmalı
LAD_SYNC = 4           # sn: kademeli pozisyon varken eşitleme aralığı
CMD_TTL = 600  # sn: bundan eski elle komut uygulanmaz
FREE = {"v": 0.0}      # işlem hesabında bu masanın boş USDT'si: aktarımlar (transfer.g_buyable / g_trade_free) dokunmaz
WAIT = {"v": 0.0}      # masa açıldı ama bütçesi Fon hesabına henüz gelmedi: bekleyen tutar. Futures bütçe tamamlarken almaz (Global spot yalnız kendi ayrılmış parasını, FUNDRES, kullanır)
_W = {"t": None, "R": None, "cfg": None, "pub": "", "sync": 0.0, "try": 0.0, "orph": 0.0, "held": False, "pull": None}


# ---------- kurallar (saf işlevler; sınamadaki kodla aynı sonucu verir: tools/test_deneme.py) ----------
def calc(rows, dk=15):
    """Kapanmış dk'lık mumlardan (ts, yüksek, düşük, kapanış, USDT hacmi) son mumun göstergeleri; veri yetmezse None.
    atr hep 15 dakikalık karşılığıdır (kaldıraç ve stop kuralı mum süresiyle değişmesin)."""
    n = PEN[dk]
    if len(rows) < n + 1 or len(rows) < 110:
        return None
    atr, pc = 0.0, rows[0][3]
    for i, r in enumerate(rows):
        tr = max(r[1] - r[2], abs(r[1] - pc), abs(r[2] - pc))
        atr = tr if i == 0 else atr + 2 / 15 * (tr - atr)
        pc = r[3]
    day = rows[-1][0] // 86_400_000
    pv = v = 0.0
    side = []  # günün mumlarında kapanış VWAP'ın üstünde mi
    vw = rows[-1][3]
    for r in rows:
        if r[0] // 86_400_000 != day:
            continue
        pv, v = pv + (r[1] + r[2] + r[3]) / 3 * r[4], v + r[4]
        vw = pv / v if v > 0 else r[3]
        side.append(r[3] > vw)
    prev = rows[-n - 1:-1]
    m = sum(r[4] for r in prev) / n
    return {"t": rows[-1][0], "q": dk * 60_000, "c": rows[-1][3], "atr": atr if dk == 15 else atr * math.sqrt(15 / dk), "vw": vw, "n": len(side) - 1, "side": side,
            "vr": rows[-1][4] / m if m > 0 else 0.0, "hh": max(r[1] for r in prev), "ll": min(r[2] for r in prev)}


def fund_flip(rates, t):
    """rates: [(an ms, oran)] eskiden yeniye. t anında ödenen fonlama, önceki 3 aynı işaretliden sonra işaret değiştirdiyse yeni işaret."""
    r = [x for x in rates if x[0] <= t]
    if len(r) < 4 or r[-1][0] != t or r[-1][0] - r[-4][0] >= 30 * 3_600_000:
        return 0
    s = [(x[1] > 0) - (x[1] < 0) for x in r[-4:]]
    return s[3] if s[3] and s[0] == s[1] == s[2] == -s[3] else 0


def signals(k, cfg, flip=0):
    """Son kapanmış mumun giriş sinyalleri: [(kural, yön, gerekçe seviyesi)]."""
    out = []
    if cfg.get("brk") and k["vr"] >= 6:
        if k["c"] > k["hh"]:
            out.append(("B", 1, k["hh"]))
        elif k["c"] < k["ll"]:
            out.append(("B", -1, k["ll"]))
    w = 12 * Q // k.get("q", Q)  # 3 saat
    if cfg.get("vwap") and k["vr"] >= 2 and k["n"] >= w:
        up, old = k["side"][-1], k["side"][-w - 1:-1]
        if up and not any(old):
            out.append(("A", 1, None))
        elif not up and all(old):
            out.append(("A", -1, None))
    if cfg.get("fund") and flip:
        out.append(("C", -flip, flip))
    return out


def broken(p, k, sign=0):
    """Girişin gerekçesi son mumda bozuldu mu? sign: bu mumun başında ödenen fonlamanın işareti (yoksa 0)."""
    s = p["side"]
    if p["rule"] == "A":
        return k["n"] >= 8 and s * (k["c"] - k["vw"]) < 0
    if p["rule"] == "B":
        return s * (k["c"] - p["lvl"]) < 0
    if p["rule"] == "M":
        return False  # elle açılan: gerekçe yok; stop, hedef, süre ve Al-kaç çıkışı yönetir
    return bool(sign) and sign == -p["lvl"]


# ---------- ayar ve kayıt ----------
def cfg_of(S):
    d = (S or {}).get(SET) if isinstance((S or {}).get(SET), dict) else {}

    def num(k, lo, hi):
        try:
            v = float(d.get(k, DEFAULT[k]))
        except (TypeError, ValueError):
            return float(DEFAULT[k])
        return min(hi, max(lo, v)) if math.isfinite(v) else float(DEFAULT[k])
    c = {k: d.get(k, DEFAULT[k]) is True for k in ("brk", "vwap", "fund", "lev_auto")}
    c.update(budget=round(num("budget", 0, 100_000), 2), stop_pct=num("stop_pct", 10, 100), start=int(num("start", 0, 1e15)),
             lev=max(x for x in LEVS if x <= num("lev", 1, LEVS[-1])))
    c["on"] = d.get("on") is True and c["budget"] >= MIN_BUDGET and any(c[k] for k in ("brk", "vwap", "fund"))
    c["low"] = c["on"] and c["budget"] < min_budget(3 if c["lev_auto"] else c["lev"])  # düşük kaldıraca bütçe az: yalnız yeni işlem durur, açık işlemler kapanmaz
    return c


def blank():
    return {"v": 1, "on": False, "funded": 0.0, "realized": 0.0, "pos": {}, "opening": {}, "mv": None, "filled": False, "start": 0, "dead": "",
            "trades": [], "log": [], "equity": [], "err": "", "sync": 0, "bar": 0, "eq": 0.0, "fee": None, "cmd_done": [], "cool": {}}


def active(R):
    """Masanın borsada parası, pozisyonu ya da sonuçlanmamış işi var mı?"""
    return bool(R and (R["funded"] > 0 or R["pos"] or R["opening"] or R["mv"] or R.get("give")))


def money(R):
    """(anlık değer, boş USDT). Nakit = yatırılan + kapanan sonuçlar + açık pozisyonların şimdiye kadar ödediği ücret / fonlama."""
    cash = R["funded"] + R["realized"] + sum(p.get("rpl", 0.0) for p in R["pos"].values())
    return (cash + sum(p.get("upl", 0.0) for p in R["pos"].values()),
            max(0.0, cash - sum(p.get("margin", 0.0) for p in R["pos"].values())))


def _refresh(R):
    eq, free = money(R)
    m = R["mv"] or {}
    R["eq"] = round(eq, 4)
    FREE["v"] = round(free + (m["amt"] if m.get("way") == "in" and m.get("st") == "ask" else 0.0), 4)  # yoldaki bütçe de korunur


def holds(c):
    """Bu coinde masanın pozisyonu ya da sonucu bekleyen emri var mı? (Futures aynı coinde işlem açmaz)"""
    R = _W["R"]
    return bool(R) and (c in R["pos"] or c in R["opening"])


def mine(D, c, since):
    """Bu coindeki pozisyonu bu masanın emri mi açtı (emir geçmişinden)? Futures onu "elle açılmış" sanıp almasın."""
    if not (_W["R"] or {}).get("start"):
        return False  # masa hiç açılmadı: Futures'ın yolu eskisiyle aynıdır, borsaya sorulmaz
    return any(  # geniş listeden elle açılan coin de bu masanındır: ayrım coin listesi değil, emrin kimliği
        str(o.get("clOrdId") or "").startswith(CL) and float(o.get("accFillSz") or 0) > 0 and str(o.get("reduceOnly")) != "true"
        and int(o.get("fillTime") or o.get("uTime") or 0) >= since
        for o in D.ex.req("GET", f"/api/v5/trade/orders-history?instType=SWAP&instId={c}-USDT-SWAP&limit=20"))


def _note(R, kind, text):
    print(f"[{SET}]", text)
    R["log"] = (R["log"] + [[int(time.time() * 1000), kind, text]])[-80:]
    if kind in ("buy", "exit") or text.startswith("MASA DURDU"):
        R.setdefault("out", []).append([kind, text])


def _once(R, key, kind, text):
    """Aynı durum sürdükçe not bir kez yazılır."""
    if R.get("told") != key:
        R["told"] = key
        _note(R, kind, text)


def _px(v):
    """Notlardaki fiyat: 6 anlamlı basamak, çok küçük fiyatta üslü yazılmaz (4.4e-06 değil 0.0000044)."""
    t = f"{float(v):.6g}"
    return t if "e-" not in t else f"{float(v):.{min(18, 5 - math.floor(math.log10(abs(float(v)))))}f}".rstrip("0")


def _mark(p, x):
    p.update(now=float(x.get("markPx") or x.get("last") or p["entry"]), upl=float(x.get("upl") or 0), rpl=float(x.get("realizedPnl") or 0),
             liq=float(x.get("liqPx") or 0) or p.get("liq"), margin=float(x.get("margin") or x.get("imr") or p["margin"]))


# ---------- para: Fon ↔ İşlem ----------
def _fund_free(D):
    from . import gspot
    return max(0.0, D.ex.funding("USDT") - gspot.FUNDRES["v"] - transfer.MRES["v"] - transfer.HOLD["v"] - _peer_hold()
               - transfer.way((_W["R"] or {}).get("start") or 0))


def _due(R):
    """Masaya doğru yolda olan ya da gönderilemediği için geri dönecek para (Fon'da; dönüş sürerken eklenen de sayılır)."""
    mv, g = R.get("mv") or {}, float((R.get("give") or {}).get("amt") or 0)
    if mv.get("way") != "in":
        return g
    return float(mv.get("amt") or 0) + (max(0.0, g - float(mv["give"]["amt"])) if mv.get("give") else g)


def _peer_due():
    """Öteki Atılım masalarına gidecek para: bu masanın gönderimi onu kullanmaz."""
    from . import atilim
    return sum(_due(m._W["R"]) for m in atilim.DESKS if m._W is not _W and m._W["R"])


def _peer_hold():
    """Öteki Atılım masasının Fon'daki parası: yola çıkmak üzere olan bütçesi ve oraya dönmüş parası. Dönen para, kullanıcı bu masayı
    ondan SONRA açtıysa serbesttir (parayı buraya vermeye karar vermiştir)."""
    from . import atilim
    t = 0.0
    for m in atilim.DESKS:
        R = m._W["R"] if m._W is not _W else None
        if R:
            t += _due(R)
            t += float(R.get("back") or 0) if float((_W["R"] or {}).get("start") or 0) / 1000 < float(R.get("back_ts") or 0) else 0.0
    return t


def _bud(R, cfg):
    """Masanın Fon'dan tamamlayacağı bütçe: kullanıcının OKX'ten elle çektiği para (_recon) ayar yeniden yazılana kadar geri çekilmez."""
    e = R.get("ext") or {}
    return max(0.0, cfg["budget"] - float(e.get("amt") or 0)) if e.get("key") == [cfg["budget"], cfg["start"]] else cfg["budget"]


def _calm():
    """İki Atılım masasında da para hareketi ya da sonucu beklenen emir yok: okunan bakiye ara durumda değil."""
    from . import atilim
    for m in atilim.DESKS:
        q = m._W["R"] or {}
        if q.get("mv") or q.get("opening") or any(p.get(k) for p in (q.get("pos") or {}).values() for k in ("closing", "gone_ts", "add_chk", "red_try")):
            return False
    return True


def _lim(R, cfg):
    """Zarar sınırı (USDT). lim_x: masadan para alınınca açık işlemlerin zarar payı daralmasın diye o işlemler bitene kadar eklenen pay."""
    return min(R["funded"] * cfg["stop_pct"] / 100 + float(R.get("lim_x") or 0), R["funded"] * 0.95)


def _cek(R, cfg, d, stay=False):
    """Masadan d USDT çıktı (zarar değildir): bütçe ve sonuç aynı oranda küçülür, açık işlemler varken zarar sınırına kalan pay USDT olarak
    aynı kalır. Çekilen para Fon'dan kendiliğinden geri tamamlanmaz (ext); stay: kalan bütçe artık budur. Dönen: kayıttan düşülen."""
    eq, key = money(R)[0], [cfg["budget"], cfg["start"]]
    room, rl0 = _lim(R, cfg) - (R["funded"] - eq), R["realized"]
    if eq - d < 0.01 and not R["pos"]:
        cut, R["funded"], R["realized"] = R["funded"], 0.0, 0.0
    else:
        cut = R["funded"] * min(0.99, d / max(eq, 1e-9))
        R["funded"], R["realized"] = round(R["funded"] - cut, 4), round(R["realized"] - d + cut, 6)
    old = float(R["ext"]["amt"]) if (R.get("ext") or {}).get("key") == key else 0.0
    R["ext"] = {"key": key, "amt": round(max(old + cut, cfg["budget"] - R["funded"] if stay else 0.0), 4)}
    R.pop("lim_p", None)
    _lim_keep(R, cfg, room)
    _refresh(R)
    return {"cut": round(cut, 4), "rl": round(rl0 - R["realized"], 6), "dx": round(R["ext"]["amt"] - old, 4), "ext": old, "key": key}


def _lim_keep(R, cfg, room):
    """Para çıkınca / geri dönünce açık işlemlerin zarar sınırına kalan payı (USDT) daralmaz: eksik kalan kısım ek pay olur."""
    ids = R.pop("lim_p", None) or [_pid(c, p) for c, p in R["pos"].items()]
    R.pop("lim_x", None)
    if R["pos"]:
        x = room - (_lim(R, cfg) - (R["funded"] - money(R)[0]))
        if x > 0.005:
            R["lim_x"], R["lim_p"] = round(x, 4), ids


def _pid(c, p):
    return f"{c}:{int(p.get('ts') or 0)}"


def _lim_end(R, cfg):
    """Ek zarar payı yalnız para çıkarken açık olan işlemler içindir: hepsi bitince, kayıp olağan sınırın altındaysa kalkar
    (sınır aşılmışsa yeni işlemler o yüzden birden kapanmasın diye masa boşalınca kalkar)."""
    if R.get("lim_x") and (not R["pos"] or not {_pid(c, p) for c, p in R["pos"].items()} & set(R.get("lim_p") or [_pid(c, p) for c, p in R["pos"].items()])
                           and R["funded"] - R["eq"] < R["funded"] * cfg["stop_pct"] / 100):
        R.pop("lim_x"), R.pop("lim_p", None)


RECON = 300  # sn: kayıt ile borsa arasındaki fark en az bu kadar ve en az üç okumada sürerse kayıt düzeltilir


def _recon(D, R, cfg):
    """İşlem hesabındaki boş para masaların kaydından azsa (kullanıcı parayı OKX'ten elle çekti) kayıt gerçeğe iner: zarar sayılmaz,
    zarar yüzdesi aynı kalır. Kayıt yalnız aşağı çekilir; açık pozisyonlara, stop ve hedeflere dokunulmaz."""
    from . import atilim, gspot
    now = time.time()
    if now < _W.get("rec", 0.0) or R["funded"] <= 0 or FREE["v"] <= 0.01 or R["eq"] <= 0 or gspot.PHYS.get("busy"):
        return
    if not _calm():
        return
    _W["rec"] = now + 60
    total = atilim.free()
    short = total - (D.ex.trading("USDT") - max(0.0, gspot.PHYS.get("v", 0.0)))
    if short < max(0.5, total * 0.01):
        R.pop("short", None)
        return
    mine, w = min(FREE["v"], short * FREE["v"] / total), R.get("short")
    if not w or now - w[3] > 600:
        R["short"] = [now, mine, 1, now]
        return
    w[1], w[2], w[3] = min(w[1], mine), w[2] + 1, now  # görülen EN KÜÇÜK fark düşülür: tek eksik okuma kaydı bozmaz
    if now - w[0] < RECON or w[2] < 3:
        return
    R.pop("short")
    d = round(w[1], 2)
    _cek(R, cfg, d)
    _note(R, "info", f"Kayıt borsaya göre düzeltildi: {config.usdt(d)} İşlem hesabında yok (OKX'ten elle çekilmiş olabilir); zarar sayılmaz, masa kalan parayla sürer")


def _others():
    """İşlem hesabında bu masanın olmayan boş para: öteki Atılım masası + Global spot."""
    from . import atilim, gspot
    return sum(m.FREE["v"] for m in atilim.DESKS if m._W is not _W) + max(0.0, gspot.PHYS.get("v", 0.0))


def _plan(R, way, amt, **k):
    """Aktarım önce kayda geçer, kayıt yazıldıktan sonra yapılır: bot o an kapanırsa sonucu kimliğiyle sorulur.
    part: masanın yalnız boş parasının bir kısmı çıkar · jid: onu isteyen Kasalar gönderimi · give: yapılamayan gönderimin parası geri girer."""
    R["mv"] = {"way": way, "amt": round(amt, 2), "cid": MVP + os.urandom(8).hex(), "ts": time.time(), "st": "new", **k}


def _rez(R):
    """Açık işlem varken masada bırakılan küçük pay (fonlama ve kapanış ücreti kuruşları)."""
    return 0.05 + 0.001 * sum(float(p.get("margin") or 0) * int(p.get("lev") or 1) for p in R["pos"].values()) if R["pos"] else 0.0


def _idle(D, R):
    """Masadan şimdi çıkarılabilecek boş para: kayıt ile İşlem hesabındaki gerçek paranın küçüğü; öteki masaların parası hariç."""
    return max(0.0, math.floor((min(money(R)[1], D.ex.trading("USDT") - _others()) - _rez(R)) * 100 + 1e-6) / 100)


def _pulls(R, jid, **k):
    """Gönderimin sonucu (bir kez yazılır, son 20'si durur): aktarım işi bunu okur, yeniden başlamada para ikinci kez alınmaz."""
    q = R.setdefault("pulls", {})
    q[jid] = {"ts": int(time.time() * 1000), **k}
    for x in list(q)[:-20]:
        del q[x]


def pull(q):
    """Aktarım (transfer.step) sorar: bu masanın boş parasından gönderim. Masanın işçisi yapar. None: sürüyor. Sonuç:
    {"amt": masadan Fon'a geçen, "tot": gönderilecek tutar} ya da {"no": neden}."""
    R = _W["R"]
    r = ((R or {}).get("pulls") or {}).get(q["id"])
    if r:
        return dict(r)
    if not R or not active(R):
        return {"amt": 0.0, "off": 1}  # masada para yok: gönderim Fon'daki parayla sürer
    _W["pull"] = {**q, "at": time.time()}
    return None


def pull_stop(jid, why):
    """Masa daha para çıkarmadıysa istek kapanır (True). Aktarım yola çıktıysa / sonuçlandıysa False: önce o işlenir."""
    R = _W["R"]
    if not R:
        return True
    if not K._LOCK.acquire(timeout=0.3):
        return False
    try:
        if (R.get("mv") or {}).get("jid") == jid or jid in (R.get("pulls") or {}):
            return False
        if (_W.get("pull") or {}).get("id") == jid:
            _W["pull"] = None
        _pulls(R, jid, no=why)
        return True
    finally:
        K._LOCK.release()


def pull_back(jid):
    """Gönderim hiçbir şey harcamadan düştü: masadan alınan para Fon'dan masaya geri döner (masa hâlâ aynı açılışla çalışıyorsa).
    Dönen: True dönecek / döndü, False Fon'da kalır, None henüz bakılamadı."""
    R = _W["R"]
    r = ((R or {}).get("pulls") or {}).get(jid) or {}
    if not r.get("amt") or r.get("back"):
        return r.get("back") == 1
    if not K._LOCK.acquire(timeout=0.3):
        return None
    try:
        cfg = _W.get("cfg") or {}
        r["back"] = 1 if cfg.get("on") and not R["dead"] and r.get("key") == [cfg["budget"], cfg["start"]] and R["start"] == cfg["start"] else 2
        if r["back"] == 1:
            g = R.get("give") if (R.get("give") or {}).get("key") == r["key"] else None
            R["give"] = {**{k: round(float(r.get(k) or 0) + float((g or {}).get(k) or 0), 6) for k in ("amt", "cut", "rl", "dx")}, "key": r["key"], "ts": time.time()}
        elif not cfg.get("on") or R["dead"]:
            _stay(R, r["amt"])
        return r["back"] == 1
    finally:
        K._LOCK.release()


def _stay(R, amt):
    """Gönderilemeyen para kapanmış masaya dönmez: Fon'da bu masanın parası olarak bekler, öteki masa onu bütçesine almaz."""
    R.update(back=round(float(R.get("back") or 0.0) + amt, 2), back_ts=time.time())
    _note(R, "info", f"{config.usdt(amt)} gönderilemedi; masa kapalı olduğu için Global fon hesabında bekliyor")


def _take_give(R, u):
    """Önceki gönderimden geri dönecek para yeni gönderimde kullanıldı: o kadarı yeni gönderimin olur, kalanı masaya dönmeye devam eder."""
    g = R.get("give")
    if not g or u < 0.005:
        return {}
    f = min(1.0, u / g["amt"])
    w = {k: round(float(g.get(k) or 0) * f, 6) for k in ("amt", "cut", "rl", "dx")}
    if g["amt"] - w["amt"] < 0.01:
        R.pop("give")
    else:
        g.update({k: round(float(g.get(k) or 0) - w[k], 6) for k in w})
    return {**w, "key": g["key"]}


def _pull_plan(D, R, cfg, q):
    """Kasalar gönderimi: önce Global'de zaten boşta olan para, yetmezse eksiği masanın boş parasından. Tutar canlı bakiyeden hesaplanır.
    held: Fon'da başka gönderimleri bekleyen para; bu gönderim ona dokunmaz."""
    ex, idle = D.ex, _idle(D, R) if cfg["on"] and not R["dead"] or R["pos"] else 0.0
    f0, tr, held, fee = transfer.g_fund_free(ex), transfer.g_trade_free(ex), float(q.get("held") or 0) + _peer_due(), 0.0
    fund, tr = max(0.0, f0 - held), max(0.0, tr - max(0.0, held - f0))  # bekleyen gönderim Fon'a sığmıyorsa kalanını İşlem'in boşundan alacak
    if q["dir"] == "g2k":
        try:
            fee = float(ex.chain()[1])
        except RuntimeError as e:
            if str(e)[:1].isdigit():
                raise  # borsa meşgul: sonraki turda yeniden sorulur
            _W["pull"] = None  # ağda çekim kapalı: para masadan hiç çıkmaz
            _pulls(R, q["id"], no=str(e)[:120])
            return
    have = math.floor(fund * 100 + 1e-6) / 100 + math.floor(tr * 100 + 1e-6) / 100 + idle - fee
    pct = transfer.pct_of(q)
    tot = transfer.pct_amt(have, pct, q.get("cap")) if pct else round(float(q["amt"]), 2)
    if tot < 1 or tot > have + 0.005:
        _pulls(R, q["id"], no=f"boşta gönderilecek para yetmiyor ({config.usdt(max(0.0, have))})")
    else:
        amt = round(min(idle, max(0.0, math.ceil((tot + fee - fund - tr) * 100 - 1e-6) / 100)), 2)
        amt, back = amt if amt >= 0.01 else 0.0, float((R.get("give") or {}).get("amt") or 0)
        u = round(min(fund, back, max(0.0, tot + fee - amt - max(0.0, fund - back))), 2)  # geri dönecek paradan kullanılan
        if not amt:
            _pulls(R, q["id"], **{"amt": 0.0, **_take_give(R, u), "tot": tot})
        else:
            _plan(R, "out", amt, part=1, jid=q["id"], tot=tot, u=u)
            return
    _W["pull"] = None


def _renew(R, cfg):
    """Yeniden "Aç"a basıldı: eldeki para taban olur, eksiği fondan tamamlanır. Açık işlem varsa kapanmaz, yeni çalışmaya geçer:
    taban masanın o anki değeridir."""
    cash = R["funded"] + R["realized"]
    base = money(R)[0] if R["pos"] else max(0.0, cash)
    R.update(start=cfg["start"], dead="", funded=round(base, 4), realized=round(cash - base, 6) if R["pos"] else 0.0, filled=False, told="")
    for k in ("give", "lim_x", "lim_p"):
        R.pop(k, None)
    _refresh(R)


def _moved(R, cfg):
    m, R["mv"] = R["mv"], None
    if m.get("give"):
        r, room = m["give"], _lim(R, cfg) - (R["funded"] - money(R)[0])
        R["funded"], R["realized"] = round(R["funded"] + r["cut"], 4), round(R["realized"] + r["rl"], 6)
        now = float(R["ext"]["amt"]) if (R.get("ext") or {}).get("key") == r["key"] else 0.0
        R["ext"] = {"key": r["key"], "amt": round(max(0.0, now - r["dx"]), 4) if "dx" in r else r["ext"]}  # arada başka gönderim gittiyse onun payı durur
        g = R.get("give") or {}
        if g.get("key") == r["key"]:  # dönüş sürerken düşen başka gönderimin parası eklenmiş olabilir: o kısım sonraki adımda döner
            if g["amt"] - r["amt"] < 0.01:
                R.pop("give")
            else:
                g.update({k: round(float(g.get(k) or 0) - float(r.get(k) or 0), 6) for k in ("amt", "cut", "rl", "dx")})
        _lim_keep(R, cfg, room)
        _note(R, "info", f"{config.usdt(m['amt'])} gönderilemediği için {TITLE} masasına geri döndü; bütçe eski hâlinde")
    elif m.get("part"):
        w = _cek(R, cfg, m["amt"], stay=bool(m.get("jid")))
        if m.get("jid"):
            _W["pull"] = None
            g = _take_give(R, float(m.get("u") or 0))
            _pulls(R, m["jid"], tot=m["tot"], key=w["key"], **{k: round(float(w.get(k) or 0) + float(g.get(k) or 0), 6) for k in ("cut", "rl", "dx")},
                   amt=round(m["amt"] + float(g.get("amt") or 0), 2))
            _note(R, "info", f"{config.usdt(m['amt'])} masanın boş parasından gönderime geçti; bütçe {config.usdt(R['funded'])}, açık işlemler aynı")
        else:
            R.update(back=round(float(R.get("back") or 0.0) + m["amt"], 2), back_ts=time.time())
            _note(R, "info", f"{config.usdt(m['amt'])} boşta kalan para Global fon hesabına döndü; açık işlemler kurallarıyla sürüyor")
    elif m["way"] == "in":
        R["funded"], R["filled"] = round(R["funded"] + m["amt"], 4), True
        R["back"] = round(max(0.0, float(R.get("back") or 0.0) - m["amt"]), 2)
        _note(R, "info", f"{config.usdt(m['amt'])} Global fon hesabından {TITLE} masasına geçti")
    else:
        pnl = R["realized"]
        R.update(funded=0.0, realized=0.0, filled=False, back=round(float(R.get("back") or 0.0) + m["amt"], 2), back_ts=time.time())
        _note(R, "info", f"{config.usdt(m['amt'])} Global fon hesabına döndü, orada bekler · bu çalışmanın sonucu {config.usdt(pnl, True)}")
    _refresh(R)


def _transfer(D, R, cfg):
    m = R["mv"]
    if m["st"] == "new":
        if _W["pub"] != m["cid"] or time.time() - m["ts"] < 6:
            return  # kayıt henüz diske / buluta yazılmadı
        if m["way"] == "in" and m["amt"] > _fund_free(D) + 0.01:
            R["mv"] = None  # plandan bu yana Fon'daki boş para azaldı: başka masanın parası alınmaz, yeniden planlanır
            _refresh(R)
            return
        if m.get("part") and m["amt"] > _idle(D, R) + 0.01:
            R["mv"] = None  # plandan bu yana boş para azaldı: açık işlemin parası alınmaz, yeniden hesaplanır
            _refresh(R)
            return
        m["st"], m["ts"] = "ask", time.time()
        _refresh(R)  # gelen para, gelir gelmez korunur
        a, b = (transfer.FUNDING, transfer.TRADING) if m["way"] == "in" else (transfer.TRADING, transfer.FUNDING)
        try:
            D.ex.move("USDT", m["amt"], a, b, m["cid"])
        except Exception as e:
            if not K._rejected(e):
                return  # yanıt kayboldu: sonuç aktarımın kimliğiyle sorulur
            R["mv"], R["mv_wait"] = None, time.time() + 300
            _refresh(R)
            _note(R, "risk", f"Para aktarımı borsada reddedildi: {str(e)[:100]}; 5 dk sonra yeniden denenecek")
            return
        _moved(R, cfg)
        return
    if time.time() - m.get("ask", 0) < 5:
        return
    m["ask"] = time.time()
    st = D.ex.move_state(m["cid"])
    if st == "success":
        _moved(R, cfg)
    elif st in ("failed", "none") and time.time() - m["ts"] > 20:
        R["mv"] = None  # yapılmamış: koşul sürüyorsa yeni kimlikle yeniden planlanır
        _refresh(R)
    elif time.time() - m["ts"] > 600:
        if m["way"] == "in" and R["pos"]:
            _once(R, "mvwait", "risk", "Masaya dönen paranın sonucu okunamadı; açık işlemler kurallarıyla sürüyor, OKX'e sorulmaya devam ediliyor")
        elif m["way"] == "in":
            R["mv"], R["dead"] = None, "bütçe aktarımının sonucu öğrenilemedi; OKX'te Fon ve İşlem bakiyene bak"
            _refresh(R)
            _note(R, "risk", "MASA DURDU: " + R["dead"])
        else:
            _moved(R, cfg)
            _note(R, "risk", "Fon hesabına dönüşün sonucu öğrenilemedi; OKX'te Fon ve İşlem bakiyene bak")


# ---------- borsa ----------
def _stock_block(c, now=None):
    """Hisseye özel giriş engeli: ABD borsası kapalı ya da bölünme yakın; yoksa None."""
    if not STOCK:
        return None
    if K.stock_closed(now):
        return "seans: ABD borsası kapalı (hafta sonu / tatil)"
    from . import bolunme
    now = now or time.time()
    if bolunme.cached(c) is None:
        return "bölünme takvimi henüz okunamadı"
    return "hisse bölünmesi yakın" if any(-CA_PRE <= now - e["at"] / 1000 <= CA_POST for e in bolunme.cached(c) or []) else None


def _split_out(D, R, now=None):
    """OKX bölünmede eski pozisyonu ve stopu siler, yenisini başka miktarla açar: açık işlem bölünmeden önce kapatılır."""
    from . import bolunme
    now = now or time.time()
    for c, p in list(R["pos"].items()):
        if not p.get("closing") and any(-CA_OUT <= now - e["at"] / 1000 <= 0 for e in bolunme.cached(c) or []):
            _shut(D, R, c, "hisse bölünmesinden önce kapatıldı")


def _shut(D, R, c, why):
    p = R["pos"][c]
    p["closing"], p["close_try"] = p.get("closing") or why, time.time()
    try:
        D.close(c, p["side"])
        _note(R, "info", f"Kapatma emri {c} · {p['closing']}")
    except Exception as e:
        R["err"] = f"{c} kapatılamadı, yeniden denenecek: {e}"[:200]  # eşitleme 30 sn'de bir yeniden dener


def _open(D, R, cfg, c, k, sg, live):
    rule, side, lvl = sg
    if holds(c):
        return False  # bu coinde zaten işlem var: sınamada da ikinci kez girilmez, not yazılmaz
    if _cooled(R, c):
        return False  # elle kapatılan coin aynı mumda yeniden açılmaz
    name = "UZUN" if side > 0 else "KISA"
    hb, hw = haber.banned(f"{c}-USDT")
    bad = (cfg["hold"] if cfg.get("hold") else "borsada bu coinde başka pozisyon var" if c in live else f"en fazla {_slots()} pozisyon" if len(R["pos"]) + len(R["opening"]) >= _slots()
           else "kara listede" if config.banned("lev", c) else f"haber: {hw}" if hb
           else "Global spot'ta elde (ters pozisyon)" if side < 0 and c in cfg.get("spot", ()) else _stock_block(c))
    sp = None if bad else D.specs().get(f"{c}-USDT-SWAP")
    if not bad and not sp:
        bad = "sözleşme bilgisi yok"
    if bad:
        _note(R, "risk", f"ENGEL {c} {name} ({RULE[rule]}): {bad}")
        return False
    lmax = sp.get("lever")
    if c not in COINS:  # geniş liste: bakım teminatı büyük olabilir, kaldıraç stop tasfiyeden önce çalışacak yerde tutulur
        lmax = genis.lev_top(c, float(cfg.get("ak_sl") or 0.022) if cfg.get("ak") else S_ATR * k["atr"] / k["c"] if k["c"] else 0)
        if not lmax:
            _note(R, "risk", f"ENGEL {c} {name} ({RULE[rule]}): zarar durdur, tasfiyeye çok yakın kalıyor")
            return False
        gt = genis.tier(c)
    lev = lev_for(cfg, k["atr"] / k["c"] if k["c"] else 0, lmax)
    px, d = k["c"], S_ATR * k["atr"]
    if cfg.get("ak"):
        cfg = {**cfg, "ak_sl": lad_sl(lev, float(cfg.get("ak_sl") or 0.022))}
    elif px and d > 0:
        d = px * lad_sl(lev, d / px)
    stop_d = px * cfg["ak_sl"] if cfg.get("ak") else d
    if not stop_d > 0 or stop_d / px >= 0.8 / lev:
        _note(R, "risk", f"ENGEL {c} {name} ({RULE[rule]}): stop %{stop_d / px * 100:.1f} uzakta, {lev}x kaldıraçta tasfiyeye çok yakın")
        return False
    eq, free = money(R)
    n = math.floor(_share(eq, free, lev) * lev / px / sp["ctVal"] / sp["lotSz"] + 1e-9) * sp["lotSz"]
    if n < sp["minSz"]:
        _note(R, "risk", f"ENGEL {c} {name} ({RULE[rule]}): borsanın en küçük işlemi için pay yetmiyor")
        return False
    if c not in COINS and n > gt[1]:
        _note(R, "risk", f"ENGEL {c} {name} ({RULE[rule]}): bu tutar bu coin için fazla büyük")
        return False  # ikinci teminat basamağında bakım teminatı büyür: tasfiye hesaplanandan yakına gelirdi
    if cfg.get("ak"):
        stop = px * (1 - side * float(cfg.get("ak_sl") or 0.022))
        cfg = {**cfg, "ak_tp": lad_tp({"lev": lev}, float(cfg.get("ak_tp") or 0.035))}
        tp = max(px * (1 + side * cfg["ak_tp"]), sp["tickSz"])
    else:
        stop = px - side * d
        tp = max(px + side * (FAR_ATR * k["atr"] if rule == "A" else px * lad_tp({"lev": lev}, 2 * d / px)), sp["tickSz"])
    try:
        D.lever(c, side, lev)
    except Exception as e:  # emir gönderilmedi: yalnız bu coin geçilir, sıradakiler denenir
        _note(R, "risk", f"ENGEL {c} {name} ({RULE[rule]}): borsa {lev}x kaldıracı ayarlamadı · {str(e)[:80]}")
        return False
    cl = CL + os.urandom(12).hex()
    w = {"cl": cl, "side": side, "ts": int(time.time() * 1000), "stop": stop, "tp": tp, "lev": lev, "ct": sp["ctVal"], "rule": rule, "lvl": lvl,
         "d": d, "bar": k["t"] + k.get("q", Q), "ak": bool(cfg.get("ak")), "ak_r": [cfg["ak_sl"], cfg["ak_tp"]] if cfg.get("ak") else None,
         **({} if c in COINS else {"mmr": gt[0], "tmax": gt[1]})}
    R["opening"][c] = w  # kimlik gönderimden önce kayda geçer: yanıt kaybolsa da emir bununla bulunur
    try:
        order_start = time.monotonic()
        try:
            avg, filled = D.open(c, side, n, stop, tp, lev, cl, maker=bool(cfg.get("maker")))
        finally:
            if not STOCK:
                desk_time.record("ftOpen", time.monotonic() - order_start)
    except Exception as e:
        if K._rejected(e):
            del R["opening"][c]
            _note(R, "risk", f"{c} {name}: borsa emri almadı · {K._say(e)[:160]}")
        else:
            w["ask"] = int(time.time() * 1000)
            _note(R, "risk", f"{c} {name}: emrin sonucu öğrenilemedi (bağlantı); borsadan doğrulanacak, emir iki kez verilmez")
        return False
    _book(R, c, w, avg, filled)
    K._mk(D, R)
    _hi_fix(D, R, cfg, c, R["pos"][c])
    if filled < n - 1e-9 and not R["pos"][c].get("hi_ok"):
        try:  # kuyruk emri kısmen doldu: zarar durdur ve hedef eldeki miktarın tamamına yeniden kurulur
            D.protect(c, side, R["pos"][c]["stop"], R["pos"][c]["tp"])
        except Exception as e:
            R["err"] = f"{c} koruması yenilenemedi: {e}"[:200]
    return True


def _book(R, c, w, avg, filled):
    R["opening"].pop(c, None)
    p = K.R_pos(w["side"], avg, filled, w["ct"], w["lev"], w["stop"], w["tp"], RULE[w["rule"]], ts=w["ts"])
    p.update(rule=w["rule"], lvl=w["lvl"], d=w["d"], bar=w["bar"], rpl=-p["qty"] * avg * 0.0005)
    if w.get("ak_r"):
        p["ak_r"] = w["ak_r"]  # emrin kurulduğu Al-kaç kuralı: sonra değişirse koruma yenilenir (K.ak_moves)
    if w.get("mmr") is not None:
        p.update(mmr=w["mmr"], tmax=w["tmax"])  # geniş liste: stop sınırı listeye bağlı kalmasın (yeniden başlama, listeden çıkma)
    R["pos"][c] = p
    _note(R, "buy", f"AÇ {c} {'UZUN' if p['side'] > 0 else 'KISA'} {p['lev']}x · {p['why']} · teminat {config.usdt(p['margin'])} · "
                    f"zarar durdur {_px(p['stop'])}" + (f" / hedef {_px(p['tp'])}" if w.get("ak") or w["rule"] != "A" else " (iz sürer)"))


def _closed(D, R, c):
    """Borsada kapanmış pozisyonun kesin sonucu (ücret, fonlama, varsa tasfiye dahil) kayda geçer."""
    p, h, herr = R["pos"][c], None, False
    if not p.get("closing") and time.time() * 1000 - p["ts"] < 15_000:
        return  # yeni açıldı: borsa listesi gecikmiş olabilir
    try:
        h = D.last_closed(c)
    except Exception:
        herr = True
    if h and int(h.get("uTime") or 0) < p["ts"]:
        h = None
    part = bool(h) and str(h.get("type") or "") in ("1", "4", "5")
    if (h is None or part) and time.time() - p.setdefault("gone_ts", time.time()) < (600 if herr or part else 30):
        return
    pnl = float(h.get("realizedPnl") or h.get("pnl") or 0) if h else p.get("rpl", 0.0) + p.get("upl", 0.0)
    why = ("tasfiye" if h and str(h.get("type")) == "3" else p.get("closing") or (_exit_why(p, h) if h else "borsada kapanmış (sonuç tahmini)"))
    del R["pos"][c]
    R["realized"] = round(R["realized"] + pnl, 6)
    bk = float(p.get("booked") or 0)  # kademelerde listeye yazılmış kısım: satırda yalnız kalanın sonucu, toplam iki kez sayılmaz
    pct = (pnl - bk) / p["margin"] * 100 if p.get("margin") else 0
    side = "UZUN" if p["side"] > 0 else "KISA"
    _cut(R, R["trades"][:-299])
    R["trades"] = (R["trades"] + [{"ts": int(time.time() * 1000), "sym": c, "side": side, "pnl": round(pnl - bk, 4), "pct": round(pct, 1), "reason": why,
                                   "open": p["ts"], "real": True, "rule": RULE[p["rule"]], "lev": p["lev"], **({"all": round(pnl, 4)} if bk else {})}])[-300:]
    _note(R, "exit", f"KAPAT {c} {side} · {config.usdt(pnl - bk, True)} (teminata göre {config.pct_s(pct)}) · {why}" + (f" · kademelerle toplam {config.usdt(pnl, True)}" if bk else ""))


def _exit_why(p, h):
    """Borsanın kendi kapattığı işlemin sebebi: kapanış fiyatı stopa mı hedefe mi değdi (yalnız yazı, karara girmez)."""
    try:
        px, st, tp = float(h.get("closeAvgPx") or 0), float(p.get("stop") or 0), float(p.get("tp") or 0)
        if p.get("booked"):  # kademe satılmışsa borsanın ortalaması o satışları da içerir: kalanın fiyatı kalanın sonucundan bulunur
            rest = float(h.get("realizedPnl") or h.get("pnl") or 0) - float(p["booked"])
            px = float(p["entry"]) * (1 + p["side"] * rest / (float(p["margin"]) * float(p["lev"])))
        ds, dt = (abs(px / x - 1) if px > 0 and x > 0 else 9 for x in (st, tp))
        if min(ds, dt) > 0.004:
            return "borsadaki zarar durdur / hedef"  # ikisine de yakın değil (OKX'te elle, ya da kayma): tahmin yazılmaz
        return "hedefe ulaştı" if dt < ds else "iz süren stop" if p.get("trailed") else "zarar durdur"
    except (TypeError, ValueError, AttributeError, KeyError, ZeroDivisionError):
        return "borsadaki zarar durdur / hedef"


def _guard(D, R, c, p, x):
    """Borsada zarar durdur dakikada bir doğrulanır; yoksa yeniden konur, fiyat geçmişse pozisyon kapanır."""
    if p.get("closing") or time.time() - p.get("stop_chk", 0) < 60:
        return
    p["stop_chk"] = time.time()
    try:
        if D.has_stop(c, p["side"]):
            return
        if p["side"] * (p["now"] - p["stop"]) <= 0:
            _shut(D, R, c, "borsada stop yoktu ve fiyat stopu geçti")
        else:
            D.place_stop(c, p["side"], p["stop"])
            _note(R, "risk", f"{c}: borsada zarar durdur yoktu; {_px(p['stop'])} seviyesine eklendi")
    except Exception as e:
        p["stop_chk"] = time.time() - 50  # sorulamadı / konamadı: 1 dk değil 10 sn sonra yeniden
        R["err"] = f"{c} stop kontrolü: {e}"[:200]


# ---------- kademeli kâr alma ----------
def lad_on(p):
    return int(p.get("lev") or 1) >= LAD_LEV


def lad_sl(lev, base):
    """Stopun girişe en çok uzaklığı. HI ve altında masanın kuralı; üstünde tasfiyeye kalan yolun %70'i: 1/kaldıraç − bakım teminatı
    (OKX ilk basamak: 50x coinlerde en çok %0,65, 75x-100x coinlerde %0,4; 31.12.2026'da okundu) − %0,1 kapanış ücreti payı."""
    if int(lev or 1) <= HI:
        return base
    return min(base, 0.7 * (1 / lev - (0.0065 if lev <= 50 else 0.004) - 0.001))


def pos_sl(p, base):
    """Açık pozisyonda stopun girişe en çok uzaklığı. Geniş listeden açılanda (mmr kayıtlı) kural sonradan gevşetilse de stop
    tasfiyenin gerisine düşmez; masanın kendi listesinde lad_sl ile aynıdır."""
    sl = lad_sl(p.get("lev"), base)
    return sl if p.get("mmr") is None else max(0.001, min(sl, genis.stop_max(p.get("lev"), p["mmr"])))


def lev_for(cfg, atr_pct, lever):
    """Yeni işlemin kaldıracı. Otomatikte bot coine göre seçer: dar stopu coinin olağan 15 dakikalık oynaklığının LEV_K katını hâlâ
    karşılayan en yüksek kaldıraç (sakin coin yüksek, oynak coin düşük); değilse kullanıcının seçtiği. Coinin borsa sınırı hiç geçilmez."""
    top = max(1, int(lever or cfg["lev"]))
    if not cfg.get("lev_auto"):
        return min(cfg["lev"], top)
    base = float(cfg.get("ak_sl") or 0.022) if cfg.get("ak") else S_ATR * atr_pct
    ok = [x for x in LEVS if LAD_LEV <= x <= top and lad_sl(x, base) >= min(base, LEV_K * atr_pct) and lad_sl(x, base) < 0.8 / x]
    return max(ok) if ok and atr_pct > 0 else min(LAD_LEV, top)


def _share(eq, free, lev):
    """Bir işlemin teminatı; HI üstünde büyüyen giriş-çıkış ücreti teminatın dışında kalsın diye pay küçülür."""
    return min(eq / _slots(), free) * 0.97 / (1 + 0.0012 * lev if lev > HI else 1)


def _hi_fix(D, R, cfg, c, p):
    """HI üstü kaldıraçta stop ve hedef, sinyalin değil GERÇEK girişin fiyatına göre yeniden kurulur: girişteki küçük kayma bile stopu
    tasfiyenin gerisine düşürebilir. Pozisyon başına bir kez."""
    lev, sd, e = int(p.get("lev") or 1), p["side"], p.get("entry")
    if lev <= HI or p.get("hi_ok") or p.get("closing") or p.get("add_chk") or not e:
        return
    p["hi_ok"] = 1
    ak = bool(cfg.get("ak"))
    sl = pos_sl(p, float(cfg.get("ak_sl") or 0.022) if ak else float(p.get("d") or 0) / e or 0.022)
    st, old = e * (1 - sd * sl), [p["stop"], p["tp"]]
    if p.get("trailed") and sd * (old[0] - st) > 0 or abs(st / old[0] - 1) < 0.0002:
        return
    p["stop"] = st
    _lad_prot(D, R, c, p, old)
    if "lad_prot" in p:
        p.pop("hi_ok", None)  # kurulamadı: yeniden denenir


def lad_moves(lev):
    """Kademelerin fiyat olarak uzaklığı (girişe göre oran)."""
    return [max(g / lev, m) for (g, _), m in zip(LAD, LAD_MIN)]


def lad_tp(p, base):
    """Pozisyonun tamamını kapatan hedefin uzaklığı. Kademe yoksa masanın kuralı; kademeler sürerken son kademenin üstünde
    (bot çalışmazsa borsa kârı alsın), üçü de bitince uzakta."""
    if not lad_on(p):
        return base
    lev = int(p["lev"])
    return max(base, LAD_FAR / lev if int(p.get("lad") or 0) >= len(LAD) else 1.2 * lad_moves(lev)[-1])


def lad_stop(p):
    """Şimdiye kadarki zirveye göre stopun olması gereken fiyat; koruma başlamadıysa None."""
    lev, pk = int(p["lev"]), float(p.get("pk") or 0)
    if int(p.get("lad") or 0) < LAD_STOP:
        return None
    x = 1 + pk * lev
    return p["entry"] * (1 + p["side"] * max(LAD_FEE, (x * (1 - (0.35 if x >= 10 else 0.25 if x >= 3 else LAD_TR)) - 1) / lev))


def _lad_book(D, R, c, px, filled, fee, k):
    """Kademe satışı kayda geçer. Para kaydı (realized) burada değişmez: borsa satılan kısmın sonucunu açık pozisyonun
    gerçekleşeninde (rpl) tutar, kapanışta hepsini birden verir; yalnız işlem listesine satır yazılır (booked)."""
    p = R["pos"][c]
    n = float(p["contracts"])
    f = min(1.0, filled / n)
    q, m = p["qty"] * f, p["margin"] * f
    pnl = p["side"] * (px - p["entry"]) * q + fee
    p.setdefault("c0", n)
    p.update(contracts=round(n - filled, 8), qty=p["qty"] - q, margin=p["margin"] - m, upl=p.get("upl", 0.0) * (1 - f), rpl=p.get("rpl", 0.0) + pnl,
             lad=k, booked=round(float(p.get("booked") or 0) + pnl, 6), red_ok=int(time.time() * 1000))
    for x in ("red_try", "red_sz", "red_k", "lad_next"):
        p.pop(x, None)
    pct, side = pnl / m * 100 if m else 0, "UZUN" if p["side"] > 0 else "KISA"
    why = f"{k}. kademe kâr"
    _cut(R, R["trades"][:-299])
    R["trades"] = (R["trades"] + [{"ts": int(time.time() * 1000), "sym": c, "side": side, "pnl": round(pnl, 4), "pct": round(pct, 1), "reason": why,
                                   "open": p["ts"], "real": True, "rule": RULE[p["rule"]], "lev": p["lev"], "part": True}])[-300:]
    old, ns = [p["stop"], p["tp"]], lad_stop(p)
    if ns and p["side"] * (ns - p["stop"]) > 0 and p["side"] * (p["now"] - ns) > 0:
        p["stop"], p["trailed"] = ns, True
    if k >= len(LAD):
        far = p["entry"] * (1 + p["side"] * lad_tp(p, 0))
        p["tp"] = max(p["tp"], far) if p["side"] > 0 else min(p["tp"], far)
    _note(R, "exit", f"KADEME {c} {side} · %{f * 100:.0f}'i satıldı · {config.usdt(pnl, True)} (teminata göre {config.pct_s(pct)}) · {why} · "
                     f"kalan sürüyor, zarar durdur {_px(p['stop'])}")
    _lad_prot(D, R, c, p, old)


def _lad_prot(D, R, c, p, old):
    """Kademeden sonra zarar durdur + kâr al kalanın tamamına kurulur (açılıştaki emir ilk miktara göreydi). Önce yenisi konur,
    sonra eskisi kalkar: pozisyon stopsuz kalmaz. Olmazsa kayıt eski yerine döner ve 10 sn sonra yeniden denenir (lad_prot)."""
    p["lad_prot"] = time.time() + 10
    try:
        if D.retarget(c, p["side"], old, [p["stop"], p["tp"]], 0) is False:
            p["stop"], p["tp"] = old  # emirler masanın kaydına uymuyor (kullanıcı değiştirmiş): dokunulmadı
        p.pop("lad_prot")
        p["ak_v"] = 0
    except Exception as e:
        R["err"] = f"{c} kademe sonrası koruma kurulamadı, yeniden denenecek: {e}"[:200]
        p["stop"], p["tp"] = old
        p["stop_chk"] = 0
        _guard(D, R, c, p, None)  # stop yoksa hemen konur


def _ladder(D, R):
    """Kaldıraç 10x ve üstü pozisyonlar: üç aralıklı satış + stopun girişe çekilmesi + iz süren stop. K._LOCK altında, eşitlemeden hemen sonra."""
    for c, p in list(R["pos"].items()):
        if not lad_on(p) or p.get("closing") or p.get("gone_ts") or p.get("add_chk") or not p.get("entry") or not p.get("now"):
            continue
        if p.get("red_try"):
            if time.time() * 1000 - p["red_try"] < 30_000:
                continue  # önceki satışın yanıtı kayboldu: miktar borsadan okunana kadar yeni emir verilmez
            for x in ("red_try", "red_sz", "red_k"):
                p.pop(x, None)  # 30 sn'dir miktar değişmedi: emir borsaya ulaşmamış
        if p.get("lad_prot") and time.time() >= p["lad_prot"]:
            _lad_prot(D, R, c, p, [p["stop"], p["tp"]])
            if p.get("closing"):
                continue
        sd, lev = p["side"], int(p["lev"])
        mv = sd * (p["now"] / p["entry"] - 1)
        p["pk"] = round(max(float(p.get("pk") or 0), mv), 8)
        k, want = int(p.get("lad") or 0), sum(1 for m in lad_moves(lev) if mv >= m)
        if want > k and time.time() >= float(p.get("lad_next") or 0):
            try:
                sp, n = D.specs()[f"{c}-USDT-SWAP"], float(p["contracts"])
                c0 = float(p.setdefault("c0", n))
                sz = K._lad_sz(n, c0, LAD[want - 1][1], 0.0, sp["lotSz"], sp["minSz"], n >= c0 - 1e-9)
                if not sz:
                    p["lad"] = want  # miktar borsanın en küçüğüne inmiyor ya da o kadarı zaten satılmış: stop yine de izler
                    if n >= c0 - 1e-9:
                        _note(R, "info", f"{c}: {want}. kademe için miktar borsanın en küçük miktarına inmiyor; pozisyon bütün olarak iz süren stopla sürüyor")
                else:
                    p["red_try"], p["red_sz"], p["red_k"] = int(time.time() * 1000), sz, want
                    p["lad_next"] = time.time() + 30
                    px, filled, fee = D.reduce(c, sd, sz)
                    _lad_book(D, R, c, px, filled, fee, want)
                    continue
            except Exception as e:
                if K._rejected(e):
                    for x in ("red_try", "red_sz", "red_k"):
                        p.pop(x, None)
                R["err"] = f"{c} kademe satışı olmadı, borsadan doğrulanacak: {e}"[:200]
                continue
        ns = lad_stop(p)
        if ns is None or sd * (ns - p["stop"]) <= p["entry"] * 0.0005:
            continue
        if sd * (p["now"] - ns) <= 0:
            _shut(D, R, c, "iz süren stop")  # fiyat stopun olması gereken yeri geçmiş (o arada taşınamadıysa)
            continue
        try:
            own = [float(a.get("slTriggerPx") or 0) for t in ("oco", "conditional") for a in D.algos(c, t, sd)]
            own = [v for v in own if v > 0 and sd * (v - ns) >= 0 and sd * (p["now"] - v) > 0]
            if own:  # kullanıcı OKX'te stopu daha sıkı yere koymuş: gevşetilmez, kayıt oradan alınır
                p["stop"], p["trailed"] = (max if sd > 0 else min)(own), True
                continue
            if D.move_stop(c, ns, sd):
                first = not p.get("trailed")
                p["stop"], p["trailed"] = ns, True
                if first:
                    _note(R, "info", f"{c}: zarar durdur girişin üstüne çekildi ({_px(ns)}); bu işlem artık zararla kapanmaz (ani fiyat boşluğu hariç)" if sd > 0 else
                          f"{c}: zarar durdur girişin altına çekildi ({_px(ns)}); bu işlem artık zararla kapanmaz (ani fiyat boşluğu hariç)")
            else:
                p["stop_chk"] = 0  # borsada stop görünmüyor: bekçi yeniden koyar
        except Exception as e:
            R["err"] = f"{c} stop taşınamadı: {e}"[:200]


def _pending(D, R, c, stop):
    """Sonucu öğrenilemeyen açma emri kendi kimliğiyle sorulur."""
    w = R["opening"][c]
    o = D.find(c, w["cl"])
    if o is None:
        if time.time() * 1000 - w.get("ask", w["ts"]) > K.OPEN_WAIT:
            del R["opening"][c]
            _note(R, "info", f"{c}: açma emri borsaya ulaşmamış (doğrulandı)")
        return
    if o.get("state") not in ("filled", "canceled", "mmp_canceled"):
        return
    if float(o.get("accFillSz") or 0) <= 0:
        del R["opening"][c]
        _note(R, "info", f"{c}: açma emri dolmadan iptal olmuş (doğrulandı)")
        return
    _book(R, c, w, float(o.get("avgPx") or 0), float(o["accFillSz"]))
    if stop:
        _shut(D, R, c, stop)


def _orphans(D, R, live):
    """Kayıtta olmayan ama bu masanın emriyle açılmış pozisyon (bot emirden hemen sonra kapandıysa / kayıt açılamadıysa): kapatılır."""
    if time.time() - _W["orph"] < 60:
        return
    _W["orph"] = time.time()
    for c, x in live.items():
        if holds(c) or not c.isascii() or (x.get("mgnMode") or "isolated") != "isolated":
            continue
        try:
            own = mine(D, c, int(float(x.get("cTime") or 0)) - 10_000)
        except Exception as e:
            print(f"[{SET}] {c}: emir geçmişi okunamadı: {e}"[:160])
            continue  # bu masanın olmayabilir: bir sembolün hatası bütün eşitlemeyi durdurmaz, 1 dk sonra yeniden sorulur
        if own:
            pos = float(x.get("pos") or 0)
            side = (1 if x["posSide"] == "long" else -1) if x.get("posSide") in ("long", "short") else (1 if pos > 0 else -1)
            _note(R, "risk", f"{c}: bu masanın açtığı pozisyon kayıtta yoktu; kapatılıyor")
            D.close(c, side)


def _money_step(D, R, cfg, flat, renew, ask):
    """Masanın para hareketi: her turda en çok bir adım (yoldaki aktarım, yeniden açma, Kasalar gönderimi, bütçe)."""
    if R["mv"]:
        _transfer(D, R, cfg)
    elif time.time() >= R.get("mv_wait", 0):
        cash, calm = R["funded"] + R["realized"], flat or _calm()
        if renew and (flat or calm and not R["dead"] and R["eq"] > 0.01):
            _renew(R, cfg)
        elif renew:
            pass  # kapanan / sonucu beklenen işlem var: yeni çalışma o bitince başlar
        elif ask and not (flat and (not cfg["on"] or R["dead"])) and _calm():  # kapalı ve boş masa: para zaten Fon'a dönüyor
            _pull_plan(D, R, cfg, ask)
        elif R.get("give") and calm:
            g = R["give"]
            if not cfg["on"] or R["dead"]:
                _stay(R, R.pop("give")["amt"])
            elif _fund_free(D) + 0.005 >= g["amt"]:
                _plan(R, "in", g["amt"], give=dict(g))
            elif time.time() - g["ts"] > 1800:
                R.pop("give")  # para Fon'da bulunamadı (kullanıcı başka yere aktarmış)
        elif R["pos"] and not cfg["on"] and not R["dead"]:
            if calm and (amt := _idle(D, R)) >= 1:
                _plan(R, "out", amt, part=1)  # kapatılan masa: boşalan para işlemler sürerken döner, kalanı son işlem bitince
        elif not flat and (R["dead"] or R["filled"] or not calm):
            pass
        elif (not cfg["on"] or R["dead"]) and R["funded"] > 0:
            amt = math.floor(min(cash, D.ex.trading("USDT") - _others()) * 100) / 100  # öbür masaların İşlem'deki parası alınmaz
            if amt >= 0.01:
                _plan(R, "out", amt)
            elif cash < 0.01:
                R.update(funded=0.0, realized=0.0, filled=False)
                _refresh(R)
            else:
                _once(R, "noout", "risk", "Kalan para İşlem hesabında bulunamadı (elle çekilmiş olabilir); OKX'te Fon ve İşlem bakiyene bak")
        elif cfg["on"] and not R["dead"] and (not R["filled"] or R["funded"] + 0.5 < _bud(R, cfg)):
            need = _bud(R, cfg) - R["funded"]
            amt = math.floor(min(need, _fund_free(D)) * 100) / 100 if need >= 0.01 else 0.0
            mb = min_budget(3 if cfg.get("lev_auto") else cfg.get("lev"))
            if R["funded"] + amt >= mb and amt >= 0.01:
                _plan(R, "in", amt)
            elif R["funded"] >= mb:
                R["filled"] = True
            else:
                _once(R, "nofund", "risk", f"Global fon hesabında boş USDT yetersiz: en az {mb:g} USDT gerekli. Para gelince kendiliğinden başlar")
                if R["pos"]:
                    R["filled"] = True  # açık işlemlerle yeniden açıldı, Fon boş: elindekiyle sürer, işlemler bitince tamamlanır


def sync(D, R, cfg):
    """Borsayla eşitleme + para aktarımı. K._LOCK altında çağrılır. Dönen: borsadaki bütün pozisyonlar."""
    R["err"] = ""
    live = D.positions()
    renew = cfg["on"] and cfg["start"] != R["start"]  # yeniden "Aç"a basıldı: açık işlemler sürer, yeni çalışma onlarla başlar
    stop = "zarar sınırı" if R["dead"] else ""  # 1.259.0: masayı kapatmak / yeniden açmak açık işlemi kapatmaz
    K.sweep_once(D, CL, R)
    for c in list(R["opening"]):
        try:
            _pending(D, R, c, stop)
        except Exception as e:
            R["err"] = f"{c} emri sorulamadı: {e}"[:200]
    for c, p in list(R["pos"].items()):
        x = live.get(c)
        if not x or (x.get("mgnMode") or "isolated") != "isolated":
            _closed(D, R, c)
            continue
        p.pop("gone_ts", None)
        _mark(p, x)
        lx = int(float(x.get("lever") or 0))
        if lx == int(p.get("lev") or 0) or lx < 1:
            p.pop("lev_lo", None)
        elif lx < int(p.get("lev") or 0) and p.get("lev_lo") != lx:
            p["lev_lo"] = lx  # düşüş stopu gevşetir: art arda ikinci okuma da aynıysa kabul edilir
        elif time.time() * 1000 - p["ts"] > 15_000:
            p.pop("lev_lo", None)
            _note(R, "info", f"{c}: kaldıraç borsada {p.get('lev')}x yerine {lx}x; kayıt ve zarar durdur ona göre yenilenir")
            p["lev"] = lx  # kullanıcı OKX'te değiştirmiş: tasfiye yeri de değişti
            p.pop("hi_ok", None), p.pop("ak_v", None)
        n = abs(float(x.get("pos") or 0))
        less = p["contracts"] - n
        if n > 0 and less > 1e-9 and p.get("red_try") and abs(less - float(p.get("red_sz") or -1)) < 1e-6 and not p.get("closing"):
            # yanıtı kaybolan kademe satışı borsada gerçekleşmiş: aynı kademe ikinci kez satılmaz
            _lad_book(D, R, c, p["now"], less, -p["qty"] * less / p["contracts"] * p["now"] * 0.0005, int(p.get("red_k") or 1))
        elif n > 0 and less < -1e-9 and time.time() * 1000 - float(p.get("red_ok") or 0) < 15_000:
            pass  # kademe satışından hemen sonra: borsa listesi hâlâ eski miktarı gösteriyor
        elif n > 0 and abs(less) > 1e-9 and not p.get("closing"):
            if less < 0:
                for f in ("pk", "lad", "c0", "ak_v", "hi_ok", "red_try", "red_sz", "red_k"):
                    p.pop(f, None)  # dışarıdan eklendi, ortalama değişti: kademe ve zirve yeni ortalamadan baştan (eski zirve yanlış stop verir)
            elif lad_on(p):
                p.setdefault("c0", p["contracts"])
            _note(R, "risk", f"{c}: pozisyon borsada masa dışında değişti ({p['contracts']:g} → {n:g} sözleşme); kayıt borsadan alındı")
            p.update(qty=p["qty"] * n / p["contracts"], contracts=n, entry=float(x.get("avgPx") or p["entry"]))
            try:
                D.protect(c, p["side"], p["stop"], p["tp"])
            except Exception as e:
                p["stop_chk"], R["err"] = 0, f"{c} koruması kurulamadı, yeniden denenecek: {e}"[:200]
        if (stop or p.get("closing")) and time.time() - p.get("close_try", 0) > 30:
            _shut(D, R, c, stop or p["closing"])
        if p.get("add_chk"):
            try:
                _add_pending(D, R, c)
            except Exception as e:
                R["err"] = f"{c} ekleme emri sorulamadı: {e}"[:200]
        _guard(D, R, c, p, x)
    _refresh(R)
    try:
        _recon(D, R, cfg)
    except Exception as e:
        print(f"[{SET}] bakiye eşitlemesi okunamadı: {type(e).__name__}")  # eşitleme olmazsa masa eskisi gibi sürer
    _lim_end(R, cfg)
    if R["funded"] > 0 and not R["dead"]:
        lost, lim = R["funded"] - R["eq"], _lim(R, cfg)
        if lost >= lim:
            R["dead"] = f"zarar sınırı doldu ({config.usdt(lim)})"
            _note(R, "risk", f"MASA DURDU: {R['dead']}. İşlemler kapanıyor, kalan para Global fon hesabına dönüyor")
            for c in list(R["pos"]):
                _shut(D, R, c, "zarar sınırı")
    flat = not R["pos"] and not R["opening"]
    ask = _W.get("pull")
    if ask and (ask["id"] in (R.get("pulls") or {}) or time.time() - ask["at"] >= 30):
        ask = _W["pull"] = None  # sonucu zaten yazıldı ya da aktarım artık istemiyor
    try:
        _money_step(D, R, cfg, flat, renew, ask)
    except Exception as e:
        if not R["pos"]:
            raise
        R["err"] = f"para adımı okunamadı, yeniden denenecek: {e}"[:200]  # kademe, stop ve elle kapatma aynı turda sürer
    _orphans(D, R, live)
    now = int(time.time() * 1000)
    if R["funded"] > 0 and (not R["equity"] or now - R["equity"][-1][0] >= Q):
        R["equity"] = (R["equity"] + [[now, round(R["eq"], 2)]])[-700:]
    R["sync"], _W["sync"] = now, time.time()
    return live


# ---------- mum kapanışında karar ----------
def _dk():
    """Karar mumu (dakika): bütün masalarda ortak."""
    from . import alkac
    return alkac.dk()


def _candles(c, dk=15):
    return mum.rows(f"{c}-USDT-SWAP", dk, acele=True)


def _topla(want, dk):
    """Mumları istek sırasıyla teslim et. Eşzamanlılık ve mum.gate sınırı değişmez."""
    def one(c):
        try:
            return _candles(c, dk)
        except Exception as e:
            return e
    if not want:
        return
    with ThreadPoolExecutor(min(mum.WORK, len(want))) as p:
        pairs = zip(want, p.map(one, want))
        # Hisse eski toplu yolu korur. Atılım hazır mumları işlerken diğerleri indirilir.
        yield from (list(pairs) if STOCK else pairs)


def _rates(c):
    d = httpcache.get_json(f"https://www.okx.com/api/v5/public/funding-rate-history?instId={c}-USDT-SWAP&limit=10", timeout=8, headers={"User-Agent": "masal/1.0"})
    if d.get("code") != "0":
        raise RuntimeError(d.get("msg"))
    return sorted((round(int(x["fundingTime"]) / 60000) * 60000, float(x.get("realizedRate") or x.get("fundingRate") or 0)) for x in d["data"])


def fetch(R, cfg):
    """Yeni kapanmış karar mumu varsa bütün coinlerin göstergeleri: (mum başlangıcı, {coin: gösterge}); yoksa None. Kilit dışında çağrılır."""
    now, dk = time.time(), _dk()
    q = dk * 60_000
    t0 = int(now * 1000) // q * q - q
    age = now - (t0 + q) / 1000
    if R["bar"] >= t0 or age < 3 or now - _W["try"] < 5:
        return None
    _W["try"] = now
    scan_start = time.monotonic()
    entry = cfg["on"] and not R["dead"] and not (STOCK and K.stock_closed())  # ABD borsası kapalıyken hissede giriş aranmaz
    wide = genis.auto(GEN, COINS) if entry else ()
    want = tuple(dict.fromkeys((*(COINS if entry else ()), *R["pos"], *wide)))
    out, miss, late = {}, 0, 0
    for c, rows in _topla(want, dk):
        try:
            if isinstance(rows, Exception):
                raise rows
            k = calc(rows, dk) if rows and rows[-1][0] == t0 else None
            if k and c in COINS and c not in OIL and (cfg.get("fund") or (R["pos"].get(c) or {}).get("rule") == "C") and t0 % 3_600_000 == 0:
                rr = _rates(c)
                k["flip"] = fund_flip(rr, t0)
                k["sign"] = next(((x[1] > 0) - (x[1] < 0) for x in rr if x[0] == t0), 0)
            if k:
                out[c] = k
            else:
                miss += c in COINS or not cfg["on"]  # geniş listeden açılanın mumu gecikirse masanın kendi kararı beklemez (çıkışı anlık fiyatla)
                late += c in wide and bool(rows) and rows[-1][0] < t0
        except Exception as e:
            miss += c in COINS or not cfg["on"]
            late += c in wide
            R["err"] = f"{c} mumu alınamadı: {e}"[:200]
    if miss and age < 45 or late and age < 10:
        return None  # borsa mumu henüz kapatmamış olabilir: birkaç saniye sonra yeniden
    if not STOCK:
        desk_time.record("ftScan", time.monotonic() - scan_start)
    return t0, out


def _ak_live(D, R, cfg):
    """Al-kaç çıkışı mum kapanışını beklemez: anlık fiyat kâr, zarar ya da süreye değince kapatır."""
    now = time.time()
    since = int(cfg.get("ak_since") or 0)
    for c, p in list(R["pos"].items()):
        if p.get("closing") or not p.get("entry") or not p.get("now"):
            continue
        side, entry, px = p["side"], float(p["entry"]), float(p["now"])
        move = side * (px / entry - 1) if entry else 0
        born = max(int(p.get("bar") or 0) / 1000.0, float(since or 0))
        age_h = (now - born) / 3600.0 if born else 0
        if move <= -pos_sl(p, float(cfg.get("ak_sl") or 0.022)):
            _shut(D, R, c, "Al-kaç zarar")
        elif move >= lad_tp(p, float(cfg.get("ak_tp") or 0.035)):
            _shut(D, R, c, "Al-kaç kâr")
        elif age_h >= float(cfg.get("ak_hold") or 16):
            _shut(D, R, c, "Al-kaç süre")


def decide(D, R, cfg, bar, live):
    """Kapanan mumla karar: önce çıkışlar, sonra (hacim oranı yüksek olandan başlayarak) girişler. K._LOCK altında."""
    t0, ks = bar
    q = _dk() * 60_000
    if not STOCK:
        desk_time.record("ftWait", time.time() - (t0 + q) / 1000)
    R["bar"] = t0
    for c, p in list(R["pos"].items()):
        k = ks.get(c)
        if not k or t0 < p["bar"] or p.get("closing"):
            continue
        if cfg.get("ak") and p.get("entry") and k.get("c"):
            side, entry, px = p["side"], float(p["entry"]), float(k["c"])
            move = side * (px / entry - 1) if entry else 0
            age_h = (t0 + q - max(p["bar"], int(cfg.get("ak_since") or 0) * 1000)) / 3_600_000
            if move <= -pos_sl(p, float(cfg.get("ak_sl") or 0.022)):
                _shut(D, R, c, "Al-kaç zarar")
            elif move >= lad_tp(p, float(cfg.get("ak_tp") or 0.035)):
                _shut(D, R, c, "Al-kaç kâr")
            elif age_h >= float(cfg.get("ak_hold") or 16):
                _shut(D, R, c, "Al-kaç süre")
            continue  # Al-kaç: gerekçe bozuldu, 24 saat ve VWAP izi bu modda çıkış değildir
        elif broken(p, k, k.get("sign", 0)):
            _shut(D, R, c, "gerekçe bozuldu (" + RULE[p["rule"]] + ")")
        elif (t0 + q - p["bar"]) >= HOLD * Q:
            _shut(D, R, c, "24 saat doldu")
        elif p["rule"] == "A":
            ns = k["c"] - p["side"] * p["d"]
            if p["side"] * (ns - p["stop"]) > abs(p["stop"]) * 0.0005:
                try:
                    if D.move_stop(c, ns, p["side"]):
                        p["stop"], p["trailed"] = ns, True
                except Exception as e:
                    R["err"] = f"{c} stop taşınamadı: {e}"[:200]
    if not cfg["on"] or R["dead"] or not R["filled"] or R["funded"] <= 0 or R["mv"] or cfg["start"] != R["start"]:
        return
    t1 = time.time()
    wide = genis.auto(GEN, COINS)  # eklenenlerde yalnız ölçülen kural (kırılım) işler
    sig = [(-k["vr"], c, s) for c, k in ks.items() if c in COINS or c in wide
           for s in signals(k, cfg if c in COINS else {"brk": cfg.get("brk")}, k.get("flip", 0))]
    sig.sort(key=lambda x: (x[1] not in COINS, *x[:2]))  # aynı mumda masanın kendi listesi önce girer, geniş liste kalan yere
    dolu = []
    late_count = 0
    for _, c, s in sig:
        if not cfg.get("hold") and not holds(c) and len(R["pos"]) + len(R["opening"]) >= _slots():
            dolu.append(c)  # 60 coinde her sinyale ayrı not yazılmaz: geçmişte işlemler görünür kalsın
            continue
        if time.time() - (t0 + q) / 1000 > (FRESH if q == Q else 60):
            late_count += 1
            _note(R, "info", f"{c}: sinyal gecikti, girilmedi")
            continue
        if K._W.get("quit"):
            break  # bot yeniden başlıyor
        # ucuz giriş kuyrukta bekler: ortak kilit uzun tutulmasın diye aynı mumdaki sonraki sinyaller hemen piyasadan alınır
        _open(D, R, {**cfg, "maker": cfg.get("maker") and time.time() - t1 < 8}, c, ks[c], s, live)
    if not STOCK:
        R["last_scan"] = {"ts": int(t1 * 1000), "signals": len(sig), "full": len(dolu), "late": late_count}
    if dolu:
        _note(R, "risk", f"ENGEL {', '.join(dict.fromkeys(dolu))}: en fazla {_slots()} pozisyon")
    _refresh(R)


def _bar_id():
    return int(time.time() * 1000) // Q * Q


def _cooled(R, c):
    return (R.get("cool") or {}).get(c) == _bar_id()


def _cool(R, c):
    R.setdefault("cool", {})[c] = _bar_id()
    # eski mumlar birikmesin
    now = _bar_id()
    R["cool"] = {k: v for k, v in R["cool"].items() if v == now}


def _cmd_done(R, cid):
    R["cmd_done"] = ((R.get("cmd_done") or []) + [cid])[-40:]


def pending_cmds(S, R):
    """Ayarlardaki masa komutları: işlenmemiş ve kimliği olanlar."""
    done = set((R or {}).get("cmd_done") or [])
    out = []
    for c in (S or {}).get("desk_cmd") or []:
        if not isinstance(c, dict) or c.get("desk") != SET:
            continue
        cid = str(c.get("id") or "")
        if cid and cid not in done:
            out.append(c)
    return out


def refuse_cmds(R, S, why):
    """İşçi yokken komut sessizce kaybolmasın: görünür sebep yazılır ve komut bir kez kapanır."""
    cmds = pending_cmds(S, R)
    for c in cmds:
        sym = str(c.get("sym") or "?").upper().split("-")[0]
        _note(R, "risk", f"ENGEL {sym} (elle): {why}")
        _cmd_done(R, str(c.get("id") or ""))
    if cmds:
        R["err"] = why[:200]


def _stale(c):
    try:
        return time.time() - float(c.get("ts") or 0) / 1000.0 > CMD_TTL
    except (TypeError, ValueError):
        return True


def _live_k(c):
    rows = _candles(c, _dk())
    q = _dk() * 60_000
    if not rows or rows[-1][0] < mum.last(_dk()) - q:
        return None  # borsa boş yanıt verdi: eski mumla miktar ve stop hesaplanmaz
    return calc(rows, _dk())


def _manual_block(R, cfg, c, side, live, adding):
    hb, hw = haber.banned(f"{c}-USDT")
    if not cfg.get("on") or R.get("dead"):
        return "masa kapalı" if not cfg.get("on") else "masa durdu"
    if R.get("filled") and not R["funded"] and not R.get("mv"):
        return "masanın parası gönderildi; bütçe için masayı kapatıp yeniden aç"
    if not R.get("filled") or R.get("mv"):
        return "bütçe henüz masada değil"
    if cfg.get("hold"):
        return cfg["hold"]
    if c not in COINS and not adding and c not in genis.coins(GEN, COINS):
        return f"bu {'hisse' if STOCK else 'coin'} {TITLE} listesinde değil"
    if c in live and not adding:
        return "borsada bu coinde başka pozisyon var"
    if not adding and len(R["pos"]) + len(R["opening"]) >= _slots():
        return f"en fazla {_slots()} pozisyon"
    if config.banned("lev", c):
        return "kara listede"
    if hb:
        return f"haber: {hw}"
    if side < 0 and c in cfg.get("spot", ()):
        return "Global spot'ta elde (ters pozisyon)"
    if _stock_block(c):
        return _stock_block(c)
    if not adding and _cooled(R, c):
        return "bu mumda elle kapatıldı; aynı mumda yeniden açılmaz"
    if c in R["opening"] or (R["pos"].get(c) or {}).get("add_chk"):
        return "önceki emrin sonucu doğrulanıyor"
    return None


def _manual_open(D, R, cfg, c, side, live):
    bad = _manual_block(R, cfg, c, side, live, False)
    if holds(c):
        bad = bad or "bu coinde zaten işlem var"
    if bad:
        _note(R, "risk", f"ENGEL {c} {'UZUN' if side > 0 else 'KISA'} (elle): {bad}")
        return "no"
    try:
        k = _live_k(c)
    except Exception as e:
        _note(R, "risk", f"ENGEL {c} (elle): mum alınamadı · {str(e)[:80]}")
        return "wait"
    if not k:
        _note(R, "risk", f"ENGEL {c} (elle): mumlar henüz yüklenmedi")
        return "wait"
    return "ok" if _open(D, R, cfg, c, k, ("M", side, None), live) else "no"


def _manual_add(D, R, cfg, c, live):
    p = R["pos"].get(c)
    side = int(p["side"]) if p else 0
    name = "UZUN" if side > 0 else "KISA"
    bad = ("açık pozisyon yok" if not p else "pozisyon kapanıyor" if p.get("closing") else "kademe satışı sürüyor" if p.get("red_try")
           else _manual_block(R, cfg, c, side, live, True))
    if bad:
        _note(R, "risk", f"ENGEL {c} {name} (elle): {bad}")
        return
    lev = int(p.get("lev") or cfg["lev"])
    sp = D.specs().get(f"{c}-USDT-SWAP")
    px = float(p.get("now") or p["entry"])
    if not sp or not px:
        _note(R, "risk", f"ENGEL {c} {name} (elle): " + ("sözleşme bilgisi yok" if not sp else "fiyat yok"))
        return
    eq, free = money(R)
    n = math.floor(_share(eq, free, lev) * lev / px / sp["ctVal"] / sp["lotSz"] + 1e-9) * sp["lotSz"]
    if n < sp["minSz"]:
        _note(R, "risk", f"ENGEL {c} {name} (elle): borsanın en küçük işlemi için pay yetmiyor")
        return
    if p.get("tmax") and p["contracts"] + n > p["tmax"]:
        _note(R, "risk", f"ENGEL {c} {name} (elle): bu tutar bu coin için fazla büyük")
        return
    q_new = p["qty"] + n * sp["ctVal"]
    avg = (p["entry"] * p["qty"] + px * n * sp["ctVal"]) / q_new
    if cfg.get("ak"):
        stop = avg * (1 - side * pos_sl(p, float(cfg.get("ak_sl") or 0.022)))
        tp = avg * (1 + side * float(cfg.get("ak_tp") or 0.035))
    else:
        stop, tp = float(p["stop"]), float(p["tp"])
        if lev > HI:  # dar stop: eski stop yeni ortalamadan uzak kalırsa tasfiyenin gerisine düşer
            stop = avg - side * min(abs(avg - stop), avg * lad_sl(lev, 1)) if side * (avg - stop) > 0 else stop
    if side * (avg - stop) / avg >= 0.8 / lev:
        _note(R, "risk", f"ENGEL {c} {name} (elle): eklenince stop {lev}x kaldıraçta tasfiyeye çok yakın kalır")
        return
    cl = CL + os.urandom(12).hex()
    p["add_chk"], p["add_ts"], p["add_from"] = cl, int(time.time() * 1000), float(p["contracts"])
    try:
        fill, got = D.open(c, side, n, None, None, None, cl)
    except Exception as e:
        if K._rejected(e):
            p.pop("add_chk", None)
            _note(R, "risk", f"ENGEL {c} {name} (elle): borsa emri almadı · {K._say(e)[:160]}")
        else:
            _note(R, "risk", f"{c} {name}: ekleme emrinin sonucu öğrenilemedi (bağlantı); borsadan doğrulanacak, emir iki kez verilmez")
        return
    if cfg.get("ak"):
        p["stop"], p["tp"] = stop, tp
        p.pop("trailed", None)  # stop yeni ortalamaya göre kuralın yeri: iz sürmüş sayılmaz
    _add_book(D, R, c, fill, got, sp)


def _add_book(D, R, c, fill, got, sp):
    p = R["pos"][c]
    p.pop("add_chk", None)
    q_add = got * sp["ctVal"]
    lev = int(p["lev"])
    qty = p["qty"] + q_add
    p.update(entry=(p["entry"] * p["qty"] + fill * q_add) / qty, qty=qty, contracts=p["contracts"] + got,
             margin=float(p.get("margin") or 0) + q_add * fill / lev)
    if lad_on(p):  # kademeler ve zirve yeni ortalamaya göre baştan (Simya ile aynı); hedef eşitlemede yeniden denetlenir
        for x in ("pk", "lad", "c0", "ak_v", "hi_ok"):
            p.pop(x, None)
    try:
        D.protect(c, p["side"], p["stop"], p["tp"])
    except Exception as e:
        p["stop_chk"] = 0
        R["err"] = f"{c} ekleme sonrası koruma kurulamadı, yeniden denenecek: {e}"[:200]
    _note(R, "buy", f"EKLE {c} {'UZUN' if p['side'] > 0 else 'KISA'} {lev}x · +{got:g} sözleşme @ {_px(fill)} · yeni ortalama {_px(p['entry'])} · "
                    f"teminat {config.usdt(p['margin'])} · zarar durdur {_px(p['stop'])} / hedef {_px(p['tp'])} (pozisyonun tamamı)")


def _add_pending(D, R, c):
    p = R["pos"].get(c)
    if not p or not p.get("add_chk"):
        return
    o = D.find(c, p["add_chk"])
    if o is None:
        if time.time() * 1000 - int(p.get("add_ts") or 0) > K.OPEN_WAIT:
            p.pop("add_chk", None)
            _note(R, "info", f"{c}: ekleme emri borsaya ulaşmamış (doğrulandı)")
        return
    if o.get("state") not in ("filled", "canceled", "mmp_canceled"):
        return
    filled = float(o.get("accFillSz") or 0)
    if filled <= 0:
        p.pop("add_chk", None)
        _note(R, "info", f"{c}: ekleme emri dolmadan iptal olmuş (doğrulandı)")
        return
    sp = D.specs().get(f"{c}-USDT-SWAP") or {"ctVal": p["qty"] / max(p["contracts"], 1e-9)}
    base = float(p.get("add_from") or 0)
    if float(p["contracts"]) + 1e-9 >= base + filled:
        p.pop("add_chk", None)
        p.pop("add_from", None)
        try:
            D.protect(c, p["side"], p["stop"], p["tp"])
        except Exception as e:
            R["err"] = f"{c} koruması kurulamadı: {e}"[:200]
        _note(R, "buy", f"EKLE {c} {'UZUN' if p['side'] > 0 else 'KISA'} {p['lev']}x · borsadan doğrulandı · yeni ortalama {_px(p['entry'])}")
    else:
        _add_book(D, R, c, float(o.get("avgPx") or p["now"]), filled, sp)
        p.pop("add_from", None)
        try:
            from . import alkac
            if c in R["pos"]:
                q = R["pos"][c]
                rr = alkac.rule(AKD)
                q["stop"] = q["entry"] * (1 - q["side"] * pos_sl(q, rr["sl"]))
                q["tp"] = q["entry"] * (1 + q["side"] * rr["tp"])
                q.pop("trailed", None)
                D.protect(c, q["side"], q["stop"], q["tp"])
        except Exception as e:
            R["err"] = f"{c} ekleme sonrası koruma kurulamadı: {e}"[:200]


def _cmds(D, R, cfg, live):
    """Elle komutlar yalnız burada, kilit altında, bir kez uygulanır."""
    left = []
    for c in list(_W.get("cmds") or []):
        cid = str(c.get("id") or "")
        if not cid or cid in (R.get("cmd_done") or []):
            continue
        sym = str(c.get("sym") or "").upper().split("-")[0]
        act = str(c.get("act") or "")
        if _stale(c):
            _note(R, "risk", f"ENGEL {sym or '?'} (elle): komutun süresi doldu")
            _cmd_done(R, cid)
            continue
        try:
            if act == "close":
                if sym not in R["pos"]:
                    _note(R, "risk", f"ENGEL {sym} (elle): açık pozisyon yok")
                elif R["pos"][sym].get("closing"):
                    _note(R, "info", f"{sym}: kapatma zaten sürüyor")
                else:
                    _shut(D, R, sym, "elle kapatıldı")
                    _cool(R, sym)
            elif act == "add":
                _manual_add(D, R, cfg, sym, live)
            elif act == "open":
                try:
                    side_n = int(c.get("side"))
                except (TypeError, ValueError):
                    side_n = 0
                if side_n not in (1, -1):
                    _note(R, "risk", f"ENGEL {sym or '?'} (elle): yön okunamadı")
                elif _manual_open(D, R, cfg, sym, side_n, live) == "wait":
                    left.append(c)
                    continue
            else:
                _note(R, "risk", f"ENGEL {sym or '?'} (elle): bilinmeyen komut")
        except Exception as e:
            _note(R, "risk", f"ENGEL {sym or '?'} (elle): {str(e)[:120]}")
        # sonucu öğrenilemeyen emir komutu bitmiş sayılır: ikinci kez verilmez, eşitleme doğrular
        _cmd_done(R, cid)
    _W["cmds"] = left
    _W["sync"] = 0.0  # kapanış sonucu bir sonraki turda okunsun


def _reprot(D, R, c, p):
    try:
        return D.retarget(c, p["side"], p.get("ak_old") or [p["stop"], p["tp"]], [p["stop"], p["tp"]], float(p.get("contracts") or 0))
    except Exception as e:
        p["ak_r"] = None  # taşınamadı: 1 dk sonra yeniden denenir
        K.ak_later(p)
        R["err"] = f"{c} koruması yenilenemedi: {e}"[:200]
        try:
            kept = D.has_stop(c, p["side"])
        except Exception:
            kept = True  # sorulamadı: kayıt da eski yerde kalır
        if kept and p.get("ak_old"):
            p["stop"], p["tp"] = p["ak_old"]  # borsada hâlâ eski emir duruyor: kayıt ve ekran onu yazar (1.218.1)
        if not kept:
            p["ak_redo"] = True  # borsada yalnız zarar durdur kalacak: kayıt doğru yerde görünse de kâr al yeniden kurulur
        p["stop_chk"] = 0
        _guard(D, R, c, p, None)  # eski emir kaldırılıp yenisi kurulamadıysa hemen yalnız zarar durdur konur


def turn(D, R, cfg):
    """İşçinin bir turu."""
    if not cfg["on"] and not active(R):
        FREE["v"] = 0.0
        return
    bar = fetch(R, cfg) if cfg["on"] or R["pos"] else None
    pending = bool(_W.get("cmds"))
    if not bar and not pending and time.time() - _W["sync"] < (LAD_SYNC if _W.get("pull") or any(lad_on(p) for p in R["pos"].values()) else SYNC) and not (R["mv"] or {}).get("st") == "new":
        return
    with K._LOCK:
        live = sync(D, R, cfg)
        if STOCK:
            _split_out(D, R)
        if pending or _W.get("cmds"):
            _cmds(D, R, cfg, live)
        if cfg.get("ak") and R.get("pos"):
            _ak_live(D, R, cfg)
        if not R["dead"] and R.get("pos"):  # masa kapalıyken de: açık işlem kademesi ve iz süren stopuyla biter
            for c, p in list(R["pos"].items()):
                _hi_fix(D, R, cfg, c, p)
            _ladder(D, R)
        if cfg.get("ak") and R.get("pos"):
            K.ak_moves(D, R, lambda c: {"sl": pos_sl(R["pos"][c], cfg["ak_sl"]), "tp": lad_tp(R["pos"][c], cfg["ak_tp"])}, lambda c, p: _reprot(D, R, c, p))
        elif not cfg.get("ak"):
            K.ak_off(R)
        if bar:
            decision_start = time.monotonic()
            try:
                decide(D, R, cfg, bar, live)
            finally:
                if not STOCK:
                    desk_time.record("ftDecision", time.monotonic() - decision_start)


def _fee(D, R):
    """Hesabın gerçek vadeli işlem ücreti (tek yön, %; ekranda gösterilir, karara girmez). 12 saatte bir okunur; okunamazsa eskisi kalır."""
    if time.time() - _W.get("fee", 0.0) < 43200 or not 120 < time.time() % 900 < 780:
        return  # mum kapanışına yakın sorulmaz: yanıt gecikirse giriş / çıkış kararı beklemesin
    _W["fee"] = time.time() - 43200 + 1800  # olmazsa yarım saat sonra yeniden
    try:
        d = D.ex.req("GET", "/api/v5/account/trade-fee?instType=SWAP&instFamily=BTC-USDT")[0]
        g = {x.get("taker") for x in d.get("feeGroup") or []}  # OKX'in yeni alanı; takerU eski ama hâlâ dolu gelebilir
        v = -float(d.get("takerU") or (g.pop() if len(g) == 1 else "")) * 100
        if math.isfinite(v) and abs(v) < 1:
            R["fee"], _W["fee"] = round(v, 4), time.time()
    except Exception:
        pass


def _loop():
    D = K._Desk()
    while True:
        time.sleep(1)
        R = _W["R"]
        try:
            turn(D, R, _W["cfg"])
            if _W["cfg"]["on"]:
                _fee(D, R)
        except Exception as e:
            R["err"], _W["sync"] = str(e)[:200], time.time()  # hata sürse de borsa saniyede bir sorulmaz


# ---------- ana tur ----------
def _lack(R, k, v, ts, sec):
    """Fon'daki para, dönen paradan (back) az görünüyor: tek okuma eksik gelmiş olabilir. En az üç ayrı okumada ve sec saniye boyunca
    hep az kaldıysa ayrılan tutar o sürede görülen EN YÜKSEK bakiyeye iner; bir kez yeterli görünürse süre baştan başlar."""
    L = R.setdefault("lack", {})
    if v >= R["back"] - 0.01:
        L.pop(k, None)
        return
    w = L.get(k)
    if not w:
        L[k] = [ts, max(0.0, v), 1, ts]
    elif ts > w[3]:
        w[1], w[2], w[3] = max(w[1], v), w[2] + 1, ts
        if ts - w[0] >= sec and w[2] >= 3:
            R["back"] = round(min(R["back"], w[1]), 2)
            L.clear()


def _wait(S):
    """Açılmış masanın henüz geçmemiş bütçesi. Elle aktarımlar buna bakmaz: kullanıcı parasını istediği yere gönderebilir."""
    R, cfg = _W["R"], cfg_of(S)
    renew = cfg["start"] != R["start"]
    bud = cfg["budget"] if renew else _bud(R, cfg)
    short = R["funded"] + 0.5 < bud
    ok = cfg["on"] and (renew or (not R["dead"] and (not R["filled"] or short))) and (renew or (R["mv"] or {}).get("way") != "out")
    have = 0.0 if (R["mv"] or {}).get("way") == "out" else max(0.0, R["funded"] + (R["realized"] if renew else 0.0))  # dönen para Fon'a iner
    # 1.208.7: masadan Fon'a dönen para (back) kullanıcı karar verene kadar orada kalır. Futures bütçesi ayarlarda değişirse
    # (kullanıcı o parayı Futures'a vermek istiyor olabilir) serbest kalır; Fon'dan çıkarsa ayrılan tutar da düşer
    if R.get("back"):
        key = transfer._fkey(S)
        if R.setdefault("back_key", key) != key:
            R["back"] = 0.0
        ts, bal = transfer.FON_SEEN.get("USDT", (0.0, 0.0))  # Global Fon'un son okunan bakiyesi (hangi masa / aktarım okuduysa)
        if R["back"] and ts > float(R.get("back_ts") or 0.0) + 2:
            from . import gspot
            _lack(R, "fon", bal, ts, 600)  # Fon'da o kadar para yok: kullanıcı götürmüş
            _lack(R, "net", bal - gspot.FUNDRES["v"], ts, 6 * 3600)  # kalan yalnız Global spot'un parası (o sayı gecikebilir: uzun beklenir)
    if not R.get("back"):
        R.pop("back_key", None)
        R.pop("lack", None)
    if R.get("lost"):
        # kayıt açılamadı: masadan dönmüş para var mı bilinmiyor. Kullanıcı masayı yeniden açana ya da Futures bütçesini değiştirene kadar Futures Fon'dan tamamlamaz
        key = transfer._fkey(S)
        if "lost_key" not in R:
            R["lost_key"], R["start"] = key, cfg["start"]  # şifre değişince masa kendiliğinden yeniden bütçe almaz: yeniden açmak kullanıcının
        if R["lost_key"] != key or (cfg["on"] and cfg["start"] == R["start"] and not R["dead"]):
            R.pop("lost"), R.pop("lost_key", None)
    m = R["mv"] or {}
    back = float(R.get("back") or 0.0) + (m["amt"] if m.get("way") == "out" else 0.0)  # yola çıkmadan önce de ayrılır
    back += float((R.get("give") or {}).get("amt") or 0)
    WAIT["v"] = 1e12 if R.get("lost") else round(max(back, max(0.0, bud - have) if ok else 0.0), 2)


def prime(state, S=None):
    """Kayıt, aktarımlar ve Futures eşitlemesi çalışmadan ÖNCE yüklenir (yeniden başlamada masanın parası sahipsiz görünmesin)."""
    if _W["R"] is None:
        R = state.get(KEY)
        _W["R"] = R = {**blank(), **copy.deepcopy(R)} if isinstance(R, dict) else blank()
        if (R.get("mv") or {}).get("st"):
            R["mv"].update(st="ask", ts=time.time())  # önceki süreç aktarımı yapmış olabilir: önce sorulur
        if (state.get("locked") or {}).get(KEY) and not state.get(KEY):
            R["lost"] = True
            R["dead"] = "kayıt açılamadı (şifre değişmiş olabilir); OKX'te açık işlemine ve bakiyene bak"
        _refresh(R)
    if S is not None:
        _wait(S)
    return _W["R"]


def step(state, S, N=None):
    R, cfg = prime(state, S), cfg_of(S)
    if not cfg["on"] and not active(R) and _W["t"] is None:
        if pending_cmds(S, R):
            refuse_cmds(R, S, f"{TITLE} işçisi çalışmıyor; masa kapalı, elle komut uygulanmadı")
            state[KEY] = json.loads(json.dumps(R))
        if state.get(KEY) is not None and state[KEY].get("on"):
            state[KEY]["on"] = R["on"] = False
        if R.get("lost") and state.get(KEY) is None:
            state[KEY] = json.loads(json.dumps(R))  # her yeniden başlamada baştan kilitlenmesin (açılamayan eski kayıt state.locked'da durur)
        if isinstance(state.get(KEY), dict):
            state[KEY].update({k: copy.deepcopy(R[k]) for k in _KEEP if k in R})
            for k in _KEEP:
                if k not in R:
                    state[KEY].pop(k, None)
        return  # hiç açılmadı ya da kapalı ve boş: iş parçacığı bile başlamaz
    if not transfer.Ex("https://www.okx.com", "OKXG").ok:
        if pending_cmds(S, R):
            refuse_cmds(R, S, f"{TITLE} işçisi çalışmıyor; OKX anahtarı yok, elle komut uygulanmadı")
            state[KEY] = json.loads(json.dumps(R))
        return
    from . import port
    G = state.get("gspotr") if isinstance(state.get("gspotr"), dict) else {}
    cfg["hold"] = port.why(state) or "portföy düşüş freni" if port.hold(state) or port.stopped(state) or (S or {}).get("stop_all") is True else "bütçe bu kaldıraç için az" if cfg.get("low") else ""
    from . import alkac
    rr = alkac.rule(AKD)
    cfg["ak"], cfg["ak_tp"], cfg["ak_sl"], cfg["ak_hold"] = AK, rr["tp"], rr["sl"], rr["hold_h"]
    cfg["maker"] = alkac.maker(S)
    cfg["ak_since"] = alkac.since(state, AKD)
    tr = ((state.get("live") or {}).get("positions") or {}) if isinstance(state.get("live"), dict) else {}
    cfg["spot"] = tuple({i.split("-")[0] for q in (G.get("positions") or {}, tr) for i in q})
    _W["cfg"] = cfg
    genis.kick()
    if STOCK:
        from . import bolunme
        bolunme.watch(COINS + tuple(c for c in (*genis.coins(GEN, COINS), *R["pos"]) if c not in COINS))
    if _W["t"] is None or not _W["t"].is_alive():
        _W["t"] = threading.Thread(target=_loop, daemon=True, name=SET)
        _W["t"].start()
    if _W.get("cmds") and (_W["t"] is None or not _W["t"].is_alive()):
        refuse_cmds(R, S, f"{TITLE} işçisi çalışmıyor; elle komut uygulanmadı")
        _W["cmds"] = []
    if not K._LOCK.acquire(False):
        return
    try:
        _W["cmds"] = pending_cmds(S, R)
        R["on"] = cfg["on"]
        for kind, text in R.pop("out", []):
            if N:
                N.add("trades" if kind != "risk" else "alerts", f"{TITLE} · {text.split(' ')[0].capitalize()}", text, 4,
                      ["chart_with_upwards_trend" if kind == "buy" else "moneybag" if "+" in text else "warning"])
        state[KEY] = json.loads(json.dumps(R))
        _W["pub"] = (R["mv"] or {}).get("cid", "")
    finally:
        K._LOCK.release()


def _wins(L):
    """Kârla biten pozisyon sayısı: kademe satışı ayrı işlem sayılmaz, kapanış satırı pozisyonun toplamıyla değerlendirilir."""
    return sum(1 for t in L if not t.get("part") and (t.get("all", t.get("pnl")) or 0) > 0)


def _cut(R, L):
    """Listeden düşen işlemlerin toplamı saklanır: geçmiş silinince masanın toplam kâr/zararı değişmez (yalnız ekran)."""
    if L:
        q = R.get("cut") or {"pnl": 0.0, "n": 0, "win": 0}
        R["cut"] = {"pnl": round(q["pnl"] + sum(t.get("pnl") or 0 for t in L), 4), "n": q["n"] + sum(1 for t in L if not t.get("part")), "win": q["win"] + _wins(L)}


def trim_log(trades=False):
    R = _W["R"]
    if R and K._LOCK.acquire(timeout=1):
        try:
            R["log"] = [] if trades else R["log"][-5:]
            if trades:
                lim = (time.time() - 2 * 86400) * 1000
                _cut(R, [t for t in R["trades"] if t["ts"] < lim])
                R["trades"] = [t for t in R["trades"] if t["ts"] >= lim]
        finally:
            K._LOCK.release()


def quiesce(timeout=20):
    """Yeniden başlamadan önce: kilit alınır (Futures zaten aldıysa ortaktır), işçi yeni iş başlatamaz; son kayıt döner."""
    if _W["R"] is None or (_W["t"] is None and not active(_W["R"])):
        return None
    if not K._W.get("held") and not K._W.get("held2"):  # eski Futures ya da öteki Atılım masası aldıysa kilit ortaktır
        if not K._LOCK.acquire(timeout=timeout):
            return None
        _W["held"] = K._W["held2"] = True
    return json.loads(json.dumps(_W["R"]))


def resume():
    if _W["held"]:
        _W["held"] = K._W["held2"] = False
        K._LOCK.release()


def _levels(state, p):
    """Ekrandaki zarar durdur ve hedef: kuralın yeri ile borsada kurulu olanın fiyata yakın olanı: kural sonradan
    değişse de açık işlemde önce çalışacak olan yazılır."""
    from . import alkac
    if not p.get("entry"):
        return {"stop": p["stop"], "tp": p["tp"] if p["rule"] != "A" else None}
    r, sd, e = alkac.rule(AKD), p["side"], p["entry"]
    sl = pos_sl(p, r["sl"])
    pick = max if sd > 0 else min
    far = min if sd > 0 else max
    return {"stop": pick(e * (1 - sd * sl), p["stop"] or e * (1 - sd * sl)), "tp": far(e * (1 + sd * lad_tp(p, r["tp"])), p["tp"] or e * (1 + sd * r["tp"]))}


def _lad_pub(p):
    """Ekran: kademelerin fiyatı ve payı, geçilen kademe, gerçekten satılan oran, stopun türü."""
    if not lad_on(p) or not p.get("entry"):
        return {}
    k, c0 = int(p.get("lad") or 0), float(p.get("c0") or 0)
    return {"lad": [[p["entry"] * (1 + p["side"] * m), t] for m, (_, t) in zip(lad_moves(int(p["lev"])), LAD)], "sold": LAD[min(k, len(LAD)) - 1][1] if k else 0,
            "got": round(max(0.0, 1 - p["contracts"] / c0), 3) if c0 else 0, "tr": bool(p.get("trailed"))}



def _rule_stats(trades):
    """Son 300 kapanışta giriş kuralı bazında net sonuç; yalnız raporlama, emir kararında kullanılmaz."""
    names = ("kırılım", "VWAP", "fonlama dönüşü")
    out = []
    for name in names:
        rows = [t for t in trades if not t.get("part") and t.get("rule") == name]
        if not rows:
            out.append({"rule": name, "closed": 0, "wins": 0, "win_rate": None, "pnl": 0.0, "avg": 0.0})
            continue
        values = [float(t.get("all", t.get("pnl")) or 0) for t in rows]
        wins = sum(v > 0 for v in values)
        pnl = round(sum(values), 2)
        out.append({"rule": name, "closed": len(values), "wins": wins,
                    "win_rate": round(wins / len(values) * 100), "pnl": pnl,
                    "avg": round(pnl / len(values), 2)})
    return out


def public(state):
    from . import alkac
    R = state.get(KEY)
    if not isinstance(R, dict):
        return None
    done = R["trades"]
    q = R.get("cut") or {"pnl": 0.0, "n": 0, "win": 0}
    n, win = sum(1 for t in done if not t.get("part")) + q["n"], _wins(done) + q["win"]
    m = R.get("mv") or {}
    return {"on": R.get("on"), "equity": round(R.get("eq") or 0, 2), "funded": R["funded"], "pnl": round((R.get("eq") or 0) - R["funded"], 2) if R["funded"] else 0,
            "upl": round(sum(p.get("upl", 0) for p in R["pos"].values()), 2), "dead": R["dead"], "err": R["err"], "sync": R["sync"], "filled": R["filled"],
            "mk": R.get("mk") or [0, 0], "mv": m.get("way") or "", "wait": R.get("told") if not R["funded"] and R.get("on") else "",
            "free": math.floor(max(0.0, money(R)[1] - _rez(R)) * 100 + 1e-6) / 100 if R["funded"] and not m and not R["dead"] else 0, "lim": round(_lim(R, _W["cfg"]), 2) if _W.get("cfg") and R["funded"] else None,
            "gone": bool(R.get("on") and R["filled"] and not R["funded"]),
            "positions": [{"sym": c, "side": "UZUN" if p["side"] > 0 else "KISA", "ts": p["ts"], "entry": p["entry"], "now": p["now"],
                           **_levels(state, p), **_lad_pub(p),
                           "liq": p["liq"], "margin": round(p["margin"], 4), "pnl": round(p.get("upl", 0), 4),
                           "why": p["why"], "lev": p["lev"], "closing": bool(p.get("closing"))} for c, p in R["pos"].items()],
            "last_scan": R.get("last_scan"),
            "trades": done[-40:][::-1], "rule_stats": _rule_stats(done[-300:]), "log": R["log"][-40:][::-1], "equity_series": R["equity"][-200:], "closed": n,
            "total": round(sum(t["pnl"] for t in done) + q["pnl"], 2), "win_rate": round(win / n * 100) if n else None, "fee": R.get("fee"), "dk": alkac.dk(),
            "wide": genis.view(GEN, COINS, alkac.rule(AKD)["sl"]) if R.get("on") else []}
