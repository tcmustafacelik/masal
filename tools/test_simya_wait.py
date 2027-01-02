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


class Borsa:
    """Sahte OKX Global. t: İşlem'deki boş USDT · f: Fon · gec: taşınan paranın görünmesi için gereken okuma sayısı"""

    def __init__(self, t, f, gec=0, sinir=True, al=None):
        self.t, self.f, self.gec, self.sinir, self.yol, self.emir, self.ok, self.al = t, f, gec, sinir, 0.0, [], True, al

    def funding(self, c, total=False):
        return self.f if c == "USDT" else (self.emir[0] / 100 if self.emir else 0.0)

    def trading(self, c):
        if self.yol:
            self.gec -= 1
            if self.gec < 0:
                self.t, self.yol = self.t + self.yol, 0.0
        return self.t

    def move(self, c, a, frm, to, cid=None):
        if c != "USDT":
            return
        if frm == transfer.FUNDING:
            self.f -= a
            self.t, self.yol = (self.t, a) if self.gec else (self.t + a, 0.0)
            if self.al:
                self.al(self)
        else:
            self.t, self.yol = self.t + self.yol - a, 0.0
            self.f += a

    def moved(self, cid):
        return None

    def market(self, inst, side, sz, quote=False, cl=None):
        assert float(sz) <= self.t + 1e-9, "borsada olmayan para harcanamaz"
        self.t -= float(sz)
        self.emir.append(float(sz))
        return {"ordId": "1"}

    def find_order(self, inst, cl):
        return None

    def req(self, method, path, body=None):
        if "max-avail-size" in path:
            if not self.sinir:
                raise RuntimeError("50030")
            return [{"availBuy": str(self.t)}]
        if "max-withdrawal" in path:
            return [{"maxWd": str(self.t)}]
        if "trade/order" in path:
            return [{"accFillSz": str(self.emir[0] / 100), "state": "filled"}]
        return [{"wdId": "w"}] if method == "POST" else []


def masa():
    """Masanın kaydı İşlem'deki gerçek paradan fazla (ör. kullanıcı parayı OKX'ten elle çekti): Fon'dan taşınan para yine gider,
    masanın İşlem'deki gerçek parasına dokunulmaz."""
    def gonder(g, kayit, amt=10.0, spot=0.0, **k):
        job = {"id": "x1", "dir": "g2m", "amt": amt, "stage": "new", "ts": int(m.time.time() * 1000), **k}
        X = {"jobs": [job], "log": []}
        with patch.object(m.time, "sleep"), patch.object(atilim, "free", side_effect=kayit if callable(kayit) else lambda: kayit), \
                patch.dict(gspot.PHYS, v=spot, busy=False), patch.dict(gspot.FUNDRES, v=0.0), patch.dict(transfer.MRES, v=0.0), \
                patch.dict(transfer.HOLD, v=0.0), patch.object(m, "_px", lambda: 100.0), \
                patch.object(m, "_g_sol_chain", lambda g: ("SOL-Solana", 0.001, 0.01, True, True)), \
                patch.dict(m.G._W, R={"addr": "A"}):
            try:
                m._g2m(g, job, X, Mock(), lambda X, t: None, {})
            except RuntimeError as e:
                return job, str(e)
        return job, ""

    for eksik in (0.0, 0.2, 4.0, 7.6, 20.0):     # kayıt - gerçek
        for k in ({}, {"pct": 100}):
            g = Borsa(20.0, 10.0)
            job, e = gonder(g, 20.0 + eksik, **k)
            assert not e and len(g.emir) == 1 and 9.7 <= g.emir[0] <= 10, (eksik, k, e)
            assert g.t >= 20.0 - 1e-9, "masanın gerçek parası eksilmez"
    g = Borsa(20.0, 10.0, gec=8)                 # fark + geç yansıma birlikte
    assert not gonder(g, 27.6)[1] and g.t >= 20.0
    g = Borsa(20.0, 10.0, gec=99)                # hiç görünmezse emir yok, para Fon'da
    job, e = gonder(g, 27.6)
    assert "SOL emri verilmedi" in e and not g.emir and abs(g.f - 10) < 1e-9 and abs(g.t - 20) < 1e-9 and not job.get("moved")
    g = Borsa(20.0, 0.0)                         # Fon boşken masanın parası alınmaz
    assert gonder(g, 27.6)[1] and not g.emir and g.t == 20.0
    g = Borsa(20.0, 10.0, sinir=False)           # OKX sınırı okunamıyorsa fark hesaba katılmaz (eski, sıkı hesap)
    assert gonder(g, 27.6)[1] and not g.emir and abs(g.f - 10) < 1e-9
    kayit = [27.6]                               # o arada masa teminat ayırdı: borsa ve kayıt birlikte düşer
    g = Borsa(20.0, 10.0, al=lambda b: (setattr(b, "t", b.t - 6), kayit.__setitem__(0, 21.6)))
    assert not gonder(g, lambda: kayit[0])[1] and g.t >= 14.0 - 1e-9
    g = Borsa(20.0, 10.0, al=lambda b: setattr(b, "t", b.t - 6))  # kayıt henüz düşmedi: sıkı davranır, emir yok
    assert gonder(g, 27.6)[1] and not g.emir


if __name__ == "__main__":
    check([0] * 6 + [11], "tr", True, 7)
    check([0] * 9, "tr", False, 9)
    check([11] * 9, "tr", False, 9, 11)
    check([0] * 9, "k", False, 9)          # KASA'dan / elle gelen parada da aynı bekleme
    check([0] * 6 + [11], "", True, 7)
    check([11], "tr", True, 1)
    masa()
    print("tamam")
