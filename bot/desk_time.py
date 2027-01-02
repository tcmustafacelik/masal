"""Salt okunur süre ölçümleri. Süreç yenilenince sayaçlar sıfırlanır."""
import threading
import time
from collections import deque
from functools import wraps

_samples = {}
_lock = threading.Lock()


def record(key, seconds):
    """Gözlem hatası işlem yolunu kesemez. Her anahtar sabit ve dahili."""
    try:
        if seconds < 0:
            return
        item = (round(seconds * 1000), int(time.time() * 1000))
        with _lock:
            if key not in _samples:
                _samples[key] = deque(maxlen=30)
            _samples[key].append(item)
    except Exception:
        pass


def timed(key):
    def decorate(fn):
        @wraps(fn)
        def run(*args, **kwargs):
            start = time.monotonic()
            try:
                return fn(*args, **kwargs)
            finally:
                record(key, time.monotonic() - start)
        return run
    return decorate


def snapshot():
    """Son, ortalama, tepe (ms), örnek sayısı, son ölçüm zamanı."""
    with _lock:
        data = {k: list(v) for k, v in _samples.items() if v}
    result = {}
    for key, items in data.items():
        ms = [v for v, _ in items]
        result[key] = [ms[-1], round(sum(ms) / len(ms)), max(ms), len(ms), items[-1][1]]
    return result
