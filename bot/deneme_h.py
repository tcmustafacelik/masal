"""Atılım · Hisse: Atılım masasının birebir aynısı (kaldıraç, otomatik kaldıraç, kademeli kâr, stop, elle aç / ekle / kapat), OKX Global
hisse vadelilerinde, ayrı bütçe, ayrı kayıt ve ayrı zarar sınırıyla (Mustafa'nın kararı, 31.12.2026).

Kod kopyalanmaz: deneme.py bu modülün içinde ikinci kez çalıştırılır, böylece her düzeltme iki masaya birden girer; modülün
değişkenleri (kayıt, iş parçacığı, boş para) iki masada ayrıdır. Yalnız aşağıdaki adlar farklıdır. Ortak kilit aynıdır (K._LOCK).

Ölçüm (31.12.2026; 12 hisse, 9 ay, 2.670 sinyal, %0,06 maliyet, işlem başına teminata göre): 10x kademeli −%0,5 (16 sa) / −%1,0 (72 sa),
20x kademeli −%1,0 / −%2,0, 3x tek hedef −%0,1 / −%0,3; hiçbiri artı değil."""
import pathlib

_SRC = pathlib.Path(__file__).with_name("deneme.py")
exec(compile(_SRC.read_text(encoding="utf-8"), str(_SRC), "exec"), globals())

COINS = ("NVDA", "TSM", "AVGO", "GOOGL", "AAPL", "MSFT", "AMZN", "META", "TSLA", "AMD", "NFLX", "COIN")  # ölçülen 12 hisse
CL = "mslh"            # Atılım msld, eski Futures mslf
TITLE = "Atılım · Hisse"
KEY, SET, AKD, MVP = "denh", "denemeh", "ahis", "dh"
STOCK = True
GEN = "h"
