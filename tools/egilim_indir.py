"""Binance vadeli arşivinden günlük mum + fonlama indirir (herkese açık; anahtar yok). Boş bir klasörde çalıştır: d.json yazar."""
import re,io,zipfile,urllib.request,json,concurrent.futures as cf,time
B="https://s3-ap-northeast-1.amazonaws.com/data.binance.vision?prefix=";V="https://data.binance.vision/"
def g(u):
    for k in range(9):
        try:return urllib.request.urlopen(u,timeout=25).read()
        except urllib.error.HTTPError as e:
            if e.code==404:return None
            time.sleep(1+k)
        except Exception:time.sleep(1+k)
    return None
def ls(p,d=True):
    out=[];m=''
    while True:
        x=g(B+p+('&delimiter=/' if d else '')+(f'&marker={m}' if m else ''))
        x=x.decode();a=re.findall(r'<Prefix>([^<]+)</Prefix>' if d else r'<Key>([^<]+)</Key>',x);a=[i for i in a if i!=p];out+=a
        if '<IsTruncated>true' not in x or not a:return out
        m=a[-1]
K="data/futures/um/monthly/klines/";F="data/futures/um/monthly/fundingRate/"
S=[s.split('/')[-2] for s in ls(K)];S=[s for s in S if s.endswith('USDT')];print(len(S),'sembol',flush=True)
ok=lambda k:'2019-12'<=k[-11:-4]<='2025-06'
def rd(k):
    z=g(V+k)
    if not z:return []
    z=zipfile.ZipFile(io.BytesIO(z));t=z.read(z.namelist()[0]).decode().splitlines();return [r.split(',') for r in t if r[:1].isdigit()]
import os
os.makedirs('c',exist_ok=True)
def one(s):
    p=f'c/{s}.json'
    if os.path.exists(p):return s,json.load(open(p))
    try:r=one0(s)[1]
    except Exception as e:print('HATA',s,e,flush=True);return s,None
    json.dump(r,open(p,'w'));return s,r
def one0(s):
    kl={};fu=[]
    ks=[k for k in ls(K+s+'/1d/',False) if k.endswith('.zip') and ok(k)]
    if len(ks)<4:return s,None
    for k in ks:
        for r in rd(k):kl[int(r[0])]=(float(r[4]),float(r[7]))
    for k in ls(F+s+'/',False):
        if k.endswith('.zip') and ok(k):
            for r in rd(k):fu.append((int(r[0]),float(r[2])))
    return s,{'k':sorted((t,*v) for t,v in kl.items()),'f':sorted(fu)}
O={}
with cf.ThreadPoolExecutor(32) as ex:
    for i,(s,d) in enumerate(ex.map(one,S)):
        if d:O[s]=d
        if i%50==0:print(i,len(O),flush=True)
json.dump(O,open('d.json','w'));print('bitti',len(O))
