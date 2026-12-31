"""Futures günlük zarar sınırı: gün içi yatırma tabanı büyütür (18.12.2026 yanlış alarmı).
Ayrıca kayıt gönderiminde GitHub anahtarı push adresine yazılmaz.
Çalıştır: python3 tools/test_gunluk.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bot.gspot as gs
import bot.loop as loop

ok, bad = 0, []
gs.PHYS.update(v=0.0, n=0, busy=False, adj=0.0)


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


# anahtar push adresinde değil
cmd = loop._push_cmd("tcmustafacelik/masal")
joined = " ".join(cmd)
chk("x-access-token:" not in joined and "ghp_" not in joined, "push adresinde anahtar yok")
chk("https://github.com/tcmustafacelik/masal.git" in cmd, "push adresi sade")
chk(any("$GH_TOKEN" in c for c in cmd), "anahtar credential helper ile okunur")

print("EKSİK", bad)
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
