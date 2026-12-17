"""Simya güvenlik denemesi (_sim_guard): Jupiter işlemi cüzdandan beklenenden fazla SOL çıkarıyorsa gönderilmez. python3 tools/test_guvenlik.py"""
import os
import sys;sys.path.insert(0,'.')
from bot import meme_gercek as M
ok=0
def run(pre,post,inp,amt,err=None,boom=False):
    def rpc(m,p):
        if boom: raise RuntimeError("x")
        if m=="getBalance": return {"value":pre}
        return {"value":{"err":err,"accounts":[{"lamports":post}]}}
    M._rpc=rpc
    try: return M._sim_guard("tx","addr",{"inputMint":inp,"inAmount":str(amt)})
    except RuntimeError as e: return "RED"
S=M.SOL
cases=[(run(10_000_000_000,9_495_000_000,S,500_000_000),"ok"),   # alım 0.5 SOL + ücret
 (run(10_000_000_000,0,S,500_000_000),"RED"),                   # cüzdan boşaltılıyor
 (run(10_000_000_000,10_400_000_000,"MINT",123),"ok"),           # satış SOL artıyor
 (run(10_000_000_000,9_000_000_000,"MINT",123),"RED"),           # satışta 1 SOL çıkıyor
 (run(10_000_000_000,0,S,1,err={"x":1}),None),                   # deneme hata: geçer
 (run(1,0,S,1,boom=True),None)]
for r,e in cases:
    good = (r=="RED")==(e=="RED") and (e is not None or r is None)
    ok+=good; print(r,e,good)
print(ok,"/",len(cases))
sys.exit(0 if ok == len(cases) else 1)
