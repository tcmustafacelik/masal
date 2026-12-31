/* ---------- Hisse sembolleri (docs/hisse.js, app.js'ten önce yüklenir) ----------
 * 1.228.0: Hisse masası Atılım'ın aynısıdır (src/deneme.ts, DN_M.h). Eski Futures'a bağlı Hisse ekranı, haftalık seçim ve test kapısı kalktı. */
const HS_ALL = ['NVDA', 'TSM', 'AVGO', 'GOOGL', 'AAPL', 'MSFT', 'AMZN', 'META', 'TSLA', 'AMD', 'NFLX', 'COIN'];
/** Hisse mi: masanın 12 hissesi ya da eski kayıtlardaki hisseler (haftalık testte geçen semboller) */
const hsIsStock = (s: string): boolean => {const r = (S as any)?.hsec?.r; return HS_ALL.includes(s) || !!(r && Object.prototype.hasOwnProperty.call(r, s))};
