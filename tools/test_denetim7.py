"""1.211.2: 1.211.1'in ikinci bağımsız denetimi (yalnız ekran, bildirim ve yazı): "Hepsini durdur" açıkken nöbetçi, fren geçişi balonu,
yedekten dönüş, fren bildirimi, deneme cümlesi, eksik İngilizce, dar telefonda tutar boyu. Çalıştır: python3 tools/test_denetim7.py"""
import json, os, re, shutil, subprocess, sys
R = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, R)
from bot import hisse_sec, kagit, notify, port, settings
ok, bad = 0, []


def chk(c, n):
    global ok
    ok, _ = (ok + 1, 0) if c else (ok, bad.append(n))


# 1. fren bildirimi: uzun titreme, "Hepsini durdur" araya girince, saat geri gidince; frenin kendisi gecikmez
class N:
    def __init__(self): self.q = []
    def add(self, *a, **k): self.q.append(a)


S, T0 = {"risk": {"port_day_pct": 8.5, "port_week_pct": 15}}, 1798560000
st, n = {"levr": {"eq": 100, "funded": 100, "reset": 0}}, N()


def tur(eq, t, durdur=False):
    st["levr"]["eq"] = eq
    port.tick(st, {**S, "stop_all": durdur}, now=T0 + t)
    port.tell(st, n, now=T0 + t)


tur(100, 0)
for i in range(400):        # 4000 sn boyunca sınırın iki yanında
    tur(91 if i % 2 else 92, 10 + 10 * i)
chk(len(n.q) == 1 and "devrede" in n.q[0][1], f"4000 sn titreme: {len(n.q)} bildirim")
chk("%9,0" in n.q[0][2] and "%8,5" in n.q[0][2], f"yüzde virgüllü: {n.q[0][2]}")
chk("9.0% (limit 8.5%)" in notify.to_en(n.q[0][2]), notify.to_en(n.q[0][2]))
tur(95, 5000); chk(st["port"]["hold"] is False and len(n.q) == 1, "fren aynı turda kalkar, bildirim bekler")
st = json.loads(json.dumps(st))     # oturum değişimi: kayıt yazılıp okunur
tur(95, 5300, True); tur(95, 5400)
tur(95, 5990); chk(len(n.q) == 1, "durdurmadan sonra süre baştan (erken)") if "calm" in st["port"] else None
tur(95, 6100); chk(len(n.q) == 2 and "kalktı" in n.q[1][1], f"10 dk sakinlikten sonra kalktı ({len(n.q)})")
tur(90, 6200); tur(95, 6300); tur(95, 3000); tur(95, 3601); chk(len(n.q) == 4, f"saat geri gidince süre yeniden başlar, takılmaz ({len(n.q)})")

h = {"levr": {"eq": 100, "funded": 100, "reset": 0}}; port.tick(h, S, now=T0)
h["port"].update(day_eq=80, week_eq=100); h["levr"]["eq"] = 79; port.tick(h, S, now=T0 + 5)
chk("haftalık" in h["port"]["why"] and "%21,0" in h["port"]["why"], f"haftalık yüzde virgüllü: {h['port']['why']}")

# 2. deneme cümlesinin sebepleri
t = {"cfg": {}, "ts": T0 - 40 * 86400, "pct": 1.2, "n": 12}
chk("ölçülemedi" in kagit.text(t, T0) and "kaçırdı" in kagit.text({**t, "miss": 5}, T0) and "3 satış" in kagit.text({**t, "n": 3, "miss": 5}, T0), "uzama sebebi")

# 3. İngilizcesi olmayan bildirim kalmasın
G = "Şimdiki Futures kuralı son 180 günde zayıf (yarılar +%10,9 / −%7,2) ve şartları sağlayan daha iyi bir ayar bulunamadı; kural değiştirilmedi. Yeni giriş kapalı, açık pozisyonlar yönetilir."
M = [G, G + " Yeni Futures girişi durdu; açık pozisyonlar kurallarıyla yönetilir.", "İleriye dönük test sonucu yok.",
     "Kural değişti ya da son ölçüm eskidi; bot yeniden ölçene kadar yeni hisse alınmaz.", "Test kapısını sen kapattın; bot test sonucuna bakmadan alır.",
     "ileriye dönük test yapılamadı (yeterli hafta yok (5))", "ileriye dönük test yapılamadı (hata)", "Hepsini durdur açık: yeni alım yok", "Portföy freni: yeni alım yok"]
for m in M:
    e = notify.to_en(m)
    chk(e != m and not re.search(r"[ığşİĞŞ]", re.sub(r"\([^()]*(\([^()]*\))?\)$", "", e)), f"İngilizcesi yok: {m[-60:]} → {e[-60:]}")
for d in ("bot/hisse_sec.py", "bot/kural_yen.py"):   # sınanan cümleler kodda aynen duruyor
    k = open(os.path.join(R, d), encoding="utf-8").read()
    chk("hisse" not in d or "test yapılamadı ({str(e)[:80] or 'hata'})" in k, "sebepsiz hata boş parantez yazmaz")
    chk(all(x in k for x in (M[2:5] if "hisse" in d else [" Yeni Futures girişi durdu; açık pozisyonlar kurallarıyla yönetilir."])), f"cümle değişmiş: {d}")
chk("1 sell is not" in notify.to_en("Kâğıt üstündeki deneme uzadı: 1 satış karar için az. Şimdiye dek +%1,2."), "1 satış tekil")

# 4. dar telefonda masa tutarı: alan (genişlik − 173, 320 / 359'da ölçülen) içinde kalır
css = open(os.path.join(R, "docs/index.html"), encoding="utf-8").read()
m = re.search(r"@media \(max-width:359px\)\{\.dbv strong:not\(\.lg\)\{font-size:(\d+)px\}\.dbv strong\.lg\{font-size:(\d+)px\}\}", css)
chk(bool(m) and not re.search(r"\.dbv strong[^{]*\{[^}]*font-size", css[m.end():]), "dar telefon kuralı en sonda, arkasından ezilmez")
lg = re.search(r"\.dbv strong\.lg\{font-size:clamp\(20px,([\d.]+)vw,34px\)\}", css)
chk(bool(lg) and float(lg[1]) * 3.6 * 7.05 <= 184, "360'ta uzun tutar sığar")   # 184: tarayıcıda ölçülen kutu
chk(bool(m) and int(m[1]) * 5.86 <= 146 and int(m[2]) * 7.2 <= 146, "360 altında tutar kutuya sığar")   # 131,50 USDT ≈ 5,86 em · 12.345,67 USDT ≈ 7,2 em (koyu)

# 5. uygulama: derlenmiş kodun kendisiyle
if shutil.which("node"):
    JS = r"""
const fs=require('fs'),R=process.argv[1],js=fs.readFileSync(R+'/docs/app.js','utf8'),k=fs.readFileSync(R+'/docs/kurallar.js','utf8'),out={};
const cut=(s,a,b)=>{const i=s.indexOf(a);return s.slice(i,s.indexOf(b,i))};
// nöbetçi kartları
const nob=(P,sc)=>{const S={port:P,levr:{}};const f=new Function('S','orig','nf','escH','sym','hsSet','hsIsStock',cut(js,'const stopAll','\n')+'\nconst akOn=()=>false,DN_=k=>S.dn&&S.dn[k],dnR=k=>DN_(k)||null,dnSet=()=>({on:false});'+'\n'+cut(js,'function pfHold()','function nobetH(x)')+';return nobetRows')
  (S,null,String,x=>x,x=>x,()=>({on:false}),()=>true);return f(null,sc).filter(r=>r[0]==='fr')[0].slice(3).map(x=>x.replace(/<\/?span>/g,''))};
const D={hold:true,stop:true,why:'bütün masalar durduruldu (elle)',day_dd:-12,day_lim:8},P={hold:true,stop:false,why:'günlük'},O={hold:false,stop:false};
out.nob=['all','gl','sp'].map(s=>[nob(D,s),nob(P,s),nob(O,s)]);
// Simya kartı ve birden çok neden (İngilizcesi parça parça çevrilir)
const mm=fs.readFileSync(R+'/docs/meme.js','utf8');
const smy=(P,R0)=>new Function('S','orig','mmSet','mmR','mmP','mmState','mmLocked','mmOuts','mmVal','U','sgn','escH',cut(js,'const stopAll','\n')+'\nconst akOn=()=>false,DN_=k=>S.dn&&S.dn[k],dnR=k=>DN_(k)||null,dnSet=()=>({on:false});'+'\n'+cut(js,'function pfHold()','function nobetRows')+cut(mm,'function portWhy()','\n}')+'\n}\n'+cut(mm,'function mmNobet()','\n}')+'\n};return mmNobet().filter(r=>r[0]==="mf")[0].slice(3)')
  ({port:P},null,()=>({on:true,max_loss:10}),()=>R0,()=>({}),()=>['Kapı kapattı','',false],()=>false,()=>[],()=>1,String,String,x=>x);
out.smy=[smy(D,{pnl:0,gate:'x'}),smy(P,{pnl:0}),smy(O,{pnl:0}),smy(D,{dead:'z'})];
const tx=new Function('EN','LANG',cut(js,'const I18N_TOK','const I18N_DONE')+';return tx')(JSON.parse(fs.readFileSync(R+'/docs/en.json','utf8')),'en');
{const S={port:D,dn:{k:{dead:'x'},h:{dead:'x'}},gspotr:{halt:'x'}};const f=new Function('S','orig','nf','escH','sym','hsSet',cut(js,'const stopAll','\n')+'\nconst akOn=()=>false,DN_=k=>S.dn&&S.dn[k],dnR=k=>DN_(k)||null,dnSet=()=>({on:false});'+'\n'+cut(js,'function pfHold()','function usDst(')+';return nobetRows')(S,null,String,x=>x,x=>x,()=>({on:false}));
 out.cok=f({halted:1,blocked_today:1},'all').filter(r=>r[0]==='fr')[0][4].replace(/<[^>]*>/g,'\n').split('\n').map(x=>x.trim()).filter(x=>x&&x!=='·').map(x=>[x,tx(x)])}
// fren geçişi balonu: lossFix + cloudPatch_ gerçek kod, bulut taklit
const src=cut(js,'let patchQ = Promise.resolve()','let SEAL_UP')+cut(js,'function cloudPatch(fn, msg)','const ghHead')+cut(js,'async function cloudPatch_(','function save(obj, msg');
const J=x=>JSON.parse(JSON.stringify(x)),W={port_day_pct:50,port_week_pct:80,daily_loss_pct:50};
async function lf(o,botNew,mid){const T=[],c={o};let n=0;const env={token:'t',pw:'p',ayarReady:Promise.resolve(),toast:x=>T.push(x),U:x=>x,document:{getElementById:()=>({hidden:true})},renderForm(){},render(){},fastWatch(){},
  cloudGet:async()=>[J(c.o),'s'],cloudPut:async x=>{if(!n++&&mid){c.o.risk=mid;return{status:409,ok:false}}c.o=J(x);return{ok:true,status:200}}};
  const S={settings:J(o)};if(botNew)Object.assign(S.settings.risk,{port_day_pct:8,port_week_pct:15,daily_loss_pct:10});
  await new Function(...Object.keys(env),'S','orig','draft','origRaw',src+';return lossFix')(...Object.values(env),S,null,null,null)();return [c.o.risk,T]}
const B=r=>({risk:r,meme:{safe_fix:2},lev:{loss_fix:1},alkac:{on:true,fix:1,desk_fix:1,lock_pct:40,cap_pct:70}});
// yedekten dönüş
const km=bak=>{const U={port_day_pct:20,port_week_pct:30,daily_loss_pct:12,kill_pct:90,port_fix:1};return new Function('draft','KM_DRAFT','toast','renderForm',cut(js,'const RISK_FIX','async function lossFix')+cut(k,'const KM_KEEP =','let KM_TAB')+cut(k,'function kmAfterLoad()','\n}')+'\n};kmAfterLoad();return draft.risk')({risk:U,grid:{}},{risk:bak,grid:{}},()=>{},()=>{})};
const V=r=>[r.port_day_pct,r.port_week_pct,r.daily_loss_pct,r.port_fix];
out.km=[{...W,kill_pct:90},{port_day_pct:5,port_week_pct:9,daily_loss_pct:3},{...W,port_day_pct:0},{...W,port_fix:1},{daily_loss_pct:3,kill_pct:15},{},[],'x',{port_day_pct:null}].map(b=>V(km(b)));
out.rule=(t=>t.map(x=>new Function(cut(js,'const nRule','\n')+';return nRule')()({title:x})))(['Hisse yeni girişi kapandı','Simya yeni alımı durdu','Stocks: new entries off','Simya: new buys on','Spot yenileyici · kapalı tutuyor','Simya · alım','Portföy freni devrede']);
(async()=>{const q={...W};delete q.daily_loss_pct;
 out.lf=[await lf(B({...W}),false),await lf(B({...W}),true),await lf(B({...W}),true,{port_day_pct:40,port_week_pct:60,daily_loss_pct:30,port_fix:1}),await lf(B(q),true),await lf(B({port_day_pct:5,port_week_pct:9,daily_loss_pct:3}),true),await lf(B({...W,port_day_pct:null}),true)];
 process.stdout.write(JSON.stringify(out))})();
"""
    r = subprocess.run(["node", "-e", JS, R], capture_output=True, text=True)
    chk(r.returncode == 0, "node: " + r.stderr[-400:])
    if r.returncode == 0:
        o = json.loads(r.stdout)
        for ad, (d, p, y) in zip(("Özet", "Global", "Spot"), o["nob"]):
            chk(d == ["devrede", "Hepsini durdur açık: yeni alım yok"], f"{ad}: Hepsini durdur açık → {d}")
            chk(p == ["devrede", "Portföy freni: yeni alım yok"] and y[0] == "sakin", f"{ad}: düşüş freni → {p} / {y}")
        chk(o["smy"][0] == ["devrede", "Hepsini durdur açık: yeni alım yok"] and o["smy"][1][0] == "devrede" and o["smy"][2][0] == "sakin" and "Simya masası durdu" in o["smy"][3][1], f"Simya: {o['smy']}")
        chk(len(o["cok"]) == 6 and all(a != b for a, b in o["cok"]), f"birden çok neden İngilizcede çevrilir: {o['cok']}")
        F = "Frenler daraltıldı: portföy günlük %8 · portföy haftalık %15"
        L = o["lf"]
        chk(L[0][1] == [F + " · Spot günlük kayıp %10"] and L[1][1] == L[0][1], f"balon yeni botta da çıkar: {L[1][1]}")
        chk(L[2][0]["port_day_pct"] == 40 and L[2][1] == [], f"çakışmada kullanıcının işaretli değeri kalır: {L[2]}")
        chk("daily_loss_pct" not in L[3][0] and L[3][1] == [F], f"dosyada olmayan sınır gevşetilmez: {L[3]}")
        chk(L[4][1] == [] and L[4][0]["port_fix"] == 1, f"zaten dar: balon yok {L[4]}")
        chk(L[5][0]["port_day_pct"] == 8, f"boş (null) alan onarılır: {L[5]}")
        chk(settings.DEFAULTS["risk"]["daily_loss_pct"] <= 10 and settings.DEFAULTS["risk"]["port_day_pct"] <= 8 and settings.DEFAULTS["risk"]["port_week_pct"] <= 15, "botun varsayılanı zaten dar")
        chk(o["km"] == [[8, 15, 10, 1], [5, 9, 3, 1], [8, 15, 10, 1], [50, 80, 50, 1], [20, 30, 3, 1], [20, 30, 12, 1], [20, 30, 12, 1], [20, 30, 12, 1], [8, 30, 12, 1]], f"yedekten dönüş: {o['km']}")
        chk(o["rule"] == [True] * 5 + [False] * 2, f"Kurallar süzgeci: {o['rule']}")
print(f"{ok} geçti" + (f" · KALDI {len(bad)}:\n  " + "\n  ".join(bad) if bad else ""))
sys.exit(1 if bad else 0)
