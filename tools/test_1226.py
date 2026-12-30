"""1.226.0 Atılım ekranı ve ayarları aynı sayıyı söyler (Mustafa'nın videosundan). Çalıştır: python3 tools/test_1226.py"""
import json, os, re, subprocess, sys
KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
rd = lambda p: open(os.path.join(KOK, p), encoding="utf-8").read()
app, dn, css = rd("src/app.ts"), rd("src/deneme.ts"), rd("docs/index.html")
ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


chk("o ? ` · ${op.lev}×`" in dn, "radar: açık coinde işlemin kendi kaldıracı")
chk("[[Date.now(), +r.equity]]" in dn, "bakiye seyri şimdiki bakiyeyle biter")
chk(dn.count("+r.funded || +s.budget") >= 1, "Ayarlar'daki bütçe masadakiyle aynı")
chk("OV_ALL=allNet()" in app and app.count("function allNet") == 1 and "const all=allNet();" in app, "Özet sekmesi Özet açılmadan da dolar, tek hesap")
chk("k==='lev.max_pos'&&hsPct()" in app, "Futures en fazla pozisyon iki yerde aynı")
chk("üç masada ortak" not in app and "Spot, Global ve Futures yeni işlem açmaz" not in app, "kara liste bütün masalarda")
bn = rd("bot/settings.py")
chk('("spot", "lev", "gspot")' in bn and 'config.BAN["meme"]' in bn, "bot da kara listeyi her masaya uygular")
chk("Math.min(20, o?.deneme?.lev_auto !== false ? 20" in app, "20x üstü kaldıraçta yanlış 'hiç işlem açmaz' uyarısı yok")
chk('id=\\"akDen\\"' in app.replace('"', '\\"') and "showDen(true)" in app, "Al-kaç › Atılım'dan masaya geçiş")
chk(".dnman .ladd{flex:1;justify-content:center" in css, "UZUN / KISA yazısı ortada")
chk("D?.trades||[]" in app and "'i-flag',`${t.sym} ${t.side}" in app, "Son hareketler Atılım'ı da sayar")
i = app.index("const trNum = ")
js = app[i:app.index("/** Akış satırları", i)].replace("(t: string): string", "(t)")
T = ["zarar durdur 48675, kâr al 52756.1 yapıldı", "zarar durdur 0.740542 / hedef 0.8", "zarar durdur 1.234,5 TL", "zarar durdur 12.50 TL", "hedef 2.2 ATR", "2.5x kaldıraç", "ortalama 58.7289 ·"]
r = subprocess.run(["node", "-e", "const nf=(v,d)=>v.toLocaleString('tr-TR',{minimumFractionDigits:d,maximumFractionDigits:d});" + js + f";console.log(JSON.stringify({json.dumps(T)}.map(trNum)))"], capture_output=True, text=True)
chk(json.loads(r.stdout or "[]") == ["zarar durdur 48.675, kâr al 52.756,1 yapıldı", "zarar durdur 0,740542 / hedef 0,8", "zarar durdur 1.234,5 TL", "zarar durdur 12,50 TL", "hedef 2,2 ATR", "2.5x kaldıraç", "ortalama 58,7289 ·"], f"bot notunda fiyat Türkçe yazılır {r.stdout} {r.stderr[-200:]}")
print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
