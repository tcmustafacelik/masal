"""1.194.2: portföy düşüş freni masa başlangıcı sıfırlanınca yanlış devreye girmez, gerçek zararda yine çalışır; çekilen Simya
kârı kayıp sayılmaz; fren telefona bir kez bildirilir; nabız yenilenemezse yedek iş istenir. Ağ yok.
Çalıştır: python3 tools/test_fren.py"""
import copy, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme_gercek as G, nabiz, notify, port

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


S = {"risk": {"port_day_pct": 8, "port_week_pct": 15}}
PZT = 1797800400  # 21.12.2026 00:00 (İstanbul)
CAR = PZT + 2 * 86400 + 18 * 3600


def st(value=20, start=20, eq=55, funded=60):
    return {"levr": {"eq": eq, "funded": funded, "reset": 0}, "memer": {"value": value, "start": start, "start_ts": 1}, "live": {}}


# 1. "bugünden say": başlangıç para hareketi olmadan değişir (iki yön)
for start in (140, 5):
    s = st(20, start)
    port.tick(s, S, now=PZT + 60)
    port.tick(s, S, now=CAR)
    s["memer"].update(start=20, start_ts=2)
    for t in (CAR + 5, CAR + 86400):
        P = port.tick(s, S, now=t)
        chk(not P["hold"] and abs(P["week_dd"]) < 0.01, f"başlangıç {start} → 20: fren {P['why']} {P['week_dd']}")
    s["memer"]["value"] = 2  # ardından gerçek zarar: fren çalışır
    chk(port.tick(s, S, now=CAR + 86400 + 5)["hold"], f"başlangıç {start}: sonraki gerçek zararda fren yok")

# 2. sıfırlama eski zararı silmez
s = st(20, 20)
port.tick(s, S, now=CAR)
s["memer"]["value"] = 5
chk(port.tick(s, S, now=CAR + 5)["hold"], "gerçek düşüşte fren yok")
s["memer"].update(start=5, start_ts=2)
chk(port.tick(s, S, now=CAR + 10)["hold"], "yeniden başlatma gerçek zarar frenini kaldırdı")

# 3. Futures yeniden başlatma: fona alınan kâr kayıttan düşer, kayıp değildir
s = st()
s["levr"].update(harvest=40, taken=10)
port.tick(s, S, now=CAR)
s["levr"].update(funded=55, harvest=0, taken=0, reset=9)
P = port.tick(s, S, now=CAR + 5)
chk(not P["hold"] and abs(P["day_dd"]) < 0.01, f"Futures yeniden başlatma: {P['why']}")

# 4. yatırma / çekme / masalar arası aktarım
s = st()
port.tick(s, S, now=CAR)
s["memer"].update(value=70, start=70)
chk(not port.tick(s, S, now=CAR + 5)["hold"], "yatırma")
s["memer"].update(value=0, start=0)
s["levr"].update(eq=125, funded=130)
chk(not port.tick(s, S, now=CAR + 10)["hold"], "Simya → Futures")

# 5. kârıyla birlikte çekilen Simya parası
R = {"start": 50.0, "value": 500.0, "start_ts": 1}
s = {"memer": R, "levr": {"eq": 50, "funded": 50}}
port.tick(s, S, now=CAR)
G._ADJ.append((-500.0, None))
G._apply_adj(R)
R["value"] = 0.0
chk(R["start"] == 0 and R["taken"] == 450, f"taken {R}")
chk(not port.tick(s, S, now=CAR + 5)["hold"], "çekilen kâr kayıp sayıldı")
R2 = {"start": 50.0}
G._shift(R2, -20)
chk(R2 == {"start": 30.0}, "olağan çekimde taken yazılmaz")

# 6. eski kayıt (takılı fren) bir kez açılır; elle durdurma açılmaz
s = st()
s["port"] = {"day": "2026-12-25", "week": "2026-W52", "day_eq": -45, "week_eq": -45, "day_fund": 80, "week_fund": 80, "hold": True, "why": "x", "told": True}
P = port.tick(s, S, now=PZT + 4 * 86400 + 3600)
chk(not P["hold"] and P["v"] == 2 and P["week_eq"] == 75, f"takılı fren: {P}")
s["levr"]["eq"] = 40
chk(port.tick(s, S, now=PZT + 4 * 86400 + 3605)["hold"], "geçişten sonra gerçek zararda fren yok")
s = st()
chk(port.tick(s, {**S, "stop_all": True}, now=CAR)["hold"], "Hepsini durdur")

# 7. bildirim bir kez
class N:
    q = []
    def add(self, *a, **k): self.q.append(a)
s = st()
port.tick(s, S, now=CAR); port.tell(s, N())
s["levr"]["eq"] = 30
for i in range(3):
    port.tick(s, S, now=CAR + 5 + i); port.tell(s, N())
chk(len(N.q) == 1 and "devrede" in N.q[0][1], f"fren bildirimi {N.q}")
s["levr"]["eq"] = 55
port.tick(s, S, now=CAR + 20); port.tell(s, N(), now=CAR + 20)
chk(len(N.q) == 1 and s["port"]["hold"] is False, "fren kalkar ama bildirimi 10 dk sakin kalınca gelir")
for i in range(20):    # 1.211.1: düşüş sınırın iki yanında gidip gelince bildirim yağmaz
    s["levr"]["eq"] = 30 if i % 2 else 55
    port.tick(s, S, now=CAR + 30 + 10 * i); port.tell(s, N(), now=CAR + 30 + 10 * i)
chk(len(N.q) == 1, f"sınırda titreme: {len(N.q)} bildirim")
s["levr"]["eq"] = 55
for t in (300, 600, 901):
    port.tick(s, S, now=CAR + t); port.tell(s, N(), now=CAR + t)
chk(len(N.q) == 2 and "kalktı" in N.q[1][1] and s["port"].get("told") is False and "calm" not in s["port"], "fren kalktı bildirimi")
chk(notify.to_en(N.q[0][2]).startswith("daily portfolio drop") and "New entries stopped" in notify.to_en(N.q[0][2]), notify.to_en(N.q[0][2]))

# 8. nabız yedeği
now = time.time()
chk(not nabiz.due(now * 1000 - 14 * 60000, 0, now) and nabiz.due(now * 1000 - 20 * 60000, 0, now), "yedek zamanı")
chk(not nabiz.due(now * 1000 - 60 * 60000, now * 1000 - 5 * 60000, now) and nabiz.due(0, 0, now), "yedek istendikten sonra")
got = []
class Yanit:
    def close(self): pass
nabiz.urllib.request.urlopen = lambda r, timeout=0: got.append((r.full_url, r.data)) or Yanit()
os.environ.update(GH_TOKEN="t", GITHUB_REPOSITORY="a/b")
chk(nabiz.relay() and got[0][0].endswith("/a/b/actions/workflows/nabiz.yml/dispatches") and b'"deneme": "1"' in got[0][1], f"yedek isteği {got}")

print(f"{ok} geçti, {len(bad)} kaldı", *bad, sep="\n  ")
sys.exit(1 if bad else 0)
