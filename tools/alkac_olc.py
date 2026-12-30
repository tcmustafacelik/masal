"""Al-kaç adaylarının geçmiş ölçümü. Yalnız herkese açık OKX mumu ve fonlama okur; emir vermez, docs/data yazmaz.

Çalıştır: python3 tools/alkac_olc.py
Hesap bot/alkac_olc.py ile aynıdır: seçim ilk 120 gün, doğrulama son 60 gün.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot.alkac_olc import *  # noqa: F401,F403
from bot.alkac_olc import main

if __name__ == "__main__":
    main()
