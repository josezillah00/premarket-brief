"""Çevrimdışı test: gerçek kaynaklarla AYNI biçimde sahte veri üretir ve build'i çalıştırır.
Fiyatlar rastgeledir (yalnızca kodu test etmek için). Kullanım: python -m tests.fixture
"""
import json
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from bias import build as B
from bias.config import FOMC_DECISIONS, NY

rng = np.random.default_rng(7)
TODAY = date(2026, 12, 16)


def bdays(start, end):
    return pd.bdate_range(start, end)


def make_vix(idx):
    v = np.empty(len(idx)); v[0] = 18
    for i in range(1, len(idx)):
        v[i] = max(9, v[i - 1] + 0.06 * (17 - v[i - 1]) + rng.normal(0, 1.1) + (8 if rng.random() < 0.004 else 0))
    return pd.Series(v, index=idx)


def make_ohlc(idx, vix, start_px, drift):
    sig = vix.shift(1).fillna(18).to_numpy() / 100 / np.sqrt(252) * 0.85
    r = rng.normal(drift, 1, len(idx)) * sig
    c = start_px * np.exp(np.cumsum(r))
    o = np.r_[start_px, c[:-1]] * np.exp(rng.normal(0, 0.15, len(idx)) * sig)
    hi = np.maximum(o, c) * np.exp(np.abs(rng.normal(0, 0.5, len(idx))) * sig)
    lo = np.minimum(o, c) * np.exp(-np.abs(rng.normal(0, 0.5, len(idx))) * sig)
    tz = pd.DatetimeIndex(idx).tz_localize("America/New_York")  # yfinance gibi tz-aware
    return pd.DataFrame({"Open": o, "High": hi, "Low": lo, "Close": c}, index=tz)


def make_intraday(last_close):
    end = datetime(2026, 12, 16, 6, 0, tzinfo=NY)
    idx = pd.date_range(end - timedelta(days=6), end, freq="15min", tz=NY)
    idx = idx[~((idx.weekday == 5) | ((idx.weekday == 4) & (idx.hour >= 17)) | ((idx.weekday == 6) & (idx.hour < 18)))]
    idx = idx[~((idx.hour == 17))]
    r = rng.normal(0, 0.0012, len(idx))
    c = last_close * np.exp(np.cumsum(r))
    o = np.r_[last_close, c[:-1]]
    return pd.DataFrame({"Open": o, "High": np.maximum(o, c) * 1.0005, "Low": np.minimum(o, c) * 0.9995,
                         "Close": c}, index=idx.tz_convert("UTC"))


def fake_data():
    idx = bdays("2006-01-02", "2026-12-16")
    vix = make_vix(idx)
    raw = {"NQ": make_ohlc(idx, vix * 1.15, 1600, 0.06), "ES": make_ohlc(idx, vix, 1250, 0.05),
           "GC": make_ohlc(idx, vix * 0.9, 540, 0.04)}
    from bias.sources import _clean_daily
    daily = {k: _clean_daily(v) for k, v in raw.items()}
    intr = {}
    for k, df in daily.items():
        d = make_intraday(float(df["Close"].iloc[-2]))
        d.index = d.index.tz_convert(NY)
        intr[k] = d
    macro = {"VIX": vix, "VIX9D": vix * rng.normal(0.97, 0.05, len(idx)), "VIX3M": vix * 1.08 + 0.5,
             "VXN": vix * 1.15, "GVZ": vix * 0.9, "DXY": pd.Series(100 * np.exp(np.cumsum(rng.normal(0, .004, len(idx)))), idx),
             "WTI": pd.Series(70 * np.exp(np.cumsum(rng.normal(0, .02, len(idx)))), idx)}
    vol = {"NQ": macro["VXN"], "ES": macro["VIX"], "GC": macro["GVZ"]}
    fidx = idx[idx < "2026-12-16"]
    walk = lambda s, sd: pd.Series(s + np.cumsum(rng.normal(0, sd, len(fidx))), fidx).clip(lower=0.05)
    fred = {"DGS2": walk(3.5, .03), "DGS10": walk(4.2, .03), "DTB3": pd.Series(3.55, fidx),
            "EFFR": pd.Series(3.64, fidx), "DFEDTARU": pd.Series(3.75, fidx), "DFEDTARL": pd.Series(3.50, fidx),
            "BAMLH0A0HYM2": walk(3.2, .02)}
    # Olay tarihleri: aylık, iş günü
    ev = {}
    for k, day in (("CPI", 12), ("NFP", 5), ("PPI", 14), ("PCE", 27), ("GDP", 28), ("RETAIL", 16)):
        ds = []
        for m in pd.date_range("2013-01-01", "2027-03-01", freq="MS"):
            d = m + pd.Timedelta(days=day - 1)
            while d.weekday() >= 5:
                d += pd.Timedelta(days=1)
            ds.append(d.strftime("%Y-%m-%d"))
        ev[k] = ds
    ev["FOMC"] = sorted(FOMC_DECISIONS)
    # Forex Factory biçimi (bu hafta), "today" = Çarşamba 16 Aralık
    cal = [
        {"title": "Empire State Manufacturing Index", "country": "USD", "date": "2026-12-15T08:30:00-05:00", "impact": "Medium", "forecast": "", "previous": "4.2"},
        {"title": "Core PPI m/m", "country": "USD", "date": "2026-12-15T08:30:00-05:00", "impact": "High", "forecast": "0.2%", "previous": "0.3%"},
        {"title": "Core CPI m/m", "country": "USD", "date": "2026-12-16T08:30:00-05:00", "impact": "High", "forecast": "0.3%", "previous": "0.2%"},
        {"title": "CPI m/m", "country": "USD", "date": "2026-12-16T08:30:00-05:00", "impact": "High", "forecast": "0.2%", "previous": "0.3%"},
        {"title": "CPI y/y", "country": "USD", "date": "2026-12-16T08:30:00-05:00", "impact": "High", "forecast": "2.7%", "previous": "2.8%"},
        {"title": "Crude Oil Inventories", "country": "USD", "date": "2026-12-16T10:30:00-05:00", "impact": "Low", "forecast": "", "previous": "-1.2M"},
        {"title": "Main Refinancing Rate", "country": "EUR", "date": "2026-12-17T08:15:00-05:00", "impact": "High", "forecast": "2.00%", "previous": "2.00%"},
        {"title": "Unemployment Claims", "country": "USD", "date": "2026-12-17T08:30:00-05:00", "impact": "Medium", "forecast": "225K", "previous": "231K"},
        {"title": "Retail Sales m/m", "country": "USD", "date": "2026-12-17T08:30:00-05:00", "impact": "High", "forecast": "0.4%", "previous": "0.1%"},
        {"title": "FOMC Meeting Minutes", "country": "USD", "date": "2026-12-17T14:00:00-05:00", "impact": "High", "forecast": "", "previous": ""},
        {"title": "Bank Holiday", "country": "USD", "date": "2026-12-18T00:00:00-05:00", "impact": "Holiday", "forecast": "", "previous": ""},
    ]
    hidx = pd.date_range("2024-12-01", "2026-12-16 06:00", freq="1h", tz=NY)
    hidx = hidx[(hidx.weekday < 5) & (hidx.hour != 17)]
    hourly = {}
    for k, df in daily.items():
        r = rng.normal(0, 0.003, len(hidx))
        ev_boost = np.isin(hidx.strftime("%Y-%m-%d %H:%M"), [f"{d} 08:00" for d in ev["CPI"]] + [f"{d} 14:00" for d in ev["FOMC"]])
        r = r * np.where(ev_boost, 3.0, 1.0)
        c = float(df["Close"].iloc[-400]) * np.exp(np.cumsum(r)); o = np.r_[c[0], c[:-1]]
        hourly[k] = pd.DataFrame({"Open": o, "High": np.maximum(o, c) * 1.001, "Low": np.minimum(o, c) * 0.999, "Close": c}, index=hidx)
    zq = {(2026, 12): 96.37, (2027, 1): 96.38, (2027, 2): 96.45, (2027, 3): 96.52, (2027, 4): 96.60, (2027, 5): 96.66, (2027, 6): 96.70}
    def cot_rows(fields):
        out = []
        for i, d in enumerate(pd.date_range("2023-09-05", "2026-12-15", freq="W-TUE")):
            r = {"report_date_as_yyyy_mm_dd": d.strftime("%Y-%m-%dT00:00:00.000"), "open_interest_all": "300000"}
            for j, f in enumerate(fields):
                r[f] = str(int(60000 + 30000 * np.sin(i / 9 + j) + rng.normal(0, 4000) + (40000 if j % 2 == 0 else 0)))
            out.append(r)
        return out
    from bias.config import COT
    cot = {k: cot_rows([c["main"][0], c["main"][1], c["second"][0], c["second"][1]]) for k, c in COT.items()}
    return {"daily": daily, "intraday": intr, "hourly": hourly, "zq": zq, "cot": cot, "vol": vol, "macro": macro, "fred": fred, "events": ev, "calendar": cal}


if __name__ == "__main__":
    import logging, os
    logging.basicConfig(level=logging.INFO)
    os.environ["BIAS_DEBUG"] = "1"
    b = B.build(today=TODAY, data=fake_data())
    b["sample"] = True
    n = B.write(b)
    print("bytes", n, "errors", b["status"]["errors"])
    print(json.dumps(b["summary"], ensure_ascii=False, indent=1))
