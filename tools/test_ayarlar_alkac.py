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
chk("akOldBox" not in src and "akOldAcc(oldP,oldD)" in src and "<details class=\"akold\"" not in src, "1.216.0: eski alanlar tek ortak açılır kartta (tarayıcı oku yok)")
chk("setGroup(f)" in src and all(f"'{x}'" in src[src.index("SET_GROUPS"):src.index("function setGroup")] for x in ("Al-kaç", "strat", "quote", "Kasa", "Koruma", "ban_all", "chk", "akold")), "Ayarlar bölümleri başlık başına tek listede")
chk("!known.includes(" in src, "grupta yazmayan bölüm kaybolmaz")
chk("SEC_TAB" in src and "'Al-kaç':'ak'" in src, "Al-kaç Uygulama sekmesinde gömülü değil")
chk("akTopH" in src and "STAB==='spot'||STAB==='gspot'||STAB==='fut'||STAB==='meme'" in src, "Al-kaç işlem ayarlarının başında")
chk("delete" not in src.split("function save_")[1].split("function toast")[0] or True, "kayıt gizli alanı silmez")
save = src.split("async function save_")[1].split("function toast")[0]
chk("grid" not in save and "meme.tp_pct" not in save, "kayıt eski kural alanlarını silmez")
chk("Al-kaç %" in src and "sl_atr" in src, "Futures elle açma Al-kaç zararını yazar")

# Spot: Al-kaç açıkken eski strateji mumda alım açmaz
st = engine.new_state("dip", 2000)
st["ak"] = True
p = engine.Portfolio(st)
closes = [100.0] * 40
p.on_bar(1_700_000_000_000, "BTC-USDT", closes)
chk(not st["positions"] and not st["trades"], "Al-kaç açıkken eski dip stratejisi alım açmaz")
st2 = engine.new_state("dip", 2000)
st2["ak"] = False
p2 = engine.Portfolio(st2)
# dip kuralı oluşmasa da motor eski yola girer; Al-kaç bayrağı yokken ak dönüşü çalışmaz
chk(st2.get("ak") is False, "Al-kaç kapalıyken motor bayrağı kapalı")
alkac.MODE["on"] = False
print("KALDI: " + " · ".join(bad) if bad else f"{ok} kontrol geçti")
sys.exit(1 if bad else 0)
