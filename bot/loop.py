"""Kesintisiz çalışma: bot GitHub'da yaklaşık 50 dakika boyunca saniyede bir (STEP) tur atar.

Her turda:
  * uygulamadan kaydedilen son ayarları GitHub'dan çeker (arka planda; ayar birkaç saniyede uygulanır),
  * botun normal turunu çalıştırır (borsadaki korumalar, para hareketleri, bildirimler, mumlar),
  * önemli bir değişiklik olduysa ya da 10 sn (HEARTBEAT) geçtiyse kayıtları "data" dalına yazar.
Süre dolunca iş akışı bir sonraki oturumu kendisi başlatır.
"""
import json
import os
import re
import shutil
import subprocess
import threading
import time
import traceback

from . import run

DURATION = int(os.environ.get("LOOP_MIN", "50")) * 60
STEP = float(os.environ.get("LOOP_STEP", "0.5"))  # tur aralığı (sn): fiyat ve emir kontrolü yarım saniyede bir (tur ≈ 0,15 sn sürüyor)
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
HEARTBEAT = 5  # sn: fiyatla değişen kâr/zarar en geç bu sürede ekrana gider (işlem olunca hemen gönderilir)


def sh(*args, cwd=None, timeout=None, env=None):
    """timeout: ağa çıkan git komutları (fetch/push) takılırsa iş parçacığı sonsuza kadar beklemesin."""
    try:
        return subprocess.run(args, capture_output=True, text=True, cwd=cwd, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "zaman aşımı")


def code_rev(ref):
    """Bot kodu ve iş akışı dosyasının sürümü; ikisinden biri değişince oturum yenilenir."""
    a = sh("git", "rev-parse", f"{ref}:bot").stdout.strip()
    b = sh("git", "rev-parse", f"{ref}:.github/workflows/bot.yml").stdout.strip()
    return a + b


_FETCH = {"t": None, "ok": False, "sha": "", "rev": None, "applied": None, "ayar": ""}

_AYAR_RE = re.compile(r"^[\w-]+/[\w.-]+$")


def ayar_deposu(ref=None):
    """1.164.0: ayarlar ayrı bir depoda tutulabilir (docs/ayar_deposu.json → {"repo": "sahip/ad"}); böylece telefondaki
    GitHub anahtarı yalnız o depoya yetkili olur ve bot kodunu değiştiremez. Boşsa (varsayılan) ana depodaki dosya kullanılır.
    ref verilirse o sürümdeki işaret okunur, verilmezse çalışma kopyasındaki."""
    try:
        if ref:
            r = sh("git", "show", f"{ref}:docs/ayar_deposu.json")
            j = json.loads(r.stdout) if r.returncode == 0 else {}
        else:
            j = read_json(os.path.join(ROOT, "docs", "ayar_deposu.json"))
        repo = str(j.get("repo") or "").strip()
    except Exception:
        return ""
    return repo if _AYAR_RE.match(repo) else ""


def _fetch_ayar(repo):
    """Ayar deposunun ana dalını çeker; o depodaki ayar dosyasının içerik kimliğini döndürür (olmazsa "")."""
    if sh("git", "fetch", "-q", "--depth", "1", f"https://github.com/{repo}.git", "+main:refs/masal/ayar",
          timeout=45).returncode != 0:
        return ""
    return sh("git", "rev-parse", "refs/masal/ayar:docs/ayarlar.json").stdout.strip()


def _write_ayar():
    """Ayar deposundan çekilen dosyayı botun okuduğu yere yazar (yarım dosya kalmasın diye önce geçici dosyaya)."""
    r = sh("git", "show", "refs/masal/ayar:docs/ayarlar.json")
    if r.returncode != 0 or not r.stdout.strip():
        return False
    json.loads(r.stdout)  # bozuk içerik yazılmaz
    path = os.path.join(ROOT, "docs", "ayarlar.json")
    with open(path + ".yeni", "w", encoding="utf-8") as f:
        f.write(r.stdout)
    os.replace(path + ".yeni", path)
    return True


def ayar_ilk():
    """Oturum başında: ayarlar ayrı depodaysa en güncelini bekleyerek çek. Çekilemezse bot eski (ana depodaki) ayarlarla
    çalışmasın diye durur; iş akışı birkaç dakika sonra yeniden dener."""
    repo = ayar_deposu()
    if not repo:
        return
    for i in range(4):
        blob = _fetch_ayar(repo)
        if blob:
            try:
                if _write_ayar():
                    _FETCH["ayar"] = blob
                    print("Ayarlar ayrı depodan alındı.")
                    return
            except Exception as e:
                print("Ayar deposundaki dosya okunamadı:", e)
        time.sleep(5 * (i + 1))
    raise RuntimeError("Ayar deposuna ulaşılamadı; bot eski ayarlarla çalışmaz")


def _fetch_main():
    """Arka plan: ana dalı çeker ve gelen sürümü (commit) bir kez çözer. Tur boyunca "FETCH_HEAD" adı değil bu sabit
    sürüm kullanılır; bir sonraki çekim FETCH_HEAD'i değiştirse de yarısı eski yarısı yeni dosya alınmaz."""
    ok = sh("git", "fetch", "-q", "--depth", "1", "origin", "main", timeout=45).returncode == 0
    sha = sh("git", "rev-parse", "FETCH_HEAD").stdout.strip() if ok else ""
    if ok and sha and sha != _FETCH["sha"]:
        _FETCH["rev"] = code_rev(sha)  # yalnız sürüm değişince hesaplanır
    _FETCH["sha"] = sha or _FETCH["sha"]
    _FETCH["ok"] = bool(ok and sha)
    # ayarlar ayrı depodaysa onu da çek (çekilemezse son uygulanan ayarlar kalır)
    repo = ayar_deposu(_FETCH["sha"]) if _FETCH["sha"] else ""
    _FETCH["repo"] = repo
    _FETCH["blob"] = _fetch_ayar(repo) if repo else ""


def refresh_settings():
    """Son ayarları çeker; ana daldaki bot kodunun sürümünü ve o sürümün commit kimliğini döndürür: (rev, sha).
    git fetch (0,5-1 sn) arka planda yürür: tur onu beklemez, biten çekimin sonucu bir sonraki turda uygulanır.
    Ana dal değişmediyse (çoğu tur) hiçbir git komutu çalıştırılmaz."""
    rev = sha = None
    th = _FETCH["t"]
    if th is not None and not th.is_alive():
        if _FETCH["ok"]:
            sha = _FETCH["sha"]
            if _FETCH.get("repo"):
                blob = _FETCH.get("blob")
                if blob and blob != _FETCH["ayar"]:
                    try:
                        if _write_ayar():
                            _FETCH["ayar"] = blob
                    except Exception as e:
                        print("Ayar deposundaki dosya okunamadı:", e)
                _FETCH["applied"] = None  # ayrı depo kullanıldıkça ana daldaki ayar dosyası uygulanmaz
            elif sha != _FETCH["applied"]:
                ok = sh("git", "checkout", sha, "--", "docs/ayarlar.json").returncode == 0
                sh("git", "reset", "-q", "docs/ayarlar.json")
                if ok:
                    _FETCH["applied"] = sha
                    _FETCH["ayar"] = ""
            rev = _FETCH["rev"]
        _FETCH["t"] = None
    if _FETCH["t"] is None and time.time() - _FETCH.get("at", 0) >= 3:  # en çok 3 sn'de bir (ayar yine birkaç sn'de gelir)
        _FETCH["at"] = time.time()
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
    if not req.get("ts"):
        return False  # istek yok: test dosyası her turda okunmaz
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
    n = notifier()
    # her oturum başında (yalnız açık/kapalı durumu): "bildirim gelmiyor" denince ayar mı kapalı, kanal mı yok günlükten görülür
    print(f"Bildirim ayarı: {'açık' if n.on else 'KAPALI'} · kanal {'var' if n.topic else 'YOK'} · ntfy hesabı {'var' if os.environ.get('NTFY_TOKEN') else 'yok'} · "
          + " ".join(f"{k}={'açık' if v else 'kapalı'}" for k, v in n.cats.items()))
    if read_json("docs/data/summary.json").get("bot_ver") in (None, report.BOT_VER):
        return
    if not (n.on and n.topic):
        return
    m = {"topic": n.topic, "title": "Masal bildirim denemesi", "priority": 4, "tags": ["white_check_mark"],
         "message": f"Bot {report.BOT_VER} sürümüne geçti. Bu mesaj telefonuna geldiyse alım, satım ve para "
                    "bildirimleri de gelir. Hisse işlemleri 'Hisse · Aç/Kapat' başlığıyla gelir."}
    try:
        import json as _j
        from .notify import open_url
        with open_url("https://ntfy.sh/", _j.dumps(m).encode(), base={"Content-Type": "application/json"}, timeout=15) as r:
            print("Deneme bildirimi ntfy'a ulaştı: HTTP", r.status)
    except Exception as e:
        print("Deneme bildirimi gönderilemedi:", e)


_PUSH = {"t": None, "ok": True, "fail": 0.0}


def _push_cmd(repo):
    """Kayıt dalına gönderim. Anahtar adresin içinde durmaz: git, ortamdaki GH_TOKEN'ı credential helper ile okur
    (süreç listesinde ve hata metninde URL olarak görünmez)."""
    helper = 'credential.helper=!f() { echo "username=x-access-token"; echo "password=$GH_TOKEN"; }; f'
    return ["git", "-c", "credential.helper=", "-c", helper,
            "push", "-q", "-f", f"https://github.com/{repo}.git", "data"]


SON_PUSH = 120  # sn: oturum sonundaki son gönderim bu kadar ısrar eder. Daha uzunu, borsada stopu olmayan Simya'yı bekçisiz bırakır


def _push_dir(d, token, repo, tries=3, timeout=90, sure=0):
    """Arka plandaki gönderim tek kez ve kısa süre sınırıyla denenir (tries=1): takılan bir gönderim aynı eski kopyayı
    dakikalarca yeniden denemez; ana döngü birkaç saniye sonra güncel kayıtla yenisini başlatır.
    Yeniden başlama öncesi gönderim (bekleyerek) 3 kez denenir; kayıt diskte de durur. sure: oturum sonu. Sıradaki oturum başka
    makinede yalnız GitHub'daki kaydı görür: GitHub birkaç dakika hata verirse son alım / satım kayıttan düşmesin diye bu
    süre dolana kadar denenir."""
    ok, r = False, None
    env = os.environ.copy()
    env["GH_TOKEN"] = token
    env["GIT_TERMINAL_PROMPT"] = "0"  # helper çalışmazsa parola sormadan başarısız olsun
    try:
        sh("git", "init", "-q", "-b", "data", cwd=d)
        sh("git", "add", "-A", cwd=d)
        sh("git", "-c", "user.name=masal-bot", "-c", "user.email=masal-bot@users.noreply.github.com",
           "commit", "-qm", "Bot turu " + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), cwd=d)
        t0, i = time.monotonic(), 0
        while True:
            kalan = sure - (time.monotonic() - t0)
            r = sh(*_push_cmd(repo), cwd=d, timeout=max(5, min(45, kalan)) if sure else timeout, env=env)
            i += 1
            ok = r.returncode == 0
            if ok or (i >= tries and sure - (time.monotonic() - t0) <= 8):
                break
            time.sleep(min(3 * i, 15) if sure else 3)
        if ok and i > 3:
            print(f"Son kayıt {i}. denemede gönderildi")
        if not ok:
            _PUSH["fail"] = time.time()
            print("Kayıt gönderilemedi:", ((r.stderr if r else "") or "")[-300:].replace(token, "***"))
    except Exception as e:  # iş parçacığı sessizce ölmesin: başarısız sayılır, ana döngü yeniden gönderir
        _PUSH["fail"] = time.time()
        print("Kayıt gönderilemedi:", str(e)[:200].replace(token, "***"))
    finally:
        shutil.rmtree(d, ignore_errors=True)
        _PUSH["ok"] = ok


def push_data(wait=False, sure=0):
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
        _push_dir(d, token, repo, sure=sure)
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
        d = json.load(open("docs/data/backtest.json", encoding="utf-8"))
        # trend avcısının testi hiç yapılmadıysa (yeni sürüm) haftayı beklemeden bir kez çalıştırılır
        g = d.get("generated", 0) if isinstance(d.get("avci"), dict) else 0
    except Exception:
        g = 0
    if time.time() * 1000 - g > 7 * 86400 * 1000:
        print("Haftalık geçmiş test arka planda başladı")
        start_bt()


def flush_desks():
    """Yeniden başlamadan / oturum bitmeden önce: aktarım işleri ve gerçek masaların son hâli kayda yazılır."""
    try:
        from . import atilim, dust, kaldirac_gercek, meme_gercek, transfer
        transfer.quiesce()
        dust.quiesce()
        a, b = kaldirac_gercek.quiesce(), meme_gercek.quiesce()
        d = atilim.quiesce()  # Futures'tan sonra: kilit ortak
        st = run.load_state()
        if st.get("xfer") is not None:
            q = transfer._NoteQ()
            transfer._merge_jobs(st["xfer"], q)
        if a is not None:
            st["levr"] = a
        if b is not None:
            st["memer"] = b
        st.update({k: v for k, v in d.items() if v is not None})
        run.save_state(st)
        if st.get("xfer") is not None and q.items:
            n = notifier()
            for a, k in q.items:
                n.add(*a, **k)
            n.flush()
    except Exception as e:
        print("Masalar kaydedilemedi:", e)
    try:
        from . import notify
        notify.drain()
        st, late = run.load_state(), notify.late_dump(son=True)
        if late != st.get("ntfy"):  # son anda gidemeyenler de sonraki oturuma geçsin
            st.pop("ntfy", None)
            if late:
                st["ntfy"] = late
            run.save_state(st)
    except Exception as e:
        print("Bildirimler gönderilemedi:", e)


def resume_desks():
    try:
        from . import atilim, kaldirac_gercek, meme_gercek
        atilim.resume()
        kaldirac_gercek.resume()
        meme_gercek.resume()
    except Exception as e:
        print("Masalar devam ettirilemedi:", e)


NEXT_LEAD = 75  # sn: sıradaki oturum bu kadar önce istenir; bu oturum biter bitmez başlar (değişimdeki boşluk kısalır)


_NEXT = {"ok": False}  # sıradaki oturum bu iş akışıyla istendi mi (iş akışının son adımına bildirilir)


def _mark_next(on):
    """İş akışının son adımı yalnız bu işaret varsa yeniden istemez. İş akışı dosyası değiştiyse işaret konmaz: sırada bekleyen
    oturum eski tanımla başlayacağı için yenisi istenir."""
    p = os.path.join(os.environ.get("RUNNER_TEMP") or "/tmp", "masal_sira")
    try:
        if on:
            open(p, "w").close()
        elif os.path.exists(p):
            os.remove(p)
    except OSError as e:
        print("Sıra işareti yazılamadı:", type(e).__name__)


def ask_next():
    """1.208.0: sıradaki oturum bitişten önce istenir. Aynı anda iki bot çalışmaz: iş akışındaki "concurrency" yenisini bu
    oturum kapanana kadar bekletir. İstek gitmezse iş akışının son adımı eskisi gibi kendisi ister."""
    token, repo = os.environ.get("GH_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        return False
    import urllib.request
    try:
        urllib.request.urlopen(urllib.request.Request(
            f"https://api.github.com/repos/{repo}/actions/workflows/bot.yml/dispatches", method="POST",
            data=b'{"ref":"main"}',
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "masal/1.0"}),
            timeout=15).close()
        print("Sıradaki oturum önceden istendi")
        _NEXT["ok"] = True
        return True
    except Exception as e:
        print("Sıradaki oturum önceden istenemedi:", type(e).__name__)
        return False


_HB = {"ok": True, "busy": False, "last": 0, "fail": 0, "streak": 0, "rel": 0}  # nabız durumu (uygulamada görünür)


def main():
    from . import nabiz
    from .notify import heartbeat
    hb0 = (read_json("docs/data/summary.json").get("perf") or {}).get("hb") or {}
    _HB["last"], _HB["rel"] = int(hb0.get("last") or 0), int(hb0.get("rel") or 0)  # önceki oturumun son nabzı: uyarının düşeceği an
    start, last_sig, last_push, n, errors, last_hb = float(os.environ.get("MASAL_T0") or time.time()), None, 0, 0, 0, 0
    start_rev = os.environ.get("MASAL_REV") or code_rev("HEAD")
    try:
        # 1.185.1: kod güncellemesinde süreç yenilenir; eski sürecin yarım kalan yenileyici taraması sahipsiz sürer, sonucunu
        # kimse okumaz ve bota işlemci yükü olur. Yeni süreç henüz tarama başlatmadan önce bunlar kapatılır.
        subprocess.run(["pkill", "-f", r"bot\.(kural_yen|hisse_sec|global_yen|spot_yen) tarama"], timeout=10,
                       capture_output=True)
    except Exception as e:
        print("Eski taramalar kapatılamadı:", e)
    try:
        from . import notify
        notify.late_load(run.load_state().get("ntfy"))
    except Exception as e:
        print("Bekleyen bildirimler okunamadı:", e)
    try:
        recovery_note()
    except Exception as e:
        print("Yeniden başlama notu gönderilemedi:", e)
    try:
        version_note()
    except Exception as e:
        print("Deneme bildirimi hazırlanamadı:", e)
    ayar_ilk()
    weekly_backtest()
    asked = False
    wf_new = False
    _mark_next(False)
    while time.time() - start < DURATION:
        t0 = time.time()
        if not asked and t0 - start >= DURATION - NEXT_LEAD:
            asked = True
            threading.Thread(target=ask_next, daemon=True).start()  # tur beklemesin
        n += 1
        try:
            rev, sha = refresh_settings()
            if rev and sha and start_rev and rev != start_rev:
                wf = lambda r: sh("git", "rev-parse", f"{r}:.github/workflows/bot.yml").stdout.strip()
                if wf(sha) != wf("HEAD"):
                    print("İş akışı güncellendi; oturum yenisiyle değiştiriliyor.")
                    wf_new = True
                    break
                # yalnız bot kodu değişti: aynı oturumda birkaç saniyede yeniden başla (yeni oturumu 1 dk beklemeden)
                import sys
                good = os.environ.get("MASAL_SHA") or "HEAD"  # şu an çalışan (açılabildiği bilinen) kodun sürümü
                ok = sh("git", "checkout", sha, "--", "bot").returncode == 0
                sh("git", "reset", "-q", "bot")
                # yeni kod açılabiliyor mu? açılamıyorsa eski kodla devam (bozuk gönderim botu kilitlemesin)
                if ok and sh(sys.executable, "-c", "import bot.loop, bot.run, bot.transfer, bot.dust, bot.money, bot.kaldirac, bot.kaldirac_gercek, bot.deneme, bot.deneme_h, bot.atilim, bot.gspot, bot.meme, bot.meme_gercek, bot.meme_aktar, bot.hisse_sec, bot.baskatip, bot.kural_yen, bot.global_yen, bot.spot_yen, bot.kurallar, bot.hata, bot.nabiz", timeout=120).returncode == 0:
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
            # Üst üste başarısızsa (ntfy bu çıkış adresini sınırlamış olabilir) dakikada bir değil 5 dk'da bir denenir:
            # sık yeniden deneme sınırı daha da uzatır, asıl bildirimlerin gitmesini de engeller.
            if time.time() - last_hb > (20 * 60 if _HB["ok"] else 60 if _HB["streak"] < 3 else 300) and not _HB["busy"]:
                hb_n = notifier()  # ayarlar ana turda okunur (arka planda okunursa config tur ortasında değişebilirdi)

                def _hb(n_=hb_n):
                    try:
                        _HB["ok"] = bool(heartbeat(n_))
                    except Exception as e:
                        _HB["ok"] = False
                        print("Nabız kurulamadı:", e)
                    if _HB["ok"]:
                        _HB["last"], _HB["streak"] = int(time.time() * 1000), 0
                        try:
                            from .notify import late_send
                            late_send(n_)  # ntfy bu makineden kabul ediyor
                        except Exception as e:
                            print("Geciken bildirimler gönderilemedi:", type(e).__name__)
                    else:
                        _HB["fail"] += 1
                        _HB["streak"] += 1
                        if nabiz.due(_HB["last"], _HB["rel"]) and nabiz.relay():  # bu makine sınırlı: başka makineden yenilenir
                            _HB["rel"] = int(time.time() * 1000)
                    from .notify import HB_ERR
                    run.PERF["hb"] = {"last": _HB["last"], "fail": _HB["fail"], "ok": _HB["ok"], "err": "" if _HB["ok"] else HB_ERR[0], "rel": _HB["rel"]}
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
                push_data(wait=True, sure=SON_PUSH)  # bitmeden önce son kayıt mutlaka gönderilsin
                raise  # üst üste hata: oturum biter, bir dakika sonra yenisi başlar
        took = time.time() - t0
        run.PERF["turn"] = round(took, 2)
        if took > STEP:
            print(f"Uzun tur: {took:.1f} sn")
        time.sleep(max(0.1, STEP - took))
    flush_desks()
    push_data(wait=True, sure=SON_PUSH)
    _mark_next(_NEXT["ok"] and not wf_new)
    print(f"Oturum bitti: {n} tur.")


class _Mask:
    """Depo herkese açık, GitHub Actions günlüğü de herkese açık: ekrana yazılan tutarlar (USDT, TL, coin miktarı) gizlenir.
    Ayrıntı uygulamada şifreli kayıtta durur; günlükte yalnız ne olduğu görünür.
    Satır tamamlanınca süzülür: print("x", tutar, "USDT") her parçayı ayrı yazar; parça parça süzülünce sayı ile
    birimi ayrı düşüp tutar açıkta kalıyordu."""
    import re as _re
    NUM = _re.compile(r"[+\-−]?[$€₺]\s?\d[\d.,]*|(?<!OKX )(?<![\d.,])[+\-−]?\d[\d.,]*\s?/\s?\d[\d.,]*"
                      r"|[+\-−]?\d[\d.,]*(?:e[+\-]?\d+)?\s?(?:[$€₺](?!\s?\d)|(?:USDT|USDC|USD|TL|TRY|EUR|[A-Z]{2,10})\b|sözleşme|kontrat)"
                      r"|(?<![A-Za-z0-9])[+\-−]?\d[\d.,]*(?:e[+\-]?\d+)? (?=[A-Z0-9]*[A-Z])[A-Z0-9]{1,12}\b"  # "12.5 1INCH", "3 S", "1e-05 ETH"
                      r"|\d[\d.,]*(?:e[+\-]?\d+)?(?=\s?→\s?\d[\d.,]*(?:e[+\-]?\d+)?\s?(?:USDT|USDC|TL|EUR|sözleşme|kontrat))"  # "12.50 → 3.00 USDT": ilk sayının birimi yok
                      )
    # borsanın İngilizce ret yazısı: "size: 120 contracts", "Available balance is 12.34"
    ENG = _re.compile(r"((?:balance|available|size|amount|margin|lamports|need|required|(?<![\w\-/])usd[tc])(?: usd[tc])?(?: is| of)?(?:[:=] ?| )\(?)[+\-−]?\d[\d.,]*(?:e[+\-]?\d+)?|()[+\-−]?\d[\d.,]*(?= (?:contracts?|usd[tc]|lamports)\b)", _re.I)
    # ([$€₺](?!\d): "AL G005 $5.00" yazısında coin adının sonundaki rakam "005 $" diye eşleşip asıl tutarı açıkta bırakmasın)

    def __init__(self, out):
        self.out = out
        self.own = threading.local()  # yarım satır iş parçacığı başına: iki parçacık aynı anda yazınca sayı ile birimi ayrılmasın
        self.lock = threading.Lock()

    @classmethod
    def mask(cls, s):
        s = cls.NUM.sub(lambda m: "•••" + ("" if m.group(0)[-1].isdigit() else " " + m.group(0).split()[-1].lstrip("0123456789.,+-−$€₺")), s)
        return cls.ENG.sub(lambda m: (m.group(1) or "") + "•••", s)

    def write(self, s):
        s = str(s)
        buf = getattr(self.own, "buf", "") + s
        if "\n" in buf:
            head, _, buf = buf.rpartition("\n")
            head = self.mask(head + "\n")
            with self.lock:
                self.out.write(head)
        self.own.buf = buf
        return len(s)

    def flush(self):
        buf, self.own.buf = getattr(self.own, "buf", ""), ""
        with self.lock:
            if buf:  # yarım satır (ör. süreç bitiyor): süzülmüş olarak yazılır
                self.out.write(self.mask(buf))
            self.out.flush()

    def __getattr__(self, k):
        return getattr(self.out, k)


if __name__ == "__main__":
    import sys
    sys.stdout, sys.stderr = _Mask(sys.stdout), _Mask(sys.stderr)
    from . import hata
    hata.install()  # yutulan kod hataları sayılır, telefona bildirilir
    kod = 0
    try:
        main()
    except SystemExit as e:
        kod = e.code if isinstance(e.code, int) else 0 if e.code is None else 1
    except KeyboardInterrupt:  # oturum GitHub'dan iptal edildi
        kod = 130
    except Exception:
        traceback.print_exc()
        kod = 1
    # Kayıtlar gönderildi. Arka planda ağ okuyan iş parçacığı sürerken Python'un olağan kapanışı bazen çöküyor (SSL; oturum
    # "başarısız" sayılır, sıradaki 1 dk gecikir): kapanış adımları atlanır, süreç doğrudan biter
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(kod)
