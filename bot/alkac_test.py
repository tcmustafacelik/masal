"""Al-kaç ölçümü: Kurallar 'Şimdi test et' ve haftalık yenileme. Ayrı süreçte, bir masa bir kez.
Sonuç yalnız kayda yazılır. Canlı kural değişmez, masa kapanmaz, öneri uygulanmaz."""
import json
import os
import subprocess
import sys
import time

WHO = {"kyen": "fut", "gyen": "global", "hsec": "hisse", "syen": "spot", "atilim": "atilim", "simya": "simya"}
EVERY = 7 * 86400
_TH = {"p": None, "desk": "", "man": ""}


def busy():
    p = _TH.get("p")
    return bool(p is not None and p.poll() is None)


def _A(state):
    A = state.get("alkac")
    if not isinstance(A, dict):
        A = state["alkac"] = {}
    if not isinstance(A.get("meas"), dict):
        A["meas"] = {}
    if not isinstance(A.get("mq"), dict):
        A["mq"] = {}
    return A


def queue(state, who):
    desk = WHO.get(who)
    if not desk:
        return "bilinmeyen masa"
    A = _A(state)
    A["mq"][desk] = {"ts": int(time.time()), "who": who}
    return ""


def _start(desk, man=""):
    if busy():
        return False
    root = os.path.join(os.path.dirname(__file__), "..")
    _TH["p"] = subprocess.Popen([sys.executable, "-m", "bot.alkac_olc", desk], cwd=root,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    _TH["desk"], _TH["man"] = desk, man
    return True


def _collect(state):
    p = _TH.get("p")
    if p is None or p.poll() is None:
        return
    out, err = p.communicate()
    desk = _TH.get("desk")
    _TH.update(p=None, desk="", man="")
    A = _A(state)
    A["mq"].pop(desk, None)
    try:
        rec = json.loads(out.strip().splitlines()[-1])
    except Exception:
        rec = {"desk": desk, "err": (err or "ölçüm okunamadı")[:160]}
    rec["ts"] = int(time.time())
    A["meas"][desk] = rec
    A["meas_ts"] = rec["ts"]


def tick(state, S):
    """Al-kaç açıkken çağrılır. Eski yenileyici taraması bu turda başlamaz (çağıran atlar)."""
    from . import alkac, kurallar
    if not alkac.on(S):
        return
    _collect(state)
    if busy() or kurallar.scanning():
        return
    A = _A(state)
    for desk, q in list(A["mq"].items()):
        if _start(desk, (q or {}).get("who") or ""):
            return
    now = time.time()
    for desk in ("spot", "global", "fut", "hisse", "atilim"):
        ts = float((A["meas"].get(desk) or {}).get("ts") or 0)
        if now - ts >= EVERY:
            _start(desk)
            return
    if "simya" not in A["meas"]:
        A["meas"]["simya"] = {"desk": "simya", "none": True, "ts": int(now),
                              "why": "Simya için uzun mum geçmişi yok; ölçüm yapılamaz."}


def stop(state):
    p = _TH.get("p")
    if p is not None and p.poll() is None:
        p.terminate()
    _TH.update(p=None, desk="", man="")
    if isinstance(state.get("alkac"), dict):
        state["alkac"]["mq"] = {}


def public(state):
    A = state.get("alkac") if isinstance(state.get("alkac"), dict) else {}
    meas = A.get("meas") if isinstance(A.get("meas"), dict) else {}
    out = {}
    for desk, r in meas.items():
        if not isinstance(r, dict):
            continue
        out[desk] = {k: r.get(k) for k in ("ts", "train", "test", "n", "dd", "better", "none", "why", "err", "ok")}
        best = r.get("best") if isinstance(r.get("best"), dict) else None
        if best:
            out[desk]["best"] = best.get("name")
            out[desk]["best_test"] = best.get("test")
    q = A.get("mq") if isinstance(A.get("mq"), dict) else {}
    return {"meas": out, "busy": busy(), "q": list(q)}
