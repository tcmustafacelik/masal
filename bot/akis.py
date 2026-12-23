"""Masa akışı (1.190.0): son 24 saatte sinyal veren coin/token → masa kontrolünden geçen → elenme sebebi.
Yalnız sayım ve ekran içindir; hiçbir alım-satım kararı buradan okunmaz."""
import time

KEEP = 24 * 3600_000


def _init(D):
    if D.get("flow_v") != 2:  # 1.190.1: gerçek masanın sonucu da sayılıyor; eski yarım sayımla karışmasın
        D.update(flow={}, flow_t0=int(time.time() * 1000), flow_v=2)
    return D["flow"]


def note(D, key, ts, bad, table):
    """Aynı coin/token bir kez sayılır; geçen 24 saat boyunca geçti kalır, elenen son sebebiyle durur. bad: engel yazısı
    (yoksa geçti); table: (başlangıç, kısa sebep) çiftleri. Emir yolundan çağrılır: hiçbir durumda hata vermez."""
    try:
        F = _init(D)
        old = F.get(key)
        if old and old[1] == "ok" and ts - old[0] < KEEP:
            return
        F[key] = [ts, next((k for a, k in table if str(bad).startswith(a)), "fren") if bad else "ok"]
        if len(F) > 50:
            D["flow"] = {k: v for k, v in F.items() if ts - v[0] < KEEP}
    except Exception as e:
        print("Akış sayımı yazılamadı:", e)


def real(R, key, had, bad, table):
    """Gerçek masanın sonucu (emir işlendikten sonra): alındı, reddedildi (bad) ya da sonucu bekleniyor."""
    try:
        now = int(time.time() * 1000)
        if key in R["pos"] and not had:
            return note(R, key, now, None, table)
        if key in (R.get("opening") or {}):
            bad = "sonuç bekleniyor"
        if bad:
            note(R, key, now, bad, (("sonuç bekleniyor", "sonuç bekleniyor"), *table))
    except Exception as e:
        print("Akış sayımı yazılamadı:", e)


def _top(d):
    return sorted(([k, n] for k, n in d.items()), key=lambda x: -x[1])


def public(D, want=None, R=None):
    """{sig: sinyal veren, ok: kontrolden geçen, red: [[sebep, sayı], …], got: gerçek masanın aldığı (masa kapalıysa None),
    no: geçip de gerçek masanın almadıkları}. want(key): yalnız bu masanınkiler; R: gerçek masa kaydı."""
    D = D if isinstance(D, dict) else {}
    live = R if isinstance(R, dict) and R.get("on") else None
    _init(D)
    ts, red, no, ok, got = time.time() * 1000, {}, {}, 0, 0
    for key, (t, k) in (D.get("flow") or {}).items():
        if ts - t >= KEEP or (want and not want(key)):
            continue
        if k != "ok":
            red[k] = red.get(k, 0) + 1
            continue
        ok += 1
        r = (live.get("flow") or {}).get(key) if live else None
        if not r or r[0] < t:
            continue
        if r[1] == "ok" or (r[1] == "sonuç bekleniyor" and key in (live.get("pos") or {})):
            got += 1
        else:
            no[r[1]] = no.get(r[1], 0) + 1
    return {"t0": D["flow_t0"], "sig": ok + sum(red.values()), "ok": ok, "red": _top(red), "got": got if live else None, "no": _top(no)}
