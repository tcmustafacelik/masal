#!/usr/bin/env python3
"""1.193.0: ortak aç / kapa ve liste seçimi (son 5/10/20/Tümü, Kâr/Zarar) yerinde mi (kaynak denetimi, ağ yok)."""
import os
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rd = lambda p: open(os.path.join(R, p), encoding="utf-8").read()
app, mm, ms, dn, km = (rd(f"src/{x}.ts") for x in ("app", "meme", "masa", "deneme", "kurallar"))
css = rd("docs/index.html")
n = 0


def ok(c, t):
    global n
    assert c, t
    n += 1


shut = app[app.index("const AC_SHUT="):].split("\n")[0]
for t in ("Açık pozisyonlar", "Alım kapıları", "Ajanlar", "Masalar", "Sinyal radarı", "Son işlemler"):
    ok(f"'{t}'" not in shut, t + " kapalı gelmemeli")
root = app[app.index("const AC_ROOT="):].split("\n")[0]
for v in ("#homev", "#mainv", "#gspotv", "#denv", "#memev", "#kasav", "#masav"):
    ok(v in root, v + " aç / kapa dışında kalmış")
ok(".mmulk" in app, "kilit satırı katlanan listede kalmamalı")
for i, s in (("jrn", app), ("xlg", app), ("mmtr", mm), ("krh", km), ("krb", km)):
    ok(f"'{i}'" in s, "liste seçimi yok: " + i)
ok(".acg.acg.acg.acg{display:none!important}" in css, "kapalı bölüm gizlenmiyor")
ok(ms.count('data-al="1"') >= 3 and dn.count('data-al="1"') >= 3 and mm.count('data-al="1"') >= 2, "uyarı işareti eksik: durdu / para çıktı yazısı kapalı bölümde kalır")
ok("open=al||" in app and "Uyarı varken bu bölüm kapanmaz" in app, "uyarılı bölüm zorla açık değil")
print(f"tamam: {n} denetim")
