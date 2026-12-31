#!/usr/bin/env python3
"""1.193.0: ortak aç / kapa ve liste seçimi (son 5/10/20/Tümü, Kâr/Zarar) yerinde mi (kaynak denetimi, ağ yok)."""
import os
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
app = open(os.path.join(R, "src/app.ts"), encoding="utf-8").read()
mm = open(os.path.join(R, "src/meme.ts"), encoding="utf-8").read()
css = open(os.path.join(R, "docs/index.html"), encoding="utf-8").read()
n = 0
def ok(c, t):
    global n
    assert c, t
    n += 1
shut = app[app.index("const AC_SHUT="):].split("\n")[0]
for t in ("Açık pozisyonlar", "Elde tokenler", "Eldeki coinler", "Elimdeki coinler", "Hisse pozisyonları"):
    ok(f"'{t}'" not in shut, t + " kapalı gelmemeli (açık para görünür kalmalı)")
ok(".kmp,.kmq" in app, "bekleyen kural önerisi kapalı kartta kalmamalı")
ok(".mmulk" in app, "kilit satırı katlanan listede kalmamalı")
for i in ("sptr", "jrn", "msf", "gln"):
    ok(f"'{i}'" in app, "liste seçimi yok: " + i)
for i in ("mmtr", "mmlg"):
    ok(f"'{i}'" in mm, "liste seçimi yok: " + i)
ok(".acg.acg.acg.acg{display:none!important}" in css, "kapalı bölüm gizlenmiyor")
dn = open(os.path.join(R, "src/deneme.ts"), encoding="utf-8").read()
ok(app.count('data-al="1"') >= 1 and dn.count('data-al="1"') >= 3 and mm.count('data-al="1"') >= 3, "uyarı işareti eksik: durdu / para çıktı yazısı kapalı bölümde kalır")
ok("open=al||" in app and "Uyarı varken bu bölüm kapanmaz" in app, "uyarılı bölüm zorla açık değil")
ok("'Simya',sell?" in app, "Son hareketler'de Simya yok")
km = open(os.path.join(R, "src/kurallar.ts"), encoding="utf-8").read()
for i in ("hom", "xlg"):
    ok(f"'{i}'" in app, "liste seçimi yok: " + i)
for i in ("krh", "krb"):
    ok(f"'{i}'" in km, "liste seçimi yok: " + i)
print(f"tamam: {n} denetim")
