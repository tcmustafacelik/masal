"""Kesintisiz çalışma: bot GitHub'da yaklaşık 50 dakika boyunca saniyede bir (STEP) tur atar.

Her turda:
  * uygulamadan kaydedilen son ayarları GitHub'dan çeker (arka planda; ayar birkaç saniyede uygulanır),
  * botun normal turunu çalıştırır (borsadaki korumalar, para hareketleri, bildirimler, mumlar),
  * önemli bir değişiklik olduysa ya da 10 sn (HEARTBEAT) geçtiyse kayıtları "data" dalına yazar.
Süre dolunca iş akışı bir sonraki oturumu kendisi başlatır.
"""
import json
import os
import shutil
import subprocess
import threading
import time
import traceback

from . import run

DURATION = int(os.environ.get("LOOP_MIN", "50")) * 60
STEP = int(os.environ.get("LOOP_STEP", "1"))  # tur aralığı (sn): fiyat ve emir kontrolü saniyede bir
HEARTBEAT = 10  # sn: fiyatla değişen kâr/zarar en geç bu sürede ekrana gider (işlem olunca hemen gönderilir)


def sh(*args, cwd=None, timeout=None):
    """timeout: ağa çıkan git komutları (fetch/push) takılırsa iş parçacığı sonsuza kadar beklemesin."""
    try:
        return subprocess.run(args, capture_output=True, text=True, cwd=cwd, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "zaman aşımı")


def code_rev(ref):
    """Bot kodu ve iş akışı dosyasının sürümü; ikisinden biri değişince oturum yenilenir."""
    a = sh("git", "rev-parse", f"{ref}:bot").stdout.strip()
    b = sh("git", "rev-parse", f"{ref}:.github/workflows/bot.yml").stdout.strip()
    return a + b


_FETCH = {"t": None, "ok": False, "sha": "", "rev": None, "applied": None}


def _fetch_main():
    """Arka plan: ana dalı çeker ve gelen sürümü (commit) bir kez çözer. Tur boyunca "FETCH_HEAD" adı değil bu sabit
    sürüm kullanılır; bir sonraki çekim FETCH_HEAD'i değiştirse de yarısı eski yarısı yeni dosya alınmaz."""
    ok = sh("git", "fetch", "-q", "--depth", "1", "origin", "main", timeout=45).returncode == 0
    sha = sh("git", "rev-parse", "FETCH_HEAD").stdout.strip() if ok else ""
    if ok and sha and sha != _FETCH["sha"]:
        _FETCH["rev"] = code_rev(sha)  # yalnız sürüm değişince hesaplanır
    _FETCH["sha"] = sha or _FETCH["sha"]
    _FETCH["ok"] = bool(ok and sha)


def refresh_settings():
    """Son ayarları çeker; ana daldaki bot kodunun sürümünü ve o sürümün commit kimliğini döndürür: (rev, sha).
    git fetch (0,5-1 sn) arka planda yürür: tur onu beklemez, biten çekimin sonucu bir sonraki turda uygulanır.
    Ana dal değişmediyse (çoğu tur) hiçbir git komutu çalıştırılmaz."""
    rev = sha = None
    th = _FETCH["t"]
    if th is not None and not th.is_alive():
        if _FETCH["ok"]:
            sha = _FETCH["sha"]
            if sha != _FETCH["applied"]:
                ok = sh("git", "checkout", sha, "--", "docs/ayarlar.json").returncode == 0
                sh("git", "reset", "-q", "docs/ayarlar.json")
                if ok:
                    _FETCH["applied"] = sha
            rev = _FETCH["rev"]
        _FETCH["t"] = None
    if _FETCH["t"] is None:
        _FETCH["t"] = threading.Thread(target=_fetch_main, daemon=True)
        _FETCH["t"].start()
    return rev, sha


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def custom_backtest():
    """Uygulamadan istenen "bu ayarlarla test et" isteği varsa çalıştırır."""
    # İstek, ayarlarla birlikte şifreli kutuda durur: dosyanın düz hâlinde görünmez (eskiden düz dosyaya bakıldığı için
    # uygulamadaki "Bu ayarlarla test et" hiç başlamıyor, ekranda "Test çalışıyor…" kalıyordu). Tur zaten ayarları
    # açıp okuduğu için (settings.load) onun açtığı kopya kullanılır; dosya yeniden okunup çözülmez.
    from . import settings
    req = (settings._GOOD.get("d") or {}).get("test_req")
    req = req if isinstance(req, dict) else {}
    bt = read_json("docs/data/backtest.json")
    done = ((bt.get("custom") or {}).get("ts"), (bt.get("lev") or {}).get("ts"))  # Spot isteği / Futures kural testi
    if req.get("ts") and req.get("ts") not in done and req.get("ts") != getattr(custom_backtest, "started", None):
        if start_bt("--custom"):
            custom_backtest.started = req["ts"]
            print("İstenen geçmiş test arka planda başladı")
    return False


def notifier():
    from . import settings
    from .notify import Notifier
    return Notifier(settings.load())


def recovery_note():
    """Bot bir süre çalışmadıysa yeniden başladığını bildirir."""
    upd = read_json("docs/data/summary.json").get("updated") or 0
    gap = (time.time() * 1000 - upd) / 60000
    if upd and gap > 5:
        n = notifier()
        n.add("alerts", "Bot yeniden çalışıyor", f"Bot {gap:.0f} dakika sessiz kaldıktan sonra yeniden başladı.", 4,
              ["white_check_mark"])
        n.flush()


def version_note():
    """Yeni bot sürümünün ilk açılışında telefona bir deneme bildirimi gider (bildirim kanalı uçtan uca sınanır).
    Günlüğe yalnız durum yazılır (kanal adı yazılmaz)."""
    from . import report
    if read_json("docs/data/summary.json").get("bot_ver") in (None, report.BOT_VER):
        return
    n = notifier()
    print(f"Bildirim ayarı: {'açık' if n.on else 'KAPALI'} · kanal {'var' if n.topic else 'YOK'} · "
          + " ".join(f"{k}={'açık' if v else 'kapalı'}" for k, v in n.cats.items()))
    if not (n.on and n.topic):
        return
    m = {"topic": n.topic, "title": "Masal bildirim denemesi", "priority": 4, "tags": ["white_check_mark"],
         "message": f"Bot {report.BOT_VER} sürümüne geçti. Bu mesaj telefonuna geldiyse alım, satım ve para "
                    "bildirimleri de gelir. Global spot alım-satımları artık bildiriliyor."}
    try:
        import json as _j
        import urllib.request
        with urllib.request.urlopen(urllib.request.Request(
                "https://ntfy.sh/", data=_j.dumps(m).encode(), method="POST",
                headers={"Content-Type": "application/json", "User-Agent": "masal/1.0"}), timeout=15) as r:
            print("Deneme bildirimi ntfy'a ulaştı: HTTP", r.status)
    except Exception as e:
        print("Deneme bildirimi gönderilemedi:", e)


_PUSH = {"t": None, "ok": True, "fail": 0.0}


def _push_dir(d, token, repo, tries=3, timeout=90):
    """Arka plandaki gönderim tek kez ve kısa süre sınırıyla denenir (tries=1): takılan bir gönderim aynı eski kopyayı
    dakikalarca yeniden denemez; ana döngü birkaç saniye sonra güncel kayıtla yenisini başlatır.
    Oturum sonu / yeniden başlama öncesi son gönderim (bekleyerek) 3 kez denenir."""
    ok, r = False, None
    try:
        sh("git", "init", "-q", "-b", "data", cwd=d)
        sh("git", "add", "-A", cwd=d)
        sh("git", "-c", "user.name=masal-bot", "-c", "user.email=masal-bot@users.noreply.github.com",
           "commit", "-qm", "Bot turu " + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), cwd=d)
        for i in range(tries):
            r = sh("git", "push", "-q", "-f", f"https://x-access-token:{token}@github.com/{repo}.git", "data", cwd=d, timeout=timeout)
            if r.returncode == 0:
                ok = True
                break
            if i + 1 < tries:
                time.sleep(3)
        if not ok:
            _PUSH["fail"] = time.time()
            print("Kayıt gönderilemedi:", ((r.stderr if r else "") or "")[-300:].replace(token, "***"))
    except Exception as e:  # iş parçacığı sessizce ölmesin: başarısız sayılır, ana döngü yeniden gönderir
        _PUSH["fail"] = time.time()
        print("Kayıt gönderilemedi:", str(e)[:200].replace(token, "***"))
    finally:
        shutil.rmtree(d, ignore_errors=True)
        _PUSH["ok"] = ok


def push_data(wait=False):
    """Kayıtların o anki kopyası alınır, gönderim arka planda yapılır (tur 1-2 sn beklemesin).
    Önceki gönderim sürüyorsa bu tur atlanır, bir sonraki turda yeniden denenir."""
    token, repo = os.environ.get("GH_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        return False
    th = _PUSH["t"]
    if th is not None and th.is_alive():
        if not wait:
            return False
        th.join()
    if not wait and time.time() - _PUSH["fail"] < 5:
        return False  # az önce başarısız oldu: her turda değil, 5 sn arayla yeniden denenir
    d = f"/tmp/masal-data-{time.time_ns()}"
    os.makedirs(d + "/docs")
    shutil.copytree("docs/data", d + "/docs/data", ignore=shutil.ignore_patterns("*.tmp"))
    if wait:
        _push_dir(d, token, repo)
        return _PUSH["ok"]
    _PUSH["t"] = threading.Thread(target=_push_dir, args=(d, token, repo, 1, 30), daemon=True)
    _PUSH["t"].start()
    return True


BT = None  # arka planda çalışan geçmiş test (bot turlarını bekletmesin)


def start_bt(*args):
    global BT
    if BT is None or BT.poll() is not None:
        BT = subprocess.Popen(["python", "-m", "bot.backtest", "30", *args])
        return True
    return False


def bt_finished():
    """Arka plandaki test bittiyse True döner (sonuç hemen kaydedilsin diye)."""
    global BT
    if BT is not None and BT.poll() is not None:
        BT = None
        return True
    return False


def weekly_backtest():
    try:
        g = json.load(open("docs/data/backtest.json", encoding="utf-8")).get("generated", 0)
    except Exception:
        g = 0
    if time.time() * 1000 - g > 7 * 86400 * 1000:
        print("Haftalık geçmiş test arka planda başladı")
        start_bt()


def flush_desks():
    """Yeniden başlamadan / oturum bitmeden önce: aktarım işleri ve gerçek masaların son hâli kayda yazılır."""
    try:
        from . import dust, kaldirac_gercek, transfer
        transfer.quiesce()
        dust.quiesce()
        a = kaldirac_gercek.quiesce()
        st = run.load_state()
        if st.get("xfer") is not None:
            q = transfer._NoteQ()
            transfer._merge_jobs(st["xfer"], q)
        if a is not None:
            st["levr"] = a
        run.save_state(st)
        if st.get("xfer") is not None and q.items:
            n = notifier()
            for a, k in q.items:
                n.add(*a, **k)
            n.flush()
    except Exception as e:
        print("Masalar kaydedilemedi:", e)
    try:
        from .notify import drain
        drain()
    except Exception as e:
        print("Bildirimler gönderilemedi:", e)


def resume_desks():
    try:
        from . import kaldirac_gercek
        kaldirac_gercek.resume()
    except Exception as e:
        print("Masalar devam ettirilemedi:", e)


_HB = {"ok": True, "busy": False, "last": 0, "fail": 0}  # nabız durumu (uygulamada görünür)


def main():
    from .notify import heartbeat
    start, last_sig, last_push, n, errors, last_hb = float(os.environ.get("MASAL_T0") or time.time()), None, 0, 0, 0, 0
    start_rev = os.environ.get("MASAL_REV") or code_rev("HEAD")
    try:
        recovery_note()
    except Exception as e:
        print("Yeniden başlama notu gönderilemedi:", e)
    try:
        version_note()
    except Exception as e:
        print("Deneme bildirimi hazırlanamadı:", e)
    weekly_backtest()
    while time.time() - start < DURATION:
        t0 = time.time()
        n += 1
        try:
            rev, sha = refresh_settings()
            if rev and sha and start_rev and rev != start_rev:
                wf = lambda r: sh("git", "rev-parse", f"{r}:.github/workflows/bot.yml").stdout.strip()
                if wf(sha) != wf("HEAD"):
                    print("İş akışı güncellendi; oturum yenisiyle değiştiriliyor.")
                    break
                # yalnız bot kodu değişti: aynı oturumda birkaç saniyede yeniden başla (yeni oturumu 1 dk beklemeden)
                import sys
                good = os.environ.get("MASAL_SHA") or "HEAD"  # şu an çalışan (açılabildiği bilinen) kodun sürümü
                ok = sh("git", "checkout", sha, "--", "bot").returncode == 0
                sh("git", "reset", "-q", "bot")
                # yeni kod açılabiliyor mu? açılamıyorsa eski kodla devam (bozuk gönderim botu kilitlemesin)
                if ok and sh(sys.executable, "-c", "import bot.loop, bot.run, bot.transfer, bot.dust, bot.money, bot.kaldirac, bot.kaldirac_gercek, bot.gspot", timeout=120).returncode == 0:
                    try:
                        flush_desks()
                        push_data(wait=True)
                        os.environ["MASAL_T0"], os.environ["MASAL_REV"], os.environ["MASAL_SHA"] = str(start), rev, sha
                        print("Bot kodu güncellendi; aynı oturumda yeniden başlatılıyor.", flush=True)
                        os.execv(sys.executable, [sys.executable, "-m", "bot.loop"])
                    except Exception:
                        if good == "HEAD":
                            os.environ.pop("MASAL_SHA", None)
                        else:
                            os.environ["MASAL_SHA"] = good
                        sh("git", "checkout", good, "--", "bot")  # yeniden başlanamadı: diskteki kod da çalışan sürüme dönsün
                        sh("git", "reset", "-q", "bot")
                        resume_desks()
                        raise
                else:
                    # diskte, çalışan sürüm geri yüklenir (ilk indirilen HEAD değil: oturum içinde daha önce güncellenmiş olabilir)
                    sh("git", "checkout", good, "--", "bot")
                    sh("git", "reset", "-q", "bot")
                    print("Yeni bot kodu açılamadı; eski kodla devam ediliyor.")
                    start_rev = rev
            # nabız 20 dk'da bir; bot 30 dk susarsa telefona uyarı düşer. ntfy.sh ücretsiz kullanımda IP başına günlük
            # mesaj sınırı var (3 dk'lık nabız günde ~960 istekle sınırı doldurup 429 alıyordu; gerçek bildirimler de
            # gidemiyordu). Yanıt alınamazsa 1 dk sonra yeniden denenir.
            if time.time() - last_hb > (20 * 60 if _HB["ok"] else 60) and not _HB["busy"]:
                hb_n = notifier()  # ayarlar ana turda okunur (arka planda okunursa config tur ortasında değişebilirdi)

                def _hb(n_=hb_n):
                    try:
                        _HB["ok"] = bool(heartbeat(n_))
                    except Exception as e:
                        _HB["ok"] = False
                        print("Nabız kurulamadı:", e)
                    if _HB["ok"]:
                        _HB["last"] = int(time.time() * 1000)
                    else:
                        _HB["fail"] += 1
                    from .notify import HB_ERR
                    run.PERF["hb"] = {"last": _HB["last"], "fail": _HB["fail"], "ok": _HB["ok"], "err": "" if _HB["ok"] else HB_ERR[0]}
                    _HB["busy"] = False
                _HB["busy"] = True
                threading.Thread(target=_hb, daemon=True).start()  # ntfy yavaşsa tur beklemesin
                last_hb = time.time()
            custom_backtest()
            if bt_finished():
                last_sig = None  # test sonucunu hemen kaydet
            sig = run.main()
            errors = 0
            if not _PUSH["ok"]:  # arka plandaki son gönderim başarısızsa yeniden gönder
                last_sig, _PUSH["ok"] = None, True
            if sig != last_sig or time.time() - last_push >= HEARTBEAT:
                if push_data():
                    last_sig, last_push = sig, time.time()
        except Exception:
            errors += 1
            traceback.print_exc()
            if errors >= 5:
                flush_desks()
                push_data(wait=True)  # bitmeden önce son kayıt mutlaka gönderilsin
                raise  # üst üste hata: oturum biter, bir dakika sonra yenisi başlar
        took = time.time() - t0
        run.PERF["turn"] = round(took, 2)
        if took > STEP:
            print(f"Uzun tur: {took:.1f} sn")
        time.sleep(max(0.2, STEP - took))
    flush_desks()
    push_data(wait=True)
    print(f"Oturum bitti: {n} tur.")


class _Mask:
    """Depo herkese açık, GitHub Actions günlüğü de herkese açık: ekrana yazılan tutarlar (USDT, TL, coin miktarı) gizlenir.
    Ayrıntı uygulamada şifreli kayıtta durur; günlükte yalnız ne olduğu görünür."""
    import re as _re
    NUM = _re.compile(r"[+\-−]?[$€₺]\s?\d[\d.,]*|[+\-−]?\d[\d.,]*\s?(?:[$€₺]|(?:USDT|USDC|USD|TL|TRY|EUR|[A-Z]{2,10})\b)")

    def __init__(self, out):
        self.out = out

    def write(self, s):
        return self.out.write(self.NUM.sub(lambda m: "•••" + ("" if m.group(0)[-1].isdigit() else " " + m.group(0).split()[-1].lstrip("0123456789.,+-−$€₺")), s))

    def __getattr__(self, k):
        return getattr(self.out, k)


if __name__ == "__main__":
    import sys
    sys.stdout, sys.stderr = _Mask(sys.stdout), _Mask(sys.stderr)
    main()
