"""1.207.2: ekran dokunuşta bir kez açılır (yanıp sönmez); sekme ve başlık simgeleri birbirinden ayrı (kaynak denetimi).
Çalıştır: python3 tools/test_gorunum.py"""
import os, re, sys
R = os.path.join(os.path.dirname(__file__), "..")
rd = lambda p: open(os.path.join(R, p), encoding="utf-8").read()
h, a = rd("docs/index.html"), rd("src/app.ts")
bad = []
if "body.vin" in h or "viewIn" in a:
    bad.append("içerik kartlarına ekran açılış hareketi geri gelmiş (canlı veride ikinci kez oynar)")
if h.count("@keyframes vin{") != 1 or "main.wrap:not([hidden]),.ovw:not([hidden]){animation:vin" not in h:
    bad.append("açılış hareketi tek ve kalıcı kapta olmalı")
deck = re.findall(r'data-v="\w+".*?#(i-\w+)', h[h.index('id="deck"'):h.index('id="ofBar"')])
head = re.findall(r"#(i-\w+)", h[h.index('id="asstBtn"'):h.index('class="upd"')])
mode = re.search(r"\$\{ic\('(i-\w+)'\)\}</span><span><b>Canlı</b>", a)
hep = deck + head + ([mode.group(1)] if mode else [])
if len(deck) != 7 or not mode or len(set(hep)) != len(hep):
    bad.append(f"aynı simge iki yerde: {hep}")
for s in hep:
    if f'<symbol id="{s}"' not in h:
        bad.append(f"simge yok: {s}")
print("KALDI: " + " · ".join(bad) if bad else f"tamam: {len(hep)} ayrı simge, tek açılış hareketi")
sys.exit(1 if bad else 0)
