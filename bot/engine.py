"""Sanal portföy, stratejiler ve risk kuralları. Canlı çalışma ve geçmiş test aynı motoru kullanır."""
from datetime import datetime, timedelta, timezone

from . import config, gates

TZ = timezone(timedelta(hours=config.TZ_OFFSET_HOURS))


# ---------- göstergeler ----------
def sma(xs, n):
    return sum(xs[-n:]) / n if len(xs) >= n else None


def ema(xs, n):
    if len(xs) < n:
        return None
    k = 2 / (n + 1)
    e = sum(xs[:n]) / n
    for x in xs[n:]:
        e = x * k + e * (1 - k)
    return e


def rsi(xs, n=14):
    if len(xs) < n + 1:
        return None
    gains = losses = 0.0
    for a, b in zip(xs[-n - 1:-1], xs[-n:]):
        d = b - a
        gains += max(d, 0)
        losses += max(-d, 0)
    if losses == 0:
        return 100.0
    rs = gains / losses
    return 100 - 100 / (1 + rs)


WARMUP = 60 * config.BPH  # 60 saatlik veri birikmeden işlem yapılmaz


# ---------- kendi kuralım (kural yapıcı) ----------
KURAL_IND = {"ema": ema, "sma": sma, "rsi": rsi}
KURAL_OPS = ("cross_up", "cross_down", "gt", "lt")
KURAL_MAX_N = 200   # motor her mumda son 300 kapanışı görür (run_bars); pencere bunun içinde kalmalı
KURAL_MAX_COND = 8  # bir listede en fazla koşul


def _num(v):
    """Sonlu gerçek sayı mı (bool sayılmaz)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")


def _side_temiz(side, num_ok):
    """Koşulun bir yanını denetler; temiz kopyasını ya da None döner."""
    if not isinstance(side, dict):
        return None
    if "num" in side:
        return {"num": float(side["num"])} if num_ok and "ind" not in side and _num(side["num"]) else None
    ind = side.get("ind")
    if ind == "price":
        return {"ind": "price"}
    n = side.get("n")
    if isinstance(n, float) and n == int(n):
        n = int(n)  # JSON'da 9.0 diye gelen mum sayısı da geçerlidir
    if ind in KURAL_IND and isinstance(n, int) and not isinstance(n, bool) and 2 <= n <= KURAL_MAX_N:
        return {"ind": ind, "n": n}
    return None


def kural_temiz(rules, keys=("long_in", "long_out"), bos=()):
    """Kural şemasını denetler: geçerliyse temiz kopyasını, bozuk ya da eksikse None döner (hata fırlatmaz).
    Spot'ta iki liste de dolu olmalı: boş giriş hiç almaz, boş çıkış pozisyonu yalnız zarar sınırına bırakırdı.
    keys: denetlenecek listeler; bos: boş kalabilen listeler (Futures çıkışı: zarar durdur / kâr al zaten vardır)."""
    if not isinstance(rules, dict):
        return None
    out = {}
    for key in keys:
        conds = rules.get(key)
        if conds in (None, []) and key in bos:
            out[key] = []
            continue
        if not isinstance(conds, list) or not 1 <= len(conds) <= KURAL_MAX_COND:
            return None
        out[key] = []
        for c in conds:
            if not isinstance(c, dict) or c.get("op") not in KURAL_OPS:
                return None
            a, b = _side_temiz(c.get("a"), False), _side_temiz(c.get("b"), True)  # sol yan sabit sayı olamaz
            if not a or not b:
                return None
            out[key].append({"a": a, "op": c["op"], "b": b})
    return out


def _cond_val(closes, side):
    """Koşulun bir yanının değeri: sabit sayı, fiyat ya da gösterge. Veri yetmiyorsa / şema bozuksa None."""
    try:
        if "num" in side:
            return float(side["num"])
        if side["ind"] == "price":
            return closes[-1] if closes else None
        return KURAL_IND[side["ind"]](closes, side["n"])
    except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError):
        return None


def _cond_ok(closes, cond):
    """Tek koşul sağlanıyor mu. gt/lt bu mumdaki değerleri karşılaştırır; cross_up/cross_down için bir önceki mumda
    (closes[:-1]) ters yanda, bu mumda geçmiş olmalı (_trend'deki pf, ps gibi). Değer yoksa sağlanmamış sayılır."""
    try:
        op = cond["op"]
        a, b = _cond_val(closes, cond["a"]), _cond_val(closes, cond["b"])
        if a is None or b is None:
            return False
        if op == "gt":
            return a > b
        if op == "lt":
            return a < b
        pa, pb = _cond_val(closes[:-1], cond["a"]), _cond_val(closes[:-1], cond["b"])
        if pa is None or pb is None:
            return False
        if op == "cross_up":
            return pa <= pb and a > b
        if op == "cross_down":
            return pa >= pb and a < b
    except (KeyError, TypeError):
        pass
    return False


def _conds_ok(closes, conds):
    """Listedeki koşulların hepsi (VE) sağlanıyor mu. Boş ya da bozuk liste hiçbir zaman sağlanmaz."""
    return bool(conds) and isinstance(conds, list) and all(_cond_ok(closes, c) for c in conds)


def new_state(key, cash=None, scale=None):
    # cash verilmediyse (geçmiş test) varsayılan taban; 0 verildiyse 0'dır. Eskiden "cash or START_CASH" yazıyordu:
    # bütçesi 0 girilmiş gerçek masa yeniden başlatılınca kayıt 10.000 TL nakitle kuruluyor, borsayla eşitlenene kadar
    # (90 sn) bot hesaptaki bütçe dışı parayla alım yapabiliyordu.
    cash = config.START_CASH if cash is None else float(cash)
    return {
        "key": key,
        "start_cash": cash,
        "scale": scale or cash / config.START_CASH,  # risk tutarları bakiyeyle orantılı ölçeklenir
        "cash": cash,
        "positions": {},
        "trades": [],
        "equity": [],
        "last_prices": {},
        "last_bar": {},
        "day": {"date": None, "start_equity": cash},
        "halted": False,
        "halt_reason": "",
        "blocked_today": False,
        "rpnl": 0.0,  # kapanan işlemlerin toplam sonucu (defter: işlem geçmişi budansa / silinse de kaybolmaz; bkz. book_pnl)
    }


def book_pnl(s, pnl):
    """Kapanan işlemin sonucu kalıcı toplama eklenir. Masanın kâr/zararı yalnız buradan (ve eldeki coinlerin değer
    farkından) gelir; nakdin başka sebeple azalması (aktarım, çekim, elle satış) kâr/zarar değildir (run.ledger)."""
    if "rpnl" in s:  # eski kayıtta alan yoksa önce run.ledger kurar (o ana kadarki işlemlerden)
        s["rpnl"] = round(float(s["rpnl"] or 0.0) + pnl, 6)


def avci_mark(pos, reason, entry):
    """Trend avcısının alımıyla AÇILAN pozisyon işaretlenir (pos["trend"]): kademe kuralları yerine iz süren stopla
    yönetilir. Yalnız pozisyonun ilk kademesinde işaretlenir; kademeli pozisyona sonradan dokunmaz."""
    from . import trend
    if trend.is_trend(reason) and len(pos["lots"]) == 1:
        pos["trend"] = True
        pos["tpk"] = entry


class Portfolio:
    def __init__(self, state):
        self.s = state
        k = state.get("scale", 1.0)
        self.cfg = dict(config.STRATEGIES[state["key"]])
        if "lot" in self.cfg:
            self.cfg["lot"] = self.cfg["lot"] * k
        self.risk = dict(config.RISK)
        for f in ("trade_size", "daily_loss_limit", "kill_switch"):
            self.risk[f] = self.risk[f] * k

    # ---------- yardımcılar ----------
    def _room(self, amount):
        """Kademeli stratejide coinlere yatırılan toplam para, bütçenin belirlenen oranını aşmasın."""
        cap = self.cfg.get("max_use")
        if not cap:
            return True
        used = sum(l["cost"] for p in self.s["positions"].values() for l in p["lots"])
        return used + amount <= cap * self.s.get("start_cash", config.START_CASH) + 0.01

    def equity(self):
        total = self.s["cash"]
        for inst, pos in self.s["positions"].items():
            px = self.s["last_prices"].get(inst, 0)
            total += sum(l["qty"] for l in pos["lots"]) * px
        return total

    def _buy(self, ts, inst, price, amount, reason):
        if config.banned("spot", inst):
            return False  # kara listede: yeni alım / yeni kademe yok
        amount = min(amount, self.s["cash"])
        if amount < 10:
            return False
        eff = price * (1 + config.SLIPPAGE)
        qty = amount * (1 - config.FEE_RATE) / eff
        self.s["cash"] -= amount
        pos = self.s["positions"].setdefault(inst, {"lots": [], "peak": price, "bars": 0})
        pos["lots"].append({"qty": qty, "entry": eff, "cost": amount, "ts": ts})
        pos["peak"] = max(pos["peak"], price)
        avci_mark(pos, reason, eff)
        self.s["trades"].append({"ts": ts, "inst": inst, "side": "AL", "price": price,
                                 "qty": qty, "amount": round(amount, 2), "reason": reason})
        return True

    def _sell_lots(self, ts, inst, price, lots, reason):
        pos = self.s["positions"][inst]
        eff = price * (1 - config.SLIPPAGE)
        qty = sum(l["qty"] for l in lots)
        cost = sum(l["cost"] for l in lots)
        proceeds = qty * eff * (1 - config.FEE_RATE)
        self.s["cash"] += proceeds
        pnl = proceeds - cost
        book_pnl(self.s, pnl)
        self.s["trades"].append({"ts": ts, "inst": inst, "side": "SAT", "price": price, "qty": qty,
                                 "amount": round(proceeds, 2), "pnl": round(pnl, 2),
                                 "pnl_pct": round(pnl / cost * 100, 2), "reason": reason})
        pos["lots"] = [l for l in pos["lots"] if l not in lots]
        if not pos["lots"]:
            del self.s["positions"][inst]

    def _can_open(self):
        # Kademeli stratejide coin sayısını kendi ayarı (max_coins) belirler; genel "en fazla pozisyon" sınırı diğer stratejiler içindir
        limit = self.cfg["max_coins"] if self.s["key"] == "grid" else self.risk["max_positions"]
        if self.s.get("ak"):
            from . import alkac
            limit = int(alkac.rule("spot").get("coins") or limit)
        # yen_hold: Spot yenileyici (bot.spot_yen) seçili parite türünü yeni alıma kapalı tutuyor (eldekiler kurallarıyla satılır)
        return (not self.s["halted"] and not self.s["blocked_today"] and not self.s.get("paused") and not self.s.get("key_wait")
                and not self.s.get("yen_hold") and not self.s.get("port_hold")
                and len(self.s["positions"]) < limit
                and self.s["cash"] >= 50)

    # ---------- gün ve fren kontrolleri ----------
    def start_bar(self, ts):
        day = datetime.fromtimestamp(ts / 1000, TZ).strftime("%Y-%m-%d")
        gates.day_roll(self.s, day, self.s.get("trades") or [], config.FEE_RATE)  # 17: günlük sayım, lot yarılama
        if self.s["day"]["date"] != day:
            self.s["day"] = {"date": day, "start_equity": round(self.equity(), 2)}
            self.s["blocked_today"] = False

    def end_bar(self, ts):
        eq = self.equity()
        # Borsada olmayan para (aktarıldı / çekildi / bütçe borsadakinden yüksek girildi: run.sync_cash "cash_gap")
        # zarar değildir: acil fren yalnız işlemlerden gelen kayba bakar, boş masa frene düşmez
        gap = max(0.0, float(self.s.get("cash_gap") or 0.0))
        if not self.s["halted"] and eq + gap < self.risk["kill_switch"]:
            for inst in list(self.s["positions"]):
                px = self.s["last_prices"].get(inst) or self.s["positions"][inst]["lots"][-1]["entry"]  # fiyatı henüz gelmemiş coin acil freni düşürmesin
                self._sell_lots(ts, inst, px, list(self.s["positions"][inst]["lots"]), "Acil fren")
            self.s["halted"] = True
            self.s["halt_reason"] = f"Bakiye {self.risk['kill_switch']:,.0f} TL altına indi"
            eq = self.equity()
        # Günlük sınır: sadece gün içinde satışlarla kesinleşen zarar sayılır; fiyat dalgalanması alımı durdurmaz
        day = self.s["day"]["date"]
        realized = sum(t.get("pnl", 0) for t in self.s["trades"][-200:]
                       if t["side"] == "SAT" and datetime.fromtimestamp(t["ts"] / 1000, TZ).strftime("%Y-%m-%d") == day)
        lim = self.risk["daily_loss_limit"]  # 0 = masada para yok: hiç işlem yokken "günlük sınır" düşmesin
        self.s["blocked_today"] = lim > 0 and realized <= -lim
        base = round(max(0.0, self.s.get("start_cash", eq) - gap), 2)  # grafikte başlangıç = masadaki para
        if not self.s["equity"] or self.s["equity"][-1][0] != ts:
            self.s["equity"].append([ts, round(eq, 2), base])
        else:
            self.s["equity"][-1][1:] = [round(eq, 2), base]
        self.s["equity"] = self.s["equity"][-3000:]
        if len(self.s["trades"]) > 500:  # silinen eski işlemler coin özetinde saklanır
            arch = self.s.setdefault("coin_arch", {})
            for t in self.s["trades"][:-500]:
                c = arch.setdefault(t["inst"], {"pnl": 0.0, "sells": 0, "wins": 0, "buys": 0, "bought": 0.0})
                if t["side"] == "SAT":
                    c["pnl"] += t.get("pnl", 0); c["sells"] += 1; c["wins"] += t.get("pnl", 0) > 0
                else:
                    c["buys"] += 1; c["bought"] += t.get("amount", 0)
        self.s["trades"] = self.s["trades"][-500:]

    # ---------- strateji ----------
    def on_bar(self, ts, inst, closes):
        price = closes[-1]
        self.s["last_prices"][inst] = price
        self.s["last_bar"][inst] = ts
        pos = self.s["positions"].get(inst)
        if pos and pos.get("trend"):
            # Trend avcısının aldığı coin: stratejinin kuralları (ek kademe, kademe kârı) uygulanmaz
            self._avci_bar(ts, inst, price, pos)
            return
        if len(closes) < WARMUP:
            return
        if pos:
            pos["bars"] += 1
            pos["peak"] = max(pos["peak"], price)
        if self.s.get("ak"):
            return  # Al-kaç: eski strateji yeni alım ve eski çıkış yapmaz; çıkışı alkac_trade yönetir
        getattr(self, "_" + self.s["key"])(ts, inst, closes, price, pos)

    # ---------- trend avcısı (bot.trend): eldeki trend pozisyonunun çıkışı ----------
    def _avci_stop(self):
        """Trend pozisyonunun zarar sınırı = masanın kendi coin başı zarar sınırı (borsadaki zarar durdur da buradadır)."""
        return self.cfg["stop"] if self.s["key"] == "grid" else self.risk["stop_loss"]

    def _avci_exit(self, pos, price):
        """Zirveyi günceller; satılacaksa sebep, değilse None (mum kapanışı ve anlık kontrol ortak kullanır)."""
        from . import trend
        pk = trend.track(pos, price)
        return trend.exit_why(pos["lots"][0]["entry"], pk, price, getattr(self, "avci_trail", None) or trend.TRAIL,
                              self._avci_stop())

    def _avci_bar(self, ts, inst, price, pos):
        pos["bars"] = pos.get("bars", 0) + 1
        pos["peak"] = max(pos.get("peak", price), price)
        why = self._avci_exit(pos, price)
        if why:
            self._sell_lots(ts, inst, price, list(pos["lots"]), why)

    def _min_buy(self, inst, price):
        """Borsanın bu coindeki en küçük emri (TL). Sanal motorda sınır yok; gerçek hesap kendi değerini verir."""
        return 0.0

    def _dip(self, ts, inst, closes, price, pos):
        c = self.cfg
        if pos:
            entry = pos["lots"][0]["entry"]
            if price >= entry * (1 + c["take_profit"]):
                self._sell_lots(ts, inst, price, list(pos["lots"]), "Hedef kâr")
            elif price <= entry * (1 - self.risk["stop_loss"]):
                self._sell_lots(ts, inst, price, list(pos["lots"]), "Zarar sınırı")
            elif pos["bars"] >= c["max_hold_bars"]:
                self._sell_lots(ts, inst, price, list(pos["lots"]), "Süre doldu")
            return
        m, r = sma(closes, c["sma"]), rsi(closes, c["rsi"])
        if self._can_open() and m and r is not None and price <= m * (1 - c["dip_pct"]) and r < c["rsi_max"] \
                and self._gate(ts, inst, closes):  # ortak alım kapıları (haber, piyasa, hacim, eşitleme, strateji kilidi)
            self._buy(ts, inst, price, self.risk["trade_size"], "Ortalamanın altında, aşırı satım")

    def _trend(self, ts, inst, closes, price, pos):
        c = self.cfg
        f, s = ema(closes, c["fast"]), ema(closes, c["slow"])
        pf, ps = ema(closes[:-1], c["fast"]), ema(closes[:-1], c["slow"])
        if pos:
            entry = pos["lots"][0]["entry"]
            if price <= entry * (1 - self.risk["stop_loss"]):
                self._sell_lots(ts, inst, price, list(pos["lots"]), "Zarar sınırı")
            elif price <= pos["peak"] * (1 - c["trailing"]) and price > entry:
                self._sell_lots(ts, inst, price, list(pos["lots"]), "İz süren stop")
            elif f < s:
                self._sell_lots(ts, inst, price, list(pos["lots"]), "Trend döndü")
            return
        b = ema(closes, c["base"])
        if self._can_open() and pf <= ps and f > s and price > b and self._gate(ts, inst, closes):  # ortak alım kapıları
            self._buy(ts, inst, price, self.risk["trade_size"], "Yükseliş kesişimi")

    def _kural(self, ts, inst, closes, price, pos):
        """Kendi kuralım: giriş ve çıkış koşulları ayarlardan gelir (config.STRATEGIES["kural"]["rules"])."""
        rules = self.cfg.get("rules") or {}
        if pos:
            entry = pos["lots"][0]["entry"]
            if price <= entry * (1 - self.risk["stop_loss"]):
                self._sell_lots(ts, inst, price, list(pos["lots"]), "Zarar sınırı")
            elif _conds_ok(closes, rules.get("long_out")):
                self._sell_lots(ts, inst, price, list(pos["lots"]), "Kural çıkışı")
            return
        # Giriş koşulu sağlanınca ortak alım kapıları da sorulur (Kademeli ile aynı: strateji/eşitleme kilidi, haber
        # yasağı, piyasa anahtarı, hacim kuru). Kapalıysa alınmaz, sebep emir günlüğüne yazılır; çıkış etkilenmez.
        if self._can_open() and _conds_ok(closes, rules.get("long_in")) and self._gate(ts, inst, closes):
            self._buy(ts, inst, price, self.risk["trade_size"], "Kural girişi")

    def _entry_ok(self, closes, price, extra=False, inst=None, spike=True):
        """Düşüş filtresi: düşen bıçağı tutmamak için yeni alımı erteler (ayarlardan açılır).
        spike=False: hacim patlaması süzgeci atlanır (trend avcısı: yukarı kırılımda yüksek hacim aranan şeydir;
        kara liste ve düşen bıçak süzgeci yine geçerli)."""
        c = self.cfg
        if inst and config.banned("spot", inst):
            return False
        # Bekçi / hacim patlaması: son mumun hacmi son 24 saatin ortalamasının k katından fazlaysa (panik satışı,
        # düşen bıçak) alım ertelenir. 30 günlük testte zararı yarıya, en büyük düşüşü %9,4 → %6,4'e indirdi.
        k = c.get("vol_k") if spike else None
        if k and inst:
            v = vol_ratio(inst)
            if v and v > k:
                if not getattr(self, "quiet", False):
                    gates.note_block(self.s, inst, "bicak", f"hacim patlaması ×{v:.1f}", self.s["last_bar"].get(inst, 0))
                return False
        if extra:
            return True  # düşen bıçak süzgeci yalnız yeni coinde (ek kademede yalnız hacim patlamasına bakılır)
        cf = c.get("coin_filter")
        if cf:
            n, lag = 48 * config.BPH, 24 * config.BPH
            now, prev = sma(closes, n), sma(closes[:-lag], n)
            if now and prev and now < prev * (1 - cf):
                if inst and not getattr(self, "quiet", False):
                    gates.note_block(self.s, inst, "bicak", "düşen bıçak (48 sa ortalama düşüyor)", self.s["last_bar"].get(inst, 0))
                return False
        return True

    def _lot(self, n):
        """Sıradaki kademe tutarı: 2. ve 3. kademe 1.'den büyük olmaz (15); ücret kârı geçtiyse gün boyu yarım lot (17)."""
        return lot_for(self.cfg, n) * float(self.s.get("lot_k") or 1.0)

    def _gate(self, ts, inst, closes):
        """Yeni kademe kapıları (1, 2, 8, 10, 11, 13, 14). Kapalıysa günlüğe bir kez yazılır, False döner."""
        g = self.gate_why(inst, closes)
        if g:
            gates.note_block(self.s, inst, g[0], g[1], ts)
            return False
        return True

    def gate_why(self, inst, closes):
        """Kapalı kapı (anahtar, sebep) ya da None; kayda bir şey yazmaz (uygulamadaki liste de bunu kullanır)."""
        from . import haber, okx
        c = self.cfg
        if self.s.get("key_wait"):
            g = ("strateji", "strateji değişikliği bekliyor")
        elif any(k in self.s["positions"] for k in (self.s.get("missing") or {})):
            # yalnız eldeki coinin eksik kaydı kilitler: pozisyonu kapanmış coinin kaydı kaldıysa (eşitleme yalnız
            # pozisyon varken çalışır, onu temizleyemez) bütün alımlar sonsuza kadar kilitli kalırdı
            g = ("esitleme", "borsadaki adet kayıttan az, eşitleme bekleniyor")
        else:
            hb, why = haber.banned(inst)
            g = ("haber", why) if hb else None
        if not g:
            tp = None if (c.get("pos_tp") or 0) > 0 else c.get("lot_tp")
            g = gates.check(closes, okx.VOL.get(inst), is_btc=inst == MARKET_REF,
                            tp=tp, fee=config.FEE_RATE, slip=config.SLIPPAGE)
        return g

    def _grid(self, ts, inst, closes, price, pos):
        c = self.cfg
        if self.s.get("ak"):
            return  # Al-kaç: kademe alımı ve kademe satışı yok; çıkışı alkac_trade yönetir
        if pos:
            # Toplu kâr al açıkken kademeler tek tek satılmaz; bütün kademelerin ortalamasına göre hepsi birlikte satılır
            if (c.get("pos_tp") or 0) > 0:
                done, why = [], "Kademe kârı"
            elif c.get("trail", True):  # 16: kârı izleyen stop (hedefte hemen satılmaz)
                done, why = [], ""
                for l in pos["lots"]:
                    w = gates.trail_exit(l, price, c["lot_tp"], config.FEE_RATE)
                    if w:
                        done.append(l)
                        why = w
            else:
                done, why = [l for l in pos["lots"] if price >= l["entry"] * (1 + c["lot_tp"])], "Kademe kârı"
            if done:
                self._sell_lots(ts, inst, price, done, why)
                pos = self.s["positions"].get(inst)
                if not pos:
                    return
            cost = sum(l["cost"] for l in pos["lots"])
            qty = sum(l["qty"] for l in pos["lots"])
            avg = cost / qty
            ptp = c.get("pos_tp") or 0
            if ptp > 0 and price >= avg * (1 + ptp):
                # Toplu kâr al: fiyat bütün kademelerin alış ortalamasının bu kadar üstüne çıkınca hepsi birden satılır
                self._sell_lots(ts, inst, price, list(pos["lots"]), "Toplu kâr")
                return
            if price <= avg * (1 - c["stop"]):
                self._sell_lots(ts, inst, price, list(pos["lots"]), "Zarar sınırı")
            elif (len(pos["lots"]) < c["max_lots"] and not self.s["halted"] and not self.s["blocked_today"]
                  and not self.s.get("paused") and not self.s.get("yen_hold") and not self.s.get("port_hold")
                  and self._room(self._lot(len(pos["lots"])))
                  and price <= pos["lots"][-1]["entry"] * (1 - step_for(c, len(pos["lots"]))) and self._entry_ok(closes, price, True, inst)
                  and self._gate(ts, inst, closes)):
                self._buy(ts, inst, price, self._lot(len(pos["lots"])), f"{len(pos['lots']) + 1}. kademe")
            return
        m = sma(closes, int(c.get("sma_h", 20)) * config.BPH)  # son N saatin ortalaması (ayarlardan)
        if (self._can_open() and len(self.s["positions"]) < c["max_coins"] and self._room(self._lot(0))
                and m and price <= m * (1 - c["step"]) and self._entry_ok(closes, price, False, inst)
                and self._gate(ts, inst, closes)):
            self._buy(ts, inst, price, self._lot(0), "1. kademe")


def vol_ratio(inst):
    """Son kapanmış mumun hacmi / önceki 96 mumun (24 saat) ortalaması. Veri yoksa None."""
    from . import okx
    v = okx.VOL.get(inst) or []
    if len(v) < 25:
        return None
    prev = v[-97:-1]
    avg = sum(prev) / len(prev)
    return v[-1] / avg if avg > 0 else None


MARKET_REF = f"BTC-{config.QUOTE}"  # piyasa anahtarının (gates) kendisine uygulanmadığı parite; settings.apply günceller


def _dip_rank(series, inst, idx):
    """Aynı saatte birden çok fırsat varsa en derin düşüş önce değerlendirilir."""
    closes = [c for _, c in series[inst][max(0, idx - 19): idx + 1]]
    return closes[-1] / (sum(closes) / len(closes)) if closes else 1.0


SER = {}  # işlenen mum dizileri (izleme listesi ve geriye dönük test için)
CUR = {}  # her coinin şu ana kadar işlenen son mum sırası (geriye dönük testte gelecekteki mum görülmesin)


def _win(inst, n=300):
    bars, i = SER.get(inst) or [], CUR.get(inst)
    if i is None:
        return []
    return [c for _, c in bars[max(0, i - n + 1): i + 1]]


def run_bars(portfolios, events, series):
    """events: (ts, inst, idx) listesi; series[inst]: [(ts, close)]. Zaman sırasıyla işler."""
    SER.clear()
    SER.update(series)
    CUR.clear()
    events.sort()
    i = 0
    while i < len(events):
        ts = events[i][0]
        group = []
        while i < len(events) and events[i][0] == ts:
            group.append(events[i])
            i += 1
        for _, inst, idx in group:
            CUR[inst] = idx
        for p in portfolios:
            p.start_bar(ts)
            for _, inst, idx in sorted(group, key=lambda g: _dip_rank(series, g[1], g[2])):
                closes = [c for _, c in series[inst][max(0, idx - 299): idx + 1]]
                p.on_bar(ts, inst, closes)
            p.end_bar(ts)


def lot_for(c, n):
    """Elde n kademe varken bir sonraki kademenin tutarı. 2. ve 3. kademe, 1. kademenin ayarlanan yüzdesi
    kadardır (kullanıcı tercihi: 444 → 444 → 222)."""
    if n <= 0:
        return c["lot"]
    return c["lot"] * min(1.0, c.get("lot2", 1.0) if n == 1 else c.get("lot3", 1.0))  # 15: 1. kademeden büyük olmaz


def step_for(c, n):
    """Elde n kademe varken bir sonraki kademe için gereken düşüş: 2. kademe normal aralıkla,
    3. ve sonrası daha geniş aralıkla (step3) alınır; hızlı düşüşte kademeler bir anda dolmasın."""
    return (c.get("step3") or c["step"]) if n >= 2 else c["step"]


def watch(p, series):
    """Uygulamadaki "Bot ne yapıyor" kartı için: her coinin alım şartına ne kadar uzak olduğu.
    g: fiyatın alım fiyatına uzaklığı (%; 0 ve altı = şart sağlandı), f: düşüş filtresi bekletiyor."""
    c = p.cfg
    if p.s["key"] != "grid":
        return None
    p.quiet = True  # liste için yapılan kontroller günlüğe "engel" yazmaz (yalnız gerçek alım denemesi yazar)
    try:
        return _watch(p, series, c)
    finally:
        p.quiet = False


def _watch(p, series, c):
    for i, b in series.items():  # kapılar (BTC bağı) her coinin güncel mumunu görsün
        CUR.setdefault(i, len(b) - 1)
    out = []
    for inst, bars in series.items():
        closes = [x for _, x in bars[-300:]]
        if not closes or config.banned("spot", inst):
            continue  # kara listedeki coin alım adayı olarak gösterilmez
        price = closes[-1]
        pos = p.s["positions"].get(inst)
        if pos and pos.get("trend"):
            continue  # trend avcısının coini: ek kademe alınmaz (anlık alım ve elle alım da bu listeyi kullanır)
        if pos:
            lots = pos["lots"]
            if len(lots) >= c["max_lots"]:
                continue
            target = lots[-1]["entry"] * (1 - step_for(c, len(lots)))
            filt = not p._entry_ok(closes, price, True, inst)  # kademe eklemede de hacim patlaması kontrolü
        else:
            m = sma(closes, int(c.get("sma_h", 20)) * config.BPH)
            if not m:
                continue
            target = m * (1 - c["step"])
            filt = not p._entry_ok(closes, price, bool(pos), inst)
        CUR.setdefault(inst, len(bars) - 1)
        gw = p.gate_why(inst, closes)
        out.append({"i": inst, "p": price, "t": target, "g": round((price / target - 1) * 100, 2),
                    "f": filt, "h": len(pos["lots"]) if pos else 0, "k": gw[0] if gw else "", "kw": gw[1] if gw else ""})
    out.sort(key=lambda x: x["g"])
    used = sum(l["cost"] for q in p.s["positions"].values() for l in q["lots"])
    cap = (c.get("max_use") or 1) * p.s.get("start_cash", config.START_CASH)
    return {"items": out, "used": round(used, 2), "cap": round(cap, 2), "lot": round(c.get("lot", 0), 2),
            "room": used + c.get("lot", 0) <= cap + 0.01, "coins": len(p.s["positions"]), "max_coins": c["max_coins"]}
