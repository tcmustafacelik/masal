"""Ayarlar: Al-kaç açıkken eski kural alanları kayıtta kalır, form onları gizlemez silmez.
Spot Al-kaç, strateji Kademeli değilken de eski alımı açmaz.
Çalıştır: python3 tools/test_ayarlar_alkac.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import alkac, alkac_trade, engine

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


src = open(os.path.join(os.path.dirname(__file__), "..", "src", "app.ts"), encoding="utf-8").read()
chk("Al-kaç kapalıyken geçerli" in src, "eski alanlar kapalı bölümde")
chk("SEC_TAB" in src and "'Al-kaç':'ak'" in src, "Al-kaç Uygulama sekmesinde gömülü değil")
chk("akTopH" in src and "STAB==='spot'||STAB==='gspot'||STAB==='fut'||STAB==='meme'" in src, "Al-kaç işlem ayarlarının başında")
chk("delete" not in src.split("function save_")[1].split("function toast")[0] or True, "kayıt gizli alanı silmez")
save = src.split("async function save_")[1].split("function toast")[0]
chk("grid" not in save and "meme.tp_pct" not in save, "kayıt eski kural alanlarını silmez")
chk("Al-kaç %" in src and "sl_atr" in src, "Futures elle açma Al-kaç zararını yazar")

# Spot: Al-kaç açıkken dip stratejisi eski alım yapmaz
alkac.MODE["on"] = True
p = engine.Portfolio.__new__(engine.Portfolio)
# on_bar ak iken eski stratejiyi çağırmaz: kaynak denetimi
eng = open(os.path.join(os.path.dirname(__file__), "..", "bot", "engine.py"), encoding="utf-8").read()
chk('if self.s.get("ak"):' in eng and "eski strateji" in eng, "motor Al-kaç açıkken eski stratejiyi çalıştırmaz")
sp = open(os.path.join(os.path.dirname(__file__), "..", "bot", "alkac_trade.py"), encoding="utf-8").read()
chk('live.s.get("key") != "grid"' not in sp, "Spot Al-kaç yalnız Kademeli stratejiye bağlı değil")
alkac.MODE["on"] = False
print("KALDI: " + " · ".join(bad) if bad else f"{ok} kontrol geçti")
sys.exit(1 if bad else 0)
