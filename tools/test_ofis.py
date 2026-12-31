"""1.207.0: Canlı Ofis yalnız okur, kilitliyken bilgi göstermez, bütün durumları ve İngilizcesi var (kaynak denetimi, ağ yok).
Çalıştır: python3 tools/test_ofis.py"""
import json, os, re, sys
R = os.path.join(os.path.dirname(__file__), "..")
rd = lambda p: open(os.path.join(R, p), encoding="utf-8").read()
src, app, css, js = rd("src/ofis.ts"), rd("src/app.ts"), rd("docs/index.html"), rd("docs/ofis.js")
EN = json.loads(rd("docs/en.json"))
ok, bad = 0, []


def chk(c, n):
    global ok
    ok, _ = (ok + 1, 0) if c else (ok, bad.append(n))


for w in ("cloudPatch", "cloudPut", "ghPut", "ghDel", "save(", "kmSend", "setStopAll", "fetch(", "XMLHttpRequest", "localStore(", "localStorage", "data-dn", "data-km", "data-desk"):
    chk(w not in src, f"ofis yazma / istek yolu içermez: {w}")
draw = src[src.index("function ofDraw()"):src.index("const ofEntry")]
chk(draw.index("ofLocked()") < draw.index("ofDesks()"), "kilit denetimi masalardan önce")
chk("if (ofLocked()) return;" in src and "ofLocked() ? ''" in src, "kilitliyken giriş kartı ve geçiş yok")
for k in ("spot", "gspot", "simya"):
    chk(f"add('{k}'" in src, f"masa: {k}")
chk("['k', 'h']" in src and "add(m.net" in src, "masa: Atılım ve Hisse")
for k in ("run", "open", "rest", "stop", "off", "none"):
    chk(f"{k}: ['" in src[src.index("const OF_TX"):], f"durum: {k}")
chk("p.new != null" in src, "öneri yoksa karar beklenmez")
chk("prefers-reduced-motion:reduce){.ofs *{animation:none" in css and ".ofz .owv" in css and ".ofhid" in css, "hareketi azalt / eski veri / gizli sayfa")
st = css[css.index("1.207.0 · Canlı Ofis"):css.index("1.209.0 · Gece", css.index("1.207.0 · Canlı Ofis"))]
chk(not re.search(r"#[0-9a-fA-F]{3,8}\b(?![\w-]*[ .{>])", re.sub(r"#of\w+", "", st)) and not re.search(r"#[0-9A-Fa-f]{6}", src), "sabit renk yok")
chk(css.index('src="ofis.js') < css.index('src="app.js') and "ofis.js" in rd("docs/sw.js") and "ofis" in rd("tools/surum.py") and "docs/ofis.js" in rd(".github/workflows/denetim.yml"), "dosya bütün listelerde")
chk("meme" not in re.sub(r"'meme'|st\.meme|, 'meme|meme'", "", re.sub(r"/\*.*?\*/", "", src, flags=re.S)).lower().replace("alınmaz", ""), "ekranda Simya adı")
chk("if (ofBack()) return true;" in app and "OF_RET=false;showView" in app, "geri tuşu ofise, sekme ofisten çıkarır")
chk("s2 = 'off'; [why, note]" in src and "n0 ? 'open' : 'off'" not in src, "kapalı masada açık işlem varken kişi oturmaz")
chk("'BUGÜN DURDU'" in src and "'ACİL FREN'" in src and "o-day" in css, "günlük / toplam / acil duruş ayrı")
chk("of:OF_ON?1:OF_RET?2:0" in app and "n.of===1" in app, "yenilenince ofiste kalır")
chk("(+x.cash||0)<50" in app and "self.s[\"cash\"] >= 50" in rd("bot/engine.py"), "Spot para yetersiz sınırı botla aynı")
chk(all(x in src for x in ("!L.armed", "s.okx?.ok === false", "spotLow(L) ? az", "gReal(G) < 5", "hsShut()", "can('spot')")), "işlem açamayan masa 'arıyor' görünmez")
chk(src.index("else if (off)") < src.index("else if (x.dead)"), "kapalı masa durdu görünmez")
chk("setTimeout(ofBar,0)" in app and "'setv', 'histv', 'masav'" in src and "OF_RET = OF_OV = false; showKural(false)" in rd("src/kurallar.ts") and "ofClear()" in src, "ofis başka ekranla üst üste açılmaz, kapanınca silinir")
chk("cash\"] >= 50" in rd("bot/engine.py") and "MIN_ORDER = 5.0" in rd("bot/gspot.py"), "en küçük alım sınırı botla aynı")
tok = re.compile(r"[+−-]?%?\d[\d.,:]*%?|\b[A-Z][A-Z0-9]{1,11}\b")


def key(t):
    n = iter(range(99))
    return tok.sub(lambda m: "{%d}" % next(n), t)


body = src[src.index("function ofDesks"):src.index("/* ---- izometrik")]
txt = [t for t in re.findall(r"'([^'\\\n]{6,})'", body) if re.search(r"[a-zçğıöşü]{3}", t) and " " in t and "var(" not in t and not re.search(r"=|\w\(|\?\.|\? \(", t)]
miss = [t for t in txt if t not in EN and key(t) not in EN]
chk(len(txt) > 40 and not miss, f"İngilizcesi eksik: {miss[:4]}")
print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
