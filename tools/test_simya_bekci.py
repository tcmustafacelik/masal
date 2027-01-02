"""Simya Bekçi güvenlik regresyonları: ağ/cüzdan/emir yok."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import meme

now = int(time.time() * 1000)
cfg = meme.cfg_of({"meme": {"min_liq": 10000, "min_age_min": 5, "max_age_h": 168,
                            "max_fdv": 20000000, "min_buys": 6, "need_lp_lock": True,
                            "no_authority": True, "max_top10": 30}})
def pair(age=30, liq=50000, fdv=1000000, buys=10):
    return {"pairAddress":"pair", "pairCreatedAt":now-age*60000,
            "liquidity":{"usd":liq}, "fdv":fdv, "txns":{"m5":{"buys":buys}}}
def rug(**kw):
    d={"v":2,"rugged":False,"risks":[],"score_normalised":10,"lp":100,
       "pools":{},"mint":False,"freeze":False,"top10":20}
    d.update(kw); return d
checks=[]
def ck(ok, name):
    checks.append((bool(ok),name))
p=pair()
ck(meme._risk("MINT",p,rug(),cfg,now) is None,"sağlıklı otomatik aday geçer")
ck("likidite düşük" in meme._risk("MINT",pair(liq=100),rug(),cfg,now,manual=True),"elle alım düşük likiditeyi atlayamaz")
ck(meme._risk("MINT",p,None,cfg,now,manual=True)=="RugCheck raporu yok","elle alım RugCheck raporu yoksa engellenir")
ck("havuz kilidi okunamadı" in meme._risk("MINT",p,rug(lp=None),cfg,now,manual=True),"eksik havuz kilidi verisi engellenir")
ck("mint yetkisi açık" in meme._risk("MINT",p,rug(mint=True),cfg,now,manual=True),"mint yetkisi açıkken engellenir")
ck("dondurma yetkisi açık" in meme._risk("MINT",p,rug(freeze=True),cfg,now,manual=True),"freeze yetkisi açıkken engellenir")
ck("cüzdan dağılımı okunamadı" in meme._risk("MINT",p,rug(top10=None),cfg,now,manual=True),"ilk 10 dağılımı okunamazsa engellenir")
ck("RugCheck tehlike" in meme._risk("MINT",p,rug(risks=[{"name":"danger","level":"danger"}]),cfg,now,manual=True),"tehlikeli RugCheck raporu elle alımda da engellenir")
ck("çok yeni" in meme._risk("MINT",pair(age=1),rug(),cfg,now,manual=True),"çok yeni havuz elle alımda da engellenir")
ck(meme._risk("MINT",pair(fdv=90000000,buys=0),rug(),cfg,now,manual=True) is None,"elle alımda yalnız otomatik seçim filtreleri esner")
bad=[n for ok,n in checks if not ok]
print(f"Simya Bekçi: {len(checks)-len(bad)}/{len(checks)} geçti")
for x in bad: print("BAŞARISIZ:",x)
sys.exit(1 if bad else 0)
