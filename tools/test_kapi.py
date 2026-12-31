"""Sabah / akşam özeti. python3 tools/test_kapi.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

ok, bad = 0, []
def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c: bad.append(n)

# 1.183.12 sabah/akşam özeti
from bot import baskatip as BK
body = BK.build({"gspotr": {"eq": 30}}, S={"lev": {"hold": False}, "gspot": {"on": True, "real": True}})
chk("kapalı" not in body, "özet: kapı açıkken yazılmaz")
print("EKSİK", bad); print(f"SONUÇ {ok} / {ok + len(bad)}"); sys.exit(1 if bad else 0)
