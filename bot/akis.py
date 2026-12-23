"""Masa akışı (1.190.0): son 24 saatte sinyal veren coin/token → masa kontrolünden geçen → elenme sebebi.
Yalnız sayım ve ekran içindir; hiçbir alım-satım kararı buradan okunmaz."""
import time

KEEP = 24 * 3600_000


def note(D, key, ts, bad, table):
    """Aynı coin/token bir kez sayılır, son kararı geçerlidir. bad: engel yazısı (yoksa geçti); table: (başlangıç, kısa sebep) çiftleri."""
    F = D.setdefault("flow", {})
    F[key] = [ts, next((k for a, k in table if str(bad).startswith(a)), "fren") if bad else "ok"]
    if len(F) > 50:
        D["flow"] = {k: v for k, v in F.items() if ts - v[0] < KEEP}


def public(D, want=None):
    """{sig: sinyal veren, ok: geçen, red: [[sebep, sayı], …] çoktan aza}. want(key): yalnız bu masanınkiler."""
    ts, red, ok = time.time() * 1000, {}, 0
    t0 = D.setdefault("flow_t0", int(ts)) if D else int(ts)  # sayımın başladığı an: ilk 24 saatte ekranda yazılır
    for key, (t, k) in ((D or {}).get("flow") or {}).items():
        if ts - t >= KEEP or (want and not want(key)):
            continue
        if k == "ok":
            ok += 1
        else:
            red[k] = red.get(k, 0) + 1
    return {"t0": t0, "sig": ok + sum(red.values()), "ok": ok, "red": sorted(([k, n] for k, n in red.items()), key=lambda x: -x[1])}
