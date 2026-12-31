"""Sanal portföy, stratejiler ve risk kuralları. Canlı çalışma ve geçmiş test aynı motoru kullanır."""
from datetime import datetime, timedelta, timezone

from . import config, gates

TZ = timezone(timedelta(hours=config.TZ_OFFSET_HOURS))


# ---------- göstergeler ----------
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


class Portfolio:
    def __init__(self, state):
        self.s = state
        k = state.get("scale", 1.0)
        self.cfg = dict(config.STRATEGIES[state["key"]])
        if "lot" in self.cfg:
            self.cfg["lot"] = self.cfg["lot"] * k
        self.risk = dict(config.RISK)
        for f in ("daily_loss_limit", "kill_switch"):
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
        """Yeni alım yapılabilir mi (coin sayısı masanın Al-kaç kuralından)."""
        from . import alkac
        s = self.s
        return (not s["halted"] and not s["blocked_today"] and not s.get("paused") and not s.get("port_hold")
                and len(s["positions"]) < int(alkac.rule("spot").get("coins") or 1) and s["cash"] >= 50)

    def _lot(self):
        """Bir alımın tutarı; ücret kârı geçtiyse gün boyu yarım (17)."""
        return self.cfg["lot"] * float(self.s.get("lot_k") or 1.0)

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

    # ---------- trend avcısı (bot.trend): eldeki trend pozisyonunun çıkışı ----------
    def _min_buy(self, inst, price):
        """Borsanın bu coindeki en küçük emri (TL). Sanal motorda sınır yok; gerçek hesap kendi değerini verir."""
        return 0.0


def run_bars(p, events, series):
    """Yeni kapanan mumlar kayda geçer (son fiyat, gün başı, frenler). events: (ts, inst, sıra); alım satım kararı burada verilmez."""
    events.sort()
    i = 0
    while i < len(events):
        ts = events[i][0]
        p.start_bar(ts)
        while i < len(events) and events[i][0] == ts:
            _, inst, idx = events[i]
            p.s["last_prices"][inst], p.s["last_bar"][inst] = series[inst][idx][1], ts
            i += 1
        p.end_bar(ts)
