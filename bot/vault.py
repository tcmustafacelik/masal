"""Gerçek hesap verilerini şifreler (PBKDF2-SHA256 + AES-GCM, WebCrypto ile uyumlu; uygulama aynı şifreyle çözer).

Anahtar: MASAL_VERI_SIFRE gizli ayarı (yalnız kayıt şifresi; borsaya erişim vermez). Tanımlı değilse eskisi gibi
OKX_API_PASSPHRASE. Açarken ikisi de denenir: veri şifresine geçişte eski şifreyle yazılmış kayıtlar da açılır.
Şifre tanımlı değilse veri yazılmaz (seal None döner): herkese açık depoya şifresiz para bilgisi gitmez (1.164.0).
"""
import base64
import hashlib
import json
import os
import zlib

ITER = 600_000  # 1.176.5: 150 bin → 600 bin (günümüzde önerilen); eski kayıtlar kendi tur sayısıyla açılır


def password():
    return (os.environ.get("MASAL_VERI_SIFRE") or "").strip() or os.environ.get("OKX_API_PASSPHRASE") or ""


def _passwords():
    """Açmada denenecek şifreler: önce yazma şifresi, sonra (geçiş için) OKX şifresi."""
    out = []
    for pw in ((os.environ.get("MASAL_VERI_SIFRE") or "").strip(), os.environ.get("OKX_API_PASSPHRASE") or ""):
        if pw and pw not in out:
            out.append(pw)
    return out


def _key(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, ITER, 32)


_SEAL = {}  # oturum boyunca aynı tuz ve anahtar: PBKDF2 (150 bin tur) her kayıtta yeniden hesaplanmaz


def seal(obj, pw=None, z=False, raw=None, level=6):
    """z: veri şifrelenmeden önce sıkıştırılır (zlib). Şifreli metin sıkışmadığı için kutu ~4-5 kat küçülür ve
    şifreleme de kısalır. Özet (uygulama 1.82+ okur) ve botun kendi kaydı (state.json) böyle yazılır; unseal iki
    biçimi de okur (1.82'den beri), bu yüzden eski bot koduna dönülse de kayıt açılır.
    raw: nesnenin önceden kodlanmış JSON metni (çağıran zaten kodladıysa ikinci kez kodlanmaz).
    level: sıkıştırma düzeyi (her turda yazılan kayıt için 1: en hızlı, kazanç neredeyse aynı)."""
    pw = pw if pw is not None else password()
    if not pw:
        return None  # şifre yok: veri şifresiz yazılmaz
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if pw not in _SEAL:
        salt = os.urandom(16)
        _SEAL[pw] = (salt, _key(pw, salt))
    salt, key = _SEAL[pw]
    iv = os.urandom(12)  # her kayıtta yeni IV (AES-GCM güvenliği için şart)
    if raw is None:
        raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    raw = raw.encode()
    if z:
        raw = zlib.compress(raw, level)
    ct = AESGCM(key).encrypt(iv, raw, None)
    b = lambda x: base64.b64encode(x).decode()
    box = {"enc": 1, "iter": ITER, "salt": b(salt), "iv": b(iv), "ct": b(ct)}
    if z:
        box["z"] = 1
    return box


def is_sealed(x):
    return isinstance(x, dict) and x.get("enc") == 1 and "ct" in x


_OPEN = {}


def unseal(box, pw=None):
    """Şifreli değilse olduğu gibi döner; çözülemezse ValueError. pw verilmezse veri şifresi ve OKX şifresi denenir."""
    if not is_sealed(box):
        return box
    pws = [pw] if pw is not None else _passwords()
    if not any(pws):
        raise ValueError("Şifre yok")
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    d = lambda k: base64.b64decode(box[k])
    raw = None
    for p in pws:
        ck = (p, box["salt"], box.get("iter", ITER))
        if ck not in _OPEN:  # aynı tuzla anahtar bir kez türetilir (her tur 150 bin PBKDF2 turu yapılmasın)
            _OPEN[ck] = hashlib.pbkdf2_hmac("sha256", p.encode(), d("salt"), box.get("iter", ITER), 32)
        try:
            raw = AESGCM(_OPEN[ck]).decrypt(d("iv"), d("ct"), None)
            break
        except Exception:
            continue
    if raw is None:
        raise ValueError("Şifre uyuşmuyor")
    if box.get("z"):
        raw = zlib.decompress(raw)
    return json.loads(raw)
