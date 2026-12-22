"""1.184.1 belirsiz borsa yanıtı ret sayılmaz: 502 / boş yanıt / "zaman aşımı" (50004) gelen para gönderimi "başarısız"
sayılmaz, ikinci kez gönderilmez; önce borsaya sorulur. Ağ yok.  Çalıştır: python3 tools/test_yanit.py"""
import io, json, os, sys, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import gspot, kaldirac_gercek as F, transfer as T

ok, bad = 0, []


def chk(c, n):
    global ok
    ok += 1 if c else 0
    if not c:
        bad.append(n)


T._pace = lambda *a: None
T.time.sleep = lambda s: None
ANS, SENT = [], []


def urlopen(r, timeout=0):
    SENT.append((r.get_method(), r.full_url))
    c, b = ANS.pop(0)
    if c != 200:
        raise urllib.error.HTTPError(r.full_url, c, "x", {}, io.BytesIO(b))
    return io.BytesIO(b)


T.urllib.request.urlopen = urlopen
X = T.Ex("https://test", "OKXG")


def go(m, *a):
    ANS[:], SENT[:] = list(a), []
    try:
        return X.req(m, "/api/v5/asset/withdrawal", {"a": 1} if m == "POST" else None)
    except Exception as e:
        return e


J = lambda c, d=None: (200, json.dumps({"code": c, "msg": "m", "data": d or []}).encode())
for n, a in {"502 boş": (502, b""), "502 sayfa": (502, b"<html>"), "504 {}": (504, b"{}"), "200 boş": (200, b""), "liste": (200, b"[]"),
             "zaman aşımı kodu": J("50004"), "sistem hatası kodu": J("50026")}.items():
    e = go("POST", a)
    chk(isinstance(e, OSError) and T._net_err(e), f"{n}: sonuç bilinmiyor sayılır {e!r}")
    chk(len(SENT) == 1, f"{n}: gönderim kendiliğinden yinelenmez")
    chk(not gspot._rejected(e) and not F._rejected(e), f"{n}: ret sayılmaz")
e = go("POST", J("58350"))
chk(isinstance(e, RuntimeError) and not T._net_err(e), "açık ret, ret olarak kalır")
e = go("POST", (401, json.dumps({"code": "50111", "msg": "anahtar"}).encode()))
chk(isinstance(e, RuntimeError), "HTTP hatasıyla gelen açık ret, ret olarak kalır")
chk(go("GET", (502, b""), J("0", [{"x": 1}])) == [{"x": 1}] and len(SENT) == 2, "okuma bir kez yeniden denenir")
e = go("GET", (502, b""), (502, b""))
chk(isinstance(e, OSError) and len(SENT) == 2, "okuma ikinci kez de olmazsa bırakılır")
chk(go("POST", J("0", [{"wdId": "1"}])) == [{"wdId": "1"}], "olağan yanıt değişmedi")

# Spot (OKX TR): okuma 502'de bir kez yeniden denenir; emir ve açık HTTP reddi yinelenmez
for k in ("OKX_API_KEY", "OKX_API_SECRET", "OKX_API_PASSPHRASE"):
    os.environ[k] = "test"
from bot import live
Y = live.OkxPrivate()


def tr(m, *a):
    ANS[:], SENT[:] = list(a), []
    try:
        return Y._req(m, "/api/v5/x", {"a": 1} if m == "POST" else None)
    except Exception as e:
        return e


chk(tr("GET", (502, b""), J("0", [{"x": 1}])) == [{"x": 1}] and len(SENT) == 2, "Spot: okuma 502'de yeniden denenir")
chk(tr("GET", (200, b""), J("0", [{"x": 1}])) == [{"x": 1}], "Spot: boş yanıtta okuma yeniden denenir")
chk(isinstance(tr("GET", (502, b""), (502, b"")), Exception) and len(SENT) == 2, "Spot: okuma en çok bir kez yinelenir")
chk(isinstance(tr("POST", (502, b"")), Exception) and len(SENT) == 1, "Spot: emir kendiliğinden yinelenmez")
chk(isinstance(tr("GET", (401, b"{}")), Exception) and len(SENT) == 1, "Spot: açık HTTP reddi yinelenmez")

print(*("KALDI  " + n for n in bad), sep="\n")
print(f"SONUÇ {ok} / {ok + len(bad)}")
sys.exit(1 if bad else 0)
