"""1.222.0: masanın yeni işlem açamama sebebi (para yok / yetmiyor, test kapısı) her ekranda aynı yerden; pencere kapanınca doğru masa."""
import json, os, re, subprocess, sys, tempfile
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
js = open(f"{R}/docs/app.js", encoding="utf-8").read()
src = {f: open(f"{R}/src/{f}.ts", encoding="utf-8").read() for f in ("app", "ofis", "deneme", "kurallar", "hisse", "meme")}


def fn(ad):
    i = js.index(f"function {ad}(")
    j = js.index("\n}", i)
    tek = js.index("\n", i)
    return js[i:tek] if js[i:tek].rstrip().endswith("}") and js[i:tek].count("{") == js[i:tek].count("}") else js[i:j + 2]


def const(ad):
    i = js.index(f"const {ad} = ")
    return js[i:js.index(";\n", i) + 1]


T = r"""
let S={},AK=false,HS=true,HON=true,GY=false,SY=false,SH={k:0,h:0};
const akOn=()=>AK,hsHold=()=>HS&&!AK,gyHold=()=>GY,syHold=()=>SY,hsSet=()=>({on:HON,list:['NVDA']}),levShort=k=>SH[k],U=v=>v+' USDT';
%s
const out=[],ok=(c,n)=>{if(!c){console.log('KALDI: '+n);process.exitCode=1}else out.push(n)},w=k=>(deskLack(k)||['—'])[0];
const sp=(cash,pos=[],more={})=>S.strategies={live:{armed:true,cash,positions:pos,...more}};
sp(16);ok(w('spot')==='para yetersiz','16 TL alıma yetmez');sp(0);ok(w('spot')==='para yok','0 TL');sp(50);ok(w('spot')==='—','50 TL yeter');
sp(16,[{}]);ok(w('spot')==='—','elde coin varken masa çalışıyor');sp(16,[],{locked:true});ok(w('spot')==='—','kilitliyken bilgi yok');
S.gspotr={phys:0,positions:[]};ok(w('global')==='para yok','Global boş');S.gspotr={phys:4.9,positions:[]};ok(w('global')==='para yetersiz','Global 5 altı');
S.gspotr={phys:5,positions:[]};ok(w('global')==='—','Global 5');S.gspotr={phys:0,positions:[{val:3}]};ok(w('global')==='—','Global elde coin');delete S.gspotr;ok(w('global')==='—','Global kaydı yok');
ok(w('fut')==='—','Futures kaydı yok');S.levr={on:true,funded:0,positions:[]};ok(w('fut')==='para yok'&&w('hisse')==='para yok','Futures boş');
S.levr={on:false,funded:0,positions:[]};ok(w('fut')==='—','kapalı masa ayrı yazılır');
S.levr={on:true,funded:5,positions:[]};ok(w('fut')==='—','sinyal elenmediyse para yeter sayılır');SH.k=12;ok(w('fut')==='para yetersiz'&&w('hisse')==='—','yalnız kripto yetmiyor');SH.k=0;
S.kyen={closed:true};ok(futHold(),'test kapattı');AK=true;ok(!futHold()&&!deskStop('ft').length&&!deskStop('hs').length,'Al-kaç açıkken test kapısı yazılmaz');AK=false;
const t=s=>deskStop(s).map(r=>r[2]+'/'+r[3]).join();
ok(t('ft')==='Kural testi/kapı kapalı','Futures dikkat');ok(t('hs')==='Test kapısı/kapı kapalı','Hisse dikkat');HON=false;ok(t('hs')==='','kapalı Hisse masası uyarmaz');HON=true;
S.levr.on=false;ok(t('ft')===''&&t('hs')==='','kapalı Futures masası uyarmaz');S.levr.on=true;S.kyen={closed:false};HS=false;ok(t('ft')===''&&t('hs')==='','açıkken satır yok');
S.gspotr={phys:0,positions:[]};GY=true;ok(t('gl')==='Yenileyici/kapı kapalı,Masadaki para/para yok','Global iki sebep');sp(16);ok(t('sp')==='Masadaki para/para yetersiz','Spot dikkat');ok(!deskStop('mm').length,'Simya kendi kartını yazar');
const al=()=>deskStop('all').map(r=>r[4].replace(/<[^>]+>/g,'')).join();ok(al()==='Spot · Global: yeni işleme yetecek para yok','Özet: parası yetmeyen masalar');S.settings={gspot:{on:false}};ok(al().startsWith('Spot:'),'kapalı masa sayılmaz');
sp(500);ok(al()==='','para yeterken Özet satırı yok');
console.log('ok '+out.length);
"""
kod = "\n".join([const("gReal"), const("spotEmpty"), const("spotLow"), fn("deskLack"), fn("futHold"), fn("deskStop")])
with tempfile.TemporaryDirectory() as d:
    open(f"{d}/t.js", "w", encoding="utf-8").write(T % kod)
    r = subprocess.run(["node", f"{d}/t.js"], capture_output=True, text=True)
print(r.stdout.strip(), r.stderr.strip()[-800:])
assert r.returncode == 0 and "ok 28" in r.stdout, "deskLack / deskStop"
# pencereler: Spot ekranına elle dokunulmaz
el = [m for v in src.values() for m in re.findall(r"getElementById\('mainv'\)\.hidden ?= ?(\w+)", v)]
assert el == ["true"], f"mainv yalnız mainShow içinde yazılır: {el}"
assert sum(v.count("mainShow(on)") for v in src.values()) == 6 and "mainShow(false)" in src["ofis"], "altı pencere + ofisten masa"
assert "r[3] !== 'sakin' && r[3] !== 'Al-kaç'" in src["app"], "Al-kaç bilgisi uyarı sayılmaz"
en = json.load(open(f"{R}/docs/en.json", encoding="utf-8"))
assert en["1 konu dikkat istiyor"] == "1 item needs attention"
for k in (": yeni işleme yetecek para yok", "Masadaki para · para yok", "Kural testi · kapı kapalı", "Henüz işlem yok; masadaki para alıma yetmiyor", "yeni giriş kapalı · {0} pozisyon"):
    assert k in en, k
print("tamam")
