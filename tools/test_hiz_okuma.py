"""Bağımsız borsa okumaları aynı anda yapılır; yazılan alanlar eski sıradaki sonuçla aynı kalır.
Ağ yok: sahte istemci her okumada kısa bekler. Çalıştır: python3 tools/test_hiz_okuma.py"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

ok, bad = 0, []


def chk(c, n):
    global ok
    if c:
        ok += 1
    else:
        bad.append(n)


WAIT = 0.12


class Fake:
    def __init__(self):
        self.paths = []

    def _req(self, method, path, body=None):
        self.paths.append(path)
        time.sleep(WAIT)
        if path == "/api/v5/account/balance":
            return [{"totalEq": "100", "details": [
                {"ccy": "TRY", "availBal": "40", "eqUsd": "1", "liab": "0"},
                {"ccy": "USDT", "availBal": "2", "eqUsd": "2", "liab": "0"},
            ]}]
        if path == "/api/v5/account/config":
            return [{"acctLv": "1"}]
        if "max-avail-size" in path:
            return [{"availBuy": "2"}]
        if "asset-valuation" in path:
            return [{"totalBal": "80"}]
        if "asset/balances" in path:
            return [{"ccy": "TRY", "availBal": "10"}, {"ccy": "USDT", "availBal": "1"}]
        raise RuntimeError(path)


os.environ["OKX_API_KEY"] = "k"
from bot import live, okx, run

live.OkxPrivate = Fake
okx.rate = lambda c: 40.0 if c == "USDT" else 1.0
okx.acct_rows = lambda rows: None
run._CACHE.clear()
t0 = time.perf_counter()
out = run.check_okx()
took = time.perf_counter() - t0
chk(out.get("ok") and out.get("try") == 40 and out.get("acct") == "Spot", f"hesap özeti {out}")
chk(out.get("quote_ok") is True and out.get("total_tl") == 80 and out.get("fund_tl") == 50, f"fon ve parite {out}")
# bakiye sırayla, kalan dört okuma birlikte: süre dört beklemeyi toplamaz
chk(took < WAIT * 3.2, f"hesap okuması birlikte {took:.2f} sn")

from bot import transfer as T


class G:
    ok = True

    def req(self, method, path, body=None):
        time.sleep(WAIT)
        if "asset-valuation" in path:
            return [{"totalBal": "14.15"}]
        if "asset/balances" in path:
            return [{"bal": "3", "frozenBal": "0"}]
        if "account/balance" in path:
            return [{"details": [{"ccy": "USDT", "eq": "25", "availBal": "20"}]}]
        if "max-avail-size" in path:
            return [{"availBuy": "20"}]
        if "max-withdrawal" in path:
            return [{"maxWd": "20"}]
        raise RuntimeError(path)


T._GUID["v"] = "1"
T._rate = lambda: 40.0
T.kasa_balance = lambda: {}
T._BAL.clear()
t0 = time.perf_counter()
T._balances({"g": G(), "tr": type("E", (), {"ok": False})()}, {}, 0.0)
took = time.perf_counter() - t0
got = T._BAL.get("out") or {}
chk(got.get("g_val") == 14.15 and got.get("g_fund_all") == 3 and got.get("g_trade") == 25, f"global özet {got}")
chk(took < WAIT * 4.2, f"global bakiye birlikte {took:.2f} sn")

print(f"{ok} geçti, {len(bad)} kaldı")
for x in bad:
    print(" -", x)
sys.exit(1 if bad else 0)
