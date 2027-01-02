"""Simya için çevrimdışı ön kontrol. Ağ ve gerçek emir yok."""
import sys
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bot import meme_aktar as m, transfer, atilim, gspot


def check(values, via, expected, attempts, reserve=0):
    g = Mock()
    g.trading.side_effect = values
    job = dict(via=via, wait=True, moved=True, plan={"f": 10.0}, clOrd="test")
    with patch.object(m.time, "sleep"), patch.object(transfer, "_g_ask", return_value=20), \
            patch.object(atilim, "free", return_value=reserve), patch.dict(gspot.PHYS, v=0):
        try:
            m._buy_sol(g, job, 10, 1, {}, Mock())
        except RuntimeError as exc:
            assert not expected and "SOL emri verilmedi" in str(exc), exc
            if reserve:
                assert "vadeli rezervi" in str(exc)
        assert g.trading.call_count == attempts
        assert g.market.call_count == int(expected)
        g.move.assert_not_called()


if __name__ == "__main__":
    check([0] * 6 + [11], "tr", True, 7)
    check([0] * 9, "tr", False, 9)
    check([11] * 9, "tr", False, 9, 11)
    check([0] * 6, "k", False, 6)
    check([11], "tr", True, 1)
