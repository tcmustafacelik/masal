"""Telefona bildirim: ntfy.sh üzerinden. Konu adı ayarlarda şifreli saklanır."""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

from . import vault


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
        self.en = S.get("lang") == "en"
        try:
            self.daily_hour = min(23, max(0, int(n.get("daily_hour", 21))))
        except (TypeError, ValueError):
            self.daily_hour = 21

    def add(self, cat, title, message, priority=3, tags=None):
        if self.on and self.topic and self.cats.get(cat, True):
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
_SND = {"t": None}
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
    open_url("https://ntfy.sh/", json.dumps(m).encode(), base={"Content-Type": "application/json"}).read()


def _sender(own=True, until=None):
    """own=False: drain() çağıranın iş parçacığında çalışır (oturum kapanıyor; until = en geç bitiş anı)."""
    down = False  # bir bildirim bütün denemelerde gidemediyse sıradakiler uzun beklemez (ntfy dönünce eski bildirim yağmasın)
    while True:
        with _SLOCK:
            if not _OUTQ or (until and time.time() > until):
                if own:
                    _SND["t"] = None  # çıkış kilit altında işaretlenir: bu andan sonra eklenen bildirim yeni gönderici başlatır
                return
            t_add, m = _OUTQ.pop(0)
        sent = False
        if time.time() - t_add > MAX_AGE:
            STAT["drop"] += 1  # çok bekledi: saatler sonra "alındı" bildirimi yanıltır (uygulamadaki zil listesinde zaten var)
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
                    break  # ntfy isteği açıkça reddetti (biçim / yetki): yeniden denemek sonucu değiştirmez
        else:
            down = True
        if not sent:
            STAT["drop"] += 1
            print("Bildirim gönderilemedi:", STAT["err"])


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
    return dict(STAT, q=len(_OUTQ))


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
                    "OKX'teki zarar durdur emirleri (Spot, Global, Futures) çalışmaya devam ediyor.",
         "delay": f"{minutes}m", "sequence_id": HB_ID}
    if n.en:
        m["title"], m["message"] = "Bot stopped", (f"No sign from the Masal bot for {minutes} minutes. If the app shows a last run seconds ago, it is running. "
                                                    "Stop-loss orders on OKX (Spot, Global, Futures) keep working.")
    try:
        open_url("https://ntfy.sh/", json.dumps(m).encode(), base={"Content-Type": "application/json"}).read()
    except Exception as e:
        print("Nabız mesajı kurulamadı:", e)
        HB_ERR[0] = f"kur: {e}"[:120]
        return False
    return True
