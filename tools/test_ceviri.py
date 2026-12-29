"""1.204.1: İngilizce çeviri tablosu — örnek cümledeki rakam karşılıkta sabit kalmaz (her masada aynı tutar yazıyordu).
Çalıştır: python3 tools/test_ceviri.py"""
import json, os, re, sys
R = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(R, "tools")); sys.path.insert(0, R)
import en_src as E

EN = json.load(open(os.path.join(R, "docs/en.json"), encoding="utf-8"))
ok, bad = 0, []


def chk(c, n):
    global ok
    ok, _ = (ok + 1, 0) if c else (ok, bad.append(n))


chk(EN["pozisyonda {0} {1}"] == "in positions {0} {1}" and EN["boşta {0} {1}"] == "idle {0} {1}", "tutar yer tutucu")
chk(EN["{0} kârda · {1} zararda"] == "{0} in profit · {1} at a loss" and EN["{0} kapanış"] == "{0} closes", "sayı yer tutucu")
chk(E._val("3 hareket daha", "3 more moves") == "{0} more moves" and E._val("a {0} b", "{0} x") == "{0} x", "_val")
# karşılıkta, anahtarın yer tutucusuna denk gelen sabit rakam kalmasın
SABIT = {"Kapalı ({0}): masa hiç durmaz"}
kal = [k for k, v in EN.items() if k not in SABIT and len(set(re.findall(r"\{\d+\}", k)) - set(re.findall(r"\{\d+\}", v))) and re.search(r"(?<![\w{])%?\d+(?!\w|\})", re.sub(r"\{\d+\}", "", v))]
chk(not kal, f"sabit rakam: {kal[:5]}")
chk(all(set(re.findall(r"\{\d+\}", v)) <= set(re.findall(r"\{\d+\}", k)) for k, v in EN.items()), "karşılıkta fazladan yer tutucu yok")
# 1.211.1: uygulamanın kendi çeviri işleviyle (docs/app.js) yenileyici ve deneme cümleleri: karşılığı var, sayı bozulmuyor
import shutil, subprocess
if shutil.which("node"):
    JS = """const fs=require('fs'),R=process.argv[1],js=fs.readFileSync(R+'/docs/app.js','utf8');
const f=new Function('EN','LANG',js.slice(js.indexOf('const I18N_TOK'),js.indexOf('const I18N_DONE'))+';return tx');
const tx=f(JSON.parse(fs.readFileSync(R+'/docs/en.json','utf8')),'en');process.stdout.write(JSON.stringify(JSON.parse(process.argv[2]).map(x=>tx(x))))"""
    C = {"Kâğıt üstündeki denemeyi de geçti: +%2,0.": "It also passed the paper trial: +2.0%.",
         "Kâğıt üstündeki deneme zararda bitti: −%2,0. Yeni 30 günlük deneme başladı.": "The paper trial ended at a loss: −2.0%. A new 30 day trial has started.",
         "Kâğıt üstünde deneniyor: 10 / 30 gün, şimdiye dek −%2,0, 9 satış.": "On paper trial: 10 / 30 days, so far −2.0%, 9 sells."}
    T = list(C) + ["Kural yenileyici · kapalı tutuyor", "Kural yenileyici · kâğıt üstünde deneme",
        "Elle test: şimdiki kural 180 günde +%5,0 (yarılar +%2,0 / +%3,0); sağlam; yeni giriş kâğıt üstündeki denemeden sonra açılır.",
        "yeni ayar kâğıt üstünde deneniyor; yeni alım yok, eldeki coinler kurallarıyla satılır. Haftada bir yeniden sınar; deneme 30 günün sonunda artıdaysa kendisi açar."]
    O = json.loads(subprocess.run(["node", "-e", JS, R, json.dumps(T)], capture_output=True, text=True, check=True).stdout)
    chk(all(o == C[t] for t, o in zip(T, O) if t in C), f"cümle sonundaki yüzde: {O[:3]}")
    M = "Kâğıt üstünde deneniyor: 10 / 30 gün, şimdiye dek −%2,0, 9 satış."
    S2 = json.loads(subprocess.run(["node", "-e", JS, R, json.dumps([M + "\nKâğıt üstündeki denemeyi de geçti: +%2,0.", M + "\nkarşılığı olmayan bir satır"])], capture_output=True, text=True, check=True).stdout)
    chk(S2 == [C[M] + "\n" + C["Kâğıt üstündeki denemeyi de geçti: +%2,0."], M + "\nkarşılığı olmayan bir satır"], f"çok satırlı not: {S2}")
    from bot import notify
    chk(all(notify.to_en(t) == o for t, o in zip(T, O)), "bot ve uygulama aynı çevirir")
    chk(all(t != o for t, o in zip(T, O)), "deneme cümlelerinin İngilizcesi var")
print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
