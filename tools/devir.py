#!/usr/bin/env python3
"""Hesaplar arası devir: iş bir Claude hesabında yarım kalırsa öbürü (Claude ya da Duet) aynı yerden sürdürür.

  python3 tools/devir.py basla            İşe başlarken: günceller, yarım iş var mı söyler
  python3 tools/devir.py al               Yarım kalan değişiklikleri bu klasöre getirir
  python3 tools/devir.py kaydet "not"     Yarım işi (değişen dosyalar + not) GitHub'da `yarim` dalına yazar; main'e dokunmaz
  python3 tools/devir.py bitti            İş gönderildikten sonra: yarım iş kaydını kapatır

Not: ne yapıldı · ne kaldı · sıradaki adım. `yarim` dalı yalnız geçici kopyadır; yayın ve bot onu kullanmaz."""
import os
import re
import subprocess
import sys
import tempfile
import time

KOK = subprocess.run(["git", "-C", os.path.dirname(os.path.abspath(__file__)), "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip()
DAL = "yarim"
ATLA = ["docs/ayarlar.json", "docs/data", "docs/bag", "veri", "bildirim"]  # canlı / kişisel veri kopyalanmaz
GIZLI = re.compile(r"\.(jks|keystore|p12|pem|key)$|(^|/)(\.env|parola|sifre|secret)[^/]*$", re.I)


def g(*a, env=None, ok=True, girdi=None):
    r = subprocess.run(["git", *a], cwd=KOK, capture_output=True, input=girdi, env={**os.environ, **(env or {})})
    if ok and r.returncode:
        sys.exit("git " + " ".join(a[:3]) + ": " + r.stderr.decode(errors="replace").strip()[-600:])
    return r.stdout.decode(errors="replace").strip() if ok else r


def getir():
    """Uzaktaki `yarim` dalının son commit'i ya da None."""
    if g("ls-remote", "--heads", "origin", DAL) == "":
        return None
    g("fetch", "-q", "origin", f"+refs/heads/{DAL}:refs/remotes/origin/{DAL}")
    c = g("rev-parse", f"origin/{DAL}")
    return c if g("log", "-1", "--format=%s", c).startswith("YARIM:") else None  # başka commit'i gösteriyorsa iş bitmiştir


def farki(c):
    return g("diff", "--name-status", f"{c}^", c)


def basla():
    if g("status", "--porcelain", "--untracked-files=no"):
        print("! Bu klasörde gönderilmemiş değişiklik var; önce onlara bak (git status).")
    else:
        g("pull", "-q", "--rebase")
    c = getir()
    if not c:
        print("Yarım iş yok (yarim dalı boş).")
    else:
        dk = int((time.time() - int(g("log", "-1", "--format=%ct", c))) / 60)
        print(f"YARIM İŞ VAR · {dk} dk önce kaydedildi\n--- not\n{g('log', '-1', '--format=%B', c)}\n--- değişen dosyalar\n{farki(c)}")
        if dk < 20:
            print("! 20 dakikadan yeni: öbür hesap hâlâ çalışıyor olabilir. Mustafa 'orada bitti' demediyse önce sor.")
        print("Sürdürmek için: python3 " + os.path.relpath(__file__, KOK) + " al")
    try:
        L = [x for x in open(os.path.join(KOK, "DEVIR.md"), encoding="utf-8").read().split("\n") if x.startswith("- ") and "SÜRÜYOR" in x]
        if L:
            print("DEVIR.md'de süren işler:\n" + "\n".join(L[:5]))
    except OSError:
        pass


def al():
    c = getir()
    if not c:
        return print("Yarım iş yok.")
    if g("status", "--porcelain", "--untracked-files=no"):
        sys.exit("Bu klasörde gönderilmemiş değişiklik var; üstüne yazılmadı.")
    m = re.search(r"^Dal: (\S+)$", g("log", "-1", "--format=%B", c), re.M)
    if m and m[1] not in ("HEAD", g("rev-parse", "--abbrev-ref", "HEAD")):  # iş başka daldaydı: önce o dala geçilir
        g("fetch", "-q", "origin", f"+refs/heads/{m[1]}:refs/remotes/origin/{m[1]}")
        g("checkout", "-q", "-B", m[1], f"origin/{m[1]}")
    yama = subprocess.run(["git", "diff", "--binary", f"{c}^", c], cwd=KOK, capture_output=True, check=True).stdout
    r = g("apply", "--3way", "--whitespace=nowarn", ok=False, girdi=yama)
    g("reset", "-q", ok=False) if r.returncode == 0 else None
    print(g("log", "-1", "--format=%B", c))
    print(farki(c))
    print("Değişiklikler klasöre geldi; testleri çalıştırıp devam et." if r.returncode == 0 else "Bazı dosyalar çakıştı (<<<<<<< işaretleri): elle birleştir.\n" + r.stderr.decode(errors="replace")[-800:])


def kaydet(notu):
    if len(notu.strip()) < 15:
        sys.exit("Not yaz: ne yapıldı · ne kaldı · sıradaki adım.")
    with tempfile.TemporaryDirectory() as t:
        env = {"GIT_INDEX_FILE": os.path.join(t, "i")}
        g("read-tree", "HEAD", env=env)
        g("add", "-A", "--", ".", *[":!" + x for x in ATLA if g("check-ignore", "-q", x, ok=False).returncode], env=env)
        degisen = [x for x in g("diff", "--cached", "--name-only", "HEAD", env=env).split("\n") if x]
        kotu = [x for x in degisen if GIZLI.search(x)]
        if kotu:
            sys.exit("Gizli olabilecek dosya, kaydedilmedi: " + ", ".join(kotu))
        agac = g("write-tree", env=env)
    c = g("commit-tree", agac, "-p", "HEAD", "-m", "YARIM: " + notu.strip() + "\n\nDal: " + g("rev-parse", "--abbrev-ref", "HEAD"))
    g("push", "-q", "--force", "origin", f"{c}:refs/heads/{DAL}")
    print(f"Yarım iş kaydedildi: {len(degisen)} dosya, `{DAL}` dalı.")


def bitti():
    if getir():
        g("push", "-q", "--force", "origin", f"HEAD:refs/heads/{DAL}")  # dal silinmez (her ortam izin vermez): biten işi gösterir
        print("Yarım iş kapatıldı.")
    else:
        print("Açık yarım iş yok.")


if __name__ == "__main__":
    A = sys.argv[1:] or ["basla"]
    {"basla": basla, "al": al, "bitti": bitti, "kaydet": lambda: kaydet(" ".join(A[1:]))}.get(A[0], lambda: sys.exit(__doc__))()
