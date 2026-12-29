"""Eğilim kuralı, bot/egilim.py tanımı DEĞİŞMEDEN (40/60/90 gün, 20 gün oynaklık, toplam ≤1 kat, %0,1 maliyet, gerçek fonlama).
Dönem: 2020-04 – 2025-06 (kural seçilirken görülmemiş). Evren A: her ay başı son 30 günün hacmine göre ilk 18 (o gün var olanlar, sonradan silinenler dahil). Evren B: egilim.COINS sabit listesi.
GEÇER: A'da yıllık getiri > 0, 5 tam yıl + yarım yıldan en az 4'ü artı, Sharpe ≥ 0,7, en büyük düşüş ≤ %25, maliyet 2 kat iken de artı. Biri tutmazsa GEÇMEZ.
Kullanım: python3 tools/egilim_5yil.py d.json (önce tools/egilim_indir.py). Emir vermez."""
import json,sys,math,datetime as dt
sys.path.insert(0,__file__.rsplit('/',2)[0] if '/' in __file__ else '..')
from bot import egilim as E
D=json.load(open(sys.argv[1]));DAY=E.DAY
ms=lambda y,m,d=1:int(dt.datetime(y,m,d,tzinfo=dt.timezone.utc).timestamp()*1000)
STB={'USDCUSDT','BUSDUSDT','TUSDUSDT','FDUSDUSDT','USDPUSDT','BTCDOMUSDT','DEFIUSDT','BTCSTUSDT','FOOTBALLUSDT','BLUEBIRDUSDT'}
K={s:{r[0]:(r[1],r[2]) for r in d['k']} for s,d in D.items() if s not in STB}
F={}
for s in K:
    q={}
    for t,f in D[s]['f']:
        k=((t-60000)//DAY)*DAY   # (gün başı, gün sonu]
        q[k]=q.get(k,0)+f
    F[s]=q
def uni(t):
    v=[]
    for s,p in K.items():
        z=[p[t-i*DAY][1] for i in range(1,31) if t-i*DAY in p]
        if len(z)==30:v.append((sum(z),s))
    return [s for _,s in sorted(v)[-18:]]
fix=[x for c in E.COINS for x in (c+'USDT','1000'+c+'USDT') if x in K]
def run(a,b,mode,cost=.001):
    eq=1;W={n:{} for n in E.LOOK};R=[];U=None;m=None;t=a;leg=[0,0]
    while t<=b:
        d=dt.datetime.fromtimestamp(t/1000,dt.timezone.utc)
        if d.month!=m:m=d.month;U=uni(t) if mode=='A' else fix
        # t günü kapanışıyla ağırlık, t+1 getirisi
        cl={}
        for s in U:
            x=[];q=t
            while q in K[s] and len(x)<=91:x.append(K[s][q][0]);q-=DAY
            if x:cl[s]=x[::-1]
        g=0
        for n in E.LOOK:
            w=E.weights(cl,n);o=W[n]
            g-=sum(abs(w.get(c,0)-o.get(c,0)) for c in {*w,*o})*cost/3;W[n]=w
            for c,v in w.items():
                if t+DAY in K[c]:
                    z=v*(K[c][t+DAY][0]/K[c][t][0]-1)-v*F[c].get(t+DAY,0);g+=z/3;leg[v<0]+=z/3
        R.append((t+DAY,g));t+=DAY
    return R,leg
def st(R):
    e=p=1;dd=0
    for _,g in R:e*=1+g;p=max(p,e);dd=max(dd,1-e/p)
    x=[g for _,g in R];m=sum(x)/len(x);s=(sum((g-m)**2 for g in x)/len(x))**.5
    return e**(365/len(x))-1,m/s*365**.5,dd,e
A,B=ms(2020,4),ms(2025,6,28)
ok=None
for mode in 'AB':
    for c in (.001,.002):
        R,leg=run(A,B,mode,c);y,s,dd,e=st(R)
        print(mode,c,f'yıllık {y:+.1%} sharpe {s:.2f} düşüş {dd:.1%} toplam x{e:.2f} uzun {leg[0]:+.2f} kısa {leg[1]:+.2f}')
        Y={}
        for t,g in R:
            k=dt.datetime.fromtimestamp(t/1000,dt.timezone.utc).year;Y[k]=Y.get(k,1)*(1+g)
        print('   ',{k:f'{v-1:+.1%}' for k,v in Y.items()})
        if mode=='A':
            if c==.001:ok=[y>0,sum(v>1 for v in Y.values())>=4,s>=.7,dd<=.25]
            else:ok.append(y>0)
print('ŞARTLAR',ok,'GEÇER' if all(ok) else 'GEÇMEZ')
p=K['BTCUSDT'];print('BTC al-tut yıllık',f'{(p[B][0]/p[A][0])**(365*DAY/(B-A))-1:+.1%}')
