"""1.183.23 kod denetimi (ek paket istemez): bot dosyalarında tanımsız ad kalmasın, Spot bakiye eşleştirmesi gerçekten çalışsın.
Neden: _spot_sync içinde tanımsız "state" vardı; try/except hatayı yutuyor, OKX TR'deki elle alım / satım masaya hiç
yansımıyordu ve hiçbir test bunu görmüyordu. python3 tools/test_kod.py"""
import builtins, glob, os, symtable, sys, time
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)

ok, bad = 0, []
def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c: bad.append(n)

KNOWN = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__package__", "__spec__"}
def undefined(path):
    top = symtable.symtable(open(path, encoding="utf-8").read(), path, "exec")
    have, need = {s.get_name() for s in top.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()}, set()
    def walk(t):
        for s in t.get_symbols():
            if t is not top and s.is_global() and s.is_assigned():
                have.add(s.get_name())  # "global x" ile işlev içinde kurulan ad
            if s.is_referenced() and (s.is_global() or t is top):
                need.add((s.get_name(), t.get_name()))
        for c in t.get_children():
            walk(c)
    walk(top)
    return sorted(f"{n} ({w})" for n, w in need if n not in have and n not in KNOWN)

for f in sorted(glob.glob(os.path.join(ROOT, "bot", "*.py"))):
    u = undefined(f)
    chk(not u, f"{os.path.basename(f)}: tanımsız ad {u}")

from bot import run
calls = {}
class Live:
    armed = True
    s = {"positions": {"AVAX-TRY": {"lots": [{"qty": 0.5}]}}, "hold_ck": time.time() * 1000}
    api = None
    def resolve_unsure(self): pass
    def reconcile(self, snap=None): pass
    def cancel_orphans(self, own, have=None): pass
    def check_holdings(self, **k): calls["check"] = k
    def adopt_hand(self, have, free, quote, ts): calls["adopt"] = (have, free)
def go(okx):
    calls.clear()
    run._SPOT.clear()
    run._SPOT.update(out={"have": {"AVAX": 0.5, "SOL": 1.0}, "qty": {}, "pending": set(), "ts": 1}, orph=time.time() * 1000)
    run._spot_sync(Live(), {"okx": okx} if okx else {})
now = time.time() * 1000
go({"ok": True, "try": 100.0, "cash_tl": 250.0, "ts": now})
chk("check" in calls and "adopt" in calls, "Spot: elle satış / elle alım kontrolü çalışır")
chk(calls.get("check", {}).get("free") == 250.0 and calls.get("adopt", (0, 0))[1] == 250.0, "Spot: borsadaki boş nakit kontrole gider")
go({"ok": True, "try": 100.0, "usdt_tl": 40.0, "ts": now})
chk(calls.get("check", {}).get("free") == 140.0, "Spot: cash_tl yoksa TL + USDT karşılığı")
go({"ok": True, "try": 100.0, "ts": now - 600_000})
chk("check" in calls and calls["check"]["free"] is None, "Spot: bayat hesap okuması nakit kanıtı sayılmaz")
go(None)
chk("adopt" in calls and calls["adopt"][1] is None, "Spot: hesap henüz okunmadıysa hata vermez")
print("EKSİK", bad); print(f"SONUÇ {ok} / {ok + len(bad)}"); sys.exit(1 if bad else 0)
