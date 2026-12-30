"""Kasalar: boş bakiye, masa nakdi ve Al-kaç bölüştürmesi. Ağ yok, para taşınmaz.
Çalıştır: python3 tools/test_kasalar.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import alkac, transfer

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


# Al-kaç açıkken Global spot yenileyici kapısı bölüştürmeyi kesmez
alkac.MODE["on"] = True
S = {"alkac": {"on": True}, "gspot": {"on": True, "real": False, "yen": True}, "lev": {"on": True}}
chk(transfer._desk_live(S, "gs") is True, "Al-kaç açıkken Global spot bölüştürmede açık sayılır")
S2 = {"alkac": {"on": True}, "gspot": {"on": False, "real": False}, "lev": {"on": True}}
chk(transfer._desk_live(S2, "gs") is False, "sahibi kapattıysa bölüştürme Global spot'a gitmez")
alkac.MODE["on"] = False
S3 = {"alkac": {"on": False}, "gspot": {"on": True, "real": False}}
chk(transfer._desk_live(S3, "gs") is False, "Al-kaç kapalıyken real false bölüştürmeyi keser")

src = open(os.path.join(os.path.dirname(__file__), "..", "src", "app.ts"), encoding="utf-8").read()
chk("src:useDesk?'bot':'bos'" in src, "Kasalar masa parası seçilince src bot gider")
chk("Spot botunun boş nakdini de kullan" in src, "Spot masa nakdi açık seçim")
chk("kasa?.usdt" in src, "KASA gönderilebilir tutar USDT, ETH dahil değil")
chk("Açık pozisyon var" in src and "Hisse pozisyonları" in src, "Futures dönüşü açık pozisyonda nedenini yazar")
chk("use_bot" not in src.split("async function kvSend")[1].split("function kvCustom")[0] or "KV_DESK" in src, "Kasalar gönderimi ayardaki use_bot'u sessizce uygulamaz")

print("KALDI: " + " · ".join(bad) if bad else f"{ok} kontrol geçti")
sys.exit(1 if bad else 0)
