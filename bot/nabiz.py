"""Nabız yedeği (1.194.2): "Bot durdu" uyarısını başka bir GitHub makinesinden erteler.

ntfy sınırı gönderen makinenin adresine göre işler; botun makinesi sınırlıysa (HTTP 429) nabız yenilenemiyor ve bot
çalıştığı hâlde telefona "30 dakikadır çalışmıyor" düşüyordu (24.12.2026, 22:53-00:30). Bot nabzı 15 dk yenileyemezse
.github/workflows/nabiz.yml işini ister (relay); iş kısa sürer, yalnız uyarıyı yeniden kurar. Bot gerçekten durursa bu işi
isteyen kalmaz ve uyarı yine 30 dakikada düşer. Emir, aktarım ve kayıt yazma yok."""
import json
import os
import time
import urllib.request

EVERY = 15 * 60  # sn: son başarılı nabızdan (ya da yedekten) bu kadar sonra yedek istenir; uyarı 30. dakikada düşer
TRIES = 3        # yedeğin makinesi de sınırlıysa en çok bu kadar ayrı makinede denenir


def due(last_ms, relay_ms, now=None):
    return (now or time.time()) - max(last_ms or 0, relay_ms or 0) / 1000 >= EVERY


def relay(n=1):
    """Yedek işi ister; GitHub isteği kabul ettiyse True."""
    token, repo = os.environ.get("GH_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        return False
    try:
        urllib.request.urlopen(urllib.request.Request(
            f"https://api.github.com/repos/{repo}/actions/workflows/nabiz.yml/dispatches", method="POST",
            data=json.dumps({"ref": "main", "inputs": {"deneme": str(n)}}).encode(),
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "masal/1.0"}),
            timeout=15).close()
        print("Nabız yedeği istendi")
        return True
    except Exception as e:
        print("Nabız yedeği istenemedi:", e)
        return False


def main():
    from . import loop, settings
    from .notify import Notifier, heartbeat
    loop.ayar_ilk()
    if heartbeat(Notifier(settings.load())):
        print("Nabız yenilendi")
        return 0
    try:
        n = int(os.environ.get("DENEME") or 1)
    except ValueError:
        n = TRIES
    return 0 if n < TRIES and relay(n + 1) else 1


if __name__ == "__main__":
    raise SystemExit(main())
