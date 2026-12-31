"""Telefona bildirim: ntfy.sh üzerinden. Konu adı ayarlarda şifreli saklanır."""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

from . import config, vault


_TOK = re.compile(r"[+−-]?%?\d[\d.,:]*%?|\b[A-Z][A-Z0-9]{1,11}\b")
_EN = None
_ONE = re.compile(r"(?<![\d.,%])1 (day|coin|item|trade|close|token|stock|step|signal|position|row|sell|buy|trial|setting|run|desk)s\b")


_CAPS = {"KAPAT": "CLOSE", "KISA": "SHORT", "UZUN": "LONG"}


def _en_num(v):
    if v in _CAPS:
        return _CAPS[v]
    if re.fullmatch(r"\d+\.", v):  # sıra sayısı: "2." → "2" (İngilizcede "step 2")
        return v[:-1]
    if re.search(r"\d[.,]$", v):  # cümle sonu noktası / liste virgülü ("+%2,0.") sayının parçası değil (uygulamadaki enNum ile aynı)
        return _en_num(v[:-1]) + v[-1]
    if re.search(r"\.(\d{1,2}|\d{4,})(?!\d)", v):  # tarih (19.11), sayı değil
        return v
    if not re.fullmatch(r"[+−-]?%?[\d.,]+%?", v) or ":" in v:
        return v
    pct = "%" in v
    x = v.replace("%", "").replace(".", "\x01").replace(",", ".").replace("\x01", ",")
    return x + "%" if pct else x


def to_en(text):
    """Uygulamayla aynı sözlük (docs/en.json) ve aynı kalıp yöntemiyle İngilizceye çevirir; bulunamazsa aynen bırakır."""
    global _EN
    if _EN is None:
        try:
            with open(os.path.join(os.path.dirname(__file__), "..", "docs", "en.json"), encoding="utf-8") as f:
                _EN = json.load(f)
        except Exception:
            _EN = {}
    out = []
    for line in str(text).split("\n"):
        core = " ".join(line.split())
        if core in _EN:
            out.append(_EN[core])
            continue
        vals = []
        key = _TOK.sub(lambda m: (vals.append(m.group(0)), "{%d}" % (len(vals) - 1))[1], core)
        if re.match(r"(AL|SAT) [A-Z0-9%]", core) and vals:  # "AL CHIRP 0.038 SOL" → "BUY CHIRP…" (satır başındaki işlem sözcüğü)
            vals[0] = "BUY" if vals[0] == "AL" else "SELL"
        e = (_EN.get(key + "#ord") if any(re.fullmatch(r"\d+\.", v) for v in vals) else None) or _EN.get(key)
        out.append(re.sub(r"\{(\d+)\}", lambda m: _en_num(vals[int(m.group(1))]), e) if e is not None else line)
        if e is not None:   # "1 sells" → "1 sell" (uygulamadaki tx ile aynı)
            out[-1] = _ONE.sub(r"1 \1", out[-1])
    return "\n".join(out)


# 1.220.0: gidemeyen bildirimler. ntfy sınırı makinenin adresine göre işler ve sınırlı adreste bütün oturum (~50 dk) sürebilir
# (30.12.2026 günlükleri): 11 dk'lık yeniden deneme yetmiyor, bildirim siliniyordu. Artık burada bekler, şifreli kayıtla
# sonraki oturuma geçer (state["ntfy"]) ve ntfy yeniden kabul edince tek mesajda, saatleriyle gider.
_LATE = {"q": [], "fly": [], "en": False}
LATE_AGE = 6 * 3600  # sn: bundan eski olan gönderilmez (uygulamadaki zilde durur)
LATE_MAX = 60


def _late_add(t, m):
    """_SLOCK tutulurken çağrılır."""
    _LATE["q"].append([int(t), m])
    STAT["drop"] += max(0, len(_LATE["q"]) - LATE_MAX)
    del _LATE["q"][:-LATE_MAX]


def late_dump(son=False):
    """Kayda yazılacak bekleyenler (yoksa None). run.SEALED içinde: şifreli durur. son: oturum kapanıyor; elde gönderilen ve
    kuyruktaki de yazılır (o anda gitmişse iki kez düşebilir, hiç gitmemesinden iyidir)."""
    with _SLOCK:
        q = _LATE["fly"] + _LATE["q"]
        if son:
            q = q + [[int(t), m] for t, m in ([_SND["m"]] if _SND.get("m") else []) + _OUTQ]
        return [list(x) for x in q[-LATE_MAX:]] or None


def late_load(q):
    """Oturum başında önceki oturumdan kalanlar. Bozuk kayıt atılır."""
    ok, now = [], time.time()
    for x in q if isinstance(q, list) else []:
        try:
            t, m = float(x[0]), x[1]
            if 0 <= now - t < LATE_AGE and isinstance(m["topic"], str) and m["topic"] and m["title"]:
                ok.append([int(t), {"topic": m["topic"], "title": str(m["title"]), "message": str(m.get("message") or ""),
                                    "priority": min(5, max(1, int(m.get("priority") or 3))), "tags": []}])
        except (TypeError, ValueError, KeyError, IndexError, OverflowError):
            continue
    with _SLOCK:
        _LATE["q"] = (ok + _LATE["q"])[-LATE_MAX:]


def late_send(n=None):
    """Bekleyenleri tek mesajda gönderir (sınırı yeniden doldurmasın). Gidemezse yerinde bekler. n: güncel ayar (Notifier);
    bildirim kapatıldıysa bekleyenler silinir."""
    with _SLOCK:
        if _LATE["fly"] or not _LATE["q"]:
            return False
        if n is not None and not (n.on and n.topic):
            if not n.on:  # kanal okunamadıysa beklerler
                _LATE["q"] = []
            return False
        new = [x for x in _LATE["q"] if time.time() - x[0] < LATE_AGE]
        STAT["drop"] += len(_LATE["q"]) - len(new)
        _LATE["fly"], _LATE["q"] = new, []
    ok = keep = False
    try:
        if new:
            _post(_late_msg(new, n.topic if n is not None else new[-1][1]["topic"]))
            ok = True
    except Exception as e:
        STAT["fail"] += 1
        STAT["fail_ts"], STAT["err"] = int(time.time() * 1000), _err(e)
        code = getattr(e, "code", None)
        keep = not isinstance(code, int) or code == 429 or code >= 500  # açık ret: yeniden denemek sonucu değiştirmez
    finally:
        with _SLOCK:
            if keep:
                _LATE["q"] = (new + _LATE["q"])[-LATE_MAX:]
            elif not ok:
                STAT["drop"] += len(new)
            _LATE["fly"] = []
    if ok:
        STAT["ok"] += 1
        STAT["ok_ts"] = int(time.time() * 1000)
        print("Geciken bildirimler gönderildi:", len(new))
    return ok


def _late_msg(new, topic):
    en, lines, size = _LATE["en"], [], 0
    for i, (t, m) in enumerate(new):
        line = f"{time.strftime('%H:%M', time.gmtime(t + config.TZ_OFFSET_HOURS * 3600))} · {m['title']}: {' '.join(str(m.get('message') or '').split())}"[:300]
        if size + len(line.encode("utf-8", "replace")) > 3300:  # ntfy sınırı 4096 bayt: uzunu dosya eki olurdu
            k = len(new) - i
            lines.append(f"+{k} more in the app's bell" if en else f"+{k} bildirim daha, uygulamadaki zilde")
            break
        lines.append(line)
        size += len(line.encode("utf-8", "replace")) + 1
    return {"topic": topic, "title": f"{len(new)} delayed notification(s)" if en else f"Geciken {len(new)} bildirim",
            "message": "\n".join(lines), "priority": max(int(m.get("priority") or 3) for _, m in new), "tags": ["hourglass"]}


class Notifier:
    def __init__(self, S):
        n = S.get("notify") or {}
        self.on = bool(n.get("enabled"))
        self.cats = {"trades": n.get("trades", True), "alerts": n.get("alerts", True), "daily": n.get("daily", True), "money": n.get("money", True),
                     "rules": n.get("rules", True)}  # rules: kural yenileyiciler ve Kurallar menüsü (bot.kurallar)
        self.topic = ""
        if self.on and n.get("topic"):
            try:
                self.topic = vault.unseal(n["topic"]) if vault.is_sealed(n["topic"]) else n["topic"]
            except ValueError as e:
                print("Bildirim konusu çözülemedi:", e)
        tok = ""
        if n.get("token"):
            try:
                tok = vault.unseal(n["token"]) if vault.is_sealed(n["token"]) else ""  # açık metin anahtar kabul edilmez
            except ValueError as e:
                print("ntfy erişim anahtarı çözülemedi:", e)
        tok = tok.strip() if isinstance(tok, str) and re.fullmatch(r"tk_[A-Za-z0-9]{10,64}", tok.strip() if isinstance(tok, str) else "") else ""
        if tok != _TOKEN["app"]:
            _TOKEN["app"], _TOKEN["bad"] = tok, False  # yeni anahtar: önceki ret unutulur
        STAT["acct"] = ("red" if _TOKEN["bad"] else "uygulama") if tok else ("red" if _TOKEN["bad"] else "gizli") if os.environ.get("NTFY_TOKEN") else "yok"
        self.queue = []
        self.en = _LATE["en"] = S.get("lang") == "en"
        try:
            self.daily_hour = min(23, max(0, int(n.get("daily_hour", 21))))
        except (TypeError, ValueError):
            self.daily_hour = 21

    def add(self, cat, title, message, priority=3, tags=None):
        if self.on and self.topic and self.cats.get(cat, True):
            title, message = title.replace("Al-kaç ", ""), message.replace("Al-kaç: ", "").replace("Al-kaç ", "")
            if self.en:
                title, message = to_en(title), to_en(message)
            # Öncelik en az 4: telefon uykudayken (Doze) normal öncelikli bildirimler uygulama açılana kadar
            # bekletilebiliyor; yüksek öncelik anında iletilir. Günlük özet acil değil, normal kalır.
            if cat != "daily":
                priority = max(priority, 4)
            self.queue.append({"topic": self.topic, "title": title, "message": message,
                               "priority": priority, "tags": tags or []})

    def flush(self):
        """Bildirimler arka planda sırayla gönderilir: ntfy yavaşsa bot turu beklemez."""
        if self.queue:
            with _SLOCK:  # kuyruğa ekleme ve "gönderici çalışıyor mu" kontrolü tek adımda (bildirim kuyrukta unutulmasın)
                now = time.time()
                _OUTQ.extend((now, m) for m in self.queue[:15])  # bir turda en fazla 15 bildirim
                del _OUTQ[:-MAXQ]  # ntfy uzun süre yanıt vermezse kuyruk sınırsız büyümesin (en eskiler düşer)
                _start_sender()
        self.queue = []


_OUTQ = []
_SND = {"t": None, "m": None}
_SLOCK = threading.Lock()
_WAKE = threading.Event()  # drain(): bekleyen yeniden denemeler beklemeyi bırakır (oturum kapanıyor)
# Geçici hata / ntfy hız sınırı (429) / sunucu hatasında bildirim atılmaz: bu aralıklarla (~11 dk boyunca) yeniden denenir.
# Eskiden 2 sn arayla iki denemeden sonra siliniyordu: ntfy.sh, GitHub'ın ortak çıkış adresini sınırladığında
# (ücretsiz kullanımda sınır IP başınadır) o anki alım/satım/para bildirimleri telefona hiç gitmiyordu.
RETRY = (2, 20, 60, 120, 240, 240)
MAXQ = 500
MAX_AGE = 900  # sn: kuyrukta bundan uzun beklemiş bildirim gönderilmez
# Gönderim durumu (tutar / konu adı içermez): özetteki "perf.nt" alanına yazılır, uygulama Ayarlar › Bildirimler'de gösterir
STAT = {"ok": 0, "fail": 0, "drop": 0, "err": "", "ok_ts": 0, "fail_ts": 0}


def _err(e):
    code = getattr(e, "code", None)
    return f"HTTP {code}" if isinstance(code, int) else type(e).__name__


_TOKEN = {"bad": False, "app": ""}  # app: uygulamadan girilen anahtar (Ayarlar › Bildirimler, şifreli); gizli ayardan önce gelir


def headers(base=None):
    """ntfy hesabının erişim anahtarı (GitHub gizli ayarı NTFY_TOKEN) varsa gönderim hesapla yapılır: anonim gönderimin
    ortak IP sınırlarına takılmaz. Anahtar reddedilirse (401/403) oturumun geri kalanında anonim gönderilir."""
    h = {"User-Agent": "masal/1.0", **(base or {})}
    tok = _TOKEN["app"] or os.environ.get("NTFY_TOKEN", "").strip()
    if tok and not _TOKEN["bad"]:
        h["Authorization"] = "Bearer " + tok
    return h


def open_url(url, data=None, method="POST", base=None, timeout=10):
    for _ in range(2):
        h = headers(base)
        try:
            return urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=h), timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403) and "Authorization" in h:
                _TOKEN["bad"] = True
                print("ntfy erişim anahtarı reddedildi; anonim gönderime dönüldü")
                continue
            raise


def _post(m):
    open_url("https://ntfy.sh/", json.dumps(m, ensure_ascii=False).encode("utf-8", "replace"), base={"Content-Type": "application/json"}).read()


def _sender(own=True, until=None):
    """own=False: drain() çağıranın iş parçacığında çalışır (oturum kapanıyor; until = en geç bitiş anı)."""
    down = False  # bir bildirim bütün denemelerde gidemediyse sıradakiler uzun beklemez (ntfy dönünce eski bildirim yağmasın)
    while True:
        if own and not down and _LATE["q"] and not _OUTQ and STAT["ok_ts"] >= STAT["fail_ts"]:
            late_send()  # ntfy az önce kabul etti
        with _SLOCK:
            _SND["m"] = None  # önceki bildirim ya gitti ya bekleyenlere geçti
            if until and time.time() > until:  # oturum kapanıyor, süre doldu: kalanlar sonraki oturuma
                while _OUTQ:
                    _late_add(*_OUTQ.pop(0))
            if not _OUTQ:
                if own:
                    _SND["t"] = None  # çıkış kilit altında işaretlenir: bu andan sonra eklenen bildirim yeni gönderici başlatır
                return
            t_add, m = _SND["m"] = _OUTQ.pop(0)
        sent = refused = False
        if time.time() - t_add > MAX_AGE:
            with _SLOCK:
                _late_add(t_add, m)  # çok bekledi: tek başına "alındı" demesi yanıltır, saatiyle birlikte gecikenlerde gider
            continue
        for n, wait in enumerate((0,) + RETRY):  # sıra bozulmaz: bildirim gidene (ya da süre dolana) kadar sıradakiler bekler
            if wait:
                if not own or _WAKE.is_set() or down:
                    if n > 1:
                        break  # oturum kapanıyor / ntfy yanıt vermiyor: yalnız ilk hızlı yeniden deneme, uzun bekleme yok
                    time.sleep(wait)
                else:
                    _WAKE.wait(wait)  # beklerken drain() çağrılırsa hemen son bir kez denenir
            try:
                _post(m)
                sent, down = True, False
                STAT["ok"] += 1
                STAT["ok_ts"] = int(time.time() * 1000)
                break
            except Exception as e:
                STAT["fail"] += 1
                STAT["fail_ts"], STAT["err"] = int(time.time() * 1000), _err(e)
                code = getattr(e, "code", None)
                if isinstance(code, int) and 400 <= code < 500 and code != 429:
                    refused = True
                    break  # ntfy isteği açıkça reddetti (biçim / yetki): yeniden denemek sonucu değiştirmez
        else:
            down = True
        if not sent:
            print("Bildirim gönderilemedi:", STAT["err"], "" if refused else "(sonra yeniden denenecek)")
            if refused:
                STAT["drop"] += 1
            else:
                with _SLOCK:
                    _late_add(t_add, m)


def _start_sender():
    """_SLOCK tutulurken çağrılır."""
    t = _SND["t"]
    if t is None or not t.is_alive():
        _WAKE.clear()
        _SND["t"] = threading.Thread(target=_sender, daemon=True)
        _SND["t"].start()


def drain(timeout=25):
    """Yeniden başlamadan önce bekleyen bildirimler gönderilsin (uzun yeniden deneme beklemeleri kesilir)."""
    _WAKE.set()
    t = _SND["t"]
    if t is not None and t.is_alive():
        t.join(timeout)
    if _OUTQ and not (t is not None and t.is_alive()):
        _sender(own=False, until=time.time() + timeout)


def stat():
    """Gönderim durumunun kopyası (özet için) + kuyrukta bekleyen sayısı."""
    return dict(STAT, q=len(_OUTQ) + len(_LATE["q"]))


HB_ID = "masal-nabiz"
HB_ERR = [""]  # son nabız hatası (özette görünür)


def heartbeat(n, minutes=30):
    """Ölü adam düğmesi: ntfy'da ileri tarihli bir "Bot durdu" mesajı bekletilir.
    Bot çalıştıkça bu mesaj silinip yeniden kurulur; bot durursa süre dolunca telefona düşer."""
    if not n.topic:
        return True
    try:
        open_url(f"https://ntfy.sh/{n.topic}/{HB_ID}", method="DELETE").read()
    except Exception as e:
        # silinemediyse bekleyen eski "Bot durdu" mesajı süresi dolunca düşer (yanlış alarm): hemen yeniden denenir
        print("Nabız silinemedi:", e)
        HB_ERR[0] = f"sil: {e}"[:120]
        return False
    if not (n.on and n.cats.get("alerts", True)):
        return True
    m = {"topic": n.topic, "title": "Bot durdu", "priority": 5, "tags": ["rotating_light"],
         "message": f"Masal botundan {minutes} dakikadır haber alınamadı. Uygulamada 'son tur' birkaç saniye önceyse bot çalışıyordur. "
                    "OKX'teki zarar durdur emirleri (Spot, Global, Atılım, Hisse) çalışmaya devam ediyor.",
         "delay": f"{minutes}m", "sequence_id": HB_ID}
    if n.en:
        m["title"], m["message"] = "Bot stopped", (f"No sign from the Masal bot for {minutes} minutes. If the app shows a last run seconds ago, it is running. "
                                                    "Stop-loss orders on OKX (Spot, Global, Atılım, Stocks) keep working.")
    try:
        open_url("https://ntfy.sh/", json.dumps(m).encode(), base={"Content-Type": "application/json"}).read()
    except Exception as e:
        print("Nabız mesajı kurulamadı:", e)
        HB_ERR[0] = f"kur: {e}"[:120]
        return False
    return True
