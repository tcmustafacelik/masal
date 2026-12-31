"use strict";
const HS_ALL = ['NVDA', 'TSM', 'AVGO', 'GOOGL', 'AAPL', 'MSFT', 'AMZN', 'META', 'TSLA', 'AMD', 'NFLX', 'COIN'];
const hsIsStock = (s) => { const r = S?.hsec?.r; return HS_ALL.includes(s) || !!(r && Object.prototype.hasOwnProperty.call(r, s)); };
