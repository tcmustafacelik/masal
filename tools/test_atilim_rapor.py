"""1.243.0 Atılım: giriş kuralı bazında kapanış istatistiği yalnız raporlama içindir. Ağ/emir yok."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import deneme

rows = [
    {"rule": "kırılım", "pnl": 4.0},
    {"rule": "kırılım", "pnl": -2.0},
    {"rule": "VWAP", "pnl": -3.0},
    {"rule": "VWAP", "pnl": -1.0, "part": True},
    {"rule": "fonlama dönüşü", "pnl": 0.0},
    {"rule": "başka", "pnl": 100.0},
]
got = deneme._rule_stats(rows)
assert got == [
    {"rule": "kırılım", "closed": 2, "wins": 1, "win_rate": 50, "pnl": 2.0, "avg": 1.0},
    {"rule": "VWAP", "closed": 1, "wins": 0, "win_rate": 0, "pnl": -3.0, "avg": -3.0},
    {"rule": "fonlama dönüşü", "closed": 1, "wins": 0, "win_rate": 0, "pnl": 0.0, "avg": 0.0},
]
assert deneme._rule_stats([])[0]["win_rate"] is None
print("Atılım kural raporu: 7/7")
