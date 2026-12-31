"""Atılım'ın iki masası (kripto: deneme, hisse: deneme_h) dışarıdan tek yer gibi kullanılır: aktarımlar, eski Futures eşitlemesi, ana tur."""
from . import deneme, deneme_h

DESKS = (deneme, deneme_h)


def free():
    """İşlem hesabında iki masanın boş USDT'si: aktarımlar dokunmaz."""
    return sum(m.FREE["v"] for m in DESKS)


def wait():
    """İki masanın Fon hesabında beklediği / oraya dönmüş parası."""
    return sum(m.WAIT["v"] for m in DESKS)


def active():
    return any(m.active(m._W["R"]) for m in DESKS)


def holds(c):
    return any(m.holds(c) for m in DESKS)


def share(live, pre=None):
    """deneme.share, iki masa için art arda: (değer, boş para, ara durum, iki masanın sembolleri çıkmış liste) ya da None."""
    eq = fr = 0.0
    busy = hit = False
    for m in DESKS:
        s = m.share(live, pre)
        if s:
            hit, eq, fr, busy, live = True, eq + s[0], fr + s[1], busy or s[2], s[3]
    return (eq, fr, busy, live) if hit else None


def mine(D, c, since):
    return any(m.mine(D, c, since) for m in DESKS)


def prime(state, S=None):
    for m in DESKS:
        m.prime(state, S)


def step(state, S, N=None):
    for m in DESKS:
        try:
            m.step(state, S, N)
        except Exception as e:
            print(f"{m.TITLE} masası hatası:", e)


def trim_log(trades=False):
    for m in DESKS:
        m.trim_log(trades)


def quiesce():
    """{kayıt adı: son kayıt}: yeniden başlamadan önce (kilit ortak; eski Futures'tan sonra çağrılır)."""
    return {m.KEY: m.quiesce() for m in DESKS}


def resume():
    for m in DESKS:
        m.resume()
