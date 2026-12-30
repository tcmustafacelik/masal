"""Simya masası (GERÇEK): sinyal motorunun (meme.py ajanları) al/sat kararlarını Simya sıcak cüzdanında gerçek parayla uygular.

Bütçe: cüzdandaki SOL ve tokenlerin değeri (sabit değil; eşitlemeyle okunur). Para kullanıcının elle aktarımıyla
(Global → Simya) ya da açıksa Simya payıyla (dışarıdan gelen yatırmanın yüzdesi; transfer._mpay_step, aynı g2m yolu)
gelir, KASA'ya elle gider. Kâr masada kalır: girişler boş SOL'un yüzdesi olduğu için kasa büyüdükçe büyür.
Aktarımlar kâr/zarar sayılmaz (başlangıç değeri düzeltilir).

Cüzdan: Trust Wallet'ta ayrı açılan Simya cüzdanı. Anahtar GitHub gizli ayarından gelir (MEME_SOL_SEED: 12 kelime
ya da MEME_SOL_KEY: özel anahtar); hiçbir yere yazılmaz, kaydedilmez. Kelimelerden üretilen adres ayarlardaki
meme.wallet adresiyle birebir tutmazsa masa HİÇBİR işlem yapmaz (yanlışlıkla KASA'nın kelimeleri girilse bile).

Alım-satım Jupiter Ultra üzerinden (SOL ↔ token). Kurallar:
  - Her girişte cüzdandaki boş SOL'un %size_pct'i; ücretler için en az 0.02 SOL hep bırakılır
  - Fiyat etkisi %max_slip'i aşan alım reddedilir; satışta da bakılır (1.183.0). Normal kâr al / iz süren stopta
    kötü yol birkaç kez beklenir, sonra bölünerek veya sınırlı denemeden sonra satılır: pozisyon sonsuza kilitlenmez
  - Toplam zarar freni: max_loss $ > 0 ise o kadar zararda masa durur (açık tokenler satılır); 0 kapalı. Varsayılan 15
  - Deneme masası bir tokeni satınca gerçek masa da satar; satılamayan token her turda yeniden denenir
  - Kademeli kâr alma (meme.ladder_of): kısmi satış olayları elde kalanın oranıyla gelir; her biri bir kez uygulanır,
    yarım kalan (tp_due) birleştirilip yeniden denenir. "sold" = ilk tutarın satılan yüzdesi (yedek kâr al çift satmasın)
  - Elle alım / ekleme: olaydaki tutar (USDT karşılığı SOL; en çok boş SOL − 0,02), aynı fiyat etkisi sınırı; istek
    kimliği bir kez işlenir (R["mdone"]). Bekçi kontrolleri olay üretilmeden önce meme._manual_apply'da yapılır
  - Simya bekçisi (_guard): son gerçek satışların toplamı cüzdana göre eşiği aşan zarardaysa giriş payı geçici yarıya
    iner, sonraki satışlar toparlanınca geri gelir (ayar değişmez; etkin değer botta)
"""
import base64
import hashlib
import hmac
import copy
import json
import os
import queue
import threading
import time
import unicodedata
import urllib.error
import urllib.request

from cryptography.hazmat.primitives import serialization

from . import akis, alkac, config
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

RPC = os.environ.get("MEME_SOL_RPC") or "https://api.mainnet-beta.solana.com"  # isteğe bağlı özel RPC (gizli ayar)
# Jupiter Swap V2 (Ultra'nın yerine; aynı /order + /execute). Anahtarsız erişim yavaş (≈0,5 istek/sn) ama yeter;
# JUP_API_KEY gizli ayarı varsa gönderilir. Eski lite-api yalnız yedek.
JUPS = ("https://api.jup.ag/swap/v2", "https://lite-api.jup.ag/ultra/v1")
JUP_PRICE = ("https://api.jup.ag/price/v3", "https://lite-api.jup.ag/price/v3")
SOL = "So11111111111111111111111111111111111111112"
TOKEN_PROGS = ("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")
RESERVE = 0.02  # SOL; işlem ücreti ve token hesabı kirası için hep kalır (alıma dahil edilmez)
MIN_TRADE = 1.0  # USDT: en küçük gerçek alım. 10 USDT duvarı yok. Pay bundan küçükse ve boş SOL yetiyorsa 1 USDT alınır.
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
CBBTC = "cbbtcf3aa214zXHbiAZQwf4122FBYbraNdFqgw4iMij"  # Coinbase sarılı BTC (Solana): toz dönüştürmede "BTC" hedefi
BASES = {SOL, USDC, USDT, CBBTC}  # nakit/ana coin: masaya pozisyon olarak katılmaz
HAND_MIN = 1.0  # USDT: cüzdanda elle alınan (kayıtta olmayan) token bu değerin üstündeyse masaya katılır
HAND_RECHECK = 120  # sn (1.182.0; eskiden 600): küçük (katılmayan) tokenin fiyatı en erken bu kadar sonra yeniden sorulur
_HAND_CK = {}
TP_RETRY = 20_000  # ms: başarısız kısmi satış en erken bu kadar sonra yeniden denenir
DEFAULT = {"real": False, "wallet": "", "max_loss": 15.0, "max_slip": 3.0, "real_reset": 0, "hand_sync": True, "dust_auto": True}
SELL_IMP_RETRY = 3  # normal çıkışta yüksek fiyat etkisi: bu kadar tur bekle, sonra böl / sat
TITLE = "Simya"
SYNC = 10
_A = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_Q = queue.Queue()
_LOCK = threading.Lock()
_W = {"t": None, "R": None, "cfg": {}, "key": None}

# Simya bekçisi: masanın geçmiş testi yapılamıyor (tokenler yeni, geçmiş verisi yok); koruma canlı sonuca bakar.
# Küçültme: son GUARD_N gerçek satışın toplamı, o satışlardan önceki cüzdan değerinin eşiğinden fazla ekside ise giriş
#   payı GUARD_CUT katına (yarıya) iner. Eşik ayara oranlıdır: GUARD_STOPS tane karşılıksız zarar kes kadar
#   (varsayılan ayarda 5 × %15 giriş × %15 zarar kes = cüzdanın %11,25'i). Olağan bir kötü seride (10 işlemde 6-7 zarar,
#   3-4 kâr) toplam bunun altında kalır; eşiği aşmak, kazançların zararları hiç karşılamadığı bir dönem demektir.
#   Sınırlar %8–%25: çok küçük ayarda tek işlemle tetiklenmesin, çok büyük ayarda da koruma geç kalmasın.
# Geri alma: küçültmeden SONRA en az GUARD_OK_N satış olmuş ve bunların son GUARD_OK_N tanesinin toplamı artıdaysa.
# Histerezis: iki yönde de yalnız son durum değişikliğinden sonraki satışlar sayılır (aynı kötü seri ikinci kez
#   tetiklemez, eski zararlar geri almayı geciktirmez) → bir açılıp kapanma en az GUARD_MIN + GUARD_OK_N satış sürer.
GUARD_N, GUARD_MIN, GUARD_OK_N, GUARD_CUT, GUARD_STOPS = 10, 3, 5, 0.5, 5
GUARD_PCT = (8.0, 25.0)


def guard_limit(cfg):
    """Küçültme eşiği: cüzdan değerinin yüzdesi."""
    try:
        v = GUARD_STOPS * float(cfg.get("size_pct") or 0) * float(cfg.get("sl_pct") or 0) / 100
    except (TypeError, ValueError):
        v = 0.0
    return round(min(GUARD_PCT[1], max(GUARD_PCT[0], v)), 2)


def size_pct(R, cfg):
    """Etkin giriş payı (%): ayardaki pay, bekçi küçülttüyse onun GUARD_CUT katı. Ayar değişmez."""
    return float(cfg["size_pct"]) * (GUARD_CUT if (R.get("guard") or {}).get("on") else 1.0)


def entry_sol(free, px, pct):
    """Otomatik giriş (SOL). free: ücret payı (RESERVE) düşülmüş boş SOL.
    Pay 1 USDT ve üstündeyse o kadar. Pay daha küçükse ve boş SOL 1 USDT'ye yetiyorsa 1 USDT.
    Boş SOL 1 USDT'den azsa 0: alım yok, ücret payına dokunulmaz. 10 USDT sınırı yok."""
    try:
        free, px, pct = float(free), float(px), float(pct)
    except (TypeError, ValueError):
        return 0.0
    if not (free > 0 and px > 0 and pct > 0):
        return 0.0
    want = free * pct / 100.0
    if want * px >= MIN_TRADE:
        return min(want, free)
    if free * px + 1e-9 >= MIN_TRADE:
        return min(free, MIN_TRADE / px)
    return 0.0


def _guard(R, cfg, now=None):
    """Bekçinin kararı (yalnız kayıt; emir vermez). Durum değiştiyse "cut" / "back", değişmediyse None döner."""
    g = R.get("guard")
    if not isinstance(g, dict):
        g = R["guard"] = {"on": False, "since": 0}
    now = int(now or time.time() * 1000)
    lim = g["lim"] = guard_limit(cfg)
    sells = [t for t in R.get("trades") or [] if t.get("side") == "SAT" and t.get("real") and (t.get("ts") or 0) > (g.get("since") or 0)]
    if not g.get("on"):
        last = sells[-GUARD_N:]
        tot = sum(float(t.get("pnl") or 0) for t in last)
        base = float(R.get("value") or 0) - tot  # bu satışlardan önceki cüzdan değeri (yaklaşık)
        if len(last) >= GUARD_MIN and tot < 0 and base > 0 and -tot / base * 100 >= lim:
            g.update(on=True, since=last[-1]["ts"], ts=now, n=len(last), loss=round(-tot / base * 100, 1))
            return "cut"
    elif len(sells) >= GUARD_OK_N and sum(float(t.get("pnl") or 0) for t in sells[-GUARD_OK_N:]) > 0:
        g.update(on=False, since=sells[-1]["ts"], ts=now, n=GUARD_OK_N)
        return "back"
    return None


def _g(v):
    return f"{float(v):g}".replace(".", ",")


def _guard_tell(state, R, cfg, ev, N):
    """Durum değişikliği: masa günlüğü, Kurallar geçmişi (yalnız yüzde; para yok) ve "rules" bildirimi."""
    g, full = R["guard"], float(cfg["size_pct"])
    half = full * GUARD_CUT
    if ev == "cut":
        why = (f"Son {g['n']} satışın toplamı cüzdanın {config.pct_s(-g['loss'], 1)} kadarı (eşik −%{_g(g['lim'])}). "
               f"Sonraki {GUARD_OK_N} satışın toplamı artıya dönünce pay eski haline gelir.")
        title, old, new = "Simya bekçisi payı küçülttü", full, half
        _note(R, "risk", f"Simya bekçisi: giriş payı %{_g(full)} → %{_g(half)} (geçici). {why}")
    else:
        why = f"Küçültmeden sonraki son {GUARD_OK_N} satışın toplamı artıda."
        title, old, new = "Simya bekçisi payı geri aldı", half, full
        _note(R, "info", f"Simya bekçisi: giriş payı %{_g(half)} → %{_g(full)} (eski haline döndü). {why}")
    try:
        from . import kurallar
        kurallar.log(state, "smy", ev, {"size": round(old, 2)}, {"size": round(new, 2)}, why=why)
    except Exception as e:
        print("Simya bekçisi: geçmişe yazılamadı:", e)
    if N:
        N.add("rules", title, f"Giriş payı %{_g(old)} → %{_g(new)} · {why} Ayarın değişmedi.", 4 if ev == "cut" else 3,
              ["shield" if ev == "cut" else "white_check_mark"])


def b58e(b):
    n = int.from_bytes(b, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = _A[r] + s
    return "1" * (len(b) - len(b.lstrip(b"\0"))) + s


def b58d(s):
    n = 0
    for c in s:
        n = n * 58 + _A.index(c)
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return b"\0" * (len(s) - len(s.lstrip("1"))) + b


def _pub(k):
    return Ed25519PrivateKey.from_private_bytes(k).public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def _slip10(seed, path):
    i = hmac.new(b"ed25519 seed", seed, hashlib.sha512).digest()
    k, c = i[:32], i[32:]
    for x in path:
        i = hmac.new(c, b"\0" + k + (x | 0x80000000).to_bytes(4, "big"), hashlib.sha512).digest()
        k, c = i[:32], i[32:]
    return k


def load_key(want):
    """Gizli ayardan anahtarı bulur; adres `want` ile tutmazsa None. (anahtar, adres, açıklama) döner."""
    raw = (os.environ.get("MEME_SOL_KEY") or "").strip()
    words = " ".join((os.environ.get("MEME_SOL_SEED") or "").lower().split())
    cands = []
    if raw:
        try:
            b = bytes(json.loads(raw)) if raw.startswith("[") else bytes.fromhex(raw) if len(raw) in (64, 128) else b58d(raw)
            cands.append((b[:32], "özel anahtar"))
        except Exception:
            pass
    if words:
        seed = hashlib.pbkdf2_hmac("sha512", unicodedata.normalize("NFKD", words).encode(), b"mnemonic", 2048)
        for p in ((44, 501, 0, 0), (44, 501, 0), (44, 501)):
            cands.append((_slip10(seed, p), "12 kelime m/" + "'/".join(map(str, p)) + "'"))
    if not cands:
        return None, "", "gizli ayar yok (MEME_SOL_SEED)"
    for k, how in cands:
        a = b58e(_pub(k))
        if want and a == want:
            return k, a, how
    if not want:
        return None, "", "cüzdan bağlanmadı: uygulamada adresi onayla"
    return None, "", "cüzdan adresi tutmadı; işlem yapılmaz (girilen kelimeler Simya cüzdanının mı?)"


_CAND = {}


def candidates():
    """Gizli ayardaki anahtardan türetilebilen adresler (yalnız herkese açık adres; anahtar dışarı çıkmaz):
    uygulama bunları gösterir, kullanıcı kendi Simya adresini seçip onaylar (meme.wallet)."""
    out = []
    raw = (os.environ.get("MEME_SOL_KEY") or "").strip()
    words = " ".join((os.environ.get("MEME_SOL_SEED") or "").lower().split())
    # Gizli ayar oturum boyunca değişmez; adresler bir kez türetilir. Özet her turda status() ile buraya gelir: 2048 turluk
    # anahtar türetme (~1,2 ms) her turda yinelenmesin. Bellekte yalnız herkese açık adresler ve girdinin özeti durur.
    sig = hashlib.sha256((raw + "\0" + words).encode()).digest()
    if _CAND.get("sig") == sig:
        return list(_CAND["out"])
    try:
        if raw:
            b = bytes(json.loads(raw)) if raw.startswith("[") else bytes.fromhex(raw) if len(raw) in (64, 128) else b58d(raw)
            out.append(b58e(_pub(b[:32])))
    except Exception:
        pass
    if words:
        seed = hashlib.pbkdf2_hmac("sha512", unicodedata.normalize("NFKD", words).encode(), b"mnemonic", 2048)
        for p in ((44, 501, 0, 0), (44, 501, 0), (44, 501)):
            out.append(b58e(_pub(_slip10(seed, p))))
    _CAND["sig"], _CAND["out"] = sig, list(dict.fromkeys(out))
    return list(_CAND["out"])


def _hdr(url):
    h = {"User-Agent": "masal/1.0", "Accept": "application/json"}
    k = os.environ.get("JUP_API_KEY")
    if k and "api.jup.ag" in url:
        h["x-api-key"] = k
    return h


def _post(url, body):
    r = urllib.request.Request(url, data=json.dumps(body).encode(), headers={**_hdr(url), "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=20) as f:
        return json.load(f)


def _get(url):
    r = urllib.request.Request(url, headers=_hdr(url))
    with urllib.request.urlopen(r, timeout=20) as f:
        return json.load(f)


_JUP = {"i": 0}  # çalışan Jupiter adresi (biri kapanırsa öbürü)


_JLAST = {"t": 0.0}


def _jup(path, body=None):
    err = None
    w = 2.0 - (time.time() - _JLAST["t"])  # anahtarsız erişim ≈0,5 istek/sn: art arda istekte 429 alınmasın
    if w > 0 and not os.environ.get("JUP_API_KEY"):
        time.sleep(w)
    _JLAST["t"] = time.time()
    for n in range(len(JUPS)):
        base = JUPS[(_JUP["i"] + n) % len(JUPS)]
        try:
            r = _post(base + path, body) if body is not None else _get(base + path)
            _JUP["i"] = (_JUP["i"] + n) % len(JUPS)
            return r
        except urllib.error.HTTPError as e:
            if e.code in (404, 410, 401, 403) and n + 1 < len(JUPS) and body is None:
                err = e
                continue  # adres kapanmış / anahtar istiyor: yedek adres denenir (yalnız emir alma; gönderim tekrarlanmaz)
            raise
        except (urllib.error.URLError, TimeoutError) as e:
            if n + 1 < len(JUPS) and body is None:
                err = e
                continue  # adres ağdan kalkmış: yedek denenir
            raise
    raise err


def _rpc(method, params):
    d = _post(RPC, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    if "error" in d:
        raise RuntimeError(f"RPC {method}: {d['error'].get('message')}")
    return d["result"]


def _cu16(b, i):
    n = s = 0
    while True:
        x = b[i]
        i += 1
        n |= (x & 0x7F) << s
        s += 7
        if not x & 0x80:
            return n, i


def sign_tx(tx_b64, key):
    """Jupiter'in verdiği imzasız işlemi Simya anahtarıyla imzalar (yalnız kendi imza yerine yazar)."""
    tx = bytearray(base64.b64decode(tx_b64))
    nsig, i = _cu16(tx, 0)
    msg = bytes(tx[i + 64 * nsig:])
    j = 1 if msg[0] & 0x80 else 0  # v0 iletisi sürüm baytıyla başlar
    j += 3  # başlık
    nkeys, j = _cu16(msg, j)
    keys = [msg[j + 32 * x: j + 32 * x + 32] for x in range(nkeys)]
    me = _pub(key)
    if me not in keys[:nsig]:
        raise RuntimeError("işlem bu cüzdan için değil; imzalanmadı")
    pos = keys.index(me)
    tx[i + 64 * pos: i + 64 * pos + 64] = Ed25519PrivateKey.from_private_bytes(key).sign(msg)
    return base64.b64encode(bytes(tx)).decode()


def _swap(key, addr, inp, out, amount):
    o = _jup(f"/order?inputMint={inp}&outputMint={out}&amount={int(amount)}&taker={addr}")
    if not o.get("transaction"):
        raise RuntimeError(o.get("errorMessage") or o.get("error") or "Jupiter işlem vermedi")
    o["_inp"], o["_amt"] = inp, int(amount)  # güvenlik denemesi için istenen (yanıttaki alan eksik / farklı olsa da)
    return o


SIM_FEE = 0.02  # SOL: ağ ücreti + öncelik ücreti + yeni token hesabı kirası için pay (gerçek gider bunun çok altında)


SYS_PROG = "11111111111111111111111111111111"


def _tok_accs(addr):
    """Cüzdanın token hesapları: [(hesap adresi, mint, ham miktar)] (en çok 40, büyükten küçüğe)."""
    out = []
    for prog in TOKEN_PROGS:
        for a in _rpc("getTokenAccountsByOwner", [addr, {"programId": prog}, {"encoding": "jsonParsed", "commitment": "confirmed"}])["value"]:
            inf = a["account"]["data"]["parsed"]["info"]
            out.append((a["pubkey"], inf["mint"], int(inf["tokenAmount"]["amount"]), bool(inf.get("delegate")), bool(inf.get("closeAuthority"))))
    return sorted([t for t in out if t[2] > 0], key=lambda x: -x[2])[:40]  # boş hesaplar sorulmaz (deneme adres sınırı)


def _tok_bad(post, me, mint, pre, inp, spend, had_del=False, had_cls=False):
    """Denemeden sonraki token hesabı (base64) kurala aykırı mı? Aykırıysa nedeni, değilse None.
    SPL düzeni: mint 0-32 · sahip 32-64 · miktar 64-72 · yetkili (delege) etiketi 72 · kapatma yetkilisi etiketi 129."""
    d = b"" if post is None else base64.b64decode((post.get("data") or [""])[0])
    if post is None or not int(post.get("lamports") or 0) or not d:
        # hesap kapandı (deneme kapanan hesabı lamports 0 + boş veriyle döndürür): yalnız satılan token buysa olağan
        return None if pre == 0 or mint == inp else "token hesabı kapatılıyordu"
    if len(d) < 165:
        return None  # beklenmedik biçim: karar verilmez
    if d[32:64] != b58d(me):
        return "token hesabının sahibi değişiyordu"
    if d[72:76] != b"\0\0\0\0" and not had_del:  # (önceden atanmış yetkili bu işlemin işi değil)
        return "token hesabına harcama yetkilisi atanıyordu"
    if d[129:133] != b"\0\0\0\0" and d[133:165] != b58d(me) and not had_cls:
        return "token hesabına kapatma yetkilisi atanıyordu"
    now = int.from_bytes(d[64:72], "little")
    if now < pre and not (mint == inp and pre - now <= spend):
        return "işlemin dışındaki token cüzdandan çıkıyordu"
    return None


def _sim_guard(signed, addr, o):
    """Gönderimden önce imzalı işlem zincirde denenir (simulateTransaction). İşlem GÖNDERİLMEZ (RuntimeError) eğer:
      * cüzdandan çıkacak SOL alımda verilecek tutar + ücret payını, satışta ücret payını aşıyorsa,
      * cüzdan hesabı başka programa devrediliyorsa (sahip System Program'dan çıkıyorsa),
      * cüzdanın token hesaplarında sahip / harcama yetkilisi / kapatma yetkilisi değişiyorsa ya da satılan token
        dışında bir token azalıyorsa (Jupiter'den bozuk / kötü niyetli işlem gelirse cüzdan boşaltılamasın),
      * deneme hata veriyorsa (zincirde de başarısız olacak işlem gönderilmez),
      * denemeye hiç ulaşılamazsa ya da deneme cüzdan hesabını döndürmezse (RPC yok / boş hesap):
        işlem GÖNDERİLMEZ, sonraki tur yeniden dener (açık bırakılmaz)."""
    inp = o.get("_inp") or o.get("inputMint")
    spend = max(int(o.get("_amt") or 0), int(o.get("inAmount") or 0))
    sim = lambda adrs: _rpc("simulateTransaction", [signed, {"encoding": "base64", "sigVerify": False, "replaceRecentBlockhash": True,
                                                             "commitment": "confirmed", "accounts": {"encoding": "base64", "addresses": adrs}}])["value"]
    try:
        pre = _rpc("getBalance", [addr, {"commitment": "confirmed"}])["value"]
    except Exception as e:
        print("Simya: işlem denemesi yapılamadı:", str(e)[:100])
        raise RuntimeError("işlem denemesi yapılamadı; gönderilmedi, sonra yeniden denenecek") from e
    try:
        toks = _tok_accs(addr)
    except Exception as e:
        raise RuntimeError("cüzdanın token hesapları okunamadı; işlem gönderilmedi, sonra yeniden denenecek") from e
    try:
        v = sim([addr] + [t[0] for t in toks])
    except Exception:
        # token hesaplarıyla sorulamadı (ör. "Too many accounts": adres sayısı işlemdeki hesap sayısını aşıyor):
        # en azından cüzdanın SOL / sahip denetimi yapılır; o da yapılamazsa işlem gönderilmez (sonra yeniden denenir)
        toks = []
        try:
            v = sim([addr])
        except Exception as e:
            print("Simya: işlem denemesi yapılamadı:", str(e)[:100])
            raise RuntimeError("işlem denemesi yapılamadı; gönderilmedi, sonra yeniden denenecek") from e
    if not isinstance(v, dict):
        raise RuntimeError("işlem denemesi hesap bilgisi vermedi; gönderilmedi, sonra yeniden denenecek")
    if v.get("err"):
        raise RuntimeError(f"işlem denemede başarısız ({str(v.get('err'))[:80]}); gönderilmedi")
    accs = v.get("accounts") or []
    acc = accs[0] if accs else None
    if not isinstance(acc, dict) or "lamports" not in acc:
        raise RuntimeError("işlem denemesi hesap bilgisi vermedi; gönderilmedi, sonra yeniden denenecek")
    if acc.get("owner") and acc["owner"] != SYS_PROG:
        raise RuntimeError("güvenlik: işlem cüzdanı başka bir programa devrediyordu; imzalanan işlem gönderilmedi")
    loss = int(pre) - int(acc["lamports"])
    sol_spend = int(spend * 1.01) if inp == SOL else 0  # (+%1: Jupiter ücreti tutarın dışında kesilirse büyük alımda pay yetsin)
    if loss > sol_spend + SIM_FEE * 1e9:
        raise RuntimeError(f"güvenlik: işlem cüzdandan beklenenden fazla SOL çıkarıyordu ({loss / 1e9:.4f} SOL, "
                           f"beklenen en çok {(sol_spend + SIM_FEE * 1e9) / 1e9:.4f}); imzalanan işlem gönderilmedi")
    for (pk, mint, amt, hd, hc), post in zip(toks, accs[1:]):
        why = _tok_bad(post, addr, mint, amt, inp, spend, hd, hc)
        if why:
            raise RuntimeError(f"güvenlik: {why} ({mint[:6]}…); imzalanan işlem gönderilmedi")
    return loss


def _execute(key, o):
    signed = sign_tx(o["transaction"], key)
    _sim_guard(signed, b58e(_pub(key)), o)
    body = {"signedTransaction": signed, "requestId": o["requestId"]}
    for i in range(3):
        try:
            r = _post(JUPS[_JUP["i"]] + "/execute", body)  # emri veren adrese (requestId o adrese ait)
            break
        except Exception:
            # Yanıt gelmedi: işlem zincire gitmiş olabilir. Aynı imzalı işlem yeniden sorulur (aynı imza zincirde iki kez
            # gerçekleşemez); böylece alınan/satılan token "olmadı" sanılıp kayıtsız kalmaz.
            if i == 2:
                raise
            time.sleep(2)
    if r.get("status") != "Success":
        raise RuntimeError(f"işlem başarısız: {r.get('error') or r.get('code') or r}"[:160])
    return r


def _holdings(addr):
    out = {}
    for prog in TOKEN_PROGS:
        for a in _rpc("getTokenAccountsByOwner", [addr, {"programId": prog}, {"encoding": "jsonParsed", "commitment": "confirmed"}])["value"]:
            info = a["account"]["data"]["parsed"]["info"]
            t = info["tokenAmount"]
            if int(t["amount"]) > 0:
                out[info["mint"]] = {"raw": int(t["amount"]), "dec": int(t["decimals"]), "ui": float(t["uiAmount"] or 0)}
    return out


def _cu16e(n):
    out = b""
    while True:
        b = n & 0x7F
        n >>= 7
        out += bytes([b | (0x80 if n else 0)])
        if not n:
            return out


def close_empty(key, addr):
    """Boşalan token hesaplarını kapatır; her birinin kirası (~0.002 SOL) cüzdana geri döner."""
    me = _pub(key)
    got = 0
    for prog in TOKEN_PROGS:
        accs = [a["pubkey"] for a in _rpc("getTokenAccountsByOwner", [addr, {"programId": prog}, {"encoding": "jsonParsed", "commitment": "confirmed"}])["value"]
                if int(a["account"]["data"]["parsed"]["info"]["tokenAmount"]["amount"]) == 0]
        for i in range(0, len(accs), 8):
            part = accs[i:i + 8]
            keys = [me] + [b58d(a) for a in part] + [b58d(prog)]
            bh = b58d(_rpc("getLatestBlockhash", [{"commitment": "finalized"}])["value"]["blockhash"])
            pi = len(keys) - 1
            ins = b"".join(bytes([pi]) + _cu16e(3) + bytes([j + 1, 0, 0]) + _cu16e(1) + bytes([9]) for j in range(len(part)))
            msg = bytes([1, 0, 1]) + _cu16e(len(keys)) + b"".join(keys) + bh + _cu16e(len(part)) + ins
            tx = _cu16e(1) + Ed25519PrivateKey.from_private_bytes(key).sign(msg) + msg
            try:
                _rpc("sendTransaction", [base64.b64encode(tx).decode(), {"encoding": "base64"}])
                got += len(part)
            except Exception as e:
                print("Token hesabı kapatılamadı:", str(e)[:120])
    return got


def _sol(addr):
    return _rpc("getBalance", [addr, {"commitment": "confirmed"}])["value"] / 1e9


def _solpx():
    d = _get("https://www.okx.com/api/v5/market/ticker?instId=SOL-USDT")
    return float(d["data"][0]["last"])


def _jup_prices(mints):
    """DexScreener'da olmayan tokenler için yedek fiyat (Jupiter)."""
    if not mints:
        return {}
    try:
        for base in JUP_PRICE:
            try:
                d = _get(base + "?ids=" + ",".join(mints))
                return {m: float(v.get("usdPrice") or 0) for m, v in (d or {}).items() if v}
            except Exception:
                continue
    except Exception:
        pass
    return {}


def _new(cfg):
    return {"addr": "", "how": "", "sol": 0.0, "solpx": 0.0, "value": 0.0, "start": 0.0, "pos": {}, "trades": [], "log": [],
            "equity": [], "dead": "", "err": "", "sync": 0, "reset": cfg.get("real_reset", 0), "on": False, "base1": True}


def _note(R, kind, text):
    # Actions günlüğü herkese açık: token adı + saniye, zincirde Simya cüzdanını ele verebilir; yalnız olayın türü yazılır
    print("[" + __name__.split(".")[-1] + "]", {"buy": "alım", "exit": "satış", "risk": "engel/uyarı"}.get(kind, "bilgi"))
    R["log"].append([int(time.time() * 1000), kind, text])
    if kind in ("buy", "exit") or text.startswith(("MASA DURDU", "Günlük zarar")):
        R.setdefault("out", []).append([kind, text])  # telefona bildirim (ana turda gönderilir)
    R["log"] = R["log"][-80:]


_BTC = {"px": 0.0, "t": 0.0}


def _btcpx():
    if time.time() - _BTC["t"] > 60:
        try:
            _BTC["px"] = float(_get("https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT")["data"][0]["last"])
            _BTC["t"] = time.time()
        except Exception:
            pass
    return _BTC["px"]


def _bases(R, h):
    """Cüzdandaki ana coinlerin (USDC, USDT, sarılı BTC) değeri: toz dönüştürmeyle gelen para masanın değerinde kalır.
    İlk ölçümde (eski kayıt) var olan tutar kâr sayılmasın diye başlangıca bir kez eklenir."""
    v = sum((h.get(m) or {}).get("ui", 0) for m in (USDC, USDT))
    b = (h.get(CBBTC) or {}).get("ui", 0)
    if b:
        px = _btcpx() or float(R.get("btc_px") or 0)
        if px:
            R["btc_px"] = px
        v += b * px
    v = round(max(0.0, v), 4)
    if not R.get("bases_on"):
        R["bases_on"] = True
        if R.get("start") and v > 0:
            R["start"] = round(R["start"] + v, 2)
    R["base_usd"] = v
    return v


OUT_MIN = 0.5  # USDT; bundan küçük elle giriş/çıkış başlangıç değerini değiştirmez


def _own_sigs(R):
    X = _W.get("xfer") or {}
    return ({t.get("sig") for t in R.get("trades") or [] if t.get("sig")}
            | {j.get("txId") for j in X.get("jobs") or [] if j.get("txId")})


def _tx_flow(tx, addr):
    """Zincir işleminin cüzdana etkisi: (imzalayan biz miyiz, SOL farkı (ağ ücreti hariç), {token: miktar farkı})."""
    meta, keys = tx.get("meta") or {}, (((tx.get("transaction") or {}).get("message") or {}).get("accountKeys") or [])
    if meta.get("err"):
        return False, 0.0, {}
    signed, d = False, 0.0
    for i, k in enumerate(keys):
        if (k.get("pubkey") if isinstance(k, dict) else k) != addr:
            continue
        signed = bool(isinstance(k, dict) and k.get("signer"))
        d = ((meta.get("postBalances") or [])[i] - (meta.get("preBalances") or [])[i] + (int(meta.get("fee") or 0) if i == 0 else 0)) / 1e9
        break
    tok = {}
    for sgn, side in ((-1, "preTokenBalances"), (1, "postTokenBalances")):
        for b in meta.get(side) or []:
            if b.get("owner") == addr:
                tok[b["mint"]] = tok.get(b["mint"], 0.0) + sgn * float((b.get("uiTokenAmount") or {}).get("uiAmountString") or 0)
    d += tok.pop(SOL, 0.0)
    return signed, d, {m: v for m, v in tok.items() if abs(v) > 1e-9}


_SOL0 = {}  # adres -> [ilk 0 okuma anı, sayı]: zincir dolu derken süren 0 okuma


def _sol_ok(addr, prev):
    """1.208.5: SOL bakiyesi. Dolu cüzdan birden 0 okunursa zincirdeki son işlemin sonrasındaki bakiyeye bakılır (her çıkış bir
    işlemdir): o da 0 diyorsa gerçektir. Demiyorsa ya da okunamıyorsa önceki bakiye kullanılır: toplam zarar freni yanlış
    okumayla satmaz, ama eşitleme de durmaz (elle alınan tokenlerin zarar kesi buradan çalışır)."""
    v = _sol(addr)
    if v > 1e-9 or (prev or 0) < 0.003:
        _SOL0.pop(addr, None)
        return v
    try:
        s = _rpc("getSignaturesForAddress", [addr, {"limit": 1, "commitment": "confirmed"}])
        tx = _rpc("getTransaction", [s[0]["signature"], {"encoding": "jsonParsed", "commitment": "confirmed", "maxSupportedTransactionVersion": 1}]) if s else None
        keys = (((tx or {}).get("transaction") or {}).get("message") or {}).get("accountKeys") or []
        for i, k in enumerate(keys):
            if (k.get("pubkey") if isinstance(k, dict) else k) == addr and ((tx.get("meta") or {}).get("postBalances") or [])[i] == 0:
                return v
    except Exception:
        pass
    # Zincir "dolu" dese de bakiye iki kez üst üste 0 geldiyse ve aradan 90 sn geçtiyse eski bakiye bırakılır:
    # tek bir 0 okuma hâlâ yok sayılır (fren yanlış satmaz), kalıcı 0 ise fren ve satış eski bakiyeyle beklemez.
    z = _SOL0.get(addr)
    now = time.time()
    if not z or now - z[0] > 180:
        _SOL0[addr] = [now, 1]
        return prev
    z[1] += 1
    if z[1] >= 3 and now - z[0] >= 90:
        _SOL0.pop(addr, None)
        return v
    return prev


def _still(addr, m):
    """Token cüzdan listesinde yok: tek başına sorulunca duruyor mu? Sorulamazsa duruyor sayılır (kayıt silinmesin)."""
    try:
        r = _rpc("getTokenAccountsByOwner", [addr, {"mint": m}, {"encoding": "jsonParsed", "commitment": "confirmed"}])["value"]
        return any(int(a["account"]["data"]["parsed"]["info"]["tokenAmount"]["amount"]) > 0 for a in r)
    except Exception:
        return True


def _ext_flow(R, prices):
    """1.192.3: cüzdandan elle gönderilen (ya da dışarıdan gelen) para masanın zararı / kârı sayılmaz: başlangıç değeri o
    kadar düzeltilir. Yalnız zincirdeki işlem okunur, emir verilmez. Botun kendi satışları ve Masal'ın aktarımları
    (_ADJ ile zaten düzeltilir) atlanır; takas (bir şey çıkıp başka şey giren işlem) para çekme değildir.
    Dönen: okunan yeni işlem sayısı. Okunamazsa hata yükselir (son okunan yer ilerlemez, sonra yeniden denenir)."""
    addr = R["addr"]
    par = {"limit": 50, "commitment": "confirmed"}
    if R.get("flow_sig"):
        par["until"] = R["flow_sig"]
    new = _rpc("getSignaturesForAddress", [addr, par]) or []
    page = new
    while R.get("flow_sig") and len(page) == 50 and len(new) < 500:  # arada 50'den çok işlem olduysa eskileri de okunur
        page = _rpc("getSignaturesForAddress", [addr, {**par, "before": page[-1]["signature"]}]) or []
        new = new + page
    if not R.get("flow_sig"):  # ilk okuma: yalnız bundan sonrakiler sayılır
        R["flow_sig"] = new[0]["signature"] if new else ""
        return 0
    own, px = _own_sigs(R), float(R.get("solpx") or 0)
    for x in reversed(new):  # eskiden yeniye
        sig = x["signature"]
        if not x.get("err") and sig not in own:
            try:
                tx = _rpc("getTransaction", [sig, {"encoding": "jsonParsed", "commitment": "confirmed", "maxSupportedTransactionVersion": 1}])
            except RuntimeError as e:
                if "not supported" not in str(e):
                    raise
                R["flow_sig"] = sig  # ileride çıkacak, okunamayan yeni işlem türü: takılıp kalmasın, atlanır
                continue
            if not tx:
                raise RuntimeError("işlem ayrıntısı henüz okunamadı")
            signed, d, tok = _tx_flow(tx, addr)

            def val(m, v):
                if m in (USDC, USDT):
                    return v
                if m == CBBTC:
                    return v * float(R.get("btc_px") or 0)
                p = prices.get(m) or (R["pos"].get(m) or {}).get("px") or _jup_prices([m]).get(m) or 0
                return v * float(p)
            move = 0.0
            if signed and not any(v > 0 for v in tok.values()) and d < 0.003 and (d < -0.003 or tok):
                move = min(0.0, d) * px + sum(val(m, v) for m, v in tok.items())  # yalnız çıkış: elle gönderim
            elif not signed and d > 0.003 and not tok:
                jobs = [j for j in (_W.get("xfer") or {}).get("jobs") or [] if j.get("dir") == "g2m" and j.get("stage") != "failed"]
                if not any(j.get("stage") == "new" or abs(float(j.get("sol") or 0) - d) <= max(0.012, d * 0.03) for j in jobs):
                    move = d * px  # dışarıdan gelen SOL (Masal'ın kendi aktarımı değil)
            elif not signed and tok and all(m in BASES and v > 0 for m, v in tok.items()):
                move = sum(val(m, v) for m, v in tok.items())
            if abs(move) >= OUT_MIN and R.get("start"):
                _shift(R, move, 0.01)
                _note(R, "info", f"Cüzdan{'dan elle gönderilen' if move < 0 else 'a dışarıdan gelen'} {config.usdt(abs(move))} {'zarar' if move < 0 else 'kâr'} sayılmadı")
                if move < 0:  # telefona bildirim + ekranda uyarı: kullanıcı yapmadıysa cüzdan tehlikede olabilir
                    R["outs"] = ((R.get("outs") or []) + [[int((x.get("blockTime") or time.time()) * 1000), round(-move, 2)]])[-10:]
                    R.setdefault("out", []).append(["gone", f"Simya cüzdanından {config.usdt(-move)} çıktı. Sen yapmadıysan hemen kontrol et."])
        R["flow_sig"] = sig
    return len(new)


def _flow_check(R, h, prices):
    """Bakiye değiştiyse zincire bakılır (değişmediyse sorulmaz). İşlem listesi gecikirse birkaç eşitleme daha denenir."""
    k = (round(R.get("sol") or 0, 6), tuple(sorted((m, str(x.get("raw"))) for m, x in h.items())))
    if k == _W.get("flow_k") and R.get("flow_sig") is not None:
        return
    first = R.get("flow_sig") is None
    n = _ext_flow(R, prices)
    _W["flow_n"] = 0 if n or first else int(_W.get("flow_n") or 0) + 1
    if n or first or _W["flow_n"] >= 3:
        _W["flow_k"], _W["flow_n"] = k, 0


BRK_SURE, BRK_MAX = 3, 60  # sn: fren, zincir doğrulanınca 3 sn sonra (anlık yanlış fiyat elensin), doğrulanamazsa en geç 60 sn'de


def _flow_sure(R):
    """Zincirdeki son işlemden sonraki SOL bakiyesi şimdiki bakiyeyle aynı mı: aynıysa okunmamış para çıkışı yoktur
    (token göndermek de ağ ücreti yüzünden SOL'u değiştirir)."""
    if not R.get("flow_sig"):
        return False
    tx = _rpc("getTransaction", [R["flow_sig"], {"encoding": "jsonParsed", "commitment": "confirmed", "maxSupportedTransactionVersion": 1}]) or {}
    keys = (((tx.get("transaction") or {}).get("message") or {}).get("accountKeys") or [])
    for i, k in enumerate(keys):
        if (k.get("pubkey") if isinstance(k, dict) else k) == R["addr"]:
            return abs(((tx.get("meta") or {}).get("postBalances") or [])[i] / 1e9 - float(R.get("sol") or 0)) < 1e-6
    return False


def _brake_ok(R, prices):
    """Toplam zarar freninden hemen önce: düşüş elle para çekmekten mi? Zincir okunur; son işlemle bakiye tutuyorsa sınır
    3 sn sonra da aşılıyorken satılır. Tutmuyorsa ya da zincir okunamıyorsa en çok 60 sn beklenir, sonra fren yine çalışır."""
    now = time.time()
    t0 = R.setdefault("brk_t", now)
    if now - t0 < 6:
        _Q.put(("sync",))  # olağan 10 sn'lik eşitleme beklenmez
    try:
        _ext_flow(R, prices)
        sure = _flow_sure(R)
    except Exception:
        sure = False
    return now - t0 >= (BRK_SURE if sure else BRK_MAX)


def _ak_rest(R, cfg, prices):
    """Al-kaç'ta kârda yarısı satılmış tokenin kalanı: sanal masa görmese de (elle alınan token, veri kesintisi) zirveden zarar kes
    kadar dönünce satılır. Sanal masada olan tokende 5 puan geç çalışır (önce onun kararı). Fiyat 6 saat hiç gelmezse de satılır."""
    from . import alkac
    now, ak0 = time.time(), alkac.since(cfg.get("_state"), "simya")
    for p_m, p in R["pos"].items():
        if prices.get(p_m) and p.get("px"):
            p["px_ts"], p["pkp"] = now, max(float(p.get("pkp") or 0), p["px"])
        if not p.get("part") or p.get("closing") or not p.get("ui"):
            continue
        wide = float(cfg.get("sl_pct") or 15) + (0 if p.get("hand") else 5)
        if p.get("pkp") and p.get("px") and p["px"] <= p["pkp"] * (1 - wide / 100):
            p["closing"] = f"iz süren stop (zirveden %{(1 - p['px'] / p['pkp']) * 100:.0f} geri)"
        elif now - max(p.setdefault("part_ts", now), ak0) > float(cfg.get("rest_h") or 24) * 3600 + (0 if p.get("hand") else 600):
            p["closing"] = "kalan kısmın süresi doldu"
        elif now - p.setdefault("px_ts", now) > 6 * 3600:
            p["closing"] = "fiyat 6 saattir gelmiyor"


def _value(R, prices):
    v = R["sol"] * R["solpx"] + float(R.get("base_usd") or 0)
    for m, p in R["pos"].items():
        px = prices.get(m) or p.get("px") or 0
        p["px"] = px
        p["val"] = round(p["ui"] * px, 4) if p.get("ui") and px else round(p.get("cost", 0), 4)
        v += p["val"]
    return v


def _impact_of(o):
    """Jupiter kotasyonundan fiyat etkisi (%). Okunamazsa None."""
    if not isinstance(o, dict):
        return None
    try:
        if o.get("priceImpact") is not None:
            return abs(float(o["priceImpact"]))
        if o.get("priceImpactPct") is not None:
            return abs(float(o["priceImpactPct"])) * 100
        if o.get("inUsdValue") and o.get("outUsdValue"):
            return max(0.0, (1 - float(o["outUsdValue"]) / float(o["inUsdValue"])) * 100)
    except (TypeError, ValueError):
        return None
    return None


def _sell_emergency(reason):
    r = str(reason or "").lower()
    return any(k in r for k in ("zarar", "stop", "süre", "likidite", "toplam zarar", "masa durdu", "acil",
                                "çekim", "sweep", "toz", "elle", "deneme masası sattı", "yeniden deneme"))


def _sell_impact(p, o, cfg, reason, frac):
    """Satış fiyat etkisi. Dönen: (bekle, sebep, böl). Asla sonsuza kilitlemez."""
    cfg = cfg or {}
    try:
        lim = float(cfg.get("max_slip") or 3)
    except (TypeError, ValueError):
        lim = 3.0
    imp = _impact_of(o)
    if imp is None or imp <= lim:
        p.pop("imp_n", None)
        return False, "", False
    n = int(p.get("imp_n") or 0) + 1
    p["imp_n"] = n
    why = f"fiyat etkisi %{imp:.1f}, sınır %{lim:g}"
    emerg = _sell_emergency(reason)
    wait_n = 1 if emerg else SELL_IMP_RETRY
    if n <= wait_n:
        return True, why + f" · deneme {n}/{wait_n}", False
    if not emerg and frac >= 0.999 and n <= wait_n + 2:
        return False, why, True  # bölünmüş satış
    p.pop("imp_n", None)
    return False, why + " · sınırlı deneme sonrası çıkış (pozisyon kilitlenmesin)", False


def _sell(key, R, m, reason, cfg, frac=1.0):
    p = R["pos"][m]
    frac = 1.0 if not frac or frac >= 0.999 else max(0.01, float(frac))
    try:
        h = _holdings(R["addr"]).get(m)
    except Exception:
        h = {"raw": p["raw"]} if p.get("raw") else None
    if not h:
        if time.time() * 1000 - p["ts"] < 120000 or p.get("raw"):
            raise RuntimeError("token cüzdanda henüz görünmüyor; yeniden denenecek")
        del R["pos"][m]
        if not _lost_sale(R, m, p):
            _note(R, "info", f"{p['sym']} cüzdanda yok; kayıttan çıkarıldı")
        return
    if frac < 1 and p.get("val") and p["val"] * (1 - frac) < 1:
        frac = 1.0  # kalan 1 $'ın altında kalacaksa hepsi satılır (küçük artık satılamaz)
    # yalnız masanın payı satılır: cüzdanda kayıttakinden belirgin fazla varsa (kullanıcının elle aldığı / gönderdiği aynı
    # token) fazlası cüzdanda kalır (1.183.2; eskiden cüzdandaki tamamı satılıp gelir masanın kârı sayılıyordu). Küçük fark
    # (yuvarlama, lehe fiyat) satışa katılır ki artık kalmasın. Bütün cüzdanı satmak yalnız çekim süpürmesinin işi (_sweep).
    have = int(h["raw"])
    mine = int(p.get("raw") or 0)
    for _ in range(3):  # 1.210.5: ekleme cüzdana henüz yansımadıysa birkaç saniye beklenir
        if not _late(p, have):
            break
        time.sleep(1.5)
        try:
            have = int((_holdings(R["addr"]).get(m) or {}).get("raw") or have)
        except Exception:
            pass
    late = _late(p, have)
    base = mine if late or (mine and have > mine * HAND_ADD_K) else have
    amt = base if frac >= 1 else int(base * frac)
    full, kesik = frac >= 1, late and amt > have
    if kesik:
        # yalnız görünen kısım satılır; maliyeti de o orandadır. Kalanı kayıtta durur, tam satışsa yeniden denenir
        amt = have
        frac = amt / base
    if amt <= 0:
        return
    o = _swap(key, R["addr"], m, SOL, amt)
    skip, why_imp, split = _sell_impact(p, o, cfg, reason, frac)
    if skip:
        _note(R, "risk", f"GERÇEK SATIŞ BEKLEDİ {p['sym']}: {why_imp}")
        raise RuntimeError(why_imp)
    if split:
        _note(R, "info", f"{p['sym']}: fiyat etkisi yüksek, yarısı satılıyor ({why_imp})")
        return _sell(key, R, m, reason + " · bölünmüş", cfg, 0.5)
    if why_imp:
        reason = f"{reason} · {why_imp}"
    sol0 = None
    if full:
        try:
            sol0 = _sol(R["addr"])  # yanıtsız satışta gelen SOL bu bakiyeden hesaplanır (_lost_sale)
        except Exception:
            pass
    try:
        r = _execute(key, o)
    except Exception:
        if full:
            # yanıt gelmedi ya da başarısız: işlem zincire gitmiş olabilir. Token cüzdandan kaybolursa kayıt silinirken
            # satış satırı (kâr/zarar) bu bilgiyle yazılır; token durursa satış normal yeniden denenir
            p["sell_try"] = {"ts": int(time.time() * 1000), "sol0": sol0, "reason": reason}
        raise
    p.pop("sell_try", None)
    got = int(r.get("outputAmountResult") or o.get("outAmount") or 0) / 1e9
    usd = got * R["solpx"]
    cost = p["cost"] * frac
    pnl = usd - cost
    R["trades"].append({"ts": int(time.time() * 1000), "sym": p["sym"], "mint": m, "side": "SAT", "usd": round(usd, 2),
                        "pnl": round(pnl, 2), "pct": round(pnl / cost * 100, 1) if cost else 0, "reason": reason,
                        "sig": r.get("signature"), "real": True, "bts": p.get("ts"), **({"own": True} if p.get("man") or p.get("hand") or p.get("hand_add") else {})})
    R["trades"] = R["trades"][-300:]
    if frac < 1:  # kademeli kâr al: kalan token tutulmaya devam eder
        p["cost"] -= cost
        p["sol_in"] = p.get("sol_in", 0) * (1 - frac)
        p["raw"] = base - amt  # masanın payından düşülür: cüzdandaki fazlası (kullanıcının tokeni) masaya yazılmaz
        p["sold"] = round(_sold(p) + (100 - _sold(p)) * frac, 2)  # "part"tan önce: eski kayıt varsayımı karışmasın
        p["part"] = True
        p["ui"] = p.get("ui", 0) * (1 - frac)
        p["val"] = p.get("val", 0) * (1 - frac)
        if full and kesik:
            p["closing"], p["rest"] = reason, True  # kalan görününce satış sürer
        _note(R, "exit", f"GERÇEK SAT %{frac * 100:.0f} {p['sym']} {got:.4f} SOL ({config.usdt(usd)}) · {config.usdt(pnl, True)} · {reason}")
        return
    try:
        time.sleep(2)
        close_empty(key, R["addr"])  # boşalan token hesabının kirası geri alınır
    except Exception:
        pass
    _note(R, "exit", f"GERÇEK SAT {p['sym']} {got:.4f} SOL ({config.usdt(usd)}) · {config.usdt(pnl, True)} · {reason}")
    del R["pos"][m]


def _late(p, raw):
    """Ekleme / alım yeni yapıldı ve cüzdan hâlâ eski (küçük) miktarı veriyor mu. Yeni alımda yarıdan fazlası geldiyse gecikme
    değil, kesintili (ücretli) tokendir: cüzdandaki miktar doğrudur."""
    if not p.get("adds") and raw * 2 >= (p.get("raw") or 0):
        return False
    return raw * HAND_ADD_K < (p.get("raw") or 0) and time.time() * 1000 - (p.get("add_ts") or 0) < ADD_LAG


def _lost_sale(R, m, p):
    """Yanıtı gelmeyen tam satıştan sonra token cüzdandan kaybolduysa satış satırını yazar (kâr/zarar eksik kalmasın).
    Gelen SOL: denemeden önceki bakiyeyle şimdiki farkı (arada başka işlem yoksa); yoksa son değer tahmini."""
    st = p.get("sell_try")
    if not isinstance(st, dict) or time.time() * 1000 - (st.get("ts") or 0) > 6 * 3600_000:
        return False
    other = any((t.get("ts") or 0) >= st["ts"] for t in R["trades"])
    if st.get("sol0") is not None and not other and R.get("sol", 0) > st["sol0"]:
        usd, how = (R["sol"] - st["sol0"]) * R["solpx"], "cüzdan farkı"
    else:
        usd, how = float(p.get("val") or 0), "tahmini"
    cost = float(p.get("cost") or 0)
    pnl = usd - cost
    R["trades"].append({"ts": int(time.time() * 1000), "sym": p.get("sym", m[:4]), "mint": m, "side": "SAT", "usd": round(usd, 2),
                        "pnl": round(pnl, 2), "pct": round(pnl / cost * 100, 1) if cost else 0,
                        "reason": f"{st.get('reason') or 'satış'} (yanıt gelmeden gerçekleşti · {how})", "real": True, "bts": p.get("ts"), "est": how != "cüzdan farkı", **({"own": True} if p.get("man") or p.get("hand") or p.get("hand_add") else {})})
    R["trades"] = R["trades"][-300:]
    _note(R, "exit", f"GERÇEK SAT {p.get('sym', m[:4])} ({config.usdt(usd)}) · {config.usdt(pnl, True)} · yanıt gelmeden gerçekleşti ({how})")
    return True


def _lost_part(R, m, p, f):
    """Botun yanıtı gelmeyen satışı tokenin bir kısmını (f) sattıysa satış satırı yazılır (kâr/zarar deftere girsin)."""
    st = p.pop("sell_try", None) or {}
    other = any((t.get("ts") or 0) >= (st.get("ts") or 0) for t in R["trades"])
    d = (R.get("sol", 0) - st["sol0"]) * (R.get("solpx") or 0) if st.get("sol0") is not None and not other else 0
    usd = d if d > 0 else float(p.get("val") or 0) * f
    cost = float(p.get("cost") or 0) * f
    pnl = usd - cost
    R["trades"] = (R["trades"] + [{"ts": int(time.time() * 1000), "sym": p.get("sym", m[:4]), "mint": m, "side": "SAT", "usd": round(usd, 2),
                                   "pnl": round(pnl, 2), "pct": round(pnl / cost * 100, 1) if cost else 0,
                                   "reason": f"{st.get('reason') or 'kısmi satış'} (yanıt gelmeden gerçekleşti · {'cüzdan farkı' if d > 0 else 'tahmini'})", "real": True,
                                   "bts": p.get("ts"), "est": d <= 0, **({"own": True} if p.get("man") or p.get("hand") or p.get("hand_add") else {})}])[-300:]
    _note(R, "exit", f"GERÇEK SAT {p.get('sym', m[:4])} %{f * 100:.0f} ({config.usdt(usd)}) · {config.usdt(pnl, True)} · yanıt gelmeden gerçekleşti")


def _hand_sale(R, m, p):
    """Masanın tokeni cüzdandan bot satmadan kayboldu ve aynı anda SOL arttıysa: elle satılmış (ör. Trust Wallet).
    Satış satırı yazılır; gelen: SOL artışı (arada başka işlem yoksa), varsa son değer. SOL artmadıysa satış sayılmaz
    (token başka adrese gönderilmiş olabilir): satır yazılmaz."""
    s0 = p.get("gone_sol")
    if s0 is None or R.get("sol", 0) <= s0 + 1e-6:
        return False
    other = any((t.get("ts") or 0) >= (p.get("gone_ts") or 0) - 120_000 for t in R["trades"])
    d = (R["sol"] - s0) * (R.get("solpx") or 0)
    usd, how = (float(p.get("val") or d), "tahmini") if other else (d, "cüzdan farkı")
    cost = float(p.get("cost") or 0)
    pnl = usd - cost
    R["trades"].append({"ts": int(time.time() * 1000), "sym": p.get("sym", m[:4]), "mint": m, "side": "SAT", "usd": round(usd, 2),
                        "pnl": round(pnl, 2), "pct": round(pnl / cost * 100, 1) if cost else 0,
                        "reason": f"elle satış · {how}", "real": True, "est": how != "cüzdan farkı", "hand": True})
    R["trades"] = R["trades"][-300:]
    _note(R, "exit", f"GERÇEK SAT {p.get('sym', m[:4])} ({config.usdt(usd)}) · {config.usdt(pnl, True)} · elle satıldı ({how})")
    return True


def _hand_part(R, m, p, f, sol_prev):
    """Masanın tokeninin bir kısmı (f) bot satmadan cüzdandan eksildi. SOL arttıysa elle kısmi satış: satır yazılır
    (gelen: SOL artışı; arada başka işlem varsa son değerin o kısmı). SOL artmadıysa satış sayılmaz (gönderim)."""
    if sol_prev is None or R.get("sol", 0) <= sol_prev + 1e-6:
        return
    other = any((t.get("ts") or 0) >= int(time.time() * 1000) - SYNC * 1000 - 120_000 for t in R["trades"])
    d = (R["sol"] - sol_prev) * (R.get("solpx") or 0)
    usd, how = (float(p.get("val") or 0) * f or d, "tahmini") if other else (d, "cüzdan farkı")
    cost = float(p.get("cost") or 0) * f
    pnl = usd - cost
    R["trades"].append({"ts": int(time.time() * 1000), "sym": p.get("sym", m[:4]), "mint": m, "side": "SAT", "usd": round(usd, 2),
                        "pnl": round(pnl, 2), "pct": round(pnl / cost * 100, 1) if cost else 0,
                        "reason": f"elle kısmi satış (%{f * 100:.0f}) · {how}", "real": True, "est": how != "cüzdan farkı", "hand": True})
    R["trades"] = R["trades"][-300:]
    _note(R, "exit", f"GERÇEK SAT {p.get('sym', m[:4])} %{f * 100:.0f} ({config.usdt(usd)}) · {config.usdt(pnl, True)} · elle satıldı ({how})")


def _sold(p):
    """Pozisyonun satılan kısmı (ilk tutarın %'si). Eski kayıt (yalnız "part"): bilinmiyor, yarısı sayılır."""
    try:
        v = float(p.get("sold"))
    except (TypeError, ValueError):
        return 50.0 if p.get("part") else 0.0
    return max(0.0, min(100.0, v))


EDGE_V9 = 1797886859  # 1.183.9 yayın zamanı (bts = p["ts"] bundan sonra tutarlı)
EDGE_FROM = 1798038386  # 1.192.0: Mustafa'nın kararı — bundan önce açılan pozisyonlar kapıda sayılmaz; kapı yeni işlemlerle yine çalışır
EDGE_DAYS, EDGE_MIN, EDGE_WIN = 14, 10, 0.40  # 1.183.5: son 14 günde en az 10 otomatik satış, kazanma %40 altı ve toplam eksi


def _edge_bad(R, now=None):
    """Simya kazanç kapısı: botun kendi (otomatik) işlemleri son EDGE_DAYS günde toplamda eksi ve kazanma oranı düşükse
    yeni OTOMATİK giriş durur (elle alım, eldeki tokenlerin kuralları ve satışlar sürer). Eski işlemler pencereden çıktıkça
    kapı kendiliğinden açılır (deneme sayısı EDGE_MIN'in altına iner). Dönüş: engel metni ya da None."""
    now = now or time.time()
    lim = max(now - EDGE_DAYS * 86400, EDGE_FROM) * 1000
    TR = R.get("trades") or []
    # 1.183.7: own bayrağı olmayan eski satırlar için: son 45 günde elle katılmış (hand AL) tokenler sayılmaz
    handm = {t.get("mint") for t in TR if t.get("side") == "AL" and (t.get("hand") or t.get("man"))
             and (t.get("ts") or 0) >= lim - 31 * 86400 * 1000}
    # geçiş: pencerede bts'siz (eski) satırı olan token tek pozisyon sayılır (eski kısmi satış + yeni son satış bölünmesin)
    def skip(t):
        if t.get("side") != "SAT" or (t.get("ts") or 0) < lim or t.get("hand") or t.get("man") or t.get("own"):
            return True
        if t.get("bts") and t["bts"] > 1e12 and t["bts"] < EDGE_FROM * 1000:
            return True  # EDGE_FROM'dan önce alınmış, sonra satılmış
        r = str(t.get("reason") or "")
        return r.startswith(("elle", "toz", "sweep")) or any(w in r for w in ("çekim", "masa kapatıldı"))  # kullanıcının kararı
    # 1.183.9: bts = pozisyonun açılış zamanı (p["ts"]) yalnız EDGE_V9'dan sonraki satırlarda güvenilir; öncesi (bts yok/None/
    # buy_ts) "eski" sayılır ve o tokenin pencere içindeki bütün sayılan satışları tek pozisyon olur. 14 gün sonra iz kalmaz.
    oldm = {t.get("mint") or t.get("sym") for t in TR if not skip(t) and (t.get("ts") or 0) < EDGE_V9 * 1000}
    pos = {}
    for t in TR:
        if skip(t):
            continue
        if "own" not in t and (t.get("ts") or 0) < EDGE_V9 * 1000 and t.get("mint") in handm:
            continue
        mk = t.get("mint") or t.get("sym")
        k = (mk, None if mk in oldm else t.get("bts"))  # aynı tokenin ayrı alımları ayrı, kısmi satışlar tek pozisyon
        pos[k] = pos.get(k, 0.0) + float(t.get("pnl") or 0)
    n = len(pos)
    if n < EDGE_MIN:
        return None
    tot = sum(pos.values())
    win = sum(1 for v in pos.values() if v > 0) / n
    if tot < 0 and win < EDGE_WIN:
        return (f"son {EDGE_DAYS} günde {n} otomatik işlem toplamda eksi ({config.usdt(tot, True)}, kazanma %{win * 100:.0f}); "
                "yeni otomatik alım durdu, eski işlemler pencereden çıkınca kendiliğinden açılır")
    return None


FLOW = (("masa durdu", "masa durdu"), ("zaten var", "zaten var"), ("boş SOL", "boş SOL yok"), ("son ", "kazanç kapısı"), ("en fazla", "yer dolu"),
        ("fiyat etkisi", "fiyat etkisi"), ("alınamadı", "alım olmadı"))  # akış çubuğundaki kısa sebepler (akis.real)


def _buy(key, R, ev, cfg):
    _, m, sym, why = ev[:4]
    opt = ev[4] if len(ev) > 4 and isinstance(ev[4], dict) else {}
    man = "usd" in opt  # uygulamadan elle alım / ekleme: tutar olayda
    add = man and m in R["pos"]
    if cfg.get("_no_new") and not man:
        return  # Al-kaç ayarı okunamadı: yeni otomatik alım yok, eldeki çıkış sürer
    if man:
        rid = str(opt.get("id") or "")
        if not rid or rid in (R.get("mdone") or []):
            return  # kimliksiz ya da daha önce işlenmiş istek: ikinci kez alınmaz
        R["mdone"] = ((R.get("mdone") or []) + [rid])[-60:]
    bad = ("masa durdu" if R["dead"] else "zaten var" if m in R["pos"] and not man else None)
    if not bad:
        try:
            from . import port
            st = cfg.get("_state") if isinstance(cfg, dict) else None
            if isinstance(st, dict) and port.hold(st):
                bad = port.why(st) or "portföy düşüş freni"
        except Exception:
            pass
    free = R["sol"] - RESERVE
    if man:
        try:
            usd = float(opt.get("usd"))
        except (TypeError, ValueError):
            usd = 0.0
        if not (1 <= usd <= 1_000_000) or not R["solpx"] > 0:
            _note(R, "risk", f"GERÇEK ENGEL {sym}: elle alım tutarı okunamadı")
            return
        amt = min(usd / R["solpx"], max(0.0, free))  # en çok boş SOL − ücret payı
    else:
        amt = entry_sol(max(0.0, free), R.get("solpx") or 0, size_pct(R, cfg))  # bekçi küçülttüyse yarım pay
    if not bad and (amt <= 0 or amt * (R.get("solpx") or 0) < MIN_TRADE - 1e-6):
        bad = f"boş SOL 1 USDT'nin altında ({max(0, free):.4f} SOL, ücret payı {RESERVE:g} SOL kalır)"
    if not bad and not man:
        eb = None if cfg.get("_alkac") else (_edge_bad(R) or cfg.get("_paper"))
        if eb:
            bad = eb
    if not bad and not add and len(R["pos"]) >= cfg["max_pos"]:
        bad = f"en fazla {cfg['max_pos']} token"
    if bad:
        if not man:
            akis.real(R, m, True, bad, FLOW)  # yalnız sayım (bot/akis.py)
        if bad.startswith("son ") and not man:  # kazanç kapısı ya da deneme kapısı
            now = time.time()
            if now - float(R.get("edgew_ts") or 0) < 6 * 3600:
                return  # kazanç kapısı her sinyalde yazılmaz: 6 saatte bir
            R["edgew_ts"] = now
        if bad.startswith("boş SOL") and not man:
            # cüzdan boşken her sinyalde aynı engel yazılmasın: 6 saatte bir hatırlatılır (özetteki "para bekliyor" uyarısı zaten durur)
            now = time.time()
            if now - float(R.get("solw_ts") or 0) < 6 * 3600:
                return
            R["solw_ts"] = now
            bad += "; cüzdana para gelene kadar bu engel 6 saatte bir yazılır"
        _note(R, "risk", f"GERÇEK ENGEL {sym}: {bad}")
        return
    R.pop("solw_ts", None)  # para geldi: bir sonraki boş kalışta hemen yazılsın
    o = _swap(key, R["addr"], SOL, m, amt * 1e9)
    if o.get("priceImpact") is not None:
        imp = abs(float(o["priceImpact"]))  # Ultra/V2: yüzde
    elif o.get("priceImpactPct") is not None:
        imp = abs(float(o["priceImpactPct"])) * 100  # eski: oran
    elif o.get("inUsdValue") and o.get("outUsdValue"):
        imp = max(0.0, (1 - float(o["outUsdValue"]) / float(o["inUsdValue"])) * 100)
    else:
        _note(R, "risk", f"GERÇEK ENGEL {sym}: fiyat etkisi okunamadı; alım yapılmadı")
        if not man:
            akis.real(R, m, True, "fiyat etkisi", FLOW)
        return
    if imp > cfg["max_slip"]:
        _note(R, "risk", f"GERÇEK ENGEL {sym}: fiyat etkisi %{imp:.1f}, sınır %{cfg['max_slip']:g}")
        if not man:
            akis.real(R, m, True, "fiyat etkisi", FLOW)
        return
    R.setdefault("buy_pend", {})[m] = int(time.time() * 1000)  # yanıt gelmezse eşitleme yalnız bu tokeni sahiplenir
    r = _execute(key, o)
    raw = int(r.get("outputAmountResult") or o.get("outAmount") or 0)
    R["buy_pend"].pop(m, None)
    if add:
        # ekleme: maliyet ve miktar eklenir; kademeler yeni ortalamaya göre baştan (sinyal kaydıyla aynı)
        p = R["pos"][m]
        old = int(p.get("raw") or 0)
        p["sol_in"] = p.get("sol_in", 0) + amt
        p["cost"] = p.get("cost", 0) + amt * R["solpx"]
        p["val"] = p.get("val", 0) + amt * R["solpx"]  # ilk eşitlemeye kadar ekranda zarar görünmesin
        p["raw"] = old + raw
        if old and p.get("ui"):
            p["ui"] = p["ui"] * (old + raw) / old  # sonraki eşitleme cüzdandan okur
        p["sold"] = 0
        if p.pop("rest", None):
            p.pop("closing", None)  # önceki satışın gelmeyen kalanı: yeni eklemeyi sattırmasın
        if p.get("part"):
            p["hold_ts"] = int(time.time() * 1000)  # satılmış yarının kalanına ekleme: yedek süre sınırı da buradan sayılır (1.218.1)
        for k in ("part", "part_ts", "pkp", "be", "tp_due", "tp_due_ts"):
            p.pop(k, None)
        p["adds"] = int(p.get("adds") or 0) + 1
        p["buy_ts"] = p["add_ts"] = int(time.time() * 1000)
    else:
        R["pos"][m] = {"sym": sym, "ts": int(time.time() * 1000), "sol_in": amt, "cost": amt * R["solpx"], "raw": raw,
                       "ui": 0.0, "px": 0.0, "val": 0.0, "why": why, "buy_ts": int(time.time() * 1000), **({"man": True} if man else {}),
                       "add_ts": int(time.time() * 1000)}  # cüzdanda aynı tokenden artık varsa ilk okuma yalnız onu verebilir
    R["sol"] -= amt
    _note(R, "buy", f"GERÇEK AL {sym} {amt:.4f} SOL ({config.usdt(amt * R['solpx'])}) · etki %{imp:.1f} · {why}")
    if not man:
        akis.real(R, m, False, None, FLOW)


ADD_LAG = 60_000  # ms: eklemeden sonra cüzdanın eski (küçük) miktarı bu süre kayda yazılmaz
BUY_SETTLE = 600_000  # ms: alım / eklemeden sonra cüzdan okuması bu süre kısmi satış sayılmaz


# 1.205.1: elle alınan tokenin adı alım anında fiyat görüntüsünde yoksa adresin ilk 4 harfi yazılıyor ve öyle kalıyordu ("Ffyv…").
# Ad arka planda (emir yolunu bekletmeden) bulunur; pozisyona, işlem kaydına ve notlara işlenir. Yalnız yazı değişir.
_NAMES, _NTRY = {}, {}
_NTH = {"t": None}
NAME_RETRY = 6 * 3600  # sn: adı bulunamayan token bu sıklıkla yeniden sorulur


def _nameless(s, m):
    return bool(m) and (not s or s in (m[:4], m[:4] + "…"))


def _name_fetch(ms):
    """Token adları: DexScreener, orada yoksa Jupiter. Bulunan ad temizlenip _NAMES'e yazılır."""
    from . import meme
    try:
        best = {}
        for p in meme._get(f"{meme.DS}/tokens/v1/solana/{','.join(ms)}") or []:
            b, liq = p.get("baseToken") or {}, float((p.get("liquidity") or {}).get("usd") or 0)
            if b.get("address") in ms and b.get("symbol") and liq >= best.get(b["address"], (-1, ""))[0]:
                best[b["address"]] = (liq, b["symbol"])
        for m, (_, s) in best.items():
            _NAMES[m] = meme._sym(s, m)
    except Exception as e:
        print("Simya: token adı DexScreener'dan okunamadı,", str(e)[:80])
    left = [m for m in ms if m not in _NAMES]
    if left:
        try:
            for x in meme._get("https://lite-api.jup.ag/tokens/v2/search?query=" + ",".join(left)) or []:
                if x.get("id") in left and x.get("symbol"):
                    _NAMES[x["id"]] = meme._sym(x["symbol"], x["id"])
        except Exception as e:
            print("Simya: token adı Jupiter'den okunamadı,", str(e)[:80])


def _name_fix(R, now=None):
    """Adı adres parçası olarak kalmış kayıtlara bulunan adı yazar; bulunmayanları arka planda sordurur."""
    now = now or time.time()
    rows = [(m, p) for m, p in R["pos"].items()] + [(t.get("mint"), t) for t in R["trades"]]
    bad = {m for m, r in rows if _nameless(r.get("sym"), m)}
    for m in bad & set(_NAMES):
        s = _NAMES[m]
        if _nameless(s, m):
            continue
        for k, r in rows:
            if k == m and _nameless(r.get("sym"), m):
                if "side" in r:
                    r["sym0"] = r.get("sym") or ""  # defter (pnl._fp) işlemi eski adıyla tanır: ad değişince ikinci kez sayılmaz
                r["sym"] = s
        if len({k for k, _ in rows if k and k[:4] == m[:4]}) == 1:  # aynı dört harfle başlayan başka token yoksa notlar da düzelir
            for ln in R["log"]:
                if m[:4] + "…" in str(ln[2]):
                    ln[2] = str(ln[2]).replace(m[:4] + "…", s)
    todo = sorted(m for m in bad - set(_NAMES) if now - _NTRY.get(m, 0) >= NAME_RETRY)[:30]
    if todo and (_NTH["t"] is None or not _NTH["t"].is_alive()):
        _NTRY.update({m: now for m in todo})
        _NTH["t"] = threading.Thread(target=_name_fetch, args=(todo,), daemon=True)
        _NTH["t"].start()


def _hand_sym(m):
    if m in _NAMES:
        return _NAMES[m]
    try:
        from . import meme
        with meme._LOCK:
            t = (((meme._SNAP.get("pairs") or {}).get(m) or {}).get("baseToken") or {}).get("symbol")
        if t:
            return meme._sym(t, m)
    except Exception:
        pass
    return m[:4] + "…"


def _hand_adopt(R, cfg, prices, h, sol_prev):
    """Elle alım / dönüştürme / yatırma: cüzdanda olup kayıtta olmayan token (Trust Wallet'ta elle alındı, başka tokenden
    çevrildi ya da dışarıdan geldi) değeri HAND_MIN'i geçiyorsa masaya katılır ve "elle" etiketiyle görünür; bot oradan
    yedek kurallarla yönetir (zarar kes, başa baş, kâr al). Maliyet katıldığı andaki değerdir (kâr/zarar sıfırdan başlar).
    Aynı anda SOL o kadar azalmadıysa token dışarıdan gelmiştir: masanın başlangıcı da o kadar artar (kâr sayılmaz).
    Ana coinler (SOL, USDC, USDT, sarılı BTC) pozisyon sayılmaz. Ayar hand_sync kapalıysa pozisyon katılmaz; küçük
    artıklar yine toz listesine yazılır (otomatik çevirme onları görsün). Maliyet katılma anındaki değerdir."""
    if not cfg.get("real") or R.get("dead"):
        return
    sync_on = cfg.get("hand_sync") is not False
    now = time.time()
    D = R.setdefault("dust", {})
    for m in [m for m in D if m not in h or m in R["pos"]]:
        D.pop(m, None)  # cüzdandan çıktı / masaya katıldı
    recent = {t.get("mint") for t in R.get("trades", [])[-40:] if t.get("side") == "SAT" and (t.get("ts") or 0) > now * 1000 - 900_000}
    new = [m for m in h if m not in R["pos"] and m not in BASES and m not in recent and now - _HAND_CK.get(m, 0) >= HAND_RECHECK]
    if not new:
        return
    px = {m: prices.get(m, 0) for m in new}
    need = [m for m in new if not px.get(m)]
    if need:
        px.update(_jup_prices(need[:50]))
    drop = max(0.0, ((sol_prev or 0) - R.get("sol", 0)) * (R.get("solpx") or 0))  # bu eşitlemede SOL'dan çıkan değer
    for m in new:
        known = bool(px.get(m))
        v = h[m]["ui"] * (px.get(m) or 0)
        if not known or v < HAND_MIN:
            # artık: toz bakiye listesinde kalır, her turda fiyat sorulmaz. Fiyatı henüz bilinmiyorsa (yeni token,
            # fiyat servisi geç görür) 30 sn sonra yeniden bakılır; gerçekten küçükse HAND_RECHECK sonra (1.182.0)
            _HAND_CK[m] = now - (HAND_RECHECK - 30 if not known else 0)
            D[m] = {"sym": _hand_sym(m), "amt": h[m]["ui"], "usd": round(v, 4), "unk": not known}
            continue
        if not sync_on:
            continue  # eşitleme kapalı: büyük token katılmaz; küçükler yukarıda toz listesine yazıldı
        sym, ts = _hand_sym(m), int(now * 1000)
        dep = drop < v * 0.5  # SOL azalmadı: token dışarıdan geldi (yatırma / gönderim)
        drop = max(0.0, drop - v)
        R["pos"][m] = {"sym": sym, "ts": ts, "buy_ts": ts, "sol_in": 0, "cost": round(v, 4), "raw": h[m]["raw"], "ui": h[m]["ui"],
                       "px": px[m], "val": round(v, 4), "why": "elle yatırıldı" if dep else "elle alındı", "hand": True, "est": True}
        if dep and R.get("start"):
            R["start"] = round(R["start"] + v, 2)
        R["trades"].append({"ts": ts, "sym": sym, "mint": m, "side": "AL", "usd": round(v, 2), "real": True, "hand": True,
                            "reason": "elle yatırıldı (cüzdana geldi)" if dep else "elle alım (cüzdanda bulundu)"})
        R["trades"] = R["trades"][-300:]
        _note(R, "buy", f"GERÇEK AL {sym} ({config.usdt(v)}) · {'elle yatırıldı' if dep else 'elle alındı'}; masa yönetimine alındı")


HAND_ADD_K = 1.10  # cüzdanda kayıttakinden bu kattan fazla token: fazlası elle eklenmiş sayılır (1.183.1)


def _hand_add(R, m, p, h, prices, drop=0.0, sync_on=True):
    """Cüzdanda masanın tokeninden kayıttakinden belirgin fazla var: fazlası kullanıcının elle aldığı / gönderdiği tokendir.
    Önceden fazlası masanın tokeni sayılıp maliyeti eklenmiyordu: elle alınan token masanın kârı görünüyor, kâr al ve
    zarar kes onu da satıyordu (ör. FROGBOY: 0,94 USDT'lik alımın üstüne elle alınan ~5 USDT "+%542 kâr" sanıldı).
    Fazlanın maliyeti şimdiki değeridir (elle katılımla aynı kural: kâr/zarar sıfırdan başlar). Cüzdanın SOL'u aynı anda o
    kadar azalmadıysa (drop: bu eşitlemede SOL'dan çıkan değer) token dışarıdan gelmiştir: masanın başlangıcı da o kadar artar
    (dışarıdan gelen para kâr sayılmaz). Fiyat bilinmiyorsa fazlası bu tur alınmaz (False döner; sonra yeniden bakılır)."""
    exp = int(p.get("raw") or 0)
    got = int(h[m]["raw"])
    if not exp or got <= exp * HAND_ADD_K:
        p.pop("add_drop", None)
        return True
    if not sync_on:
        return False  # elle eşitleme kapalı: fazlası kullanıcının, masaya katılmaz (satışta da satılmaz, bkz. _sell)
    p["add_drop"] = drop = max(float(p.get("add_drop") or 0), drop)  # SOL'un azaldığı eşitleme kaçmasın (katılma sonraki okumada olabilir)
    px = prices.get(m) or _jup_prices([m]).get(m) or 0
    if not px or not h[m].get("ui"):
        return False
    add_ui = h[m]["ui"] * (got - exp) / got
    v = add_ui * px
    p["cost"] = round(float(p.get("cost") or 0) + v, 6)
    p["hand_add"] = round(float(p.get("hand_add") or 0) + v, 4)
    p.pop("add_drop", None)
    # botun yanıtı kaybolan kendi eklemesi (buy_pend): para masanın SOL'undan çıktı, yatırma değildir
    own = (R.get("buy_pend") or {}).pop(m, None)
    dep = drop < v * 0.5 and not own
    if dep and R.get("start"):
        R["start"] = round(R["start"] + v, 2)
    ts = int(time.time() * 1000)
    R["trades"].append({"ts": ts, "sym": p.get("sym"), "mint": m, "side": "AL", "usd": round(v, 2), "real": True, "hand": True,
                        "reason": "elle eklendi (cüzdana geldi)" if dep else "elle eklendi (cüzdanın SOL'uyla alındı)"})
    R["trades"] = R["trades"][-300:]
    _note(R, "buy", f"GERÇEK AL {p.get('sym', m[:4])} ({config.usdt(v)}) · elle eklendi; maliyeti şimdiki değeriyle masaya katıldı")
    return True


def _sync(R, cfg, prices, held_paper, key):
    try:
        R["solpx"] = _solpx()
    except Exception:
        if not R.get("solpx"):
            raise  # SOL fiyatı hiç okunamadıysa değer hesaplanamaz; okunmuşsa son fiyatla devam (satışlar beklemesin)
    sol_prev = R.get("sol")
    R["sol"] = _sol_ok(R["addr"], sol_prev)
    h = _holdings(R["addr"])
    drop = max(0.0, ((sol_prev or 0) - R.get("sol", 0)) * (R.get("solpx") or 0))  # bu eşitlemede SOL'dan çıkan değer (elle ekleme)
    for m, p in list(R["pos"].items()):
        if _late(p, int(h[m]["raw"]) if m in h else 0):
            # 1.210.4: ekleme yeni yapıldı, cüzdan hâlâ eski miktarı veriyor. Eski miktar yeni maliyetle karşılaştırılırsa
            # yarı yarıya zarar sanılıp yedek zarar kes satardı; sonraki doğru okuma da "elle eklendi" sayılırdı
            p.pop("gone", None)
            continue
        if m in h and p.get("raw") and h[m]["raw"] > p["raw"] * HAND_ADD_K and any(
                t.get("mint") == m and t.get("side") == "SAT" and (t.get("ts") or 0) > time.time() * 1000 - 900_000 for t in R.get("trades", [])[-40:]):
            # 1.210.5: bu tokende yeni satış oldu; fazlalık satıştan önceki eski bakiye olabilir. Elle ekleme sayılmaz. Aynı anda
            # cüzdanın SOL'u o kadar azaldıysa kullanıcı gerçekten almıştır: hemen katılır (yoksa masa zararda görünürdü)
            px = prices.get(m) or p.get("px") or 0
            p["add_drop"] = max(float(p.get("add_drop") or 0), drop)
            if p["add_drop"] < (h[m].get("ui") or 0) * (1 - p["raw"] / h[m]["raw"]) * px * 0.5 or not px:
                p["add_seen"] = 0
                p.pop("gone", None)
                continue
        if m in h and (time.time() * 1000 - (p.get("buy_ts") or 0) < BUY_SETTLE and not p.get("tp_due")
                       and not p.get("sell_try")):
            # alım / eklemeden hemen sonra: cüzdan okuması gecikebilir (eski bakiye) ya da gelen token tekliften az olabilir
            # (ücretli token). Bu sürede eksik okuma kısmi satış sayılmaz; miktar cüzdandan (iki yöne de) alınır, maliyet aynı kalır
            # (kayıttakinden belirgin fazlası elle eklenmiştir: maliyeti katılır, bkz. _hand_add)
            if _hand_add(R, m, p, h, prices, drop, cfg.get("hand_sync") is not False):
                p["ui"], p["raw"] = h[m]["ui"], h[m]["raw"]
            p.pop("gone", None)
        elif m in h:
            # bekleyen kısmi satış varsa onun yarısı kadar eksilme de "gerçekleşmiş" sayılır (küçük kademe ikinci kez satılmasın)
            lim = 1 - min(0.2, float(p["tp_due"])) / 2 if p.get("tp_due") else 0.9
            if p.get("raw") and h[m]["raw"] < p["raw"] * lim and h[m]["raw"] > 0:
                # cüzdanda beklenenden az token: kısmi satış borsada gerçekleşmiş (kayda geçmeden yeniden başladı ya da yanıt gelmedi)
                st = p.get("sell_try") or {}
                ilk = not p.get("ui") and not (st.get("sol0") is not None and R.get("sol", 0) > st["sol0"] + 1e-6)
                # ilk: miktar cüzdanda ilk kez görülüyor ve SOL artmadı → satış değil, teklif edilenden az gelmiş (kesintili token)
                k = 1.0 if ilk else h[m]["raw"] / p["raw"]
                hand = not p.get("tp_due") and not p.get("sell_try")  # botun bekleyen kısmi satışı yok: elle satılmış
                if ilk:
                    pass
                elif hand:
                    _hand_part(R, m, p, 1 - k, sol_prev)
                else:
                    _lost_part(R, m, p, 1 - k)
                p["cost"] *= k
                p["sol_in"] = p.get("sol_in", 0) * k
                if not hand and not ilk:  # elle satış kâr kademesi sayılmaz (kademeler kalan miktar üstünden sürer)
                    p["sold"] = round(_sold(p) + (100 - _sold(p)) * (1 - k), 2)
                    p["part"] = True
                p.pop("tp_due", None)
                p.pop("tp_due_ts", None)
            if not p.get("raw") or h[m]["raw"] <= p["raw"]:  # gecikmeli RPC eski (büyük) bakiye verirse kayıt geri gitmesin
                p["ui"], p["raw"] = h[m]["ui"], h[m]["raw"]
                p.pop("add_drop", None), p.pop("add_seen", None)
            elif not p.get("tp_due") and not p.get("sell_try") and h[m]["raw"] > p["raw"] * HAND_ADD_K:
                # fazla: elle eklenmiş olabilir; art arda iki okumada görülmeden katılmaz (yeni satış varsa yukarıda atlandı)
                p["add_seen"] = int(p.get("add_seen") or 0) + 1
                p["add_drop"] = max(float(p.get("add_drop") or 0), drop)
                if p["add_seen"] >= 2 and _hand_add(R, m, p, h, prices, drop, cfg.get("hand_sync") is not False):
                    p["ui"], p["raw"] = h[m]["ui"], h[m]["raw"]  # elle eklenen token kayda alındı (satışta masanın tokeniyle birlikte)
                    p.pop("add_seen", None)
            p.pop("gone", None)
        elif (p.get("ui") or p.get("sell_try") or p.get("rest")) and p.get("gone", 0) < 1:
            p["gone"] = p.get("gone", 0) + 1  # tek boş okuma (RPC aksaması) pozisyonu silmez; ikincisinde silinir
            if sol_prev is not None:
                p["gone_sol"], p["gone_ts"] = sol_prev, int(time.time() * 1000)  # elle satışın ölçüsü: kaybolmadan önceki SOL
        elif p.get("ui") and _still(R["addr"], m):
            pass  # 1.208.5: liste iki kez eksik geldi ama token cüzdanda (tek tek sorulunca var): kayıt silinmez
        elif p.get("ui") or p.get("sell_try") or p.get("rest") or time.time() * 1000 - p["ts"] > 600000:
            if _lost_sale(R, m, p):
                pass
            elif p.get("rest"):  # satışta görünmeyen kalan hiç gelmedi (ücretli token): maliyeti zarar yazılır, kaybolmaz
                c = float(p.get("cost") or 0)
                R["trades"] = (R["trades"] + [{"ts": int(time.time() * 1000), "sym": p.get("sym", m[:4]), "mint": m, "side": "SAT", "usd": 0.0, "pnl": round(-c, 2),
                                               "pct": -100.0, "reason": "kalan token cüzdana gelmedi", "real": True, "bts": p.get("ts"), "est": True}])[-300:]
                _note(R, "risk", f"{p['sym']}: satıştan kalan token cüzdana gelmedi; {config.usdt(-c, True)} yazıldı")
            elif not _hand_sale(R, m, p):
                _note(R, "info", f"{p['sym']} artık cüzdanda yok; kayıttan çıkarıldı")
            del R["pos"][m]  # görülmüştü ve artık yok ya da 10 dk'dır hiç görünmedi
    bp = R.get("buy_pend") or {}
    for m in list(bp):
        if time.time() * 1000 - bp[m] > 3600_000:
            bp.pop(m, None)
    for m in held_paper:  # cüzdanda olup kayıtta olmayan: botun yanıtı gelmeyen alımı sahiplenilir
        # (1.183.2: yalnız botun bu tokende yanıtsız kalmış alımı varsa. Eskiden deneme masası tutuyor diye cüzdandaki
        # her aynı token — kullanıcının elle aldığı da — maliyeti 0 ile masaya katılıp satılabiliyordu)
        if m in h and m not in R["pos"] and cfg.get("real") and m in bp:
            px = prices.get(m, 0) or _jup_prices([m]).get(m, 0)
            if not px:
                continue  # fiyat yokken maliyet 0 yazılmaz; sonraki eşitlemede yeniden bakılır
            bp.pop(m, None)
            R["pos"][m] = {"sym": _hand_sym(m), "ts": int(time.time() * 1000), "sol_in": 0, "cost": h[m]["ui"] * px,
                           "raw": h[m]["raw"], "ui": h[m]["ui"], "px": px, "val": 0.0, "why": "cüzdanda bulundu"}
            _note(R, "info", f"{m[:6]}… tokeni cüzdanda bulundu; masa yönetimine alındı")
    _bases(R, h)
    try:
        _flow_check(R, h, prices)
    except Exception:
        pass  # sonraki eşitlemede yeniden denenir; fren ayrıca kendisi bakar (_brake_ok)
    _hand_adopt(R, cfg, prices, h, sol_prev)
    for m, p in list(R["pos"].items()):  # deneme masası çalışmasa bile en uzun tutma süresi aşılırsa satılır
        try:
            ak_since = alkac.since(cfg.get("_state"), "simya") * 1000 if cfg.get("_alkac") else 0
        except Exception:
            ak_since = 0
        held_from = max(int(p.get("ts") or 0), int(p.get("hold_ts") or 0), ak_since if cfg.get("_alkac") else 0)
        if (time.time() * 1000 - held_from > cfg.get("max_hold_h", 4) * 3600_000 + 600_000 and not p.get("hand")
                and not p.get("part") and (cfg.get("_alkac") or (
                not (p.get("val") and p.get("cost") and p["val"] > p["cost"] * (1 + cfg.get("trail_from", 30) / 100))))):
            # yedek süre sınırı yalnız yükselmeyen tokende (ay torbası ve kârdaki token süresiz tutulur)
            p["closing"] = "süre doldu (yedek)"
            held_paper = set(held_paper) - {m}
    miss = [m for m in R["pos"] if not prices.get(m)]
    if miss:
        prices = {**prices, **_jup_prices(miss)}
    v = _value(R, prices)
    if cfg.get("_alkac"):
        _ak_rest(R, cfg, prices)
        held_paper = set(held_paper) - {m for m, p in R["pos"].items() if p.get("closing")}
    # yedek çıkış: deneme masası ya da DexScreener çalışmasa da zarar kes / kâr al kendi fiyatıyla uygulanır
    for m, p in list(R["pos"].items()):
        if p.get("ui") and p.get("val") and p.get("cost") and time.time() * 1000 - p["ts"] > 60000:
            g = (p["val"] / p["cost"] - 1) * 100
            try:
                from . import meme
                lad = meme.ladder_of(cfg)
                tp_part = meme.tp_part_of(cfg)
            except Exception:
                lad, tp_part = {"on": False, "be": 15.0}, 50.0
            # elle alınan token (hand) deneme masasında yok: bot kuralları doğrudan uygulanır (pay yok); diğerlerinde yedek
            # kurallar sinyal masasının eşiklerinden biraz geç çalışır
            o5, o20, tag = (0, 0, "") if p.get("hand") else (5, 20, "yedek, ")
            if lad["on"] and g >= lad["be"] + o5:
                p["be"] = True  # başa baş stopu (yedekte sinyal masasının eşiğinden 5 puan geç kurulur, 5 puan aşağıda çalışır)
            if g <= -(cfg.get("sl_pct", 15) + o5):
                p["closing"] = f"zarar kes ({tag}%{g:+.0f})"
                held_paper = set(held_paper) - {m}
            elif lad["on"] and p.get("be") and g <= -max(1, o5):
                p["closing"] = f"başa baş stopu ({tag}%{g:+.0f})"
                held_paper = set(held_paper) - {m}
            elif g >= cfg.get("tp_pct", 100) + (min(o5, o20) if cfg.get("_alkac") else o20) and _sold(p) < tp_part - 0.01 and not p.get("tp_due"):
                # yedek kâr al da kademeli: satılan toplam tp_part'a tamamlanır (kademelerle satılmışsa ikinci kez satılmaz),
                # kalan ay torbası tutulur (tavan yok)
                p["tp_due"] = max(0.01, min(1.0, (tp_part - _sold(p)) / (100 - _sold(p))))
    R["value"] = round(v, 2)
    if not R["start"] and v > 0:
        R["start"], R["start_ts"] = round(v, 2), int(time.time() * 1000)
        _note(R, "info", f"Simya cüzdanı bağlandı; başlangıç değeri {v:.2f} USDT")  # anahtarın türetme yolu ekrana yazılmaz
    for m, p in list(R["pos"].items()):  # yarım kalan kısmi kâr al (her kademe için; başarılı olunca bir daha denenmez)
        # başarısız emirden hemen sonra denenmez: işlem zincire gitmiş ama bakiye henüz güncellenmemiş olabilir (çift satış olmasın)
        if p.get("tp_due") and not p.get("closing") and time.time() * 1000 - (p.get("tp_due_ts") or 0) >= TP_RETRY:
            try:
                _sell(key, R, m, "kâr al (yeniden deneme)", cfg, p["tp_due"])
                if m in R["pos"]:
                    p.pop("tp_due", None)
                    p.pop("tp_due_ts", None)
            except Exception as e:
                p["tp_due_ts"] = int(time.time() * 1000)
                R["err"] = f"{p['sym']} kısmi satış: {e}"[:160]
    # deneme masasının tutmadığı ama gerçekte kalan token: satış yeniden denenir
    for m in list(R["pos"]):
        if ((m not in held_paper and not R["pos"][m].get("hand")) or R["pos"][m].get("closing")) and time.time() * 1000 - R["pos"][m]["ts"] > 60000:
            # elle alınan token (hand) deneme masasında yok: satış kararını yedek kurallar verir (zarar kes, başa baş, kâr al)
            try:
                _sell(key, R, m, R["pos"][m].get("closing") or "deneme masası sattı", cfg)
            except Exception as e:
                R["err"] = f"{R['pos'].get(m, {}).get('sym', m[:4])} satılamadı: {e}"[:160]
    if R["start"] and not R["dead"] and R.get("base1") and float(cfg.get("max_loss") or 0) > 0:
        lim = -abs(cfg["max_loss"])
        if v - R["start"] > lim:
            R.pop("brk_t", None)
        trip = v - R["start"] <= lim and _brake_ok(R, prices) and v - R["start"] <= lim
    else:
        trip = False
    if trip:
        R["dead"] = f"toplam zarar {cfg['max_loss']:g} USDT sınırına ulaştı"
        _note(R, "risk", f"MASA DURDU: {R['dead']}. Açık tokenler satılıyor")
        for m in list(R["pos"]):
            try:
                _sell(key, R, m, "toplam zarar sınırı", cfg)
            except Exception as e:
                R["err"] = str(e)[:160]
    if not R["equity"] or time.time() * 1000 - R["equity"][-1][0] >= 15 * 60000:
        R["equity"].append([int(time.time() * 1000), round(R["value"], 2)])
        R["equity"] = R["equity"][-700:]


DUST_TO = {"SOL": SOL, "USDT": USDT, "USDC": USDC, "BTC": CBBTC}
DUST_EVERY = 6 * 3600  # otomatik toz çevirme aralığı (sn)
DUST_RETRY = 24 * 3600  # çevrilemeyen (Jupiter yol bulamayan) artık bu kadar sonra yeniden denenir
DUST_AUTO_MIN = 0.05  # USDT: bundan küçük artık ve fiyatı bilinmeyen token otomatik çevrilmez (ücret / sahte airdrop)


def _dust_auto(key, R, cfg):
    """1.181.0: Simya cüzdanındaki küçük token artıkları (HAND_MIN'in altında kalan, masanın tutmadığı) altı saatte bir
    kendiliğinden SOL'a çevrilir; boşalan hesapların kirası da geri alınır. Masanın tokenleri, elle alınıp masaya katılan
    tokenler ve ana coinler çevrilmez. Ayar dust_auto kapalıysa yalnız elle (Toz çevir) çalışır."""
    if not cfg.get("real") or cfg.get("dust_auto") is False or R.get("dead") or time.time() - R.get("dust_ts", 0) < DUST_EVERY:
        return
    fail = R.setdefault("dust_fail", {})
    for m in [m for m, t in fail.items() if time.time() - t >= DUST_RETRY or m not in (R.get("dust") or {})]:
        del fail[m]
    only = {m for m, d in (R.get("dust") or {}).items()
            if m not in fail and not (d or {}).get("unk") and float((d or {}).get("usd") or 0) >= DUST_AUTO_MIN}
    if only:  # boşken zaman damgası basılmaz: artık ilk göründüğü eşitlemeden sonra çevrilir
        R["dust_ts"] = time.time()
        _dust(key, R, only, "SOL", quiet=True)


def _dust(key, R, only=None, to="SOL", quiet=False):
    """Masanın tutmadığı token artıklarını seçilen ana coine (SOL, USDT, USDC ya da sarılı BTC) çevirir
    (çok küçükse Jupiter yol bulamaz; atlanır). Ana coinlerin kendisi ve masanın tokenleri çevrilmez."""
    n = 0
    dst = DUST_TO.get(str(to or "SOL").upper(), SOL)
    D = R.get("dust") or {}
    guard = quiet or only is None  # elle seçilen tokenler (Toz çevir) kullanıcının kararı: o zaman yalnız masanınkiler korunur
    if only is None:
        only = set(D)  # 1.183.2: liste verilmediyse yalnız bilinen küçük artıklar (eskiden masa dışındaki her token çevriliyordu)
    hold = _holdings(R["addr"])
    cand = [m for m in hold if m not in R["pos"] and m not in BASES and m in only] if guard else []
    try:
        px = _jup_prices(cand[:50]) if cand else {}
    except Exception:
        px = {}
    for m, h in hold.items():
        if m in R["pos"] or m in BASES or m not in only:
            continue
        # 1.183.2: çevirmeden hemen önce yeniden bakılır: artık listede yazandan belirgin fazla token (kullanıcı aynı tokenden
        # aldı) ya da şimdiki değeri küçük bakiye sınırını aşan token çevrilmez (eski liste kullanıcının tokenini satmasın)
        rec = float((D.get(m) or {}).get("amt") or 0)
        if guard and ((rec and float(h.get("ui") or 0) > rec * 1.5) or (px.get(m) and float(h.get("ui") or 0) * px[m] >= HAND_MIN)):
            continue
        try:
            _execute(key, _swap(key, R["addr"], m, dst, h["raw"]))
            (R.get("dust") or {}).pop(m, None)
            n += 1
        except Exception as e:
            if quiet:
                R.setdefault("dust_fail", {})[m] = time.time()
            else:
                _note(R, "info", f"Artık {m[:4]}… satılamadı: {str(e)[:60]}")
    try:
        time.sleep(2)
        k = close_empty(key, R["addr"])
    except Exception:
        k = 0
    if quiet and not n and not k:
        return  # otomatik turda çevrilecek bir şey çıkmadı: bildirim yok
    t = f"Küçük token artıkları: {n} tanesi {next((k for k, v in DUST_TO.items() if v == dst), 'SOL')}'ye çevrildi" + (f"; {k} boş hesap kapatılıp kirası geri alındı" if k else "")
    _note(R, "info", t)
    R.setdefault("out", []).append(["dust", t])


def _loop():
    last = 0.0
    while True:
        try:
            ev = _Q.get(timeout=1)
        except queue.Empty:
            ev = None
        R, cfg, key = _W["R"], _W["cfg"], _W["key"]
        if R is None or not key:
            continue  # cüzdan bağlı değil / adres değişti: kuyruktaki iş yapılmaz
        try:
            from . import meme
            with meme._LOCK:
                prices = {m: float(p.get("priceUsd") or 0) for m, p in (meme._SNAP.get("pairs") or {}).items()}
            held = set(cfg.get("_held") or [])
            with _LOCK:
                _apply_adj(R)
                if ev and ev[0] == "buy" and cfg.get("real"):
                    if time.time() - last > 5:
                        _sync(R, cfg, prices, held | {ev[1]}, key)
                        last = time.time()
                    _buy(key, R, ev, cfg)
                elif ev and ev[0] == "sell" and ev[1] in R["pos"]:
                    f, due = (ev[3] if len(ev) > 3 else 1.0), R["pos"][ev[1]].get("tp_due")
                    if f < 1 and due:  # önceki kademe yarım kalmış: ikisi tek satışta (elde kalanın birleşik oranı)
                        f = 1 - (1 - min(1.0, float(due))) * (1 - f)
                        ev = [ev[0], ev[1], ev[2], f]
                    _sell(key, R, ev[1], ev[2], cfg, f)
                    if ev[1] in R["pos"]:
                        R["pos"][ev[1]].pop("tp_due", None)
                        R["pos"][ev[1]].pop("tp_due_ts", None)
                elif ev and ev[0] == "sweep":
                    _sweep(key, R, cfg)
                elif ev and ev[0] == "dust":
                    _dust(key, R, set(ev[1]) if len(ev) > 1 and ev[1] is not None else None, ev[2] if len(ev) > 2 else "SOL")
                elif ev and ev[0] == "kill":
                    for m in list(R["pos"]):  # önce hepsi işaretlenir: biri satılamazsa kalanlar da eşitlemede yeniden denenir
                        R["pos"][m]["closing"] = "masa kapatıldı"
                    for m in list(R["pos"]):
                        try:
                            _sell(key, R, m, "masa kapatıldı", cfg)
                        except Exception as e:
                            R["err"] = f"{R['pos'].get(m, {}).get('sym', m[:4])} satılamadı: {e}"[:160]
                if not ev:
                    _dust_auto(key, R, cfg)
                if time.time() - last >= SYNC or (ev and ev[0] == "sync"):
                    _sync(R, cfg, prices, held, key)
                    last = time.time()
                    R["sync"] = int(time.time() * 1000)
                    _name_fix(R)
                    R["err"] = ""
        except Exception as e:
            with _LOCK:
                R["err"] = str(e)[:160]
                if ev and ev[0] == "buy":
                    _note(R, "risk", f"GERÇEK {ev[2]} alınamadı: {str(e)[:100]}")
                    if not (len(ev) > 4 and isinstance(ev[4], dict) and "usd" in ev[4]):
                        akis.real(R, ev[1], True, "alınamadı", FLOW)
                elif ev and ev[0] == "sell" and ev[1] in R["pos"] and len(ev) > 3 and ev[3] < 1:
                    R["pos"][ev[1]]["tp_due"] = ev[3]  # kısmi kâr al yeniden denenir (hepsi satılmaz)
                    R["pos"][ev[1]]["tp_due_ts"] = int(time.time() * 1000)
                    _note(R, "risk", f"GERÇEK {R['pos'][ev[1]]['sym']} kısmi satış yapılamadı, yeniden denenecek: {str(e)[:100]}")
                elif ev and ev[0] == "sell" and ev[1] in R["pos"]:
                    R["pos"][ev[1]]["closing"] = ev[2]  # bir sonraki eşitlemede yeniden denenir
                    _note(R, "risk", f"GERÇEK {R['pos'][ev[1]]['sym']} satılamadı, yeniden denenecek: {str(e)[:100]}")


def step(state, S, paper_cfg, N=None):
    sm = S.get("meme") or {}
    cfg = {**paper_cfg, **DEFAULT, **{k: v for k, v in sm.items() if k in DEFAULT}}
    M = state.get("meme") or {}
    evs = M.pop("ev", [])
    if not (os.environ.get("MEME_SOL_SEED") or os.environ.get("MEME_SOL_KEY")):
        return
    if not cfg["wallet"]:
        # cüzdan henüz onaylanmadı: anahtardan türetilen adresler yayınlanır (uygulama "Bu adres Simya cüzdanım" der)
        state["memer"] = {**(state.get("memer") or _new(cfg)), "on": False, "addr": "", "addrs": candidates(),
                          "err": "cüzdan bağlanmadı: uygulamada adresi onayla"}
        _W["R"] = None
        return
    if _W["R"] is None:
        _W["R"] = copy.deepcopy(state.get("memer")) or _new(cfg)
        for e in _W["R"].pop("evq", None) or []:
            if isinstance(e, list) and e:
                _Q.put(e)  # önceki oturumdan kalan satış işleri
        if (state.get("locked") or {}).get("memer") and not state.get("memer"):
            _W["R"]["dead"] = "kayıt açılamadı (şifre değişmiş olabilir); ayarlardan yeniden başlat"
        k, a, how = load_key(cfg["wallet"])
        _W["key"] = k
        R = _W["R"]
        R["addr"], R["how"] = (a, how) if k else ("", "")
        if not k:
            R["err"] = how
        print("Simya cüzdanı:", "eşleşti" if k else how)  # günlük herkese açık: kelime sayısı / türetme yolu yazılmaz
    R = _W["R"]
    if _W["key"] and R.get("addr") != cfg["wallet"]:
        # ayardaki adres çalışırken değişti: anahtar bırakılır, hiçbir işlem yapılmaz (yeniden eşleşme yeni oturumda)
        _W["key"], R["addr"], R["err"] = None, "", "cüzdan adresi değişti; işlem yapılmaz"
    if not _W["key"]:
        state["memer"] = {**R, "on": False}
        return
    if cfg.get("real_reset", 0) != R.get("reset", 0) and _LOCK.acquire(False):
        (state.get("locked") or {}).pop("memer", None)
        try:
            R["reset"], R["dead"], R["start"] = cfg.get("real_reset", 0), "", R["value"]
            R["start_ts"] = int(time.time() * 1000)
            R.pop("taken", None)
            R.pop("flow_sig", None)
            R.pop("brk_t", None)
            # 1.196.0: bekçi (R["guard"]) sıfırlanmaz; küçülen pay yeniden başlatınca da küçük kalır, satışlar düzelince geri gelir
            _note(R, "info", "Masa yeniden başlatıldı")
        finally:
            _LOCK.release()
    _W["xfer"] = state.get("xfer")  # elle para çıkışı aranırken Masal'ın kendi aktarımları atlanır
    _base_once(state, R)
    cfg["_held"] = list(M.get("positions") or {})
    cfg["_paper"] = None
    try:
        from . import meme
        if not cfg.get("_alkac") and meme.paper_gate(M, {**paper_cfg, "min_liq": meme.liq_now(M, paper_cfg, time.time() * 1000)}, time.time() * 1000) and N:
            why = meme.paper_text(M)
            N.add("rules", "Simya yeni alımı durdu" if why else "Simya yeni alımı açıldı",
                  (why + "." if why else ("Test kapısını sen kapattın." if paper_cfg.get("gate") is False else "Denemelerin ortalaması artıya döndü.")) + " Eldeki tokenler kurallarıyla yönetilir.", 4 if why else 3, ["shield"])
        M.pop("pgerr", None)
        cfg["_paper"] = None if cfg.get("_alkac") else meme.paper_text(M)
    except Exception as e:
        print("Simya deneme kapısı hatası:", e)
        if paper_cfg.get("gate") is not False and not cfg.get("_alkac"):
            M["pgerr"] = 1
            cfg["_paper"] = "son denemeler okunamadı; yeni otomatik alım durdu"  # ölçüm okunamazsa kapalı (Hisse kapısı gibi)
    _W["cfg"] = cfg
    if _W["t"] is None or not _W["t"].is_alive():
        _W["t"] = threading.Thread(target=_loop, daemon=True)
        _W["t"].start()
    if R.get("on") and not cfg["real"] and R["pos"]:
        _Q.put(["kill"])
    for e in evs:
        if cfg["real"] or e[0] == "sell":
            _Q.put(e)
    if not _LOCK.acquire(False):
        return  # işçi borsayla konuşuyor: bu tur bir önceki kayıt geçerli
    try:
        R["on"] = bool(cfg["real"])
        try:
            ev = _guard(R, cfg)
            if ev:
                _guard_tell(state, R, cfg, ev, N)
        except Exception as e:
            print("Simya bekçisi hatası:", e)
        for kind, text in R.pop("out", []):
            if N:
                if kind == "gone":
                    N.add("alerts", f"{TITLE} · cüzdandan para çıktı", text, 5, ["rotating_light"])
                    continue
                t = text.replace("GERÇEK ", "")
                N.add("money" if kind == "dust" else "trades" if kind != "risk" else "alerts",
                      f"{TITLE} · küçük bakiyeler" if kind == "dust" else f"{TITLE} · {t.split(' ')[0].capitalize()}", t, 4,
                      ["chart_with_upwards_trend" if kind == "buy" else "moneybag" if "+" in t else "warning"])
        state["memer"] = json.loads(json.dumps(R))
    finally:
        _LOCK.release()


def trim_log(trades=False):
    """Eski kayıtları temizle: günlük son 5 satırına iner; trades=True ise işlem geçmişi de silinir (bakiye ve kâr/zarar korunur)."""
    if _LOCK.acquire(timeout=1):
        try:
            if _W["R"]:
                del _W["R"]["log"][:-5]
                if trades:  # 1.183.14: son 15 gün korunur (güvenlik kuralları son işlemlere bakar; run.clear_old ile aynı)
                    lim = (time.time() - 15 * 86400) * 1000
                    _W["R"]["trades"] = [t for t in _W["R"]["trades"] if (t.get("ts") or 0) >= lim]
        finally:
            _LOCK.release()


_ADJ = []


def _base_once(state, R):
    """1.192.1 (Mustafa'nın isteği): cüzdan farkı bir kez bugünkü değerden başlar (elle çıkan para zarar görünüyordu).
    İşlem kayıtları değişmez; eski başlangıç "start0"da kalır. Süren Simya aktarımı varken yapılmaz (para iki kez sayılmasın)."""
    if R.get("base1") or R.get("dead") or not R.get("start") or not (R.get("value") or 0) > 0 or _ADJ:
        return False
    if any(j.get("dir") in ("g2m", "m2g") and j.get("stage") not in ("done", "failed") for j in (state.get("xfer") or {}).get("jobs") or []):
        return False
    if not _LOCK.acquire(False):
        return False
    try:
        R.pop("taken", None)
        R["base1"], R["start0"], R["start"], R["start_ts"] = True, R["start"], R["value"], int(time.time() * 1000)
        _note(R, "info", "Cüzdan farkı bugünkü değerden sayılmaya başladı")
    finally:
        _LOCK.release()
    return True


SWEEP_MIN = 0.3  # USDT; bundan küçük kırıntı çevrilmez (ücreti değerinden büyük)


def _sweep(key, R, cfg):
    _W["sweep_left"] = True  # bitene kadar "kalan var" sayılır: aktarım ücret payını (RESERVE) bırakır
    try:
        _W["sweep_left"] = bool(_sweep_do(key, R, cfg))
    finally:
        _W["sweep_done"] = time.time()  # hata olsa da aktarım beklemede kalmaz (eldeki SOL gönderilir)


def _sweep_do(key, R, cfg):
    """Simya'dan "hepsini çek" öncesi: masanın tokenleri satılır, masanın kaydında olmayan her token de (elle alınmış,
    USDC/USDT) Jupiter'le SOL'a çevrilir (wSOL çevrilmez). Kayıt dışı çeviri kâr sayılmaz (başlangıç değeri o kadar artar).
    Biri çevrilemezse ötekiler sürer; sonuç günlükte. Bitince _W["sweep_done"] (aktarım bunu bekler)."""
    for m in list(R["pos"]):
        try:
            _sell(key, R, m, "Simya'dan çekim", cfg)
        except Exception as e:
            _note(R, "risk", f"{R['pos'].get(m, {}).get('sym', m[:4])} satılamadı (çekim): {str(e)[:100]}")
    left = bool(R["pos"])  # satılamayan masa tokeni kaldı mı (kaldıysa aktarım satış ücreti payını bırakır)
    try:
        hold = _holdings(R["addr"])
    except Exception as e:
        _note(R, "risk", f"Cüzdandaki tokenler okunamadı (çekim): {str(e)[:100]}")
        hold, left = {}, True
    for m, h in hold.items():
        if m in R["pos"] or m == SOL or int(h.get("raw") or 0) <= 0:
            continue  # wSOL zaten SOL'dur (SOL→SOL takası olmaz)
        try:
            o = _swap(key, R["addr"], m, SOL, int(h["raw"]))
            if int(o.get("outAmount") or 0) / 1e9 * (R.get("solpx") or 0) < SWEEP_MIN:
                continue
            r = _execute(key, o)
            got = int(r.get("outputAmountResult") or o.get("outAmount") or 0) / 1e9
            usd = got * (R.get("solpx") or 0)
            if R.get("start") and m not in BASES:
                # masanın kaydında yoktu: gelen SOL kâr sayılmaz. Ana coinler (USDC/USDT/sarılı BTC) değere zaten
                # katılıyordu (_bases): onlar için başlangıç ikinci kez artırılmaz (1.183.2)
                R["start"] = round(R["start"] + usd, 2)
            _note(R, "exit", f"GERÇEK ÇEVİR {m[:4]}… → {got:.4f} SOL (~{usd:.2f} USDT) · çekim için")
        except Exception as e:
            left = True
            _note(R, "risk", f"{m[:4]}… SOL'a çevrilemedi (çekim): {str(e)[:100]}")
    try:
        close_empty(key, R["addr"])
    except Exception:
        pass
    return left


def _shift(R, a, low=0.0):
    """Başlangıcı a kadar kaydırır. Başlangıçtan fazlası çekildiyse aşan kısım kârdır: "taken"de durur, yoksa portföy
    freni (bot.port) çekilen kârı kayıp sanıyordu (1.194.2)."""
    s = R["start"] + a
    if s < low:
        R["taken"] = round(float(R.get("taken") or 0) + low - s, 2)
    R["start"] = round(max(low, s), 2)


def _apply_adj(R):
    """Aktarımla gelen/çıkan para (aktarım iş parçacığından): masanın kâr-zararı sayılmasın. Başlangıç değeri paranın
    gönderilmesinden SONRA kurulduysa (ilk yatırma: cüzdan boşken SOL düştü, değer onunla ölçüldü) gelen para zaten
    içindedir; ikinci kez eklenmez."""
    while _ADJ:
        x = _ADJ.pop(0)
        a, since = x if isinstance(x, tuple) else (x, None)
        if not R.get("start"):
            continue
        if a > 0 and since and R.get("start_ts", 0) >= since:
            continue
        _shift(R, a)


def quiesce(timeout=20):
    """Yeniden başlamadan önce: sıradaki emirler bitsin, işçi yeni emir başlatmasın; son kayıt döner."""
    t = time.time()
    while not _Q.empty() and time.time() - t < timeout:
        time.sleep(0.2)
    if _W["R"] is None:
        return None
    if not _LOCK.acquire(timeout=timeout):  # işçi meşgul: yarım kayıt yazılmaz, son tur kaydı geçerli
        return None
    _W["held"] = True  # bırakılmaz: süreç birazdan yeniden başlıyor (başlamazsa resume())
    R = _W["R"]
    _apply_adj(R)  # bekleyen taban düzeltmeleri kayda geçsin (yeniden başlayınca zarar/kâr sanılmasın)
    evq = []
    while True:  # sırada kalan işler kayıtla birlikte saklanır (kademe satışı yeniden başlamada kaybolmasın)
        try:
            evq.append(_Q.get_nowait())
        except queue.Empty:
            break
    _W["evq"] = evq
    out = json.loads(json.dumps(R))
    keep = [list(e) for e in evq if e and e[0] in ("sell", "kill", "sync", "sweep")]  # eski alım isteği yeniden başlamada tekrarlanmaz
    if keep:
        out["evq"] = keep
    return out


def resume():
    """Yeniden başlama olmadıysa masa çalışmaya devam etsin."""
    for e in _W.pop("evq", None) or []:
        _Q.put(e)  # yeniden başlanmadı: kuyruktan alınan işler geri konur
    if _W.pop("held", None):
        _LOCK.release()


def public(state):
    R = state.get("memer")
    if not R:
        return None
    sells = [t for t in R["trades"] if t["side"] == "SAT"]
    ppl = config.by_position([{**t, "open": t.get("bts"), "sym": t.get("mint") or t.get("sym")} for t in sells])  # kademeler tek işlem
    return {"on": R.get("on"), "gate": gate_text(state), "addr": R.get("addr"), "addrs": R.get("addrs") or [], "sol": round(R["sol"], 4), "solpx": R["solpx"], "value": R["value"],
            "start": R["start"], "start_ts": R.get("start_ts") or 0, "pnl": round(R["value"] - R["start"], 2) if R["start"] else 0, "dead": R["dead"], "err": R["err"],
            "sync": R.get("sync"), "positions": [{"mint": m, "sym": p["sym"], "ts": p["ts"], "cost": round(p["cost"], 2),
                                                  "val": p.get("val", 0), "np": not p.get("px"), "why": p["why"], "part": bool(p.get("part")),
                                                  "sold": round(_sold(p), 1), "man": bool(p.get("man")), "hand": bool(p.get("hand")),
            "est": bool(p.get("hand") or p.get("est"))} for m, p in R["pos"].items()],
            "trades": R["trades"][-40:][::-1], "log": R["log"][-40:][::-1], "equity_series": R["equity"][-200:], "fav": config.top_earners(R["trades"]),
            "sells": len(sells), "npos": len(ppl), "win_rate": round(sum(1 for v in ppl if v > 0) / len(ppl) * 100) if ppl else None, "coins": _coins(R["trades"]),
            "outs": (R.get("outs") or [])[-3:], "guard": guard_public(state), "base_usd": R.get("base_usd") or 0,
            "dust": sorted(({"ccy": m, "sym": d.get("sym"), "amt": d.get("amt"), "usd": round(float(d.get("usd") or 0), 2)}
                            for m, d in (R.get("dust") or {}).items()), key=lambda x: -x["usd"])[:30]}


def gate_text(state):
    """Yeni otomatik alımı kapatan kapı (gerçek işlemler ya da denemeler); açıksa None."""
    from . import meme
    if alkac.live(state, "simya"):
        return None  # Al-kaç: deneme ve kazanç kapısı yeni alımı kapatmaz; likidite ve tuzak kontrolleri durur
    return _edge_bad(state.get("memer") or {}) or meme.paper_text(state.get("meme"))


def guard_public(state):
    """Simya bekçisinin durumu (yalnız yüzde ve sayı; para yok): Kurallar özeti ve Simya ekranı okur."""
    g = (state.get("memer") or {}).get("guard")
    if not isinstance(g, dict):
        return None
    return {"on": bool(g.get("on")), "t": int((g.get("ts") or 0) / 1000), "lim": g.get("lim"), "cut": GUARD_CUT, "n": GUARD_N, "ok_n": GUARD_OK_N,
            "loss": g.get("loss") if g.get("on") else None}


def _coins(trades):
    """Token bazında kâr/zarar (Spot'taki bölüm): satış sayısı, kârlı olan, toplam gerçekleşen."""
    agg = {}
    for t in trades:
        if t.get("side") != "SAT":
            continue
        a = agg.setdefault(t.get("mint") or t["sym"], {"inst": t["sym"], "mint": t.get("mint"), "sells": 0, "w": 0, "realized": 0.0})
        a["sells"] += 1
        a["w"] += 1 if (t.get("pnl") or 0) > 0 else 0
        a["realized"] = round(a["realized"] + (t.get("pnl") or 0), 2)
    return list(agg.values())


def status():
    """Açık özete giden tek kelimelik durum (adres, bakiye yok): gizli ayar var mı, cüzdan onaylandı mı, tuttu mu."""
    if not (os.environ.get("MEME_SOL_SEED") or os.environ.get("MEME_SOL_KEY")):
        return "anahtar yok"
    if not candidates():
        return "anahtar bozuk"
    if _W.get("key"):
        return "bağlı"
    R = _W.get("R") or {}
    return "tutmadı" if "tutmadı" in str(R.get("err") or "") or "değişti" in str(R.get("err") or "") else "onay bekliyor"


def request_sweep():
    """Simya'dan hepsini çek: masa işçisi tokenleri satıp kayıt dışı tokenleri SOL'a çevirir (bot.meme_aktar bekler)."""
    _Q.put(["sweep"])


def request_dust(ccys, to):
    """Uygulamadan toz dönüştürme (Kasalar › Küçük bakiyeler › Simya): seçilen artıklar ana coine çevrilir."""
    _Q.put(("dust", [str(c) for c in (ccys or [])][:100] or None, str(to or "SOL")))


def request_sync():
    """Uygulamadan "Eşleştir": Simya cüzdanı hemen yeniden okunur (SOL, tokenler, değer); küçük diye ertelenen
    tokenlerin fiyatı da hemen yeniden sorulur (elle alınan token beklemeden katılır)."""
    _HAND_CK.clear()
    _Q.put(("sync",))
