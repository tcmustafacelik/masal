"""Yutulan kod hataları: bir masa hata verse de öbürleri çalışsın diye hataların çoğu yakalanıp günlüğe yazılır. Ağ hatası
için doğru olan bu yol, gerçek kod hatasını (tanımsız ad, yanlış tür) da haftalarca gizleyebilir (1.183.23'te onarılan Spot
eşleştirmesi böyle fark edilmemişti). Günlüğe yazılan kod hataları burada sayılır ve telefona günde en çok bir kez bildirilir."""
import builtins
import time

KIND = (NameError, AttributeError, TypeError, ImportError)  # ağ / borsa hataları (OSError, RuntimeError, ValueError…) değil
MIN = 3  # tanımsız ad hemen; ötekiler (borsanın eksik yanıtından da doğabilir) bu kadar yinelenince bildirilir
_N = {}  # {"yer: hata": kaç kez}
_print = builtins.print


_DAY = {"d": ""}


def _note(args):
    e = next((a for a in args if isinstance(a, KIND)), None)
    if e is None:
        return
    d = time.strftime("%Y-%m-%d")
    if _DAY["d"] != d:  # sayaç günlük: günler boyunca birikip eşiği aşan seyrek hata bildirilmez
        _DAY["d"] = d
        _N.clear()
    if len(_N) >= 50:
        _N.pop(next(iter(_N)))  # sınır dolunca en eski anahtar düşer, yeni hata yine sayılır
    where = next((a for a in args if isinstance(a, str)), "").strip(" :")
    k = f"{where}: {type(e).__name__} {e}"[:160]
    _N[k] = _N.get(k, 0) + (MIN if isinstance(e, NameError) else 1)


def install():
    """Günlüğe yazan bütün yerler `print("… yapılamadı:", e)` kalıbını kullanır: tek noktadan izlenir, çıktı değişmez."""
    def p(*args, **kw):
        try:
            _note(args)
        except Exception:
            pass  # izleme, günlüğe yazmayı asla engellemesin
        return _print(*args, **kw)
    builtins.print = p


def report(state, N, now=None):
    """Her tur: eşiği aşan yeni kod hatasını bildirir (aynı hata günde bir)."""
    now = now or time.time()
    old = state.get("kodh") if isinstance(state.get("kodh"), dict) else {}
    new = [k for k, n in list(_N.items()) if n >= MIN and now - float(old.get(k) or 0) > 86400]
    if new:
        for k in new:
            N.add("alerts", "Botta kod hatası var", f"{k}. Bot çalışıyor ama bu iş yapılamıyor; Claude'a bu yazıyı gönder.", 4, ["warning"])
        old = {**old, **{k: now for k in new}}
        state["kodh"] = {k: t for k, t in old.items() if now - float(t) < 7 * 86400}
