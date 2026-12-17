"""Veri kaynakları. Her fonksiyon ya temiz veri döndürür ya da exception fırlatır;
hata yönetimi build.py'de yapılır (bir kaynak çökerse sadece ilgili bölüm boş kalır)."""
import io
import time
import logging
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

from .config import NY

log = logging.getLogger("bias.sources")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def _get(url, params=None, timeout=30, tries=3):
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers={"User-Agent": UA}, timeout=timeout)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code}: {url}")
        except requests.RequestException as e:
            last = e
        time.sleep(2 * (i + 1))
    raise last


# ---------------------------------------------------------------- Yahoo
def _clean_daily(df):
    if df is None or len(df) == 0:
        raise ValueError("boş veri")
    df = df.copy()
    idx = pd.DatetimeIndex(df.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    df.index = idx.normalize()
    df = df[[c for c in ["Open", "High", "Low", "Close"] if c in df.columns]]
    df = df.apply(pd.to_numeric, errors="coerce").dropna(subset=["Close"])
    df = df[df["Close"] > 0]
    df = df[~df.index.duplicated(keep="last")].sort_index()
    if len(df) == 0:
        raise ValueError("boş veri")
    return df


def _yahoo_chart(symbol, interval, start=None, range_=None):
    """yfinance çalışmazsa doğrudan Yahoo chart API."""
    params = {"interval": interval, "includePrePost": "true", "events": ""}
    if range_:
        params["range"] = range_
    else:
        p1 = int(pd.Timestamp(start, tz="UTC").timestamp())
        params.update(period1=p1, period2=int(time.time()) + 86400)
    r = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}", params=params)
    res = r.json()["chart"]["result"][0]
    tzname = res.get("meta", {}).get("exchangeTimezoneName", "America/New_York")
    q = res["indicators"]["quote"][0]
    idx = pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert(tzname)
    return pd.DataFrame({"Open": q["open"], "High": q["high"], "Low": q["low"], "Close": q["close"]}, index=idx)


def yahoo_daily(symbol, start="2006-01-01", min_rows=50):
    df = None
    try:
        import yfinance as yf
        df = yf.Ticker(symbol).history(start=start, interval="1d", auto_adjust=False, actions=False)
    except Exception as e:  # noqa: BLE001
        log.warning("yfinance %s: %s", symbol, e)
    if df is None or len(df) < min_rows:
        df = _yahoo_chart(symbol, "1d", start=start)
    return _clean_daily(df)


def yahoo_intraday(symbol, interval="15m", period="5d", chart_range=None):
    """Gün içi barlar, index New York saatinde (tz-aware), bar başlangıç zamanı."""
    df = None
    try:
        import yfinance as yf
        df = yf.Ticker(symbol).history(period=period, interval=interval, prepost=True,
                                       auto_adjust=False, actions=False)
    except Exception as e:  # noqa: BLE001
        log.warning("yfinance intraday %s: %s", symbol, e)
    if df is None or len(df) < 20:
        df = _yahoo_chart(symbol, interval, range_=chart_range or period)
    df = df[["Open", "High", "Low", "Close"]].apply(pd.to_numeric, errors="coerce").dropna()
    idx = pd.DatetimeIndex(df.index)
    idx = idx.tz_localize("UTC") if idx.tz is None else idx
    df.index = idx.tz_convert(NY)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    if len(df) < 10:
        raise ValueError("gün içi veri yetersiz")
    return df


def yahoo_last(symbol, start):
    """Son kapanış (ör. vadeli kontrat fiyatı)."""
    df = yahoo_daily(symbol, start=start, min_rows=3)
    return float(df["Close"].iloc[-1])


# ---------------------------------------------------------------- FRED
_FRED = {"csv_dead": False}


def _fred_api_series(series_id, api_key, start):
    r = _get("https://api.stlouisfed.org/fred/series/observations", timeout=30, tries=2, params={
        "series_id": series_id, "api_key": api_key, "file_type": "json", "observation_start": start})
    obs = r.json().get("observations", [])
    s = pd.Series(pd.to_numeric([o.get("value") for o in obs], errors="coerce"),
                  index=pd.to_datetime([o.get("date") for o in obs], errors="coerce"), name=series_id)
    s = s[s.index.notna()].dropna().sort_index()
    if s.empty:
        raise ValueError(f"FRED API {series_id}: boş")
    return s


def fred_series(series_id, start="2006-01-01", api_key=None):
    """FRED serisi. Anahtar varsa resmi API, yoksa CSV. Index = tarih, değerler float."""
    if api_key:
        try:
            return _fred_api_series(series_id, api_key, start)
        except Exception as e:  # noqa: BLE001
            log.warning("FRED API %s: %s — CSV deneniyor", series_id, e)
    if _FRED["csv_dead"]:
        raise RuntimeError("FRED CSV erişilemiyor (önceki istek zaman aşımına uğradı)")
    try:
        r = _get("https://fred.stlouisfed.org/graph/fredgraph.csv", timeout=20, tries=1,
                 params={"id": series_id, "cosd": start})
    except Exception:
        _FRED["csv_dead"] = True
        raise
    df = pd.read_csv(io.StringIO(r.text))
    if df.shape[1] < 2:
        raise ValueError(f"FRED {series_id}: beklenmeyen format")
    s = pd.Series(pd.to_numeric(df.iloc[:, 1], errors="coerce").values,
                  index=pd.to_datetime(df.iloc[:, 0], errors="coerce"), name=series_id)
    s = s[s.index.notna()].dropna().sort_index()
    if s.empty:
        raise ValueError(f"FRED {series_id}: boş")
    return s


def fred_release_dates(release_id, api_key):
    """Bir FRED yayınının geçmiş + planlanmış yayın tarihleri (YYYY-MM-DD listesi)."""
    r = _get("https://api.stlouisfed.org/fred/release/dates", params={
        "release_id": release_id, "api_key": api_key, "file_type": "json",
        "realtime_start": "1776-07-04", "realtime_end": "9999-12-31",
        "include_release_dates_with_no_data": "true", "sort_order": "asc", "limit": 10000,
    })
    dates = sorted({d["date"] for d in r.json().get("release_dates", [])})
    # Güvenlik: günlük güncellenen yayınlar olay tarihi değildir (FOMC release'i gibi).
    years = {d[:4] for d in dates if d >= "2014"}
    per_year = len([d for d in dates if d >= "2014"]) / max(len(years), 1)
    if per_year > 25:
        raise ValueError(f"release {release_id} olay takvimi değil ({per_year:.0f}/yıl)")
    return dates


# ---------------------------------------------------------------- Forex Factory
def ff_calendar(which="thisweek"):
    r = _get(f"https://nfs.faireconomy.media/ff_calendar_{which}.json", tries=2)
    data = r.json()
    if not isinstance(data, list):
        raise ValueError("takvim formatı beklenmedik")
    return data


# ---------------------------------------------------------------- CFTC COT (resmi Socrata API)
COT_DATASETS = {"tff": "gpe5-46if", "disagg": "72hh-3qpy"}


def cot_history(kind, codes, weeks=170):
    """Haftalık COT kayıtları (en yeni sonda). codes: denenecek kontrat kodları sırasıyla."""
    last = None
    for code in codes:
        try:
            r = _get(f"https://publicreporting.cftc.gov/resource/{COT_DATASETS[kind]}.json", timeout=40, tries=2,
                     params={"cftc_contract_market_code": code, "$order": "report_date_as_yyyy_mm_dd DESC",
                             "$limit": weeks})
            rows = r.json()
            if isinstance(rows, list) and len(rows) >= 20:
                return list(reversed(rows))
            last = ValueError(f"{code}: {len(rows) if isinstance(rows, list) else '?'} kayıt")
        except Exception as e:  # noqa: BLE001
            last = e
    raise last or ValueError("COT verisi yok")
