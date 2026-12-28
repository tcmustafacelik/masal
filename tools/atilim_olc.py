"""Atılım kurallarının geçmiş testi: ekrandaki DN_TEST (src/deneme.ts) sayıları buradan gelir. Bot kullanmaz, emir vermez, yalnız herkese açık OKX verisi.
Çalıştır: python3 tools/atilim_olc.py KLASÖR  (veri KLASÖR'e iner, ~10 dk; numpy gerekir)
Varsayımlar: her alım ve satışta %0,1 ücret + kayma (28.12.2026'da 1.100 sinyalde ölçülen gecikme farkı ~0, yarım makas ~%0,005; gerçek maliyet
%0,06'ya yakın, yani sonuçlar temkinli); stop kendi fiyatından dolar; aynı mumda stop ve hedef varsa stop sayılır."""
import io, json, csv, pathlib, sys, time, urllib.request, zipfile
from datetime import datetime, timezone
import numpy as np
P0 = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "atilim_veri"); P0.mkdir(parents=True, exist_ok=True)
Q = 900000
ms = lambda y, a, g=1: int(datetime(y, a, g, tzinfo=timezone.utc).timestamp() * 1000)
C = ("BTC", "ETH", "SOL", "HYPE", "XRP", "ZEC", "DOGE", "CL", "BZ")
T0, A, T1 = ms(2026, 3, 30), ms(2026, 4), ms(2026, 12, 24)  # dönemi değiştirirsen fonlama aylarını da değiştir
last = [0.0]


def raw(u):
    for k in range(7):
        time.sleep(max(0, .13 - (time.time() - last[0]))); last[0] = time.time()
        try:
            return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "masal/1.0"}), timeout=20).read()
        except Exception as e:
            print("yeniden", e, flush=True); time.sleep(1.5 * (k + 1))
    raise SystemExit("indirilemedi: " + u)


def indir():
    for c in C:
        if (P0 / f"{c}.json").exists():
            continue
        a, R, F = T1, {}, []
        while a > T0:
            d = json.loads(raw(f"https://www.okx.com/api/v5/market/history-candles?instId={c}-USDT-SWAP&bar=15m&limit=300&after={a}"))["data"]
            if not d:
                break
            for r in d:
                R[int(r[0])] = [int(r[0]), *(float(x) for x in r[1:5]), float(r[7] or 0)]
            a = int(d[-1][0])
        q = ""  # aylık dosyaya henüz girmemiş son haftalar (son ~3 ay)
        while True:
            d = json.loads(raw(f"https://www.okx.com/api/v5/public/funding-rate-history?instId={c}-USDT-SWAP&limit=100{q}"))["data"]
            if not d:
                break
            F += [[int(x["fundingTime"]), float(x.get("realizedRate") or x["fundingRate"])] for x in d]; q = "&after=" + d[-1]["fundingTime"]
        (P0 / f"{c}.json").write_text(json.dumps({"k": [R[t] for t in sorted(R)], "f": sorted(F)})); print(c, len(R), flush=True)
    if not (P0 / "fon.json").exists():
        O = {}
        for c in C:
            U, F = {}, {}
            for m in (4, 7, 10):
                j = json.loads(raw(f"https://www.okx.com/api/v5/public/market-data-history?module=3&instType=SWAP&instFamilyList={c}-USDT&dateAggrType=monthly&begin={ms(2026, m - 1, 2)}&end={ms(2026, min(12, m + 2), 2)}"))
                U.update({g["filename"]: g["url"] for d in j["data"] for x in d["details"] for g in x["groupDetails"]}); time.sleep(.5)
            for u in U.values():
                z = zipfile.ZipFile(io.BytesIO(raw(u)))
                F.update({w["funding_time"]: w for w in csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), "utf-8"))})
            O[c] = list(F.values()); print(c, "fonlama", len(F), flush=True)
        (P0 / "fon.json").write_text(json.dumps(O))


indir()
D={};FON=json.load(open(P0 / 'fon.json'))
for c in C:
    j=json.load(open(P0 / f'{c}.json'));k=np.array([r for r in j['k'] if T0<=r[0]<T1],float);t,o,h,l,x,v=k.T;n=len(t);t=t.astype(np.int64)
    # botla aynı: ATR son 300 mumla başlar (alfa 2/15, başlangıç etkisi yok), VWAP günlük, hacim ve zirve önceki 96
    tr=np.maximum(h-l,np.maximum(abs(h-np.r_[x[0],x[:-1]]),abs(l-np.r_[x[0],x[:-1]])));atr=np.empty(n);a=tr[0]
    for i in range(n):a=a+2/15*(tr[i]-a) if i else a;atr[i]=a
    day=t//86400000;vw=np.empty(n);nd=np.empty(n,int);pv=vv=0;d0=-1;m=0
    for i in range(n):
        if day[i]!=d0:pv=vv=0;m=0;d0=day[i]
        else:m+=1
        pv+=(h[i]+l[i]+x[i])/3*v[i];vv+=v[i];vw[i]=pv/vv if vv>0 else x[i];nd[i]=m
    cs=np.r_[0,np.cumsum(v)];vr=np.zeros(n);hh=np.full(n,np.inf);ll=np.zeros(n)
    from numpy.lib.stride_tricks import sliding_window_view as W
    vr[96:]=v[96:]/np.maximum((cs[96:n]-cs[:n-96])/96,1e-9);hh[96:]=W(h,96)[:-1].max(1);ll[96:]=W(l,96)[:-1].min(1)
    up=x>vw;fr=np.zeros(n);pos={int(q):i for i,q in enumerate(t)}
    fx={round(int(w['funding_time'])/60000)*60000:float(w['funding_rate']) for w in FON[c]};ap={round(z[0]/60000)*60000:z[1] for z in j['f']};fx.update(ap)
    for q,v0 in fx.items():
        if q in pos:fr[pos[q]]=v0
    fl=np.zeros(n);ks=sorted(fx);sg=lambda v:(v>0)-(v<0)
    if c not in('CL','BZ'):
        for z in range(3,len(ks)):
            q=ks[z];s4=[sg(fx[k]) for k in ks[z-3:z+1]]
            if q in pos and q-ks[z-3]<30*3600000 and s4[3] and s4[0]==s4[1]==s4[2]==-s4[3]:fl[pos[q]]=s4[3]
    D[c]=dict(t=t,o=o,h=h,l=l,x=x,atr=atr,vw=vw,nd=nd,vr=vr,hh=hh,ll=ll,up=up,fr=fr,fl=fl)
n=min(len(D[c]['t']) for c in C);T=D['BTC']['t'];assert all((D[c]['t']==T).all() for c in C)
SG={'C':[[] for _ in range(n)],'B':[[] for _ in range(n)],'A':[[] for _ in range(n)]}
for c in C:
    d=D[c]
    for i in range(110,n):
        if d['vr'][i]>=6:
            if d['x'][i]>d['hh'][i]:SG['B'][i].append((-d['vr'][i],c,'B',1,d['hh'][i]))
            elif d['x'][i]<d['ll'][i]:SG['B'][i].append((-d['vr'][i],c,'B',-1,d['ll'][i]))
        if d['vr'][i]>=2 and d['nd'][i]>=12:
            p=d['up'][i-12:i]
            if d['up'][i] and not p.any():SG['A'][i].append((-d['vr'][i],c,'A',1,0))
            elif not d['up'][i] and p.all():SG['A'][i].append((-d['vr'][i],c,'A',-1,0))
        if d['fl'][i]:SG['C'][i].append((-d['vr'][i],c,'C',-int(d['fl'][i]),d['fl'][i]))
def sim(rules,lev,i0,i1,stop=None,cost=.0007,eq0=1.,curve=False):
    eq=eq0;P={};N=0;Wn=0;lo=1.;pk=1.;dd=0;E=[]
    def close(c,px,extra=cost):
        nonlocal eq,N,Wn
        p=P.pop(c);r=p['s']*(px/p['e']-1)*p['n']-p['n']*extra*px/p['e'];r=max(r+p['f'],-p['m'])
        eq+=r-p['n']*cost;N+=1;Wn+=(r-p['n']*cost)>0
    for i in range(i0,i1):
        for c in list(P):  # borsadaki stop / hedef: aynı mumda ikisi de varsa stop
            p=P[c];d=D[c];s=p['s'];o=d['o'][i];p['f']-=s*d['fr'][i]*p['n']
            if s*(o-p['stop'])<=0:close(c,o);continue
            if (d['l'][i]<=p['stop']) if s>0 else (d['h'][i]>=p['stop']):close(c,p['stop']);continue
            if p['r']!='A' and ((d['h'][i]>=p['tp']) if s>0 else (d['l'][i]<=p['tp'])):close(c,p['tp']);continue
        for c in list(P):
            p=P[c];d=D[c];s=p['s'];x=d['x'][i]
            br=(d['nd'][i]>=8 and s*(x-d['vw'][i])<0) if p['r']=='A' else s*(x-p['lvl'])<0 if p['r']=='B' else bool(d['fr'][i]) and np.sign(d['fr'][i])==-p['lvl']
            if br or i-p['i']>=96:close(c,x)
            elif p['r']=='A':
                ns=x-s*p['d']
                if s*(ns-p['stop'])>p['stop']*.0005:p['stop']=ns
        tot=eq+sum(p['s']*(D[c]['x'][i]/p['e']-1)*p['n']+p['f'] for c,p in P.items())
        if curve:E.append(tot)
        pk=max(pk,tot);dd=max(dd,1-tot/pk);lo=min(lo,tot/eq0)
        if stop and tot<=eq0*(1-stop):
            for c in list(P):close(c,D[c]['x'][i])
            return dict(r=eq/eq0-1,n=N,w=Wn,dd=dd,lo=lo,stop=i,E=E)
        if tot<=.02:return dict(r=-1,n=N,w=Wn,dd=1,lo=0,stop=i,E=E)
        free=eq-sum(p['m'] for p in P.values())
        for v,c,r,s,lvl in sorted(x for k in rules for x in SG[k][i]):
            if c in P or len(P)>=5:continue
            d=D[c];px=d['x'][i];dst=4*d['atr'][i]
            if dst<=0 or dst/px>=.8/lev:continue
            m=min(tot/5,free)*.97
            if m<=0.001:continue
            free-=m;P[c]=dict(s=s,e=px,n=m*lev,m=m,stop=px-s*dst,tp=px+s*2*dst,d=dst,r=r,lvl=lvl,i=i,f=0.)
    for c in list(P):close(c,D[c]['x'][i1-1])
    return dict(r=eq/eq0-1,n=N,w=Wn,dd=dd,lo=lo,stop=None,E=E)


def yari(E, rng):
    """90 günde paranın yarısını kaybetme olasılığı %: günlük sonuçlar 5'er günlük parçalarla 20.000 kez yeniden dizilir"""
    e = np.array(E)[::96]; r = np.clip(np.diff(np.r_[1, e]) / np.maximum(np.r_[1, e[:-1]], 1e-9), -.95, None)
    s = rng.integers(0, len(r) - 5, (20000, 18)); R = r[(s[:, :, None] + np.arange(5)).reshape(20000, -1)]
    return float((np.cumprod(1 + R, 1).min(1) <= .5).mean() * 100)


if __name__ == "__main__":
    i0, iE, rng = int(np.searchsorted(T, A)), int(np.searchsorted(T, T1)), np.random.default_rng(1)
    for ad, ku in (("b", "B"), ("v", "A"), ("f", "C"), ("bv", "BA"), ("bf", "BC"), ("vf", "AC"), ("bvf", "BAC")):
        o = []
        for L in (1, 2, 3, 5, 10, 20):
            a = sim(ku, L, i0, iE, cost=.001, curve=True); o.append([round(-a["r"] * 100), 100 if a["r"] <= -.99 else round(yari(a["E"], rng)), round(a["dd"] * 100)])  # üçüncü: en büyük düşüş
        g = []
        for L in (1, 2, 3, 5, 10, 20):  # gerçeğe yakın maliyet: sonuç, yarı kayıp olasılığı, en büyük düşüş
            a = sim(ku, L, i0, iE, cost=.0006, curve=True); g.append([round(a["r"] * 100), 100 if a["r"] <= -.99 else round(yari(a["E"], np.random.default_rng(1))), round(a["dd"] * 100)])
        print(ad, o, "· %0,06 maliyetle:", g)
