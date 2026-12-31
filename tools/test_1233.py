"""1.233.0: aktarımın gerçek ücreti. Bot yalnız okur (çekim / emir yok), okuma düşerse aktarım etkilenmez; ekran her yolda
ücreti ve ulaşan tutarı aynı hesapla yazar. Ağ yok, para taşınmaz. Çalıştır: python3 tools/test_1233.py"""
import json, os, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)
from bot import meme_aktar as A, settings, transfer as T

L = []
ok = lambda c, n: L.append([bool(c), n])
near = lambda a, b, e=1e-9: abs(a - b) <= e


class Ex:
    ok = True

    def __init__(self, taker, bid, ask, dead=()):
        self.t, self.b, self.a, self.dead, self.calls = taker, bid, ask, dead, []

    chain = T.Ex.chain

    def req(self, m, p, body=None):
        self.calls.append((m, p))
        if any(d in p for d in self.dead):
            raise OSError("yok")
        if "trade-fee" in p:
            return [{"taker": str(-self.t), "maker": "-0.0008"}]
        if "ticker" in p:
            return [{"askPx": str(self.a), "bidPx": str(self.b)}]
        if "ccy=SOL" in p:
            return [{"chain": "SOL-X Layer", "fee": "0.0000022", "minWd": "0.0001", "canWd": True, "canDep": True},
                    {"chain": "SOL-Solana", "fee": "0.00023", "minWd": "0.001", "canWd": True, "canDep": True}]
        return [{"chain": "USDT-Plasma", "fee": "0.0000016", "minWd": "1", "canWd": True}, {"chain": "USDT-Arbitrum One", "fee": "0.0022", "minWd": "1", "canWd": True}]


def sifir():
    T.FEES.clear()
    T._FEE_AT.update(net=0.0, g=0.0, tr=0.0)


sifir()
g, tr = Ex(.001, 59.98, 60.02), Ex(.0022, 45.99, 46.01)
F = T.fees({"g": g, "tr": tr}, 1e6)
ok(F["k"] == .0022 and F["s"] == .00023 and F["smin"] == .001 and near(F["px"], 60) and near(F["gt"], .001) and near(F["tt"], .0022)
   and near(F["gs"], .04 / 120) and near(F["ts"], .02 / 92), "değerler borsadan " + str(F))
ok(all(m == "GET" for m, _ in g.calls + tr.calls), "yalnız okur")
n = len(g.calls)
T.fees({"g": g, "tr": tr}, 1e6 + 60)
ok(len(g.calls) == n, "5 dk dolmadan yeniden sormaz")
g2 = Ex(.001, 59.98, 60.02, dead=("currencies", "ticker", "trade-fee"))
F2 = T.fees({"g": g2, "tr": tr}, 1e6 + 7 * 3600)
ok(F2["k"] == .0022 and F2["px"] == F["px"] and F2["gt"] == F["gt"], "okunamayan değer eskisi gibi kalır")
ok(T.kasa_fee(g2) == .0022 and T.kasa_fee(g) == .0022, "KASA payı: canlı, okunamazsa son bilinen")
sifir()
ok(T.kasa_fee(g2) == 1.0, "hiç okunmadıysa eski pay 1 USDT")
ok(T.fees({"g": g2, "tr": tr}, 1e6).get("gt") is None, "hiç okunmayan alan yok")
g3 = Ex(.5, 59.98, 60.02)
ok("gt" not in T.fees({"g": g3, "tr": tr}, 2e6), "saçma oran ekrana gitmez")
j = {}
A._cost(j, {"avgPx": "60", "fee": "-0.001", "feeCcy": "SOL"}, .00023)
ok(near(j["fee"], .0738), "alım: emir ücreti + ağ " + str(j))
A._cost(j, {"avgPx": "60", "fee": "-0.05", "feeCcy": "USDT"})
ok(near(j["fee"], .05), "satış ücreti USDT")
j = {}
for b in ({}, {"avgPx": ""}, {"avgPx": "x", "fee": None}, None):
    A._cost(j, b, 1)
ok(j == {}, "bozuk emir yanıtı aktarımı düşürmez, ücret yazılmaz")

# Simya → KASA: KASA adımının tutarı + ağ ücreti, Fon'a geçen tutara sığar (her kuruşta)
class G2(Ex):
    def __init__(self, usd):
        super().__init__(.001, 59.98, 60.02)
        self.usd, self.fon = usd, 0.0

    def req(self, m, p, body=None):
        if "deposit-history" in p:
            return [{"txId": "t", "state": "2", "amt": "1"}]
        if "trade/order" in p:
            return [{"accFillSz": "1", "avgPx": str(self.usd), "fee": "0", "feeCcy": "USDT"}]
        return super().req(m, p, body)

    def move(self, ccy, amt, frm, to, cid=None):
        self.fon += amt

    def funding(self, ccy, total=False):
        return self.fon


class N:
    def add(self, *a, **k):
        pass


A.G._W.update(key=b"x", R={"addr": "a"})
takilan, toplam = [], 0
for i in range(400):
    usd = 5 + i * 0.7313
    e, job = G2(usd), {"id": f"q{i}", "dir": "m2g", "stage": "sent", "txId": "t", "sold": "o", "in_trading": True, "then": "k", "amt": usd, "sent_ts": 0, "ts": 0}
    X = {"jobs": [job], "g_base": 0}
    A._m2g(e, job, X, N(), lambda *a: None)
    k = X["jobs"][1]
    toplam += 1
    if k["amt"] + 0.0022 > e.fon + 1e-9 or e.fon - k["amt"] > 0.0201:
        takilan.append((usd, e.fon, k["amt"]))
ok(toplam == 400 and not takilan, "Simya → KASA takılmaz " + str(takilan[:3]))

JS = r"""
const h=require(process.argv[1])(undefined,{masal_pw:'x'}),out=[],ok=(c,n)=>out.push([!!c,n]),DEF=JSON.parse(process.argv[2]);
h.g.__S={updated:1798742400000,fx:46,settings:{...DEF,xfer:{wd_on:true,daily_max:500},meme:{...DEF.meme,wallet:'w',on:true,real:true}},strategies:{live:{armed:true,cash:0,equity:0,start_cash:0,positions:[],recent:[],watch:{items:[]}}},
 memer:{addr:'w'.repeat(30),value:80,sol:.4,solpx:60,positions:[],trades:[],dust:[]},
 xfer:{usdtry:46,g_fund:100,g_tfree:0,g_val:100,tr_total:90,free_tl:2300,day_sum:0,daily_max:500,kasa:{usd:75,usdt:70,eth:.001,gas:.004},dep:{},jobs:[],log:[],dust:{tr:[],g:[]},fees:{k:.0022,s:.00023,smin:.001,px:60,gt:.001,gs:.0001,tt:.0022,ts:.0001}},haber:{bans:[]},port:{}};
h.run("S=__S;orig=JSON.parse(JSON.stringify(S.settings));token='t';VIEW='kasa'");
const F=(f,t,a=100)=>h.run(`kvFee('${f}','${t}',${a})`),n=(a,b,e=1e-6)=>Math.abs(a-b)<=e;
let x=F('g','k');ok(x.conv===0&&n(x.net,.0022)&&x.got===100,'g>k ağ ücreti tutarın üstüne');
x=F('g','m');ok(n(x.conv,.10945)&&n(x.net,.0138)&&n(x.got,99.37675),'g>m '+JSON.stringify(x));
x=F('m','g');ok(n(x.conv,.11)&&n(x.net,.0003)&&n(x.got,99.89),'m>g');
x=F('m','k');ok(n(x.net,.0025)&&n(x.got,99.8878),'m>k');
x=F('m','tr');ok(n(x.conv,.11+99.89*.0023)&&n(x.got,99.89*(1-.0023)),'m>tr iki çevirme');
x=F('tr','g');ok(n(x.conv,.23)&&x.net===0&&x.got===100,'tr>g yalnız TL çevirme');
x=F('g','tr');ok(n(x.conv,.23)&&n(x.got,99.77),'g>tr');
x=F('tr','m');ok(n(x.conv,.33945)&&n(x.net,.0138)&&n(x.got,99.37675),'tr>m');
x=F('tr','k');ok(n(x.conv,.23)&&n(x.net,.0022)&&n(x.got,99.9978),'tr>k');
x=F('k','g');ok(x.conv===0&&n(x.net,.004)&&x.got===100,'k>g ETH ile');
x=F('k','tr');ok(x.conv===0&&x.got===100,'k>tr çevirme yok');
x=F('k','m');ok(n(x.conv,.10945)&&n(x.net,.0178),'k>m');
ok(F('g','m',0)===null&&F('g','m','NaN')===null,'tutar yoksa hesap yok');
ok(n(h.run('kvKeep()'),.1022)&&h.run("kvEst('g','k',100)")===99.89,'KASA payı gerçek ücret kadar '+h.run("kvEst('g','k',100)"));
h.run("KV_FROM='g';KV_TO='m';renderXfer()");let q=h.els.kvQ.innerHTML;ok(q.includes('Hepsi gönderilirse')&&q.includes('Ulaşacak')&&!/NaN|undefined/.test(q),'tek dokunuşta ücret');
h.run("KV_FROM='g';KV_TO='k';KV_MODE='t';renderXfer()");h.els.xfAmt.value='50';h.els.xfAmt.oninput();q=h.els.xfFee.innerHTML;ok(q.includes('0,0022')&&q.includes('50,00')&&!/NaN|undefined/.test(q),'tutar gir g>k '+q);
h.run("KV_FROM='g';KV_TO='m';renderXfer()");h.els.mxAmt.value='50';h.els.mxAmt.oninput();q=h.els.mxFee.innerHTML;ok(q.includes('Ulaşacak')&&q.includes('SOL olarak')&&!/NaN|undefined/.test(q),'tutar gir g>m');
h.run("KV_FROM='m';KV_TO='g';renderXfer()");ok(h.els.kvForm.innerHTML.includes('Ulaşacak')&&!/NaN|undefined/.test(h.els.kvForm.innerHTML),'m>g form');
h.run("KV_FROM='m';KV_TO='g';MMX.all='all';KV_KEY='m>g';mmXfer('m2g','',true)");q=h.els.kvForm.innerHTML;ok(q.includes('yukarıdaki yalnız SOL için')&&!q.includes('Ulaşacak'),'hepsi (tokenler): ulaşacak yazılmaz');
{h.g.__T=[];h.run("toast=x=>__T.push(String(x));KV_FROM='g';KV_TO='k';KV_MODE='t';KV_KEY='';renderXfer()");h.els.xfAmt.value='100';h.run("sendXfer('g2k')");ok(h.g.__T.some(x=>x.includes('En')||x.includes('en fazla')),'g>k: ağ ücretine yer kalmayan tutar baştan uyarılır '+h.g.__T)}
h.run("S.xfer.fees=null;KV_MODE='q';KV_FROM='g';KV_TO='k';renderXfer()");ok(h.els.kvQ.innerHTML.includes('henüz okunmadı')&&h.run('kvKeep()')===.2,'değer yokken sayı uydurmaz');
h.run("S.xfer.fees={k:.0022}");ok(F('g','m')===null&&F('g','k')!==null,'eksik alan yalnız kendi yolunu kapatır');
console.log(JSON.stringify(out));
"""
r = subprocess.run(["node", "-e", JS, os.path.join(R, "tools", "ekran_dene.cjs"), json.dumps(settings.DEFAULTS)], capture_output=True, text=True, timeout=60)
if r.returncode or not r.stdout.strip():
    sys.exit("node: " + (r.stderr or "")[-1500:])
L += json.loads(r.stdout.strip().split("\n")[-1])
bad = [n for c, n in L if not c]
print("\n".join("EKSİK " + b for b in bad) or f"{len(L)} kontrol geçti")
sys.exit(1 if bad else 0)
