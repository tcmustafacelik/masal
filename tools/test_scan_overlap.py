"""Ağ ve gerçek emir olmadan sıra, bekleme ve hata yolları."""
import sys
import time
from pathlib import Path
from threading import Event
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bot import deneme as d, meme as m


def test_candles():
    release = Event()
    def candle(c, dk):
        if c == 'B':
            release.wait(2)
            raise TimeoutError()
        return c
    with patch.object(d, '_candles', candle):
        it = d._topla(['A', 'B', 'C'], 15)
        try:
            assert next(it) == ('A', 'A')
        finally:
            release.set()
        rest = list(it)
        assert rest[0][0] == 'B' and isinstance(rest[0][1], TimeoutError)
        assert rest[1] == ('C', 'C')
        assert not list(d._topla([], 15))


def test_tokens():
    dex, trend = Event(), Event()
    calls = []
    def get(url, **kw):
        calls.append(url)
        if url.startswith(m.GT):
            trend.set()
            if not dex.wait(2):
                raise TimeoutError()
            return {'data': [{'relationships': {'base_token': {'data': {'id': 'solana_' + x}}}} for x in ['A', 'C']]}
        dex.set()
        if not trend.wait(2):
            raise TimeoutError()
        return [{'chainId': 'solana', 'tokenAddress': x} for x in ['B', 'A', 'B']]
    cache = {'last': 0, 'i': 0, 'pages': {'old': (time.time() - 601, ['expired'])}}
    with patch.object(m, '_TREND', cache), patch.object(m, 'is_mint', bool), patch.object(m, '_get', get):
        assert m._candidates() == (['B', 'A', 'C'], {'B', 'A'})
        assert len(calls) == 4
        assert m._candidates() == (['B', 'A', 'C'], {'B', 'A'})
        assert len(calls) == 7


if __name__ == '__main__':
    test_candles()
    test_tokens()
