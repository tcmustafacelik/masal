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
for i in ("sptr", "jrn", "msf", "ftn", "gln"):
    ok(f"'{i}'" in app, "liste seçimi yok: " + i)
for i in ("mmtr", "mmlg"):
    ok(f"'{i}'" in mm, "liste seçimi yok: " + i)
ok(".acg.acg.acg.acg{display:none!important}" in css, "kapalı bölüm gizlenmiyor")
print(f"tamam: {n} denetim")
