"""1.211.1: çok genişletilmiş frenler bir kez daraltılır (settings.risk_fix, src/app.ts riskSafe): yalnız yeni alımı durduran üç sınır;
sonra kullanıcının yazdığı geçerlidir. Ağ yok. Çalıştır: python3 tools/test_risk.py"""
import copy, json, os, shutil, subprocess, sys, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, R)
for k in ("MASAL_VERI_SIFRE", "OKX_API_PASSPHRASE"):
    os.environ.pop(k, None)
from bot import config, engine, port, settings

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


t = tempfile.mkdtemp()
settings.PATH = os.path.join(t, "ayarlar.json")
OLD = {"trade_pct": 10, "max_positions": 7, "stop_pct": 5, "daily_loss_pct": 50, "kill_pct": 90, "port_day_pct": 50, "port_week_pct": 80}
GRID = {"stop_pct": 47.5}
no = [0]


def yaz(risk):
    no[0] += 1
    with open(settings.PATH, "w") as f:
        json.dump({"risk": risk, "grid": GRID, "x%d" % no[0]: 1}, f)
    settings._FILE["key"] = None


def yeni():     # bot yeniden başladı
    settings._GOOD.clear(); settings._FILE.update(key=None, data=None)


F = ("port_day_pct", "port_week_pct", "daily_loss_pct")
v = lambda s: [float(s["risk"][k]) for k in F]
yaz(OLD); s = settings.load()
chk(v(s) == [8, 15, 10], f"eski geniş frenler daraldı {v(s)}")
chk(all(s["risk"][k] == OLD[k] for k in ("trade_pct", "max_positions", "stop_pct", "kill_pct")) and s["grid"]["stop_pct"] == 47.5, "acil fren, stop ve alım tutarı değişmedi")
base = config.START_CASH
chk(config.RISK["daily_loss_limit"] == base * .10 and abs(config.RISK["kill_switch"] - base * .10) < 1e-6, "motora giden: günlük %10, acil fren aynı")
chk(json.load(open(settings.PATH))["risk"] == OLD, "bot ayar dosyasına yazmaz")
yeni(); chk(v(settings.load()) == [8, 15, 10], "uygulama yazmadan bot yeniden başlarsa aynı değerler")
yaz({**OLD, "port_day_pct": 5, "port_week_pct": 9, "daily_loss_pct": 3}); chk(v(settings.load()) == [5, 9, 3], "daha sıkı değer korunur")
yaz({**OLD, "port_day_pct": 0, "port_week_pct": 0}); chk(v(settings.load()) == [8, 15, 10], "kapalı fren açılır")
yaz({**OLD, "port_fix": 1}); s = settings.load(); chk(v(s) == [50, 80, 50], "düzeltmeden sonra kullanıcının yazdığı geçerli, gizli sınır yok")
yeni(); chk(v(settings.load()) == [50, 80, 50], "bot yeniden başlayınca ikinci kez uygulanmaz")
yaz({**OLD, "port_fix": 1, "port_day_pct": 0}); chk(v(settings.load())[0] == 0, "sonradan kapatabilir")
for b in ("bozuk", None, [1], {}):
    yeni(); yaz({**OLD, "port_fix": b})
    try:
        chk(v(settings.load()) == [8, 15, 10], f"bozuk işaret {b!r}: temkinli")
    except Exception as e:
        chk(False, f"bozuk işaret {b!r} botu durdurdu: {e}")

# Freni hemen tetiklese bile satış ve stop yok: aynı kayıtla eski ve yeni sınırda tek tur
S8, S50 = {"risk": {"port_day_pct": 8, "port_week_pct": 15}}, {"risk": {"port_day_pct": 50, "port_week_pct": 80}}
st = {"levr": {"eq": 75, "funded": 100, "reset": 0, "pos": {"BTC": {"stop": 1}}}, "memer": {"value": 30, "start": 40, "start_ts": 1, "pos": {"M": {}}}, "live": {},
      "port": {"v": 2, "day": None, "week": None}}
port.tick(st, S50, now=1798560000); st["levr"]["eq"] = 55
a, b = copy.deepcopy(st), copy.deepcopy(st)
A, B = port.tick(a, S50, now=1798560600), port.tick(b, S8, now=1798560600)
chk(not A["hold"] and B["hold"], "aynı düşüşte dar sınır freni devreye alır")
chk({k: a[k] for k in ("levr", "memer", "live")} == {k: b[k] for k in ("levr", "memer", "live")}, "fren masaların kaydına, pozisyona ve stopa dokunmaz")
config.RISK.update(settings.risk_cfg({**OLD, "daily_loss_pct": 10}))
P = {"key": "grid", "cash": 5000.0, "positions": {"A-USDT": {"lots": [{"qty": 10, "entry": 100, "cost": 1000, "ts": 1}], "peak": 100, "bars": 0}}, "last_prices": {"A-USDT": 95},
     "trades": [{"ts": 1798560000000, "inst": "B-USDT", "side": "SAT", "pnl": -1500, "amount": 1}], "halted": False, "blocked_today": False, "equity": [], "day": {"date": "2026-12-29", "start_equity": 7000},
     "scale": 1.0, "start_cash": 10000.0, "rpnl": 0}
p = engine.Portfolio(P); p.end_bar(1798560000000)
chk(P["blocked_today"] and P["positions"].get("A-USDT") and len(P["trades"]) == 1 and not p._can_open(), "Spot günlük sınırı: yeni alım durur, eldeki satılmaz")

# Uygulama aynı değerleri yazar, işaretler, ikinci kez dokunmaz
if shutil.which("node"):
    JS = """const js=require('fs').readFileSync(process.argv[1]+'/docs/app.js','utf8'),a=js.indexOf('const RISK_FIX'),b=js.indexOf('async function lossFix');
const f=new Function(js.slice(a,b)+';return [riskSafe,riskSay]')();const o=JSON.parse(process.argv[2]);
process.stdout.write(JSON.stringify(o.map(x=>{const c={risk:x};const r=f[0](c),r2=f[0](c);return [c.risk,f[1](r),r2]})))"""
    IN = [OLD, {**OLD, "port_day_pct": 5}, {**OLD, "port_day_pct": 0}, {**OLD, "port_fix": 1}]
    O = json.loads(subprocess.run(["node", "-e", JS, R, json.dumps(IN)], capture_output=True, text=True, check=True).stdout)
    for x, (y, r1, r2) in zip(IN, O):
        z = copy.deepcopy(x); settings.risk_fix(z)
        chk([float(y[k]) for k in F] == [float(z[k]) for k in F] and y["port_fix"] == 1 and not r2, f"uygulama = bot {y}")
        yaz(y); yeni(); chk(v(settings.load()) == [float(y[k]) for k in F], "uygulamanın kaydını bot aynen kullanır")
    chk(O[0][1] == "Frenler daraltıldı: portföy günlük %8 · portföy haftalık %15 · Spot günlük kayıp %10" and "portföy günlük" not in O[1][1], f"bildirilen yalnız değişen: {O[0][1]} / {O[1][1]}")
    y = {**O[0][0], "port_week_pct": 40}; yaz(y); chk(v(settings.load())[1] == 40, "sonradan yazılan %40 geçerli")
src = open(os.path.join(R, "src/app.ts"), encoding="utf-8").read()
chk("...rk};riskSafe(orig)}" in src and "memeSafe(x); rch = riskSafe(x)}" in src and "delete d.risk.port_fix; riskSafe(d)" in open(os.path.join(R, "src/kurallar.ts"), encoding="utf-8").read(),
    "ayar ekranı, bulut kaydı ve yedekten geri yükleme işareti tanır")
shutil.rmtree(t)
print(f"{ok} geçti, {len(bad)} kaldı", *bad, sep="\n  ")
sys.exit(1 if bad else 0)
