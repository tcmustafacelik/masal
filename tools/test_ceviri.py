"""1.204.1: İngilizce çeviri tablosu — örnek cümledeki rakam karşılıkta sabit kalmaz (her masada aynı tutar yazıyordu).
Çalıştır: python3 tools/test_ceviri.py"""
import json, os, re, sys
R = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(R, "tools"))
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
print(f"{ok} geçti" + (f" · KALDI: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
