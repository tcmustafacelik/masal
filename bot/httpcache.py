"""Herkese açık HTTP GET: gzip + iş parçacığı başına açık bağlantı.

urllib her istekte yeni TCP + TLS kurar. Global spot fiyat listesi ~0,8 sn'de bir, Futures fiyatları
3 sn'de bir, Simya DexScreener 5 sn'de bir okunur. Bağlantı açık kalınca sonraki istekler el sıkışmaz;
gzip ile Global spot fiyat listesi ~395 KB yerine ~107 KB iner. Emir / aktarım istemcileri bu modülü
kullanmaz: POST yeniden denenmez, imzalı istek yolu değişmez.

Vekil sunucu tanımlıysa urllib'e düşülür (tünel keep-alive burada yok). Zaman aşımında yeniden
denenmez. Yalnız boşta kapanmış bağlantıda (hata hemen gelir) bir kez yeni bağlantı açılır.
"""
import gzip
import http.client
import io
import json
import ssl
import threading
import urllib.error
import urllib.request
from urllib.parse import urlsplit

_TLS = threading.local()
_RETRY = (http.client.RemoteDisconnected, http.client.CannotSendRequest, http.client.ResponseNotReady,
          BrokenPipeError, ConnectionResetError, ConnectionAbortedError, ssl.SSLEOFError, ssl.SSLZeroReturnError)


def _pool():
    d = getattr(_TLS, "c", None)
    if d is None:
        d = _TLS.c = {}
    return d


def _close(key):
    c = _pool().pop(key, None)
    if c is not None:
        try:
            c.close()
        except Exception:
            pass


def _decode(raw, encoding, limit):
    if encoding == "gzip":
        raw = gzip.decompress(raw)
    if limit and len(raw) > limit:
        raise ValueError("yanıt çok büyük")
    return raw


def _urllib(url, timeout, headers, limit):
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(limit + 1) if limit else r.read()
            if limit and len(raw) > limit and r.headers.get("Content-Encoding") != "gzip":
                raise ValueError("yanıt çok büyük")
            raw = _decode(raw, r.headers.get("Content-Encoding"), limit)
            return raw
    except urllib.error.HTTPError:
        raise


def _connect(parts, timeout):
    if parts.scheme == "https":
        return http.client.HTTPSConnection(parts.hostname, parts.port or 443, timeout=timeout)
    if parts.scheme == "http":
        return http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=timeout)
    raise ValueError("desteklenmeyen adres: " + parts.scheme)


def get_bytes(url, timeout=10, headers=None, limit=0):
    """GET gövdesi (gzip açılmış). limit > 0 ise açılmış gövde bu boyutu aşınca ValueError."""
    hdrs = {"User-Agent": "masal/1.0", "Accept-Encoding": "gzip", "Connection": "keep-alive"}
    if headers:
        hdrs.update(headers)
        hdrs.setdefault("Accept-Encoding", "gzip")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("geçersiz adres")
    if urllib.request.getproxies().get(parts.scheme):
        return _urllib(url, timeout, hdrs, limit)
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    key = (parts.scheme, parts.hostname, parts.port or (443 if parts.scheme == "https" else 80), timeout)
    last = None
    for attempt in (0, 1):
        pool = _pool()
        fresh = key not in pool
        if fresh:
            pool[key] = _connect(parts, timeout)
        c = pool[key]
        try:
            c.request("GET", path, headers=hdrs)
            r = c.getresponse()
            raw = r.read(limit + 1) if limit else r.read()
        except _RETRY as e:
            _close(key)
            last = e
            if fresh or attempt:
                raise
            continue  # boşta bekleyen bağlantı kapanmış: yenisiyle bir kez daha
        except Exception:
            _close(key)
            raise
        if r.will_close:
            _close(key)
        enc = r.getheader("Content-Encoding")
        if limit and enc != "gzip" and len(raw) > limit:
            raise ValueError("yanıt çok büyük")
        if r.status != 200:
            body = raw
            try:
                body = _decode(raw, enc, 0)
            except Exception:
                pass
            raise urllib.error.HTTPError(url, r.status, r.reason, r.headers, io.BytesIO(body))
        return _decode(raw, enc, limit)
    raise last


def get_json(url, timeout=10, headers=None, limit=0):
    return json.loads(get_bytes(url, timeout=timeout, headers=headers, limit=limit))
