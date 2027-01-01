"""Testler için: bot/mum.py belleğine sahte mum koyar, ağa çıkmaz."""
from bot import alkac, mum

mum.kick = lambda *a, **k: None


def koy(inst, host=mum.OKX, kir=True, hacim=2.0, n=None, son=0, px=10.0, gec=0):
    """Düz seyreden bir coin; kir: son mum kanalın üstünde kapanır. gec: son kaç mum eksik. Dönen: son mumun açılışı."""
    dk = alkac.dk()
    q, n = dk * 60_000, n or 16 * 60 // dk + 5
    t0 = mum.last(dk) - gec * q
    R = [(t0 - (n - 1 - i) * q, px * 1.001, px * .999, px, 100.0) for i in range(n)]
    R[-1] = (t0, px * (1.02 if kir else 1.0005), px * .999, son or px * (1.01 if kir else 1), 100.0 * hacim)
    mum._R[(host, inst, dk)] = R
    return t0
