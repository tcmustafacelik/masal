"""Simya güvenlik denemesi (_sim_guard): Jupiter işlemi cüzdandan beklenenden fazla SOL çıkarıyorsa, cüzdanı başka
programa devrediyorsa, token hesaplarının sahibini / yetkililerini değiştiriyorsa ya da satılmayan token azalıyorsa
gönderilmez; deneme hata verirse, denemeye ulaşılamazsa ya da hesap bilgisi dönmezse de gönderilmez (sonra yeniden denenir).
python3 tools/test_guvenlik.py"""
import base64, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme_gercek as M

ok, bad = 0, []
ME = M.b58e(os.urandom(32)); EVIL = M.b58e(os.urandom(32)); S = M.SOL; T1 = M.b58e(os.urandom(32))
def tok(mint, amt, owner=ME, dele=False, cls=False):
    d = M.b58d(mint) + M.b58d(owner) + amt.to_bytes(8, "little")
    d += (b"\1\0\0\0" + M.b58d(EVIL)) if dele else b"\0" * 36
    d += b"\1" + b"\0" * 12 + b"\0" * 8
    d += (b"\1\0\0\0" + M.b58d(EVIL)) if cls else b"\0" * 36
    return {"data": [base64.b64encode(d).decode(), "base64"], "lamports": 2039280}

CLOSED = {"lamports": 0, "data": ["", "base64"], "owner": M.SYS_PROG}  # deneme kapanan hesabı böyle döndürür (null değil)
def run(name, want, post_sol, inp, amt, toks=(), posts=(), owner=M.SYS_PROG, err=None, boom=False, empty=False, pre=10_000_000_000, many=False):
    global ok
    def rpc(m, p):
        if boom: raise RuntimeError("ağ yok")
        if m == "getBalance": return {"value": pre}
        if m == "getTokenAccountsByOwner":
            if p[1]["programId"] != M.TOKEN_PROGS[0]: return {"value": []}
            return {"value": [{"pubkey": f"acc{i}", "account": {"data": {"parsed": {"info": {"mint": mt, "tokenAmount": {"amount": str(a)}}}}}} for i, (mt, a) in enumerate(toks)]}
        if empty: return {"value": {"err": None, "accounts": []}}
        if many and len(p[1]["accounts"]["addresses"]) > 1: raise RuntimeError("Too many accounts provided; max 1")
        return {"value": {"err": err, "accounts": [{"lamports": post_sol, "owner": owner, "data": ["", "base64"]}] + list(posts)}}
    M._rpc = rpc
    try:
        M._sim_guard("tx", ME, {"_inp": inp, "_amt": amt}); got = "ok"
    except RuntimeError: got = "RED"
    good = got == want; ok += good
    if not good: bad.append(f"{name}: {got} (beklenen {want})")

run("alım: tutar + ücret", "ok", 9_495_000_000, S, 500_000_000)
run("alım: cüzdan boşaltılıyor", "RED", 0, S, 500_000_000)
run("satış: SOL artıyor", "ok", 10_400_000_000, T1, 1000, [(T1, 1000)], [tok(T1, 0)])
run("satış: 1 SOL çıkıyor", "RED", 9_000_000_000, T1, 1000, [(T1, 1000)], [tok(T1, 0)])
run("deneme hata verdi", "RED", 10_000_000_000, S, 1, err={"InstructionError": [0, "x"]})
run("denemeye ulaşılamadı", "RED", 0, S, 1, boom=True)
run("deneme hesap bilgisi vermedi", "RED", 0, S, 1, empty=True)
run("cüzdan başka programa devrediliyor", "RED", 9_995_000_000, S, 1, owner=EVIL)
run("token hesabının sahibi değişiyor", "RED", 10_000_000_000, S, 1, [(T1, 50)], [tok(T1, 50, owner=EVIL)])
run("token hesabına harcama yetkilisi", "RED", 10_000_000_000, S, 1, [(T1, 50)], [tok(T1, 50, dele=True)])
run("token hesabına kapatma yetkilisi", "RED", 10_000_000_000, S, 1, [(T1, 50)], [tok(T1, 50, cls=True)])
run("satılmayan token azalıyor", "RED", 9_995_000_000, S, 1000, [(T1, 50)], [tok(T1, 0)])
run("satılan token istenenden fazla azalıyor", "RED", 10_100_000_000, T1, 10, [(T1, 50)], [tok(T1, 0)])
run("satılan token hesabı kapanıyor", "ok", 10_002_000_000, T1, 50, [(T1, 50)], [CLOSED])
run("dolu başka token hesabı kapanıyor (aktarıp kapat)", "RED", 10_002_000_000, S, 1000, [(T1, 50)], [CLOSED])
run("çok hesap: denemede adres sınırı → yalnız SOL denetimi, cüzdan boşaltılıyor", "RED", 0, S, 1000, [(T1, 50)], [tok(T1, 50)], many=True)
run("çok hesap: yalnız SOL denetimi, olağan alım", "ok", 9_995_000_000, S, 1000, [(T1, 50)], [tok(T1, 50)], many=True)
run("büyük alım: 30 SOL + %0,3 ücret dışarıda", "ok", 100_000_000_000 - 30_090_000_000 - 5_000_000, S, 30_000_000_000, pre=100_000_000_000)
print("EKSİK", bad); print(f"SONUÇ {ok} / {ok + len(bad)}"); sys.exit(1 if bad else 0)
