"""Botun tek turu: kesintisiz döngü (bot.loop) saniyede bir çağırır.

Kayıt her turda diskten okunur, tur sonunda yazılır. Elle tek tur:  python -m bot.run
"""
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import config, gates, haber, okx, report, settings, trend, vault
from .live import tr_err, spot_snapshot, fiyat
from .notify import Notifier
from .engine import new_state, run_bars, watch, step_for
from .report import tr

STATE_FILE = os.path.join(os.path.dirname(__file__), "..", "docs", "data", "state.json")


SEALED = ("live", "okx", "xfer", "lev", "levr", "denr", "denh", "gspotr", "money", "memer", "krl", "meme", "gspot", "port", "pnl", "kiyas", "alkac", "ntfy")  # 1.183.2: port (portföy toplamı) ve pnl (net defter) da  # herkese açık depoda bakiye ve cüzdan bilgisi şifreli durur
# lev: sinyal çekirdeği (kasa, pozisyon, işlem). levr gibi şifreli; açık özette yalnız tarama sayacı kalır (report.build)
# meme (Simya sinyal kaydı: token adresi + saat → sıcak cüzdan bulunur) ve gspot (aday listesi: gerçek masanın lot sayısı,
# son alım fiyatı) da şifreli: güvenlik taraması F4/F5/F6


_STATE = {"key": None, "st": None}  # son okunan / yazılan çözülmüş kayıt: dosya değişmediyse her turda yeniden çözülmez


def _state_key():
    try:
        stt = os.stat(STATE_FILE)
        return (STATE_FILE, stt.st_mtime_ns, stt.st_size, vault.password())
    except OSError:
        return None


def load_state():
    if not os.path.exists(STATE_FILE):
        _STATE["key"], _STATE["st"] = None, None
        return {"created": int(time.time() * 1000)}
    key = _state_key()
    cached = _STATE["st"]
    if cached is not None and key is not None and key == _STATE["key"]:
        cached.pop("_saved", None)  # diskten okunmuş gibi: önceki turun kayıt bayrağı sonraki turu etkilemez
        return cached
    with open(STATE_FILE, encoding="utf-8") as f:
        state = json.load(f)
    for k in SEALED:
        if vault.is_sealed(state.get(k)):
            try:
                state[k] = vault.unseal(state[k])
            except ValueError as e:
                # Şifre değiştiyse eski kayıt saklanır, gerçek hesap yeniden kurulur
                print(f"{k} çözülemedi: {e}")
                state.setdefault("locked", {})[k] = state.pop(k)
    _STATE["key"], _STATE["st"] = key, state
    return state


_SEALED = {}  # alan -> (ham JSON, şifre, kutu): bu turda değişmeyen alan yeniden sıkıştırılıp şifrelenmez


def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    out = dict(state)
    pw = vault.password()
    for k in SEALED:
        if out.get(k) is not None and not pw:
            out.pop(k)  # şifre yok: para/cüzdan bilgisi herkese açık depoya şifresiz yazılmaz (1.164.0)
        elif out.get(k) is not None:
            raw = json.dumps(out[k], ensure_ascii=False, separators=(",", ":"))
            c = _SEALED.get(k)
            if not (c and c[0] == raw and c[1] == pw):
                # sıkıştırılıp şifrelenir: kayıt ~5 kat küçülür (disk, "data" dalına gönderim), şifreleme de kısalır
                c = _SEALED[k] = (raw, pw, vault.seal(None, pw, z=True, raw=raw, level=1))
            out[k] = c[2]
    tmp = STATE_FILE + ".tmp"  # yarım yazılmış dosya kalmasın: önce geçici dosya, sonra tek adımda yer değiştir
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(out, ensure_ascii=False, separators=(",", ":")))  # dumps: C kodlayıcı (json.dump ~3 kat yavaş)
    os.replace(tmp, STATE_FILE)
    state.pop("_saved", None)
    _STATE["key"], _STATE["st"] = _state_key(), state


def note(L, text):
    L.setdefault("log", []).append([int(time.time() * 1000), text])
    del L["log"][:-100]
    print(text)


def sync_cash(state, L):
    """Botun nakit kaydını borsadaki gerçek boş parayla eşitler (fazlasını asla kullanmaz).
    Ayarlara borsadakinden yüksek bir bütçe girilse bile bot olmayan parayla alım denemez; fark uygulamada gösterilir."""
    o = state.get("okx") or {}
    if o.get("eksik"):
        return
    if not L.get("armed") or not o.get("ok") or o.get("try") is None or time.time() * 1000 - (o.get("ts") or 0) > 300_000:
        return
    real = float(o.get("cash_tl") if o.get("cash_tl") is not None else (o.get("try") or 0) + (o.get("usdt_tl") or 0))
    over = L["cash"] - real
    if over <= max(20.0, real * 0.01):
        L.pop("over_ts", None)
    else:
        # Alım/satım sonrası eski ölçümle yanlış eşitleme olmasın: fark iki ayrı ölçümde (90 sn arayla) sürmeli
        # ve arada işlem olmamalı
        last = max([t.get("ts", 0) for t in L.get("trades", [])[-5:]] + [0])
        if not L.get("over_ts") or last > L["over_ts"] - 30_000:
            L["over_ts"] = o["ts"]
        elif o["ts"] - L["over_ts"] >= 90_000:
            L.pop("over_ts", None)
            L["cash"] = round(real, 2)
            L["cash_gap"] = round(L.get("cash_gap", 0.0) + over, 2)
            if L.get("day"):  # eksik para "Bugün" zararı sayılmasın
                L["day"]["start_equity"] = round(L["day"].get("start_equity", 0) - over, 2)
            note(L, f"Nakit borsayla eşitlendi: kayıtta {tr(over)} TL fazla görünüyordu (borsada {tr(real)} TL boş)")
    L["real_total"] = o.get("total_tl")


def ledger(L):
    """Defter denetimi (her tur): Spot masasının kâr/zararı yalnız işlemlerden gelir.

    Sağlam kayıtta şu eşitlik tutar:  nakit + cash_gap − pending_cut = start_cash + rpnl − eldeki coinlerin maliyeti
    (rpnl: kapanan işlemlerin toplam sonucu, engine.book_pnl). Tutmuyorsa aradaki para işlemle değil başka yoldan
    masadan çıkmıştır (aktarım, çekim, borsada elle satılan coin, eski sürümde kayda geçmemiş nakit eşitlemesi):
    "cash_gap"e yazılır; kâr/zarar, acil fren ve "Bugün" bundan etkilenmez. Eskiden bu fark yalnız sync_cash'in
    yakaladığı anda tutuluyordu; başka yoldan (ya da o alan yokken) çıkan para "toplam zarar" görünüyor, boş masa
    acil frende kalıyordu.
    Eski kayıt (rpnl yok): toplam, kayıttaki işlemlerden kurulur (işlem listesi + budanmış coin özeti). Kayıtta
    karşılığı olmayan fark böylece bir kez cash_gap'e geçer (göç); kullanıcının bir şey yapması gerekmez."""
    cost = sum(l["cost"] for p in L["positions"].values() for l in p["lots"])
    if "rpnl" not in L:
        L["rpnl"] = round(sum(t.get("pnl", 0) for t in L.get("trades", []) if t.get("side") == "SAT")
                          + sum(c.get("pnl", 0) for c in (L.get("coin_arch") or {}).values()), 6)
    gap = float(L.get("cash_gap") or 0.0)
    miss = L["start_cash"] + L["rpnl"] + float(L.get("pending_cut") or 0.0) - cost - L["cash"] - gap
    if abs(miss) < 0.01:
        return
    new = round(max(0.0, gap + miss), 2)
    if new == round(gap, 2):
        return
    L["cash_gap"] = new
    if new - gap >= 1:
        note(L, f"Defter düzeltildi: {tr(new - gap)} TL masadan işlemle çıkmamış (aktarım / çekim / elle satış); kâr-zarar sayılmaz")


EQ_KEEP = 4  # bakiye seyrinde tam çözünürlükte (her mum) tutulan son nokta sayısı


def thin_equity(L):
    """Bakiye seyri uygulamada saatlik gösterilir (30 gün). Eskiden her 15 dk'lık mum için bir nokta saklanıyor
    (3000 nokta ≈ kaydın üçte ikisi), özet yazılırken dörtte biri alınıyordu. Artık saat başı olmayan eski noktalar
    saklanmaz: kayıt her tur daha hızlı okunup yazılır, grafik aynı kalır. Son EQ_KEEP nokta olduğu gibi durur
    (motor son noktayı yerinde günceller)."""
    eq = L.get("equity") or []
    if len(eq) > EQ_KEEP:
        head = [p for p in eq[:-EQ_KEEP] if p[0] % 3_600_000 == 0][-24 * 31:]
        if len(head) != len(eq) - EQ_KEEP:
            L["equity"] = head + eq[-EQ_KEEP:]
    L["eq_h"] = True  # özet (report) noktaları saatlik bilir, yeniden seyreltmez


def setup_live(state, S):
    """Gerçek hesap portföyünü ayarlara göre hazırlar."""
    armed, key, budget = bool(S["live"]), S["strategy"], float(S["budget"])
    L0 = state.get("live") or {}
    if L0.get("budget_set") is not None and budget != L0["budget_set"]:
        L0["wd_off"] = 0.0  # bütçe elle / Eşleştir ile yeniden girildi: aktarımla düşülen kısım artık içinde
    raw_budget = budget
    budget = max(0.0, budget - float(L0.get("wd_off") or 0.0))  # aktarımda botun parasından gönderilen düşülür
    if armed and not (os.environ.get("OKX_API_KEY") and os.environ.get("OKX_API_SECRET")
                      and os.environ.get("OKX_API_PASSPHRASE")):
        armed = False  # anahtar yoksa gerçek mod açılmaz, bot deneme olarak devam eder
        print("Gerçek mod istendi ama OKX anahtarları tanımlı değil; deneme modunda çalışılıyor.")
    L = state.get("live")
    if L and L.get("key") != key and L.get("armed") and L["positions"]:
        # 4: Canlıda strateji değişince eski coinler kendiliğinden SATILMAZ. Bot yeni alımı durdurur, eski strateji
        # eldeki coinleri kendi kâr al / zarar durdur kurallarıyla yönetmeye devam eder; pozisyonları sen kapatınca
        # (ya da kendiliğinden kapanınca) yeni strateji başlar.
        if not L.get("key_wait"):
            note(L, f"Strateji değişikliği bekliyor: önce eldeki {len(L['positions'])} coini kapat. O zamana kadar yeni alım yok")
        L["key_wait"] = key
        key = L["key"]
    elif L:
        L.pop("key_wait", None)
    # Acil fren ayarlardan yeniden başlatıldı: fren kalkar, kayıt girilen bütçeyle temiz başlar (eldeki coin yoksa)
    rs = int(S.get("live_reset") or 0)
    if L and rs and rs != int(L.get("reset") or 0):
        if L["positions"]:
            L["halted"], L["reset"], L["halt_reason"] = False, rs, ""
            note(L, "Acil fren kaldırıldı (eldeki coinler kayıtta kaldı)")
        else:
            old_log = L.get("log", [])
            L = new_state(key, cash=budget)
            L.update(base=budget, topups=0, last_topup=None, checkpoint=budget, log=old_log, reset=rs,
                     wd_off=float(L0.get("wd_off") or 0.0), wd_ids=list(L0.get("wd_ids") or []))
            note(L, f"Acil fren kaldırıldı: bot {tr(budget)} TL ile yeniden başladı")
            state["live"] = L
    if not L or L.get("key") != key or (armed and L.get("armed") is False):
        # İlk kurulumda, strateji değişince ya da denemeden gerçeğe geçince temiz başlanır
        old_log = (L or {}).get("log", [])
        L = new_state(key, cash=budget)
        L.update(base=budget, topups=0, last_topup=None, checkpoint=budget, log=old_log, reset=L0.get("reset", 0),
                 wd_off=float(L0.get("wd_off") or 0.0), wd_ids=list(L0.get("wd_ids") or []))
        note(L, f"Gerçek hesap {'GERÇEK' if armed else 'deneme'} modunda {tr(budget)} TL ile başladı "
                f"({config.STRATEGIES[key]['name']})")
        state["live"] = L
    elif budget != L.get("base", budget):  # bütçe değiştirildiyse aktif paraya yansıt
        gap = L.pop("cash_gap", 0.0)
        L["cash"] += gap  # eşitlemede düşülen fark: yeni bütçe gerçek bakiyeye göre girildi
        diff = budget - L["base"]
        take = diff
        if diff < 0 and L["cash"] + diff < 0:
            # Bütçe, coinlere yatırılmış tutarın altına indirildi: nakit eksiye düşmesin,
            # kalan fark coinler satıldıkça nakitten düşülür.
            take = -max(L["cash"], 0.0)
            L["pending_cut"] = round(L.get("pending_cut", 0.0) + (take - diff), 2)
            note(L, f"Bütçe düşürüldü; {tr(take - diff)} TL coinler satıldıkça düşülecek")
        L["base"], L["cash"], L["start_cash"] = budget, L["cash"] + take, L["start_cash"] + diff
        L["checkpoint"] = L.get("checkpoint", budget) + diff
        if L.get("day"):  # "Bugün" kâr/zararı para eklenip çıkarılınca bozulmasın
            L["day"]["start_equity"] = L["day"].get("start_equity", 0) + diff + gap
        note(L, f"Bottaki başlangıç parası {tr(budget)} TL yapıldı")
    T = S.get("target") or {}
    if L.get("target_done") and (not T.get("on") or L["target_done"] != f"{float(T.get('amount') or 0):.0f}{T.get('mode') or ''}"):
        L.pop("target_done")  # hedef kapatıldı ya da değiştirildi: bot kaldığı yerden devam eder
        note(L, "Kâr hedefi değişti; bot yeniden alım yapabilir")
    want_pause = bool(S["paused"]) or bool(L.get("target_done"))
    if L.get("paused", False) != want_pause:
        note(L, "Bot durduruldu: yeni alım yapılmayacak" if want_pause else "Bot yeniden başlatıldı")
    L["paused"] = want_pause
    # Spot yenileyici (bot.spot_yen; kapı settings.apply → S["spot"]["hold"]): kapalı tutuyorsa yalnız YENİ alım durur
    hold = bool((S.get("spot") or {}).get("hold")) if isinstance(S.get("spot"), dict) else False
    if bool(L.get("yen_hold", False)) != hold:
        note(L, "Spot yenileyici: yeni alım kapalı (eldeki coinler kurallarıyla satılır)" if hold else "Spot yenileyici: yeni alım açık")
    L["yen_hold"] = hold
    try:
        from . import alkac
        L["ak"] = alkac.on(S, "spot")
        if L["ak"]:
            L["yen_hold"] = False
    except Exception as e:
        print("Al-kaç Spot anahtarı:", e)
        L["ak"] = isinstance(S.get("alkac"), dict) and S["alkac"].get("on") is True and (S["alkac"].get("d") or {}).get("spot") is not False
    try:
        from . import port
        port.tick(state, S)
        try:
            from . import alkac
            alkac.tick(state, S)
        except Exception as e:
            print("Al-kaç okunamadı:", e)
        L["port_hold"], L["port_stop"] = port.hold(state), port.stopped(state)
    except Exception as e:
        L["port_hold"] = L["port_stop"] = S.get("stop_all") is True
        print("Portföy freni okunamadı:", e)
    L["hand_sync"] = (S.get("spot") or {}).get("hand_sync") is not False if isinstance(S.get("spot"), dict) else True  # borsadaki elle işlemler masaya katılsın mı
    L["kasa"], L["armed"] = float(S["kasa"]), armed
    L["budget_set"] = raw_budget
    sync_cash(state, L)
    ledger(L)
    gap = float(L.get("cash_gap") or 0.0)
    if (L["halted"] and gap > 0 and not L["positions"]
            and L["cash"] - float(L.get("pending_cut") or 0.0) + gap >= L["start_cash"] * (1 - float(S["risk"]["kill_pct"]) / 100)):
        # Fren, masadan çıkan para zarar sanıldığı için düşmüştü (işlemlerin sonucu sınırın içinde): kendiliğinden kalkar.
        # Masada para yoksa bot zaten alım yapmaz; uygulama "para yok" der.
        L["halted"], L["halt_reason"] = False, ""
        note(L, "Acil fren kalktı: bakiye düşüşü zarar değil, masadan çıkan paraydı")
    if not L.get("eq_v2"):  # eski grafik noktaları başlangıç parası bilgisi olmadan tutuluyordu; temiz başla
        L["equity"], L["eq_v2"] = [], True
    L["scale"] = L["start_cash"] / config.START_CASH
    return L


def topup(p, S, N=None):
    """Kâr ettikçe kasadan ek para. Zarardayken, durdurulmuşken ya da acil frende asla eklenmez."""
    L, T = p.s, S["topup"]
    amount = float(T["amount"])
    now = int(time.time() * 1000)
    eq = p.equity()
    days_ok = not L.get("last_topup") or now - L["last_topup"] >= float(T["days"]) * 86_400_000
    if (L["halted"] or L.get("paused") or amount <= 0 or L["kasa"] - L["start_cash"] < amount or not days_ok
            or eq < L["checkpoint"] * (1 + float(T["profit_pct"]) / 100)):
        return
    L["cash"] += amount
    L["start_cash"] += amount
    L["topups"] = L.get("topups", 0) + 1
    L["last_topup"] = now
    L["checkpoint"] = eq + amount
    L["scale"] = L["start_cash"] / config.START_CASH
    note(L, f"Kâr hedefi tuttu: kasadan +{tr(amount)} TL eklendi")
    if N:
        N.add("trades", "Kasadan ekleme", f"Kâr hedefi tuttu, bota +{tr(amount)} TL eklendi. "
               f"Bottaki para artık {tr(L['start_cash'])} TL.", 3, ["moneybag"])


def liquidate(p, S):
    L = p.s
    req = int(S.get("liquidate") or 0)
    if req and req > L.get("liquidated_at", 0):
        now = int(time.time() * 1000)
        if now - L.get("liq_try", 0) < 20_000:
            return
        L["liq_try"] = now
        for inst in list(L["positions"]):
            p._sell_lots(now, inst, L["last_prices"].get(inst, 0), list(L["positions"][inst]["lots"]),
                         "Elle: hepsini sat")
        # hepsi satılana kadar (en çok 10 dk) 20 sn'de bir yeniden denenir; bir hata isteği kaybettirmez
        if not L["positions"] or now - req > 600_000:
            L["liquidated_at"] = req
            note(L, "Uygulamadan istenen 'hepsini sat' tamamlandı" if not L["positions"]
                 else "'Hepsini sat' 10 dakikada tamamlanamadı; kalan coinler için yeniden iste")


def convert_request(p, S, N):
    """Uygulamadan/ayarlardan istenen 'boş TL'nin hepsini çevir' isteğini bir kez uygular."""
    L, ts_req = p.s, int((S.get("convert") or {}).get("ts") or 0)
    if not ts_req or ts_req <= L.get("converted_at", 0) or not p.armed:
        return
    L["converted_at"] = ts_req
    try:
        tl = p.convert_all(int(time.time() * 1000))
        if tl:
            N.add("money", f"{tr(tl)} TL {config.QUOTE}'ye çevrildi",
                  f"Alım-satım hesabındaki boş TL {config.QUOTE}'ye çevrildi; bot yeni alımlarda bunu kullanır.", 3, ["currency_exchange"])
        else:
            note(L, "Çevrilecek boş TL yok (Fonlama'dan Alım-satım hesabına aktarıldı mı?)")
    except Exception as e:
        note(L, f"HATA TL çevirme: {tr_err(e)}")


def check_target(p, S, N):
    """Kâr hedefi: açıksa ve toplam kâr hedefe ulaştıysa her şey satılır, bot yeni alım yapmaz."""
    L, T = p.s, S.get("target") or {}
    amount = float(T.get("amount") or 0)
    if not T.get("on") or amount <= 0 or L.get("target_done"):
        return
    eq = p.equity()
    profit = eq - L["start_cash"]
    total = eq + max(0.0, float(L.get("kasa") or 0) - L["start_cash"])  # kasadaki yedek para dahil
    if (total if T.get("mode") == "total" else profit) < amount:
        return
    ts = int(time.time() * 1000)
    for inst in list(L["positions"]):
        p._sell_lots(ts, inst, L["last_prices"].get(inst, 0), list(L["positions"][inst]["lots"]), "Hedef tuttu: hepsini sat")
    if L["positions"]:
        note(L, "Kâr hedefi tuttu ama bazı coinler satılamadı; bir sonraki turda tekrar denenecek")
        return
    L["target_done"], L["paused"] = f"{amount:.0f}{T.get('mode') or ''}", True
    what = f"kasa dahil toplam para {tr(total)} TL" if T.get("mode") == "total" else f"toplam kâr {tr(profit)} TL"
    note(L, f"Kâr hedefi tuttu: {what}. Her şey satıldı, bot durdu.")
    N.add("alerts", f"Hedef tuttu: {what}",
          f"{tr(amount)} TL hedefine ulaşıldı (kâr {'+' if profit >= 0 else '−'}{tr(abs(profit))} TL). Bütün coinler satıldı, bot yeni alım yapmıyor. "
          "Devam etmek için Ayarlar'dan hedefi kapat ya da yükselt.", 5, ["trophy"])


HIST_WIPE = 0  # tek seferlik geçmiş temizliği (unix sn): bu zamandan önceki işlem geçmişi bir kez temizlenir; 0 = kapalı (22.12.2026'da iki kez çalıştı)


def clear_old(state, S):
    """Uygulamadan "Eski kayıtları temizle": işlem geçmişi ve kâr/zarar hesabı korunur; günlükler ve biten işler silinir."""
    ts = int(S.get("clear") or 0)
    full = int(S.get("clear_all") or 0)
    if HIST_WIPE * 1000 > max(state.get("cleared_all_at", 0), 0):  # 1.183.14: tek seferlik "tüm geçmişi temizle" (kullanıcı istedi)
        ts = max(ts, HIST_WIPE * 1000)
        full = max(full, HIST_WIPE * 1000)
    if not ts or ts <= state.get("cleared_at", 0):
        return
    state["cleared_at"] = ts
    full = full if full > state.get("cleared_all_at", 0) else 0
    wipe = bool(full) and full == HIST_WIPE * 1000  # tek seferlik temizlik: kural yedekleri de silinir (uygulamadaki düğme silmez)
    keep = 0 if full else 5
    L = state.get("live") or {}
    if L.get("log"):
        del L["log"][:max(0, len(L["log"]) - keep)]  # aynı liste (portföy de bu listeye yazıyor)
    L["notifs"] = []
    X = state.get("xfer") or {}
    nowm = time.time() * 1000  # bankaya çekilecek TL'yi koruyan son 48 saatin g2tr işleri silinmez
    X["jobs"] = [j for j in X.get("jobs", []) if j.get("stage") not in ("done", "failed")
                 or (j.get("dir") == "g2tr" and nowm - (j.get("sent_ts") or j.get("ts") or 0) < 48 * 3600_000)]
    X["log"] = []
    for k in ("lev", "levr", "denr", "denh", "gspot", "gspotr", "meme", "memer"):
        d = state.get(k) or {}
        if d:
            d["log"] = d.get("log", [])[-keep:] if keep else []
    # "Tüm geçmişi sil": işlem geçmişleri de silinir (bakiyeler, açık pozisyonlar ve toplam kâr/zarar korunur)
    if full:
        state["cleared_all_at"] = full
        # 1.183.14: güvenlik kuralları son işlemlere bakar (günlük zarar sınırı, yeniden alım beklemesi, elle satış tanıma,
        # Simya kazanç kapısı): son 2 gün (Simya 15 gün) silinmez, yoksa temizlik bu korumaları sıfırlar
        nowm = time.time() * 1000
        keep_ms = lambda k: (15 if k == "memer" else 2) * 86400_000
        recent = lambda rows, k: [t for t in rows or [] if (t.get("ts") or 0) >= nowm - keep_ms(k)]
        L["trades"], L["coin_arch"] = recent(L.get("trades"), "live"), {}
        for k in ("lev", "levr", "denr", "denh", "gspot", "gspotr", "meme", "memer"):
            if state.get(k):
                rows = state[k].get("trades") or []
                kept = recent(rows, k)
                if k in ("gspot", "gspotr") and "rpnl" in state[k]:  # silinen satışların sonucu toplamda ayrı görünsün
                    cut = sum(t.get("pnl") or 0 for t in rows if t.get("side") == "SAT" and t not in kept)
                    state[k]["rp_cut"] = round(float(state[k].get("rp_cut") or 0.0) + cut, 6)
                if k in ("denr", "denh"):  # Atılım'ın toplamı geçmiş silinince değişmesin
                    from . import deneme
                    deneme._cut(state[k], [t for t in rows if t not in kept])
                state[k]["trades"] = kept
        try:  # Kurallar menüsü: kalıcı kural geçmişi silinir (kurallar, açık öneriler ve yedekler korunur: geri dönüş için)
            from . import kurallar
            k = kurallar._k(state)
            k["hist"] = []
            if wipe:
                k["bak"] = []  # şimdiki kurallar kyen/gyen/hsec/syen kayıtlarında durur; yalnız geri dönüş noktaları gider
            kurallar._bump(k)
        except Exception as e:
            print("Kural geçmişi temizlenemedi:", e)
    try:
        from . import kaldirac_gercek
        kaldirac_gercek.trim_log(bool(full))
        from . import meme_gercek
        meme_gercek.trim_log(bool(full))
        from . import atilim
        atilim.trim_log(bool(full))
    except Exception:
        pass
    print("Eski kayıtlar temizlendi" + (" (işlem geçmişi dahil)" if full else ""))


def hisse_state(state):
    """Aylık hisse seçimi (arka planda) ve hisse tanıma için tur başı bilgisi: seçim, hisse sembolleri, açık pozisyonlar."""
    try:
        from . import settings, hisse_sec
        h = state.get("hsec") if isinstance(state.get("hsec"), dict) else {}
        from . import kaldirac
        kaldirac.HISSE_BRK["v"] = hisse_sec.hbrk(state)   # hisse kırılımı (None: Futures çekirdeği)
        raw = [x for x in (h.get("pick") or []) if isinstance(x, str)]
        rr = h.get("r") if isinstance(h.get("r"), dict) else {}
        # 1.183.0: yalnız iki yarıda artı olanlar; PICK_N'e doldurmak için eksi sembol alınmaz
        settings.AUTO_PICK = [x for x in raw if (not rr) or hisse_sec.both_ok(rr.get(x))][: hisse_sec.PICK_N]
        settings.STOCKS = set(h.get("all") or [])
        settings.HELD = set((state.get("lev") or {}).get("positions") or {}) | set((state.get("levr") or {}).get("pos") or {})
    except Exception as e:
        print("Hisse seçimi bilgisi alınamadı:", e)


def lev_view(S):
    """Futures motoruna verilen ayar kopyası: Hisse masası açıksa seçili hisse/fon sembolleri izlenen coinlere eklenir
    (OKX Global'de aynı USDT-SWAP sözleşme türü). Kayıtlı ayar değişmez; masa kapanınca yeni hisse sinyali çıkmaz,
    açık hisse pozisyonları Futures masasının kurallarıyla yönetilmeye devam eder."""
    from . import settings
    extra = settings.hisse_coins(S)
    try:
        from . import kaldirac_gercek
        kaldirac_gercek.HISSE = set(settings.hisse_list(S))  # masa kapalıyken de: açık kalan hisse pozisyonu hisse sayılır
        kaldirac_gercek.HISSE_PCT = settings.hisse_pct(S) if extra else 0.0  # masa kapalıyken ayrım yok: kasa kriptonun
        from . import kaldirac
        kaldirac.HISSE = kaldirac_gercek.HISSE
        kaldirac.HISSE_MAX = settings.hisse_max(S) if extra else 0  # pozisyon hakları ayrı (kripto max_pos, hisse bu)
        kaldirac.KRIPTO_MAX = settings.hisse_max(S, "kripto_max") if extra and kaldirac.HISSE_MAX else 0
    except Exception:
        pass
    lv = S.get("lev") if isinstance(S.get("lev"), dict) else None
    if not extra or lv is None:
        return S
    coins = [c for c in (lv.get("coins") or []) if isinstance(c, str)]
    return {**S, "lev": {**lv, "coins": coins + [c for c in extra if c not in coins]}}


_ESKI = {}  # günlüğe durum değişince bir kez yazılır (tutar yok)


def retire_futures(state, S):
    """1.228.0 · Eski Futures / Hisse sistemi kalktı (Mustafa'nın kararı, 31.12.2026): yeni işlem açmaz, ayarı okunmaz. Yalnız ondan
    kalan açık işlem kendi stopu ve süresiyle kapanana kadar yönetilir. Dönen: hâlâ yönetilecek iş var mı."""
    R = state.get("levr") if isinstance(state.get("levr"), dict) else {}
    from . import kaldirac_gercek
    live = kaldirac_gercek._W["R"] or R  # işçinin kaydı daha yenidir
    left = bool(R.get("pos") or R.get("opening") or live.get("pos") or live.get("opening"))
    lv = S["lev"] = {**(S.get("lev") or {})}
    lv.update(on=left, real=left, hold=True, hisse_hold=True, hand_sync=False, ret=0, son=True)
    if isinstance(S.get("hisse"), dict):
        S["hisse"] = {**S["hisse"], "on": False}
    if _ESKI.get("v") != left and R:
        _ESKI["v"] = left
        print("Eski Futures: " + ("kalan işlem kendi stopuyla sürüyor" if left else "açık işlem yok"))
    if left or not R:
        if not left:
            kaldirac_gercek._W["cfg"].update(real=False, son=True)
        return left
    L = state.get("lev")
    if isinstance(L, dict) and L.get("positions"):
        L["positions"] = {}  # gerçekte olmayan sinyal kaydı
    if not R.get("son_ok"):
        # 1.228.1: işlem bitti; masada artan boş USDT bir kez Global Fon hesabına döner (Atılım / Hisse bütçesini oradan alır).
        # Para taşıma eski "Futures → Global" yolunun aynısı: kimlikli aktarım, yanıtı kaybolursa borsaya sorulur.
        bosalt = {"real": True, "ret": "son", "son": "bosalt", "real_budget": 0.0}
        X = state.get("xfer") if isinstance(state.get("xfer"), dict) else {}
        tasi = any(j.get("stage") not in ("done", "failed") and not j.get("hold") and not j.get("wait") for j in X.get("jobs") or [])
        if tasi and live.get("ret") != "son":
            R["son_ts"] = live["son_ts"] = time.time()
            lv.update(bosalt, ret=0)  # süren aktarımın parası İşlem hesabından geçiyor olabilir: bitene kadar taşıma başlamaz
            return True
        t0 = live.setdefault("son_ts", R.setdefault("son_ts", time.time()))

        def bitti():
            return live.get("ret") == "son" and not live.get("ret_try")
        sure = time.time() - t0 >= 3600
        if not (bitti() or sure) or not kaldirac_gercek._LOCK.acquire(False):
            lv.update(bosalt)
            return True
        try:
            tamam = bitti()  # işçi o arada yanıtı kaybolan bir aktarım bırakmış olabilir: kilit altında yeniden bakılır
            if tamam or sure:
                live["son_ok"] = True
                if live is not R:
                    R = state["levr"] = json.loads(json.dumps(live))
        finally:
            kaldirac_gercek._LOCK.release()
        if not (tamam or sure):
            lv.update(bosalt)
            return True
        print("Eski Futures: " + ("artan para Global Fon hesabına döndü ya da taşınacak para yok; masa kapandı" if tamam else "artan para taşınamadı; İşlem hesabında boşta, Kasalar'dan aktarılabilir"))
    kaldirac_gercek._W["cfg"].update(real=False, son=True, ret=0)  # işçi bu oturumda dönmeye devam eder: para taşımasın, işlem açmasın
    eq = float(R.get("eq") or 0)
    if R.get("on") or eq > 0:  # kalan birkaç kuruş İşlem hesabında boş paradır; masanın değeri 0
        R.update(on=False, eq=0.0, avail=0.0, funded=round(float(R.get("funded") or 0) - eq, 4), err="", halt="")
    return False


def desk_commands(state, S):
    """Uygulamadan masa komutları: {"desk_cmd": [{id, ts, desk: lev|gspot|meme, act: close|sell|buy, sym, amt}]} (her biri bir kez)."""
    done = state.setdefault("desk_done", [])
    for c in S.get("desk_cmd") or []:
        if not isinstance(c, dict):
            continue  # bozuk kayıt turu düşürmesin
        cid = str(c.get("id") or "")
        try:
            old = time.time() * 1000 - float(c.get("ts") or 0) > 600_000
        except (TypeError, ValueError):
            old = True
        if not cid or cid in done or old:
            continue
        if c.get("desk") in ("deneme", "denemeh"):
            continue  # Atılım kendi işçisinde, kendi kilidinde işler; ana tur emir vermez
        done.append(cid)
        try:
            if c.get("desk") == "lev" and c.get("act") in ("open", "add"):
                print("Masa komutu: eski Futures kalktı, yeni işlem açılmaz")
            elif c.get("desk") == "lev":
                from . import kaldirac
                kaldirac.manual_close(state, str(c.get("sym")), S=lev_view(S))
            elif c.get("desk") == "meme" and c.get("act") == "sell":
                from . import meme
                meme.manual_sell(state, str(c.get("sym")))
            elif c.get("desk") == "meme" and c.get("act") == "buy":
                from . import meme
                meme.manual_buy(state, S, c.get("sym"), c.get("amt"), cid)  # elle al / ekle: Bekçi'den geçerse alınır
            elif c.get("act") == "sync" and c.get("desk") == "spot":
                _SPOT["now"] = _OKXT["force"] = True  # OKX TR: bakiye ve hesap hemen okunur (elle işlemler katılır)
            elif c.get("act") == "sync" and c.get("desk") == "memer":
                from . import meme_gercek
                meme_gercek.request_sync()
            elif c.get("act") == "sync" and c.get("desk") == "gspotr":
                from . import gspot
                gspot.recon(state.get("gspotr"), force=True)
            elif c.get("act") == "sync" and c.get("desk") == "levr":
                from . import kaldirac_gercek
                kaldirac_gercek.request_sync()
            elif c.get("desk") == "gspotr" and c.get("act") == "buy":
                from . import gspot
                gspot.manual_buy(state, S, str(c.get("sym")), c.get("amt"))
            elif c.get("desk") == "gspotr":
                from . import gspot
                gspot.manual_sell(state, str(c.get("sym")))
        except Exception as e:
            print("Masa komutu:", e)
    state["desk_done"] = done[-50:]


def sell_selected(p, S):
    """Uygulamadan/ayarlardan istenen coinleri satar (zaman damgası yeniyse; 10 dakikadan eski istek işlenmez).
    Satılamayan coin (geçici bağlantı hatası, borsada serbest bakiye yok, sonucu doğrulanmamış emir, kısmi dolum)
    için istek kaybolmaz: 2 dakika boyunca 15 sn arayla yeniden denenir (uygulamadaki "Satılıyor" süresi)."""
    L, req = p.s, S.get("sell") or {}
    try:
        ts_req = int(req.get("ts") or 0)
    except (TypeError, ValueError):
        ts_req = 0
    now = int(time.time() * 1000)
    if ts_req and ts_req > L.get("sold_sel_at", 0):
        L["sold_sel_at"] = ts_req
        insts = [str(i) for i in (req.get("insts") or []) if isinstance(i, str)] if isinstance(req.get("insts"), list) else []
        if now - ts_req > 600_000:
            if insts:
                p._note(now, "Elle satış isteği 10 dakikadan eski; işlenmedi (yeniden iste)")
        elif insts:
            L["sell_pend"] = {"t0": now, "try": 0, "insts": insts}
    sp = L.get("sell_pend")
    if not sp:
        return
    if now - sp.get("try", 0) < 15_000:
        return
    sp["try"] = now
    for inst in sp["insts"]:
        if inst in L["positions"]:
            p._sell_lots(now, inst, L["last_prices"].get(inst, 0), list(L["positions"][inst]["lots"]), "Elle satış")
    left = [i for i in sp["insts"] if i in L["positions"]]
    if not left:
        L.pop("sell_pend", None)
    elif now - sp["t0"] > 120_000:
        L.pop("sell_pend", None)
        p._note(now, "Elle satış 2 dakikada tamamlanamadı: " + ", ".join(i.split("-")[0] for i in left) + "; yeniden iste")
    else:
        sp["insts"] = left


def buy_selected(p, S):
    """Uygulamadan elle alım: {"buy": [{id, ts, inst, amt}]} — her istek bir kez, 10 dakikadan eskisi işlenmez.
    Alınan coin botun kendi kademesi gibi yönetilir (kademe kârı, zarar durdur, sonraki kademeler)."""
    reqs = [r for r in (S.get("buy") or []) if isinstance(r, dict)]
    L = p.s
    done = L.setdefault("buy_done", [])
    now = time.time() * 1000
    def fresh(r):
        try:
            return now - float(r.get("ts") or 0) <= 600_000
        except (TypeError, ValueError):
            return False
    todo = [r for r in reqs if str(r.get("id") or "") and str(r["id"]) not in done and fresh(r)]
    if not todo:
        return
    try:
        prices = okx.prices_tl()
    except Exception as e:
        print("Elle alım: fiyat alınamadı", e)
        return  # bir sonraki turda yeniden denenir
    for r in todo:
        done.append(str(r["id"]))
        inst = str(r.get("inst") or "")
        try:
            amt = float(r.get("amt") or 0)
        except (TypeError, ValueError):
            continue
        price = okx.ASK.get(inst) or prices.get(inst) or L["last_prices"].get(inst)
        if not inst or amt < 10 or not price:
            p._note(int(now), f"Elle alım yapılamadı: {inst.split('-')[0]} " + ("tutarı 10 TL'nin altında" if inst and amt < 10 else "fiyatı bulunamadı"))
            continue
        if config.banned("spot", inst):
            p._note(int(now), f"Elle alım yapılmadı: {inst.split('-')[0]} kara listede")
            continue
        if L.get("port_stop"):
            p._note(int(now), f"Elle alım yapılmadı: {inst.split('-')[0]} · bütün masalar durduruldu")
            continue
        n = len((L["positions"].get(inst) or {}).get("lots") or [])
        if L.get("key_wait"):
            p._note(int(now), f"Elle alım yapılmadı: {inst.split('-')[0]} · strateji değişikliği bekliyor")
            continue
        tgt = next((it["t"] for it in ((L.get("watch") or {}).get("items") or []) if it.get("i") == inst), None)
        if not tgt or price > tgt:
            p._note(int(now), f"Elle alım yapılmadı: {inst.split('-')[0]} fiyatı bot hedefinin üstünde"
                    + (f" ({fiyat(price)} > {fiyat(tgt)})" if tgt else " (hedef yok)"))
            continue
        notes = len(p.log)
        if not p._buy(int(now), inst, price, amt, f"{n + 1}. kademe · elle alım") and len(p.log) == notes:
            # alım olmadı ve sebebi kayda geçmedi (boş nakit 10 TL'nin altında ya da coin bu hesapta işleme kapalı)
            p._note(int(now), f"Elle alım yapılamadı: {inst.split('-')[0]} · botta yeterli boş nakit yok ya da coin işleme kapalı")
    L["buy_done"] = done[-50:]

def fund_to_trading(state, N):
    """OKX TR'de bankadan gelen TL (ve USDT) Fonlama hesabına düşer; bot yalnız Alım-satım hesabını kullanabilir.
    Fonlamadaki para kendiliğinden Alım-satım'a alınır (dışarı aktarım işi beklerken dokunulmaz)."""
    X = state.get("xfer") or {}
    now = time.time() * 1000
    # TR'ye giden/gelen aktarım sürerken ya da Global'den gelip bankaya çekilmek üzere Nakit'e konan para varken dokunulmaz
    if any((j.get("stage") not in ("done", "failed") and "tr" in j.get("dir", ""))
           or (j.get("dir") == "g2tr" and now - (j.get("sent_ts") or j.get("ts") or 0) < 48 * 3600_000)
           for j in X.get("jobs", [])):
        return
    try:
        from . import transfer
        ex = transfer.Ex("https://tr.okx.com", "OKX")
        moved = []
        for ccy in ("TRY", "USDT"):
            amt = ex.funding(ccy)
            if amt >= (10 if ccy == "TRY" else 0.5):
                ex.move(ccy, amt, transfer.FUNDING, transfer.TRADING)
                moved.append(f"{amt:,.2f} {ccy}".replace(",", "X").replace(".", ",").replace("X", "."))
        if moved:
            state["okx"]["fund_tl"] = 0
            split = ((state.get("xfer") or {}).get("split") or {}).get("on_ts")  # açıkken para masalara bölüştürülür, Spot botuna verilmez
            N.add("money", "Para Alım-satım hesabına alındı" if split else "Para bota hazırlandı",
                  f"{' ve '.join(moved)} Fonlama'dan Alım-satım hesabına alındı; "
                  + ("yeni yatırma otomatik bölüştürülür." if split else "bot artık kullanabilir."), 3, ["inbox_tray"])
            print("Fonlamadan alım-satıma:", moved)
    except Exception as e:
        print("Fonlama aktarımı:", e)


_OKXT = {}


def check_okx():
    """Anahtarlar tanımlıysa sadece okuma yaparak bağlantıyı ve TL bakiyesini kontrol eder (emir vermez)."""
    if not os.environ.get("OKX_API_KEY"):
        return {"ok": False, "status": "Anahtar tanımlı değil"}
    try:
        from .live import OkxPrivate
        api = OkxPrivate()
        rows = api._req("GET", "/api/v5/account/balance")  # tek istekle bütün para birimleri (ayrıca borç kontrolü)
        det = {d["ccy"]: d for d in (rows[0].get("details", []) if rows else [])}
        av = lambda c: float((det.get(c) or {}).get("availBal") or 0)
        try:
            okx.acct_rows(rows)
            eksik = False
        except RuntimeError:
            eksik = True  # 1.208.5: liste eksik: nakit kaydı buna göre düşürülmez (sync_cash)
        bal = av(config.CASH)
        out = {"ok": True, "status": "Bağlantı çalışıyor", "try": round(bal, 2), "ts": int(time.time() * 1000)}
        if eksik:
            out["eksik"] = True
        out["debt"] = round(sum(float(d.get("liab") or 0) for d in det.values()), 6)
        # botun nakdi TL dışında USDT/USDC/EUR olarak da durabilir: hepsi TL karşılığıyla
        out["cash_tl"] = round(bal + sum(av(c) * okx.rate(c) for c in ("USDT", "USDC", "EUR") if av(c) > 0), 2)
        # Bakiye okunduktan sonraki okumalar birbirinden bağımsız: aynı anda sorulur, sonuçlar eski sırayla işlenir.
        jobs = []
        if time.time() - _CACHE.get("acct_t", 0) > 600:
            jobs.append(("acct", "/api/v5/account/config"))
        if config.QUOTE != config.CASH:
            jobs.append(("quote", f"/api/v5/account/max-avail-size?instId=BTC-{config.QUOTE}&tdMode=cash"))
        jobs.append(("val", "/api/v5/asset/asset-valuation?ccy=TRY"))
        jobs.append(("fund", "/api/v5/asset/balances?ccy=TRY,USDT"))
        got, err = {}, {}

        def _one(item):
            key, path = item
            try:
                got[key] = api._req("GET", path)
            except Exception as e:
                err[key] = e

        if len(jobs) == 1:
            _one(jobs[0])
        else:
            with ThreadPoolExecutor(len(jobs)) as ex:
                list(ex.map(_one, jobs))
        try:  # hesap türü (10 dakikada bir yeter): bot sadece spot ("cash") işlem yapar
            if "acct" in err:
                raise err["acct"]
            if "acct" in got:
                cfg = got["acct"][0]
                _CACHE["acct"] = {"1": "Spot", "2": "Spot ve vadeli", "3": "Çoklu para marjin", "4": "Portföy marjin"}.get(
                    str(cfg.get("acctLv")), str(cfg.get("acctLv")))
                _CACHE["acct_t"] = time.time()
            out["acct"] = _CACHE.get("acct")
        except Exception as e:
            print("Hesap türü okunamadı:", e)
        if config.QUOTE != config.CASH:  # seçili paritede işlem izni var mı (emir vermeden kontrol)
            try:
                if "quote" in err:
                    raise err["quote"]
                out["quote_ok"] = True
            except Exception as e:
                out["quote_ok"], out["quote_err"] = False, str(e)[:160]
            out["usdt"] = round(av(config.QUOTE), 2)
            out["usdt_tl"] = round(out["usdt"] * okx.rate(config.QUOTE), 2)  # boştaki USDT/USDC/EUR'nun TL karşılığı
            out["quote"] = config.QUOTE
        try:  # borsadaki gerçek toplam (işlem + fon hesabı, coinler dahil) ve fon hesabındaki boş TL
            if "val" in err:
                raise err["val"]
            out["total_tl"] = round(float(got["val"][0].get("totalBal") or 0), 2)
            if "fund" in err:
                raise err["fund"]
            fb = got["fund"]
            out["fund_tl"] = round(sum(float(b.get("availBal") or 0) * (1 if b["ccy"] == "TRY" else okx.rate("USDT")) for b in fb), 2)
        except Exception as e:
            print("Borsa toplamı okunamadı:", e)
        return out
    except Exception as e:
        return {"ok": False, "status": f"Bağlantı hatası: {tr_err(e)}"[:200], "ts": int(time.time() * 1000)}


_CACHE = {"uni": (0, None), "bars": {}}
PERF = {}  # son turların süresi (uygulamadaki bulut ekranı ve hız takibi için)


_UNI = {"t": None, "try": 0.0}


def _universe():
    """İzlenen coin listesi (10 dk'da bir yenilenir). İlk turda ve parite değişince beklenir; sonraki yenilemeler
    arka planda yapılır (2 büyük istek ana turu bekletmez), o sırada eldeki liste kullanılır."""
    t, u, q = (_CACHE["uni"] + (None,))[:3]
    if u is None or q != config.QUOTE:  # parite değişince liste hemen yenilenir
        u = okx.universe()
        _CACHE["uni"] = (time.time(), u, config.QUOTE)
    elif time.time() - t > 600 and not (_UNI["t"] and _UNI["t"].is_alive()) and time.time() - _UNI["try"] > 30:
        _UNI["try"] = time.time()

        def _bg(q0=config.QUOTE):
            try:
                v = okx.universe()
                if q0 == config.QUOTE:
                    _CACHE["uni"] = (time.time(), v, q0)
            except Exception as e:
                print("Coin listesi yenilenemedi (eldeki liste kullanılıyor):", e)
        _UNI["t"] = threading.Thread(target=_bg, daemon=True)
        _UNI["t"].start()
    return u


def _bar_no():
    return int(time.time() // (config.BAR_MIN * 60))


_BARS = {"t": None, "fail": {}}


def _stale(inst):
    """Bu coinin mumları yenilenmeli mi? Kapanmış mumlar sadece mum kapanışında değişir; arada önbellekten verilir."""
    h = _CACHE["bars"].get(inst)
    if not h:
        return True
    age = time.time() - h[1]
    if h[0] != _bar_no() or age >= 600:
        return True
    # Mum yeni kapandıysa borsa "kapandı" işaretini 1-2 sn geç koyabilir: son mum henüz gelmediyse 10 dk beklenmez,
    # ilk 90 sn içinde 4 sn arayla yeniden sorulur (karar gecikmesin)
    start = _bar_no() * config.BAR_MIN * 60
    late = not h[2] or h[2][-1][0] < start * 1000
    return late and time.time() - start < 90 and age >= 4


def _fetch_bars(need):
    """Arka plan: mumlar aynı anda çekilir (hız sınırı okx._get içinde), hepsi bitince tek adımda yayınlanır."""
    bars, vols, his = {}, {}, {}

    def one(i):
        no = _bar_no()
        try:
            bars[i] = (no, time.time(), okx.candles(i, limit=300, retries=2, vol_out=vols, hi_out=his))
        except Exception as e:
            _BARS["fail"][i] = time.time()
            print("Atlandı:", i, e)
    with ThreadPoolExecutor(max_workers=6) as ex:
        list(ex.map(one, need))
    _BARS["out"] = (bars, vols, his)


def _series(insts):
    """Coinlerin kapanmış mumları. Mum kapanışında yenileme arka planda yapılır (60 coin ~5-20 sn; ana tur beklemez:
    korumalar, aktarımlar ve masalar o sırada çalışmaya devam eder). Yeni mumlar hepsi birden yayınlanır; böylece aynı
    mumun coinleri motor tarafından birlikte değerlendirilir. Yalnız oturumun ilk turunda beklenir."""
    def merge():
        out = _BARS.pop("out", None)
        if out:
            _CACHE["bars"].update(out[0])
            okx.VOL.update(out[1])
            if len(out) > 2:
                okx.HI.update(out[2])
    th = _BARS["t"]
    if not (th and th.is_alive()):
        merge()  # canlılığa bakıldıktan sonra alınır: biten çekimin sonucu kaçmaz
        now = time.time()
        need = [i for i in sorted(insts) if _stale(i) and now - _BARS["fail"].get(i, 0) > 20]
        if need:
            th = _BARS["t"] = threading.Thread(target=_fetch_bars, args=(need,), daemon=True)
            th.start()
            if not _CACHE["bars"]:  # oturumun ilk turu: mum olmadan karar verilemez
                th.join()
                merge()
    return {i: _CACHE["bars"][i][2] for i in sorted(insts) if i in _CACHE["bars"]}


_SPOT = {}
_PX = {"t": 0.0, "v": None}


def _prices(reuse=0.0):
    """Anlık fiyat listesi (tek istek, ~100 KB). reuse (sn): bu kadar taze bir okuma varsa yeniden indirilmez
    (aynı turda anlık satış ve anlık alım kontrolü aynı listeyi kullanır; tur başına bir istek ve ~0,1 sn kazanılır)."""
    if reuse and _PX["v"] is not None and 0 <= time.monotonic() - _PX["t"] < reuse:
        return _PX["v"]
    v = okx.prices_tl()
    _PX["v"], _PX["t"] = v, time.monotonic()
    return v


def _ak_prices(live):
    """1.219.0: Al-kaç açıkken anlık satış / alım kontrolleri (instant_sells, instant_buys, trend_*) çalışmaz; fiyat listesini
    yalnız onlar okuduğu için okx.BID donuyor, Al-kaç kârı ve zararı ancak 15 dk mumuyla görüyordu. Al-kaç açıkken ve borsada
    Al-kaç'tan kalma stop dururken liste burada okunur. Okunamazsa eski fiyat silinir: bayat fiyatla satış ve taşıma olmaz."""
    s = live.s
    if not s.get("ak") and not any(l.get("ak_sl") for p in s["positions"].values() for l in p.get("lots") or []):
        return
    try:
        prices = _prices(reuse=0.5)
    except Exception:
        okx.BID.clear()
        okx.ASK.clear()
        raise
    for inst in s["positions"]:
        if prices.get(inst):
            s["last_prices"][inst] = prices[inst]


def _spot_sync(live, state):
    """Borsadaki korumaların (kâr al / zarar durdur) ve coin bakiyelerinin durumu arka planda okunur; biten okumanın
    sonucu burada, ana turda kayda işlenir (tur borsayı beklemez). Eksik koruma varsa hemen burada kurulur."""
    L = live.s
    miss = L.get("missing")
    if miss:  # pozisyonu kapanan coinin "eksik" kaydı kalmasın (eşitleme kapısı ve uygulamadaki uyarı takılı kalırdı)
        for k in [k for k in miss if k not in L["positions"]]:
            del miss[k]
    if not live.armed:
        return
    th = _SPOT.get("t")
    alive = bool(th and th.is_alive())  # önce bakılır: bu arada biten okumanın sonucu aşağıda alınır
    snap = _SPOT.pop("out", None)
    live.resolve_unsure()  # yanıtı kaybolan emir varsa önce o doğrulanıp kayda geçer
    live.reconcile(snap=snap or {})  # borsada tetiklenen korumaları kayda geçir
    if snap and snap.get("have") is not None:
        try:
            o = state.get("okx") or {}
            free = None
            if L.get("hand_sync") is not False and o.get("ok") and not o.get("eksik") and o.get("try") is not None and time.time() * 1000 - (o.get("ts") or 0) <= 300_000:
                free = float(o.get("cash_tl") if o.get("cash_tl") is not None else (o.get("try") or 0) + (o.get("usdt_tl") or 0))
            live.check_holdings(have=snap["have"], base=snap.get("qty"), pending=snap.get("pending"), free=free)  # kayıttaki coin miktarı OKX'tekiyle aynı mı
            live.adopt_hand(snap["have"], free, config.QUOTE, snap.get("ts"))  # borsada elle alınan coin masaya katılır (bot kuralları geçerli)
        except Exception as e:
            print("Bakiye eşleştirme yapılamadı:", e)
    if snap and snap.get("own"):
        try:
            # kayıtta karşılığı kalmamış (sahipsiz) koruma emirleri; yalnız botun kendi kimliğini taşıyanlar
            live.cancel_orphans(snap["own"], {**(snap.get("own_have") or {}), **(snap.get("have") or {})})
        except Exception as e:
            print("Sahipsiz koruma kontrolü:", e)
    if alive:
        return
    now = int(time.time() * 1000)
    algos = [(inst, l["algo"]) for inst, p in L["positions"].items() for l in p["lots"] if l.get("algo")]
    # bakiye eşleştirme 15 sn'de bir (coin yokken de: borsada elle alınan / satılan coin çabuk masaya yansısın);
    # uygulamadan "eşleştir" gelince hemen (1.182.0; eskiden dakikada bir)
    now_req = _SPOT.pop("now", False)
    if now_req:
        L.pop("hand_skip", None)  # küçük diye ertelenen coinlere de hemen yeniden bakılır
    due = now_req or now - L.get("hold_ck", 0) >= 15_000
    # Coin kalmasa da (hepsi satıldı) dakikada bir bekleyen korumalara bakılır: sahipsiz emir kaldıysa iptal edilir
    orphan_due = not algos and now - _SPOT.get("orph", 0) >= 60_000
    if not algos and not due and not orphan_due:
        return
    _SPOT["orph"] = now
    ccys = None
    if due:
        L["hold_ck"] = now
        ccys = "*"  # bütün bakiyeler: masadakiler + borsada elle alınanlar
    qty = {inst: sum(l["qty"] for l in p["lots"]) for inst, p in L["positions"].items()}
    api = live.api

    def _bg():
        try:
            out = spot_snapshot(api, algos, ccys, [i.split("-")[0] for i in qty])
            out["qty"] = qty
            _SPOT["out"] = out
        except Exception as e:
            print("Borsa kontrolü:", e)
    _SPOT["t"] = threading.Thread(target=_bg, daemon=True)
    _SPOT["t"].start()


_ISELL = {}  # coin -> anlık satışın yeniden denenebileceği an (ms); başarısız denemeden sonra 15 sn


def instant_sells(live):
    """Toplu kâr al açıkken: coinin bütün kademelerinin alış ortalamasının %X üstüne (satış/alış tahtası fiyatıyla) çıkıldığı an
    hepsi birden satılır; mum kapanışı beklenmez (borsada kademe başına kâr al emri olmadığı için bu kontrol bota düşer)."""
    c, s = live.cfg, live.s
    ptp = c.get("pos_tp") or 0
    trail = ptp <= 0 and c.get("trail", True)
    if s.get("ak") or s["key"] != "grid" or (ptp <= 0 and not trail) or not s["positions"]:
        return
    prices = _prices(reuse=0.4)
    ts = int(time.time() * 1000)
    for k in [k for k, v in _ISELL.items() if v <= ts or k not in s["positions"]]:
        del _ISELL[k]

    def sell(inst, price, lots, why):
        # Satış olmadıysa (borsa hatası, serbest bakiye yok, sonucu doğrulanmamış emir) her turda (1 sn) yeniden
        # denenmez: her deneme borsadaki zarar durdur emrini iptal edip günlüğe ve telefona hata yazar. 15 sn beklenir;
        # arada koruma yeniden kurulur.
        n0 = sum(len(p["lots"]) for p in s["positions"].values())
        live._sell_lots(ts, inst, price, lots, why)
        if live.armed and sum(len(p["lots"]) for p in s["positions"].values()) == n0:
            _ISELL[inst] = ts + 15_000
    for inst, pos in list(s["positions"].items()):
        if not pos.get("lots") or inst in _ISELL or (hasattr(live, "_is_unsure") and live._is_unsure(inst)):
            continue
        if pos.get("trend"):
            continue  # trend avcısının coini kademe kârıyla satılmaz: trend_sells iz süren stopla yönetir
        price = okx.BID.get(inst) or prices.get(inst)
        if not price:
            continue
        s["last_prices"][inst] = prices.get(inst, price)
        if trail:  # 16: kârı izleyen stop anlık fiyatla (alış tahtası) izlenir
            out, why = [], ""
            for l in pos["lots"]:
                w = gates.trail_exit(l, price, c["lot_tp"], config.FEE_RATE)
                if w:
                    out.append(l)
                    why = w
            if out:
                sell(inst, price, out, why)
            continue
        cost = sum(l["cost"] for l in pos["lots"])
        qty = sum(l["qty"] for l in pos["lots"])
        if qty > 0 and price >= cost / qty * (1 + ptp):
            sell(inst, price, list(pos["lots"]),
                 f"Toplu kâr · {len(pos['lots'])} kademe · ortalamanın %{(price / (cost / qty) - 1) * 100:.1f} üstünde")


def instant_buys(live, series):
    """Kademeli stratejide anlık alım: son kapanmış mumlara göre hesaplanan alım fiyatına
    şimdiki fiyat değerse hemen alır. Kurallar mum kapanışındaki alımla aynıdır."""
    c = live.cfg
    if live.s.get("ak") or live.s["key"] != "grid" or not c.get("instant"):
        return None
    w = watch(live, series)
    if not w or not w["items"]:
        return w
    any_buy = False
    # TL karşılığı anlık fiyatlar (tek istek, bu turda okunur: alım kararı eski fiyatla verilmez). Aynı turda anlık
    # satış kontrolü az önce (0,5 sn içinde) okuduysa o liste kullanılır; arada satış yapıldıysa (saniyeler sürer) yeniden okunur
    prices = _prices(reuse=0.5)
    ts = int(time.time() * 1000)
    s = live.s
    for it in sorted(w["items"], key=lambda x: (prices.get(x["i"], x["p"]) / x["t"])):
        inst = it["i"]
        # Alım şartı satış (ask) fiyatıyla kontrol edilir: gerçekte ödenecek fiyat budur
        price = okx.ASK.get(inst) or prices.get(inst)
        if it.get("k") and price and price <= it["t"]:
            live._gate(ts, inst, [x for _, x in series[inst][-300:]] if inst in series else [price])  # günlüğe yazılır
        if not price or it["f"] or it.get("k") or price > it["t"]:
            if prices.get(inst):
                s["last_prices"][inst] = prices[inst]
            continue
        if s["halted"] or s["blocked_today"] or s.get("paused") or s.get("yen_hold") or s.get("port_hold") or s.get("key_wait") or not live._room(live._lot(c["max_lots"] - 1)):
            break  # en küçük kademeye bile yer yok
        # Bekçi: alış-satış farkı yüksekse (sığ tahta) alım yapılmaz; kayma zarara çevirir
        spread = okx.SPREAD.get(inst, 0)
        if spread > config.MAX_BUY_SPREAD:
            key = f"spr_{inst}"
            sl = s.setdefault("skip_log", {})
            if ts - sl.get(key, 0) > 3_600_000:  # aynı coin için saatte bir not
                for k_ in [k_ for k_, v_ in sl.items() if ts - v_ > 3_600_000]:
                    del sl[k_]  # eski kayıtlar silinir, liste büyümez
                sl[key] = ts
                live._note(ts, f"Bekçi: {inst.split('-')[0]} alınmadı, alış-satış farkı %{spread * 100:.2f} (sınır %{config.MAX_BUY_SPREAD * 100:.1f})")
            continue
        avg = it["t"] / (1 - c["step"]) if c["step"] < 1 else it["t"]
        why = f"{c.get('sma_h', 20):g} sa ortalamanın %{(1 - price / avg) * 100:.1f} altında · fark %{spread * 100:.2f}"
        pos = s["positions"].get(inst)
        bought = False
        if pos:
            n = len(pos["lots"])
            last_e = pos["lots"][-1]["entry"]
            if n < c["max_lots"] and price <= last_e * (1 - step_for(c, n)) and live._room(live._lot(n)):
                bought = live._buy(ts, inst, price, live._lot(n),
                                   f"{n + 1}. kademe · anlık · son alımın %{(1 - price / last_e) * 100:.1f} altında · fark %{spread * 100:.2f}")
        elif live._can_open() and len(s["positions"]) < c["max_coins"] and live._room(live._lot(0)):
            bought = live._buy(ts, inst, price, live._lot(0), f"1. kademe · anlık · {why}")
        s["last_prices"][inst] = prices.get(inst, price)
        any_buy = any_buy or bool(bought)
        if bought and live.armed:
            # gerçek alım birkaç saniye sürer: sıradaki coin için fiyatlar yeniden okunur; okunamazsa bu tur başka alım yapılmaz
            try:
                prices = _prices()
                ts = int(time.time() * 1000)
            except Exception as e:
                print("Fiyatlar yenilenemedi; kalan alımlar bir sonraki tura kaldı:", e)
                break
    return None if any_buy else w  # alım olduysa liste eskidi: çağıran yeniden hesaplar


# ---------- trend avcısı (Spot masası): bot.trend sinyali, bu masanın korumaları ve emir fonksiyonlarıyla ----------
_AVSEEN = {}  # coin -> değerlendirilmiş son mum (aynı mum için ikinci kez alım denenmez)


def trend_gate(L, S):
    """Canlı trend alımı açık mı: karar ve sebebi kayda yazılır (L["avci"]; özet ve günlük buradan okur).
    Durum değişince günlüğe bir kez Türkçe not düşülür. Açıksa True döner."""
    on, why, bt, trail = trend.gate(trend.mode_of(S), trend.bt_read(), "spot")
    if on and L.get("key") != "grid":
        on, why = False, "Yalnız Kademeli stratejide çalışır"
    A = L.get("avci") or {}
    if A.get("on") != on or A.get("why") != why:
        note(L, f"Trend avcısı {'açık' if on else 'kapalı'}: {why}")
    new = {"on": on, "why": why, "bt": bt, "trail": trail}
    if A != new:
        L["avci"] = new
    return on


def trend_sells(live):
    """Eldeki trend pozisyonları anlık fiyatla (alış tahtası) izlenir: iz süren stop / zarar sınırı. Alım kapalıyken,
    bot durdurulmuşken ya da frendeyken de çalışır (çıkış hiçbir zaman engellenmez). Satış, masanın kendi satış
    fonksiyonuyladır (live._sell_lots: borsadaki korumayı kaldırır, emri verir, kayda geçirir)."""
    s = live.s
    if s.get("ak"):
        return  # Al-kaç açıkken trend çıkışı çalışmaz; pozisyonu Al-kaç kâr / zarar / süre kapatır
    held = [(i, p) for i, p in s["positions"].items() if p.get("trend") and p.get("lots")]
    if not held:
        return
    prices = _prices(reuse=0.5)
    ts = int(time.time() * 1000)
    for k in [k for k, v in _ISELL.items() if v <= ts or k not in s["positions"]]:
        del _ISELL[k]
    for inst, pos in held:
        if inst in _ISELL or (hasattr(live, "_is_unsure") and live._is_unsure(inst)):
            continue
        price = okx.BID.get(inst) or prices.get(inst)
        if not price:
            continue
        s["last_prices"][inst] = prices.get(inst, price)
        why = live._avci_exit(pos, price)
        if not why:
            continue
        n0 = sum(len(p["lots"]) for p in s["positions"].values())
        live._sell_lots(ts, inst, price, list(pos["lots"]), why)
        if live.armed and sum(len(p["lots"]) for p in s["positions"].values()) == n0:
            _ISELL[inst] = ts + 15_000  # satış olmadı: 15 sn sonra yeniden (instant_sells ile aynı kural)


def trend_buys(live, series):
    """Yeni kapanan mumda yükseliş kırılımı olan coini yarım lotla alır. Kademe alımının geçtiği bütün kapılardan geçer:
    dur/fren/günlük sınır/strateji bekleyişi/coin sayısı/nakit (_can_open), kullanım payı (_room), kara liste ve düşen
    bıçak (_entry_ok), haber yasağı + piyasa anahtarı + eşitleme + hacim (_gate), alış-satış farkı (Bekçi). Elde olan
    coin (kademeli ya da trend) yeniden alınmaz. Alım, masanın kendi alım fonksiyonuyladır (live._buy)."""
    s, c = live.s, live.cfg
    if s.get("ak") or s["key"] != "grid" or not (s.get("avci") or {}).get("on"):
        return
    now = int(time.time() * 1000)
    cands = []
    for inst, bars in series.items():
        if not bars or _AVSEEN.get(inst) == bars[-1][0]:
            continue
        ts_bar = bars[-1][0]
        if now - ts_bar > trend.FRESH_MS:
            _AVSEEN[inst] = ts_bar  # mum eski (bot yeni başladı / mum geç geldi): eski kırılım kovalanmaz
            continue
        vols = okx.VOL.get(inst) or []
        if len(vols) != len(bars):
            continue  # hacimler mumlarla aynı çekimden değil (hizasız): bir sonraki turda
        if inst in s["positions"] or inst in s.get("blocked", {}) or config.banned("spot", inst):
            _AVSEEN[inst] = ts_bar
            continue
        closes = [x for _, x in bars[-300:]]
        sig = trend.signal(closes, vols) if len(closes) >= max(trend.NEED, 240) else None
        if not sig:
            _AVSEEN[inst] = ts_bar
            continue
        cands.append((-sig["vr"], inst, ts_bar, closes, sig))
    if not cands:
        return
    for k in [k for k in _AVSEEN if k not in series]:
        del _AVSEEN[k]
    prices = _prices(reuse=0.5)
    for _, inst, ts_bar, closes, sig in sorted(cands):  # hacmi en güçlü kırılım önce
        _AVSEEN[inst] = ts_bar
        if not live._can_open() or len(s["positions"]) >= c["max_coins"]:
            gates.note_block(s, inst, "avci", "trend: yeni coine yer yok / alım kapalı", now)
            continue
        if hasattr(live, "_is_unsure") and live._is_unsure(inst):
            continue
        if trend.cooling(s.get("trades"), inst, now, okx.BAR_MS):
            continue
        price = okx.ASK.get(inst) or prices.get(inst)
        if not price or price < sig["level"] or price > closes[-1] * (1 + trend.CHASE):
            gates.note_block(s, inst, "avci", "trend: fiyat kırılım aralığının dışında", now)
            continue
        spread = okx.SPREAD.get(inst, 0)
        if spread > config.MAX_BUY_SPREAD:
            gates.note_block(s, inst, "avci", f"trend: alış-satış farkı %{spread * 100:.2f}", now)
            continue
        amount = trend.lot(live._lot(0), live._min_buy(inst, price) + 0.5)
        if amount < 10 or amount > s["cash"] or not live._room(amount):
            gates.note_block(s, inst, "avci", "trend: bütçede yer yok ya da lot en küçük emre yetmiyor", now)
            continue
        if not live._entry_ok(closes, price, False, inst, spike=False) or not live._gate(now, inst, closes):
            continue  # sebep emir günlüğüne yazıldı (bıçak / haber / piyasa / eşitleme / hacim)
        if live._buy(now, inst, price, round(amount, 2), trend.buy_why(sig["vr"])) and live.armed:
            break  # gerçek alım birkaç saniye sürer: kalan adaylar bir sonraki turda taze fiyatla değerlendirilir


def signature(state, S):
    """Kaydedilmesi gereken bir değişiklik olup olmadığını anlamak için özet."""
    parts = []
    tail = lambda d: ((d.get("log") or [None])[-1], (d.get("trades") or [{}])[-1].get("ts"))  # listeler sınıra ulaşınca uzunluk değişmez
    for k in ("lev", "levr", "denr", "denh", "gspot", "gspotr", "meme", "memer"):
        parts.append(tail(state.get(k) or {}))
    s = state.get("live") or {}
    parts.append(tail(s))
    parts.append([len(s.get("trades", [])), sorted(s.get("positions", {})), len(s.get("log", [])),
                  s.get("halted"), s.get("armed"), s.get("paused"), round(s.get("cash", 0), 2)])
    parts.append(len((state.get("money") or {}).get("seen", [])))
    parts.append((state.get("okx") or {}).get("ok"))
    xf = state.get("xfer") or {}
    parts.append([(j.get("id"), j.get("stage"), j.get("msg")) for j in xf.get("jobs", [])] + [xf.get("free_tl"), xf.get("g_val")])
    sp = xf.get("split") or {}  # otomatik bölüştürme: açılış anı, bekleyen yatırma ve eklenen tutar hemen buluta yazılsın
    parts.append([sp.get("on_ts"), sp.get("fut"), sp.get("gs"), sp.get("job"), len(sp.get("pend") or [])])
    lv = state.get("lev") or {}
    parts.append([len(lv.get("trades", [])), sorted(lv.get("positions", {})), len(lv.get("log", [])),
                  [round(v.get("stop", 0), 8) for v in (lv.get("positions") or {}).values()]])
    lr = state.get("levr") or {}
    parts.append([len(lr.get("trades", [])), sorted(lr.get("pos", {})), len(lr.get("log", [])), lr.get("err"),
                  round(lr.get("eq", 0) * 2) / 2, lr.get("halt"), lr.get("dead"), lr.get("on")])
    for dk in ("denr", "denh"):
        dn = state.get(dk) or {}
        parts.append([len(dn.get("trades", [])), sorted(dn.get("pos", {})), len(dn.get("log", [])), dn.get("err"), round(dn.get("eq", 0) * 2) / 2,
                      dn.get("dead"), dn.get("on"), dn.get("funded"), (dn.get("mv") or {}).get("cid"), (dn.get("mv") or {}).get("st")])
    mm = state.get("meme") or {}
    parts.append([len(mm.get("trades", [])), sorted(mm.get("positions", {})), len(mm.get("log", []))])
    mr = state.get("memer") or {}
    parts.append([len(mr.get("trades", [])), sorted(mr.get("pos", {})), len(mr.get("log", [])), mr.get("err"),
                  round(mr.get("value", 0) * 2) / 2, mr.get("dead"), mr.get("on"), mr.get("addr")])
    parts.append(json.dumps(S, sort_keys=True, default=str))
    return json.dumps(parts, default=str)


def main():
    t_start = time.time()
    state = load_state()
    from . import atilim
    atilim.prime(state)  # Atılım masasının parası, bakiyeye bakan her şeyden (aktarım, Futures) önce bilinsin
    try:  # kural yenileyicinin seçtiği çekirdek, ayarlar okunmadan önce motora (settings.apply Futures'a yazar)
        from . import kural_yen
        kural_yen.apply(state)
    except Exception as e:
        print("Kural yenileyici kaydı okunamadı:", e)
    try:  # Global yenileyicinin kararı (açık / kapalı + seçtiği kurallar), ayarlar okunmadan önce (settings.apply kapıyı kurar)
        from . import global_yen
        global_yen.apply(state)
    except Exception as e:
        print("Global yenileyici kaydı okunamadı (Global yeni alıma kapalı sayılır):", e)
    try:  # Spot yenileyicinin kararı (TL / USDT türü açık mı + seçtiği kurallar), ayarlar okunmadan önce (settings.apply kapıyı kurar)
        from . import spot_yen
        spot_yen.apply(state)
    except Exception as e:
        print("Spot yenileyici kaydı okunamadı (Spot yeni alıma kapalı sayılır):", e)
    try:
        from . import alkac
        alkac.bind(state)
    except Exception as e:
        print("Al-kaç kaydı bağlanamadı:", e)
    S = settings.load()
    atilim.prime(state, S)  # açılmış ama parası gelmemiş Atılım'ın beklediği tutar, masalar bütçe tamamlamadan önce bilinsin
    N = Notifier(S)
    try:  # günlüğe yazılıp geçilen kod hatası varsa telefona bildirilir
        from . import hata
        hata.report(state, N)
    except Exception as e:
        print("Kod hatası bildirimi hazırlanamadı:", e)
    try:
        return _turn(state, S, N, t_start)
    except Exception:
        # Tur yarıda kesildi. Bu turda verilmiş gerçek emir olabilir: kayıt o ana kadarki hâliyle yazılır (yazılmazsa
        # bir sonraki tur diskteki eski kayıtla başlar; alınan coin kayıtsız kalır ve aynı emir yeniden verilebilirdi).
        if not state.get("_saved"):
            try:
                state["updated"] = int(time.time() * 1000)
                save_state(state)
                print("Tur hatayla kesildi; o ana kadarki kayıt yazıldı.")
            except Exception as e:
                print("Kayıt yazılamadı:", e)
            try:
                N.flush()
            except Exception:
                pass
        raise


def _turn(state, S, N, t_start):
    _PX["v"] = None  # fiyat listesi yalnız aynı tur içinde yeniden kullanılır (önceki turun fiyatıyla karar verilmez)
    if state.get("locked") and not state.get("locked_notified"):
        state["locked_notified"] = True
        N.add("alerts", "Eski gerçek hesap kaydı açılamadı",
              "OKX şifresi değişmiş görünüyor. Bot gerçek hesabı sıfırdan başlattı; hesapta coin kaldıysa OKX'ten kontrol et. "
              "Anahtarı yenilerken aynı şifreyi kullan.", 5, ["warning"])
    from .live import LivePortfolio
    L = setup_live(state, S)
    live = LivePortfolio(L, L["armed"])
    live.notifier = N  # deneme modunda da bildirim gelir, başlıkta "Deneme" yazar
    try:  # trend avcısı: canlı alım yalnız geçmiş test artıdaysa açık; eldeki trend coinleri her durumda yönetilir
        trend_gate(L, S)
    except Exception as e:
        L["avci"] = {"on": False, "why": "Trend avcısı denetimi yapılamadı", "bt": None, "trail": trend.TRAIL}
        print("Trend avcısı denetimi yapılamadı:", e)
    live.avci_trail = (L.get("avci") or {}).get("trail")
    was_halted = L["halted"]
    try:
        _spot_sync(live, state)  # borsada tetiklenen korumaları önce kayda geçir (borsa okuması arka planda)
    except Exception as e:
        note(L, f"Borsa kontrolü yapılamadı: {tr_err(e)}")
    if L.get("pending_cut", 0) > 0 and L["cash"] > 0:  # bütçe düşürmesinin kalanını satıştan gelen nakitten al
        t = min(L["cash"], L["pending_cut"])
        L["cash"] -= t
        L["pending_cut"] = round(L["pending_cut"] - t, 2)

    # Aynı coin hem TL hem USDT paritesinden alınmasın: gerçek hesapta başka paritede tutulan coinin
    # yeni paritesi listeye alınmaz (ör. elde SOL-TRY varken SOL-USDT alınmaz)
    held = {i.split("-")[0]: i for i in L["positions"]}
    blocked = L.get("blocked", {})  # borsanın bu hesapta işleme izin vermediği coinler
    insts = {u for u in _universe() if held.get(u.split("-")[0], u) == u and u not in blocked}
    insts |= set(L["positions"])  # elde tutulan coinler listeden düşse bile takip edilir

    # Gerçek hesap kendi kaldığı yerden devam eder; listeye yeni giren coinde geçmiş mumlar yalnız göstergeyi ısıtır
    # (geçmişte işlem yapılmaz), sadece son mumdan başlanır
    live_series = series = _series(insts)
    live_events = []
    for inst, bars in live_series.items():
        seen = live.s["last_bar"].get(inst)
        if seen is None:
            live_events.append((bars[-1][0], inst, len(bars) - 1)) if bars else None
        elif bars and bars[-1][0] > seen:  # yeni mum yoksa (çoğu tur) 300 mumluk dizi taranmaz
            live_events += [(ts, inst, i) for i, (ts, _) in enumerate(bars) if ts > seen]

    try:  # 2: haber yasağı (arka planda, 10 dk'da bir); yasaklar kayıtta durur, oturum değişince kaybolmaz
        from . import gspot as _gs
        if not getattr(haber, "_LOADED", False):
            haber.load(state.get("haber_kayit"))
            haber._LOADED = True
        state["haber_kayit"] = haber.dump()
        haber.MODE = "uyari" if S.get("haber_mode") == "uyari" else "yasak"
        haber.kick({i.split("-")[0] for i in live_series} | {i.split("-")[0] for i in (_gs._SNAP.get("uni") or [])}
                   | {i.split("-")[0] for i in ((state.get("gspotr") or {}).get("positions") or {})}
                   | {str(r.get("sym") or "") for r in ((state.get("lev") or {}).get("watch") or []) if isinstance(r, dict)}
                   | {str(k) for k in ((state.get("levr") or {}).get("pos") or {})})
    except Exception as e:
        print("Haber kontrolü başlatılamadı:", e)
    try:
        gates.market_kick()  # piyasa anahtarı: BTC 5 günlük ortalama (arka planda, 5 dk'da bir)
    except Exception as e:
        print("Piyasa anahtarı başlatılamadı:", e)
    if not state.get("design") and gates.MKT["px"] > 0:
        # yeni tasarımın başladığı an: uygulamadaki "Test ve gerçek" kartı bundan sonraki sonuçları beklentiyle karşılaştırır
        state["design"] = {"ts": int(time.time() * 1000), "btc": round(gates.MKT["px"], 2), "v": "1.111"}
    try:  # piyasa anahtarı değişince bildirim (ortalama çevresinde gidip gelirse en çok 3 saatte bir)
        if not gates.market_stale():
            md, M = bool(gates.MKT["down"]), state.setdefault("mkt", {})
            # M["down"] = son BİLDİRİLEN durum: 3 saat dolmadan değişirse bildirim bekler, durum sürerse sonra gider
            if M.get("down") is None:
                M["down"] = md
            elif md != M["down"] and time.time() - M.get("note", 0) >= 3 * 3600:
                M["note"], M["down"] = time.time(), md
                if md:
                    N.add("alerts", "Piyasa anahtarı kapandı", f"BTC {gates.MKT['px']:,.0f}, 5 günlük ortalamanın "
                          f"({gates.MKT['ma']:,.0f}) altına indi. Spot yeni kademe almıyor (Global düşüşte de alır); eldekiler kurallarıyla satılır.", 3, ["shield"])
                else:
                    N.add("alerts", "Piyasa anahtarı açıldı", f"BTC {gates.MKT['px']:,.0f}, 5 günlük ortalamanın "
                          f"({gates.MKT['ma']:,.0f}) üstüne çıktı. Spot yeniden alım yapabilir.", 3, ["chart_with_upwards_trend"])
    except Exception as e:
        print("Piyasa bildirimi:", e)
    run_bars([live], live_events, live_series)
    thin_equity(L)
    liquidate(live, S)
    sell_selected(live, S)
    try:
        buy_selected(live, S)
    except Exception as e:
        print("Elle alım yapılamadı:", e)
    try:
        from . import alkac, alkac_test
        if alkac.on(S):
            alkac_test.tick(state, S)  # Al-kaç ölçümü; eski kural yazılmaz, masa kapanmaz
    except Exception as e:
        print("Kural yenileyici çalışmadı:", e)
    try:
        from . import alkac, global_yen
        if not alkac.on(S, "global"):
            global_yen.tick(state, S, N)
    except Exception as e:
        print("Global yenileyici çalışmadı:", e)
    try:
        from . import alkac, spot_yen
        if not alkac.on(S, "spot"):
            spot_yen.tick(state, S, N)
    except Exception as e:
        print("Spot yenileyici çalışmadı:", e)
    hisse_state(state)
    try:  # 1.203.0: eğilim kuralının parasız kaydı (emir yok, hiçbir masa okumaz)
        from . import egilim
        egilim.tick(state)
    except Exception as e:
        print("Eğilim izleme çalışmadı:", e)
    try:  # Kurallar menüsü: elle test / öneri / yedek istekleri ve kalıcı geçmiş (yenileyicilerin tick'lerinden sonra)
        from . import kurallar
        kurallar.step(state, S, N)
    except Exception as e:
        print("Kurallar çalışmadı:", e)
    old_fut = retire_futures(state, S)
    lev_view(S)  # hisse kümesi / payı / hakları masa komutlarından (elle ekleme) önce güncel olsun
    desk_commands(state, S)
    clear_old(state, S)
    check_target(live, S, N)
    convert_request(live, S, N)
    topup(live, S, N if L["armed"] else None)
    try:
        instant_sells(live)  # toplu kâr al: hedefe değdiği an hepsini sat
    except Exception as e:
        print("Anlık toplu satış kontrolü yapılamadı:", e)
    try:
        trend_sells(live)  # trend avcısının coinleri: iz süren stop / zarar sınırı (anlık fiyatla)
    except Exception as e:
        print("Trend avcısı satış kontrolü yapılamadı:", e)
    w = None
    try:
        w = instant_buys(live, live_series)  # fiyat alım seviyesine değdiği an al (mum kapanışını bekleme)
    except Exception as e:
        print("Anlık alım kontrolü yapılamadı:", e)
    try:
        trend_buys(live, live_series)  # trend avcısı: kademe alımlarından SONRA (yer ve bütçe önce kademenindir)
    except Exception as e:
        print("Trend avcısı alım kontrolü yapılamadı:", e)
    try:
        from . import alkac, alkac_trade
        live.s["ak"] = alkac.on(S, "spot")
        _ak_prices(live)
        if live.s["ak"]:
            alkac_trade.spot(live, live_series, state)
    except Exception as e:
        print("Al-kaç Spot:", e)
    try:
        # uygulamada "Bot ne yapıyor" kartı; anlık alım kontrolü az önce aynı listeyi hesapladıysa (ve alım olmadıysa) o kullanılır
        L["watch"] = w if w is not None else watch(live, live_series)
    except Exception as e:
        print("İzleme listesi hazırlanamadı:", e)

    if L["armed"] and L["halted"] and not was_halted:
        N.add("alerts", "Acil fren devrede", f"{L['halt_reason']}. Gerçek hesaptaki her şey satıldı, bot durdu.",
              5, ["rotating_light"])

    prev = state.get("okx") or {}
    # Hesap kontrolü (6 istek) dakikada bir yeter; araya giren turlar önceki sonucu kullanır
    # ilk turda beklenir; sonra arka planda yenilenir (6 istek ana turu bekletmez), sonuç bir sonraki turda kullanılır
    age = time.time() * 1000 - (prev.get("ts") or 0)
    # 1.182.0: 20 sn (elle satışın parası çabuk görünsün; eşitleme isteği hemen yeniler). Başarısızsa 10 sn sonra
    due = (not prev or age > 20_000 or (not prev.get("ok") and age > 10_000)
           or (_OKXT.pop("force", False) and age > 3_000))
    fresh = _OKXT.pop("out", None)
    if not prev:
        fresh = check_okx()
    elif due and not (_OKXT.get("t") and _OKXT["t"].is_alive()) and fresh is None:
        def _bg():
            try:
                _OKXT["out"] = check_okx()
            except Exception as e:
                print("Hesap kontrolü:", e)
        _OKXT["t"] = threading.Thread(target=_bg, daemon=True)
        _OKXT["t"].start()
    if fresh is not None:
        state["okx"] = fresh
        if L["armed"] and float(state["okx"].get("fund_tl") or 0) >= 10:
            fund_to_trading(state, N)
    else:
        state["okx"] = prev
    if "quote_ok" in state["okx"] and state["okx"]["quote_ok"] != prev.get("quote_ok"):
        # (bakiye / borç tutarı günlüğe yazılmaz: Actions günlüğü herkese açık, tutar şifreli özette zaten var)
        print(f"{config.QUOTE} paritesi işlem izni: {'var' if state['okx']['quote_ok'] else 'YOK - ' + state['okx'].get('quote_err', '')}")
    if state["okx"].get("acct") != prev.get("acct"):
        print(f"OKX hesap türü: {state['okx'].get('acct')} · borç: {'var' if (state['okx'].get('debt') or 0) > 0 else 'yok'}")
    if L["armed"] and (state["okx"].get("debt") or 0) > 0 and live._once_per_day("debt"):
        N.add("alerts", "OKX hesabında borç görünüyor",
              "Bot sadece spot (nakit) işlem yapar ama hesapta borç kaydı var. OKX'te Varlıklar bölümünü kontrol et.", 5, ["warning"])
    if L["armed"] and state["okx"].get("quote_ok") is False and live._once_per_day("quote"):
        N.add("alerts", f"{config.QUOTE} paritesinde işlem yapılamıyor",
              f"OKX, {config.QUOTE} paritesinde emir iznini reddetti: {tr_err(state['okx'].get('quote_err', ''))}. Bot TL'deki coinleri yönetmeye devam eder.",
              5, ["warning"])
    if L["armed"] and not state["okx"]["ok"] and (prev.get("ok") or live._once_per_day("okx")):
        N.add("alerts", "OKX bağlantısı çalışmıyor",
              state["okx"]["status"] + ". Anahtarın süresi dolmuş olabilir; uygulamadan yenileyebilirsin.", 5,
              ["key"])

    try:
        from . import money
        # para hareketleri 30 sn'de bir; 4-5 istek arka planda okunur, sonuç bir sonraki turda işlenir
        md = _CACHE.pop("money_out", None)
        if md is not None:
            money.scan(state, L, N, note, md)  # para yatırma / çekme / aktarma bildirimleri
        gd = _CACHE.pop("gmoney_out", None)
        if gd is not None:
            money.gscan(state, L, N, note, gd)  # OKX Global'e doğrudan gelen yatırma
        gw = _CACHE.pop("gwd_out", None)
        if gw is not None:
            money.gwscan(state, L, N, note, gw)  # Masal'ın yapmadığı Global çekimi: uyarı
        money.kscan(state, L, N, note)  # KASA'dan para çıktıysa uyarı
        th = _CACHE.get("money_t")
        if time.time() - _CACHE.get("money", 0) >= 30 and not (th and th.is_alive()):
            _CACHE["money"] = time.time()

            def _mbg():
                try:
                    _CACHE["money_out"] = money.fetch()
                except Exception as e:
                    print("Para hareketleri okunamadı:", e)
                try:
                    _CACHE["gmoney_out"] = money.gfetch()
                except Exception as e:
                    print("Global yatırma geçmişi okunamadı:", e)
                try:
                    _CACHE["gwd_out"] = money.gwfetch()
                except Exception as e:
                    print("Global çekim geçmişi okunamadı:", e)
            _CACHE["money_t"] = threading.Thread(target=_mbg, daemon=True)
            _CACHE["money_t"].start()
    except Exception as e:
        print("Para hareketleri kontrol edilemedi:", e)

    try:  # Başkatip: sabah ve akşam tüm masaların özeti (eski yalnız-Spot günlük özetinin yerine)
        from . import baskatip
        baskatip.tick(state, N, live.equity(), len(L.get("positions") or {}), S)
    except Exception as e:
        print("Başkatip özeti hazırlanamadı:", e)
    try:
        from . import transfer
        transfer.reserve(state)  # Simya payı birikimi: masalar (Futures eşitlemesi) bu turda da dokunmasın
        if L["armed"]:
            transfer.step(state, S, N)
            from . import dust
            dust.step(state, S, N)  # küçük bakiyeleri çevirme istekleri
    except Exception as e:
        print("Aktarım hatası:", e)
    try:
        from . import gspot
        gspot.step(state, S, N)  # Global spot: tarama + gerçek masa (emirler arka planda)
    except Exception as e:
        print("Global spot masası hatası:", e)
    if old_fut:  # eski sistemden kalan açık işlem: yalnız kapanışı yönetilir
        try:
            from . import kaldirac
            SL = lev_view(S)
            lv = dict(SL.get("lev") or {})
            try:
                from . import port
                lv["port_hold"] = port.hold(state)
                lv["port_why"] = port.why(state)
                lv["port_stop"] = port.stopped(state)
            except Exception:
                pass
            kaldirac.step(state, {**SL, "lev": lv})  # futures sinyal motoru (kararları gerçek masa uygular; ağ işi arka planda)
        except Exception as e:
            print("Kaldıraç masası hatası:", e)
        try:
            from . import kaldirac, kaldirac_gercek
            SL = lev_view(S)
            lv = {**kaldirac.DEFAULT, **(SL.get("lev") or {})}
            try:
                from . import port
                lv["port_hold"] = port.hold(state)
                lv["port_why"] = port.why(state)
                lv["port_stop"] = port.stopped(state)
            except Exception:
                pass
            kaldirac_gercek.step(state, SL, lv, N)  # aynı kararlar gerçek parayla (OKX Global)
        except Exception as e:
            print("Gerçek kaldıraç masası hatası:", e)
    try:
        from . import atilim
        atilim.step(state, S, N)  # Atılım masası: kendi bütçesi, kendi iş parçacığı (kapalıysa hiçbir şey yapmaz)
    except Exception as e:
        print("Atılım masası hatası:", e)
    try:
        from . import meme
        Sm = S
        try:
            from . import alkac
            if alkac.on(S, "simya"):
                rr = alkac.rule("simya", state)
                Sm = {**S, "meme": {**(S.get("meme") or {}), "tp_pct": rr["tp_pct"], "sl_pct": rr["sl_pct"],
                                    "max_hold_h": rr["hold_h"], "tp_part": rr.get("tp_part") or 100, "rest_h": rr["rest_h"], "ladder_on": False}}
        except Exception as e:
            print("Al-kaç Simya:", e)
            if isinstance(S.get("alkac"), dict) and S["alkac"].get("on") is True and (S["alkac"].get("d") or {}).get("simya") is not False:
                from . import alkac
                rr = alkac.rule("simya")
                Sm = {**S, "meme": {**(S.get("meme") or {}), "tp_pct": rr["tp_pct"], "sl_pct": rr["sl_pct"],
                                    "max_hold_h": rr["hold_h"], "tp_part": 100, "ladder_on": False}}
        meme.step(state, Sm)  # Simya ajanları: Gözcü, Bekçi, Ölçücü, Çıkışçı, Pump avcısı (ağ işi arka planda)
    except Exception as e:
        print("Simya masası hatası:", e)
    try:
        from . import meme, meme_gercek
        mc = {**meme.DEFAULT, **(S.get("meme") or {}), "_state": state}
        try:
            from . import alkac
            if alkac.on(S, "simya"):
                rr = alkac.rule("simya", state)
                mc["tp_pct"], mc["sl_pct"], mc["max_hold_h"] = rr["tp_pct"], rr["sl_pct"], rr["hold_h"]
                mc["tp_part"] = rr.get("tp_part") or 100
                mc["rest_h"] = rr["rest_h"]
                mc["ladder_on"] = False
                mc["_alkac"] = True
        except Exception as e:
            print("Al-kaç Simya ayarı:", e)
            if isinstance(S.get("alkac"), dict) and S["alkac"].get("on") is True and (S["alkac"].get("d") or {}).get("simya") is not False:
                from . import alkac
                rr = alkac.rule("simya")
                mc["tp_pct"], mc["sl_pct"], mc["max_hold_h"] = rr["tp_pct"], rr["sl_pct"], rr["hold_h"]
                mc["tp_part"], mc["ladder_on"], mc["_alkac"] = 100, False, True
                mc["_no_new"] = True  # ayar okunamadı: yeni alım yok, çıkış Al-kaç
        meme_gercek.step(state, S, mc, N)  # aynı kararlar Simya cüzdanında
    except Exception as e:
        print("Gerçek Simya masası hatası:", e)
    state.pop("viopr", None)  # kaldırılan VİOP (Deniz Yatırım) masasının eski kaydı
    try:  # haber "yalnız uyarı" modunda kötü haberli coin alındıysa (Spot / Global) haber başına bir bildirim
        for w in haber.drain():
            N.add("alerts", "Haberli coin alındı", w, 4, ["warning"])
    except Exception as e:
        print("Haber uyarısı gönderilemedi:", e)
    PERF["main"] = round(time.time() - t_start, 2)
    try:  # bildirim gönderim durumu (sayaç ve son hata türü; tutar / konu adı yok): uygulama Ayarlar › Bildirimler'de gösterir
        from . import notify
        PERF["nt"] = notify.stat()
        late = notify.late_dump()  # gidemeyen bildirimler şifreli kayıtla sonraki oturuma geçer
        if late:
            state["ntfy"] = late
        else:
            state.pop("ntfy", None)
    except Exception:
        pass
    try:
        from . import pnl, port
        port.tick(state, S)
        port.tell(state, N)
        pnl.ingest(state)
    except Exception as e:
        print("Kâr defteri / portföy freni yazılamadı:", e)
    state["perf"] = dict(PERF)
    # Gönderilen bildirimler buluta da yazılır (gerçek hesabın şifreli kaydında): uygulama her cihazda aynı listeyi görür
    if N.queue:
        now_ms = int(time.time() * 1000)
        L["notifs"] = [m for m in L.get("notifs", []) if now_ms - m["t"] < 86400_000][-150:] + [
            {"t": now_ms, "title": m["title"], "message": m["message"], "tags": m.get("tags", [])} for m in N.queue]
    state["updated"] = int(time.time() * 1000)
    state["universe"] = sorted(series)
    save_state(state)
    state["_saved"] = True  # (diske yazılmaz) bundan sonraki hata kaydı etkilemez
    try:
        report.build(state, S)
    except Exception as e:  # özet yazılamasa da işlemler kayıtlı kalır, bildirimler gider
        print("Özet yazılamadı:", e)
    N.flush()
    if any(series.values()) and _CACHE.get("logbar") != _bar_no():  # her turda değil, yeni 15 dk'lık mumda bir kez
        _CACHE["logbar"] = _bar_no()
        print(f"Yeni mum: {len(series)} coin takipte.")
    return signature(state, S)


if __name__ == "__main__":
    main()
