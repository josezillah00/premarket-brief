"""Hesaplamalar. Hepsi saf fonksiyon: pandas girdi -> JSON'a yazılabilir dict çıktı.

Geleceği görme (lookahead) kuralı: bir günün sinyali yalnızca o günün kapanışına kadar
bilinen veriyle hesaplanır ve ERTESİ günün getirisiyle karşılaştırılır.
"""
import math
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from .config import (EVENT_ORDER, EVENT_TYPES, FOMC_DECISIONS, MONTHS_TR, NY, NYSE_CLOSED,
                     NYSE_EARLY_CLOSE, TIER1, WEEKDAYS_TR)

SQRT252 = math.sqrt(252)


def r2(x, n=2):
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if (math.isnan(x) or math.isinf(x)) else round(x, n)


def before(obj, day):
    """Sadece `day` tarihinden ÖNCEKİ (tamamlanmış) satırlar."""
    return obj[obj.index < pd.Timestamp(day)]


def align(series, index, limit=5):
    """Seriyi verilen işlem günlerine taşı (en fazla `limit` gün ileri doldur)."""
    u = series.reindex(series.index.union(index)).sort_index().ffill(limit=limit)
    return u.reindex(index)


def pct_rank(series, value, window=252):
    s = series.dropna().iloc[-window:]
    if len(s) < 20 or value is None:
        return None
    return r2((s <= value).mean() * 100, 0)


# ================================================================ Makro tablo
def snapshot_row(key, label, s, kind="level", note=None):
    """kind: level (yüzde değişim) | rate (baz puan değişim)."""
    s = s.dropna()
    v = float(s.iloc[-1])
    row = {"key": key, "label": label, "value": r2(v, 2), "date": s.index[-1].strftime("%Y-%m-%d"),
           "kind": kind, "pct1y": pct_rank(s, v), "note": note}
    for n, name in ((1, "chg1"), (5, "chg5"), (20, "chg20")):
        if len(s) > n:
            p = float(s.iloc[-1 - n])
            row[name] = r2((v - p) * 100, 0) if kind == "rate" else r2((v / p - 1) * 100, 2)
    return row


# ================================================================ Rejim
REGIME_COMPONENTS = [
    ("trend_long", "Uzun trend", "ES 200 günlük ortalamanın üstünde mi?"),
    ("trend_mid", "Orta trend", "ES 50 günlük ortalamanın üstünde mi?"),
    ("vol_level", "VIX seviyesi", "VIX son 1 yılın medyanının altında (+) / %80 diliminin üstünde (−)"),
    ("vol_curve", "VIX vade yapısı", "VIX/VIX3M < 0,95 contango (+) / > 1,0 backwardation (−)"),
    ("dollar", "Dolar (DXY)", "20 günde %1'den fazla düşüş (+) / yükseliş (−)"),
    ("rates", "10Y faiz şoku", "20 günde 30 bp'den fazla yükseliş (−)"),
]


def regime_frame(es, vix, vix3m, dxy, y10):
    """Her işlem günü için bileşenler ve skor. es = ES günlük kapanış serisi."""
    idx = es.index
    X = pd.DataFrame(index=idx)
    X["es"] = es
    X["vix"] = align(vix, idx) if vix is not None else np.nan
    X["vix3m"] = align(vix3m, idx) if vix3m is not None else np.nan
    X["dxy"] = align(dxy, idx) if dxy is not None else np.nan
    X["y10"] = align(y10, idx) if y10 is not None else np.nan

    def sig(cond_pos, cond_neg, valid):
        out = pd.Series(0.0, index=idx)
        out[cond_pos] = 1.0
        out[cond_neg] = -1.0
        out[~valid] = np.nan
        return out

    sma50, sma200 = X.es.rolling(50).mean(), X.es.rolling(200).mean()
    C = pd.DataFrame(index=idx)
    C["trend_long"] = sig(X.es > sma200, X.es <= sma200, sma200.notna())
    C["trend_mid"] = sig(X.es > sma50, X.es <= sma50, sma50.notna())
    med = X.vix.rolling(252, min_periods=200).median()
    p80 = X.vix.rolling(252, min_periods=200).quantile(0.8)
    C["vol_level"] = sig(X.vix < med, X.vix > p80, med.notna() & X.vix.notna())
    ratio = X.vix / X.vix3m
    C["vol_curve"] = sig(ratio < 0.95, ratio > 1.0, ratio.notna())
    d20 = X.dxy.pct_change(20, fill_method=None)
    C["dollar"] = sig(d20 < -0.01, d20 > 0.01, d20.notna())
    y20 = X.y10.diff(20)
    C["rates"] = sig(pd.Series(False, index=idx), y20 > 0.30, y20.notna())
    raw = {"es": X.es, "sma50": sma50, "sma200": sma200, "vix": X.vix, "vix_med": med, "vix_p80": p80,
           "ratio": ratio, "dxy20": d20, "y10_20": y20}
    return C, raw


def regime_label(score, n):
    if n == 0 or score is None:
        return None
    r = score / n
    return "Risk-On" if r >= 0.5 else ("Risk-Off" if r <= -0.3 else "Nötr")


def _fwd(close, base_idx, days):
    f = close.shift(-days) / close - 1
    return f.reindex(base_idx)


def _cond_stats(ret, mask, base):
    r = ret[mask].dropna()
    n = len(r)
    if n < 15:
        return {"n": n}
    b = base.dropna()
    p0 = (b > 0).mean()
    p = (r > 0).mean()
    z = (p - p0) / math.sqrt(p0 * (1 - p0) / n) if 0 < p0 < 1 else 0
    t = (r.mean() - b.mean()) / (r.std(ddof=1) / math.sqrt(n)) if r.std(ddof=1) > 0 else 0
    return {"n": n, "up": r2(p * 100, 1), "mean": r2(r.mean() * 100, 3), "median": r2(r.median() * 100, 3),
            "absmean": r2(r.abs().mean() * 100, 2), "z_up": r2(z, 2), "t_mean": r2(t, 2),
            "significant": bool(abs(z) >= 2 or abs(t) >= 2)}


def regime_section(C, raw, closes, today, since):
    done = before(C, today)
    last_day = done.index[-1]
    row = done.loc[last_day]
    comps = []
    for key, name, rule in REGIME_COMPONENTS:
        v = row[key]
        comps.append({"key": key, "name": name, "rule": rule,
                      "signal": None if pd.isna(v) else int(v)})
    rw = {k: (None if pd.isna(v.get(last_day, np.nan)) else float(v.get(last_day))) for k, v in raw.items()}
    details = {
        "trend_long": f"ES {rw['es']:.0f} / SMA200 {rw['sma200']:.0f}" if rw["sma200"] else None,
        "trend_mid": f"ES {rw['es']:.0f} / SMA50 {rw['sma50']:.0f}" if rw["sma50"] else None,
        "vol_level": (f"VIX {rw['vix']:.1f} (medyan {rw['vix_med']:.1f}, %80 {rw['vix_p80']:.1f})"
                      if rw["vix"] and rw["vix_med"] else None),
        "vol_curve": f"VIX/VIX3M {rw['ratio']:.3f}" if rw["ratio"] else None,
        "dollar": f"DXY 20g {rw['dxy20'] * 100:+.2f}%" if rw["dxy20"] is not None else None,
        "rates": f"10Y 20g {rw['y10_20'] * 100:+.0f} bp" if rw["y10_20"] is not None else None,
    }
    for c in comps:
        c["detail"] = details.get(c["key"])
    valid = [c["signal"] for c in comps if c["signal"] is not None]
    score = int(sum(valid)) if valid else None
    label = regime_label(score, len(valid))

    # Geçmiş: bugün mevcut olan bileşenlerle aynı skor, ertesi gün / 5 gün getiri
    cols = [c["key"] for c in comps if c["signal"] is not None]
    H = done.loc[done.index >= pd.Timestamp(since), cols].dropna()
    hist_labels = H.sum(axis=1).apply(lambda s: regime_label(s, len(cols)))
    history = {}
    for inst, close in closes.items():
        if close is None:
            continue
        f1, f5 = _fwd(close, H.index, 1), _fwd(close, H.index, 5)
        history[inst] = {
            "all": {"d1": _cond_stats(f1, f1.notna(), f1), "d5": _cond_stats(f5, f5.notna(), f5)},
            **{lab: {"d1": _cond_stats(f1, hist_labels == lab, f1), "d5": _cond_stats(f5, hist_labels == lab, f5)}
               for lab in ("Risk-On", "Nötr", "Risk-Off")},
        }
    dist = hist_labels.value_counts().to_dict()
    # Son 60 günün skor geçmişi (grafik için)
    last = done.dropna(how="all").iloc[-60:]
    trail = [{"d": d.strftime("%Y-%m-%d"), "s": int(r.dropna().sum()), "n": int(r.notna().sum())}
             for d, r in last.iterrows()]
    return {"asof": last_day.strftime("%Y-%m-%d"), "score": score, "max": len(valid), "label": label,
            "components": comps, "history": history, "distribution": {k: int(v) for k, v in dist.items()},
            "since": since, "trail": trail}


# ================================================================ Beklenen hareket
def expected_move(df, iv, today, cfg, intraday=None):
    done = before(df, today)
    c = done["Close"]
    ref, ref_date = float(c.iloc[-1]), c.index[-1]
    ivd = before(iv.dropna(), today)
    iv_now, iv_date = float(ivd.iloc[-1]), ivd.index[-1]
    sig = iv_now / 100 / SQRT252
    dec = cfg["decimals"]

    def lv(base):
        return [{"k": k, "up": r2(base * (1 + k * sig), dec), "dn": r2(base * (1 - k * sig), dec)}
                for k in (0.5, 1.0, 1.5, 2.0)]

    out = {"ref": r2(ref, dec), "ref_date": ref_date.strftime("%Y-%m-%d"), "iv": r2(iv_now, 2),
           "iv_date": iv_date.strftime("%Y-%m-%d"), "iv_name": cfg["vol_name"],
           "sigma_pct": r2(sig * 100, 3), "sigma_pts": r2(ref * sig, dec), "levels": lv(ref)}

    if intraday is not None and len(intraday):
        tday = intraday[intraday.index.date == today]
        mid = tday[(tday.index.hour == 0) & (tday.index.minute == 0)]
        if len(mid):
            mo = float(mid["Open"].iloc[0])
            out["midnight_open"] = r2(mo, dec)
            out["levels_midnight"] = lv(mo)
        out["last"] = r2(float(intraday["Close"].iloc[-1]), dec)
        out["last_time"] = intraday.index[-1].strftime("%Y-%m-%d %H:%M")
        out["move_sigma"] = r2((out["last"] / ref - 1) / sig, 2) if sig else None

    # Kalibrasyon (son 5 yıl): implied 1σ gerçekte ne kadar tutuyor?
    ret = c.pct_change(fill_method=None)
    s_prev = align(iv.dropna(), c.index).shift(1) / 100 / SQRT252
    rng = (done["High"] - done["Low"]) / c.shift(1)
    w = c.index >= (ref_date - pd.DateOffset(years=5))
    m = w & ret.notna() & s_prev.notna() & (s_prev > 0)
    if m.sum() > 100:
        z = (ret[m].abs() / s_prev[m])
        rz = (rng[m] / s_prev[m]).replace([np.inf, -np.inf], np.nan).dropna()
        out["calib"] = {"n": int(m.sum()), "within1": r2((z <= 1).mean() * 100, 1),
                        "within2": r2((z <= 2).mean() * 100, 1), "range_sigma_mean": r2(rz.mean(), 2),
                        "range_sigma_median": r2(rz.median(), 2),
                        "range_sigma_p80": r2(rz.quantile(0.8), 2)}
    # Gerçekleşen volatilite vs implied
    rv20 = ret.iloc[-20:].std(ddof=1) * SQRT252 * 100
    tr = pd.concat([done["High"] - done["Low"], (done["High"] - c.shift(1)).abs(),
                    (done["Low"] - c.shift(1)).abs()], axis=1).max(axis=1)
    atr14 = tr.iloc[-14:].mean()
    out["rv20"] = r2(rv20, 2)
    out["iv_rv"] = r2(iv_now / rv20, 2) if rv20 else None
    out["atr14"] = r2(atr14, dec)
    out["atr14_pct"] = r2(atr14 / ref * 100, 2)
    out["yday_range_sigma"] = r2(((done["High"].iloc[-1] - done["Low"].iloc[-1]) / c.iloc[-2]) / s_prev.iloc[-1], 2) \
        if len(c) > 2 and s_prev.notna().iloc[-1] else None
    return out


# ================================================================ ICT seviyeleri
def key_levels(intraday, daily, today, cfg):
    dec = cfg["decimals"]
    out = {}
    if intraday is not None and len(intraday):
        x = intraday
        # CME seansı: 18:00'de başlar -> +6 saat kaydırınca seans tarihi çıkar
        sess = (x.index + pd.Timedelta(hours=6)).date
        cur = today
        prev_sessions = sorted({s for s in sess if s < cur})
        if prev_sessions:
            p = x[sess == prev_sessions[-1]]
            out["pdh"], out["pdl"] = r2(p["High"].max(), dec), r2(p["Low"].min(), dec)
            out["prev_session"] = prev_sessions[-1].isoformat()
        cs = x[sess == cur]
        if len(cs):
            def window(h0, h1, d):
                w = cs[(cs.index.date == d) & (cs.index.hour >= h0) & (cs.index.hour < h1)]
                return (r2(w["High"].max(), dec), r2(w["Low"].min(), dec)) if len(w) else (None, None)
            yday = today - timedelta(days=1)
            # Asya: 20:00-24:00 (önceki takvim günü), Londra: 02:00-05:00
            asia = cs[((cs.index.date == yday) & (cs.index.hour >= 20))]
            if len(asia):
                out["asia_high"], out["asia_low"] = r2(asia["High"].max(), dec), r2(asia["Low"].min(), dec)
            out["london_high"], out["london_low"] = window(2, 5, today)
            mo = cs[(cs.index.date == today) & (cs.index.hour == 0) & (cs.index.minute == 0)]
            if len(mo):
                out["midnight_open"] = r2(mo["Open"].iloc[0], dec)
            so = cs.iloc[0]
            out["session_open"] = r2(so["Open"], dec)
            out["session_high"], out["session_low"] = r2(cs["High"].max(), dec), r2(cs["Low"].min(), dec)
            o830 = cs[(cs.index.date == today) & (cs.index.hour == 8) & (cs.index.minute == 30)]
            if len(o830):
                out["open_0830"] = r2(o830["Open"].iloc[0], dec)
    if daily is not None and len(daily):
        d = before(daily, today)
        wk = d.resample("W-FRI").agg({"High": "max", "Low": "min", "Close": "last"}).dropna()
        # Bu haftanın Cuma'sı
        this_fri = pd.Timestamp(today + timedelta(days=(4 - today.weekday()) % 7))
        prev = wk[wk.index < this_fri]
        if len(prev):
            out["pwh"], out["pwl"] = r2(prev["High"].iloc[-1], dec), r2(prev["Low"].iloc[-1], dec)
        mth = d.resample("ME").agg({"High": "max", "Low": "min"}).dropna()
        pm = mth[mth.index < pd.Timestamp(today.replace(day=1))]
        if len(pm):
            out["pmh"], out["pml"] = r2(pm["High"].iloc[-1], dec), r2(pm["Low"].iloc[-1], dec)
    return out


# ================================================================ Sezonsallık
def seasonality(df, today, years):
    c = before(df, today)["Close"]
    c = c[c.index.year >= today.year - years - 1]
    out = {}
    m = c.resample("ME").last()
    mret = m.pct_change(fill_method=None).dropna()
    cur = mret[(mret.index.month == today.month) & (mret.index.year < today.year)]
    cur = cur[cur.index.year >= today.year - years]
    if len(cur) >= 5:
        out["month"] = {"name": MONTHS_TR[today.month - 1], "n": len(cur), "mean": r2(cur.mean() * 100, 2),
                        "median": r2(cur.median() * 100, 2), "up": r2((cur > 0).mean() * 100, 0),
                        "years": [{"y": int(i.year), "r": r2(v * 100, 2)} for i, v in cur.items()][::-1]}
        allm = mret[(mret.index.year >= today.year - years) & (mret.index.year < today.year)]
        out["month"]["all_mean"] = r2(allm.mean() * 100, 2)
        out["month"]["all_up"] = r2((allm > 0).mean() * 100, 0)
    # Ay içindeki ilerleme
    mtd = c[(c.index.year == today.year) & (c.index.month == today.month)]
    prev_m = c[c.index < pd.Timestamp(today.replace(day=1))]
    if len(mtd) and len(prev_m):
        out["mtd"] = r2((mtd.iloc[-1] / prev_m.iloc[-1] - 1) * 100, 2)

    # Haftanın günü (son 10 yıl, close-to-close)
    d = c.pct_change(fill_method=None)
    d = d[d.index.year >= today.year - 10].dropna()
    wd = d[d.index.weekday == today.weekday()]
    if len(wd) > 50:
        out["weekday"] = {"name": WEEKDAYS_TR[today.weekday()], "n": len(wd), "mean": r2(wd.mean() * 100, 3),
                          "up": r2((wd > 0).mean() * 100, 1), "absmean": r2(wd.abs().mean() * 100, 2),
                          "all_up": r2((d > 0).mean() * 100, 1), "all_absmean": r2(d.abs().mean() * 100, 2)}

    # Yıllık sezonsal eğri: her yıl, önceki yıl sonuna göre kümülatif % (işlem günü sırasıyla)
    paths = []
    for y in range(today.year - years, today.year):
        prev = c[c.index.year == y - 1]
        cy = c[c.index.year == y]
        if len(prev) and len(cy) > 240:
            paths.append(((cy / prev.iloc[-1] - 1) * 100).to_numpy()[:252])
    if len(paths) >= 5:
        L = min(len(p) for p in paths)
        avg = np.mean([p[:L] for p in paths], axis=0)
        prev = c[c.index.year == today.year - 1]
        cy = c[c.index.year == today.year]
        cur_path = ((cy / prev.iloc[-1] - 1) * 100).to_numpy() if len(prev) and len(cy) else np.array([])
        pos = len(cur_path)
        out["curve"] = {"years": len(paths), "avg": [r2(v, 2) for v in avg],
                        "current": [r2(v, 2) for v in cur_path], "pos": pos,
                        "rest_of_year": r2(avg[-1] - avg[min(pos, L) - 1], 2) if pos else None}
    # Önümüzdeki 5 ve 20 işlem günü: geçmiş yıllarda aynı takvim gününden itibaren (yıl sınırını aşabilir)
    fw = {}
    arr = c.to_numpy()
    for h in (5, 20):
        vals = []
        for y in range(today.year - years, today.year):
            try:
                anchor = pd.Timestamp(date(y, today.month, min(today.day, 28 if today.month == 2 else today.day)))
            except ValueError:
                continue
            i = c.index.searchsorted(anchor, side="left") - 1  # bugünden önceki son kapanış
            if 0 <= i and i + h < len(arr):
                vals.append((arr[i + h] / arr[i] - 1) * 100)
        if len(vals) >= 5:
            vals = np.array(vals)
            fw[str(h)] = {"mean": r2(vals.mean(), 2), "median": r2(np.median(vals), 2),
                          "up": r2((vals > 0).mean() * 100, 0), "n": len(vals)}
    out["forward"] = fw
    return out


# ================================================================ Olay istatistikleri
def event_study(df, dates, since):
    """dates: olay günleri (YYYY-MM-DD). Olay günü vs diğer günler."""
    c = df["Close"]
    ret = c.pct_change(fill_method=None)
    rng = (df["High"] - df["Low"]) / c.shift(1)
    idx = c.index[c.index >= pd.Timestamp(since)]
    ev = pd.DatetimeIndex(sorted({pd.Timestamp(d) for d in dates})).intersection(idx)
    if len(ev) < 8:
        return {"n": len(ev)}
    other = idx.difference(ev)
    r_e, r_o = ret.reindex(ev).dropna(), ret.reindex(other).dropna()
    g_e, g_o = rng.reindex(ev).dropna(), rng.reindex(other).dropna()
    big = r_e.abs() > 2 * r_o.abs().mean()
    return {"n": len(r_e), "absmean": r2(r_e.abs().mean() * 100, 2), "base_absmean": r2(r_o.abs().mean() * 100, 2),
            "ratio": r2(r_e.abs().mean() / r_o.abs().mean(), 2), "range": r2(g_e.mean() * 100, 2),
            "base_range": r2(g_o.mean() * 100, 2), "up": r2((r_e > 0).mean() * 100, 0),
            "big_share": r2(big.mean() * 100, 0), "max_abs": r2(r_e.abs().max() * 100, 2),
            "last": [{"d": d.strftime("%Y-%m-%d"), "r": r2(ret.get(d) * 100, 2)} for d in ev[-6:][::-1]
                     if pd.notna(ret.get(d))]}


# ================================================================ Takvim
def classify(title):
    t = (title or "").lower()
    if "minutes" in t:
        return None
    for k in EVENT_ORDER:
        if any(m in t for m in EVENT_TYPES[k]["match"]):
            return k
    return None


def parse_calendar(raw):
    rows = []
    for e in raw:
        if (e.get("country") or "").upper() != "USD":
            continue
        imp = (e.get("impact") or "").strip()
        if imp not in ("High", "Holiday"):
            continue
        try:
            dt = datetime.fromisoformat(e["date"]).astimezone(NY)
        except (KeyError, ValueError):
            continue
        allday = imp == "Holiday" or (dt.hour == 0 and dt.minute == 0)
        rows.append({"title": e.get("title", ""), "impact": imp, "date": dt.date().isoformat(),
                     "time": None if allday else dt.strftime("%H:%M"), "ts": dt.isoformat(),
                     "forecast": e.get("forecast") or None, "previous": e.get("previous") or None,
                     "kind": None if imp == "Holiday" else classify(e.get("title"))})
    rows.sort(key=lambda r: (r["date"], r["time"] or "00:00", r["title"]))
    return rows


def market_status(day):
    k = day.isoformat()
    if day.weekday() >= 5:
        return {"status": "weekend", "text": "Hafta sonu — piyasalar kapalı"}
    if k in NYSE_CLOSED:
        return {"status": "closed", "text": f"ABD borsaları KAPALI — {NYSE_CLOSED[k]} (futures saatleri kısaltılmış olabilir)"}
    if k in NYSE_EARLY_CLOSE:
        return {"status": "early", "text": f"Erken kapanış 13:00 NY — {NYSE_EARLY_CLOSE[k]}"}
    return {"status": "open", "text": "Normal işlem günü"}


def day_intensity(today_rows, status):
    kinds = {r["kind"] for r in today_rows if r["kind"]}
    highs = [r for r in today_rows if r["impact"] == "High"]
    if status["status"] in ("closed", "weekend"):
        return {"level": 0, "label": "Tatil / kapalı"}
    if "FOMC" in kinds:
        return {"level": 3, "label": "Çok yüksek — FOMC günü"}
    if kinds & TIER1:
        return {"level": 3, "label": "Yüksek — " + ", ".join(sorted(kinds & TIER1)) + " günü"}
    if highs:
        return {"level": 2, "label": "Orta — kırmızı haber var"}
    return {"level": 1, "label": "Sakin — kırmızı haber yok"}


def next_fomc(today):
    for d, sep in sorted(FOMC_DECISIONS.items()):
        dd = date.fromisoformat(d)
        if dd >= today:
            return {"date": d, "sep": sep, "days": (dd - today).days}
    return None


def fed_section(fred, today):
    def last(sid):
        s = fred.get(sid)
        if s is None or s.empty:
            return None, None
        s = before(s, today + timedelta(days=1))
        return (float(s.iloc[-1]), s.index[-1].strftime("%Y-%m-%d")) if len(s) else (None, None)

    up, up_d = last("DFEDTARU")
    lo, _ = last("DFEDTARL")
    effr, effr_d = last("EFFR")
    tb3, tb3_d = last("DTB3")
    y2, y2_d = last("DGS2")
    out = {"upper": r2(up), "lower": r2(lo), "effr": r2(effr), "effr_date": effr_d, "tbill3m": r2(tb3),
           "tbill_date": tb3_d, "y2": r2(y2), "y2_date": y2_d, "next": next_fomc(today)}
    if effr is not None and tb3 is not None:
        sp = (tb3 - effr) * 100
        out["spread3m_bp"] = r2(sp, 0)
        out["read3m"] = ("Kısa vade indirim fiyatlıyor" if sp < -15 else
                         "Kısa vade artırım fiyatlıyor" if sp > 15 else "Kısa vadede değişiklik beklentisi zayıf")
    if effr is not None and y2 is not None:
        sp2 = (y2 - effr) * 100
        out["spread2y_bp"] = r2(sp2, 0)
        out["cuts_2y"] = r2(-sp2 / 25, 1)
        out["read2y"] = ("2 yıllık ufukta indirim yönlü" if sp2 < -25 else
                         "2 yıllık ufukta artırım yönlü" if sp2 > 25 else "2 yıllık ufukta yatay")
    return out


# ================================================================ Haber anı tepkisi (saatlik veri)
def event_reaction(h, dates, hhmm, today, window_h=2):
    """Olay saatini içeren bardan başlayarak `window_h` saatlik pencerede hareket + gün sonuna devam.
    h: saatlik barlar (NY saatinde, bar başlangıç zamanı). Aynı saat penceresi olay olmayan günlerde baz alınır."""
    h = h[h.index.date < today]
    if len(h) < 200:
        return {"n": 0}
    hh, mm = (int(x) for x in hhmm.split(":"))
    ev = set(dates)
    rows = []
    for d, g in h.groupby(h.index.date):
        if d.weekday() >= 5:
            continue
        T = pd.Timestamp(datetime(d.year, d.month, d.day, hh, mm), tz=NY)
        starts = g.index
        k = starts.searchsorted(T, side="right") - 1
        if k < 0 or (T - starts[k]) >= pd.Timedelta(hours=1):
            continue
        b0 = starts[k]
        w = g[(starts >= b0) & (starts < b0 + pd.Timedelta(hours=window_h))]
        if len(w) < window_h:
            continue
        pre, post = float(g["Open"].iloc[k]), float(w["Close"].iloc[-1])
        wend = b0 + pd.Timedelta(hours=window_h)
        rest = g[(starts >= wend) & (starts.hour < 17)]
        eod = float(rest["Close"].iloc[-1]) if len(rest) else None
        rows.append({"ev": d.isoformat() in ev, "move": post / pre - 1,
                     "rng": (float(w["High"].max()) - float(w["Low"].min())) / pre,
                     "after": (eod / post - 1) if eod else None})
    if not rows:
        return {"n": 0}
    df = pd.DataFrame(rows)
    E, B = df[df.ev], df[~df.ev]
    if len(E) < 5 or len(B) < 30:
        return {"n": int(len(E))}
    cont = E.dropna(subset=["after"])
    cont = cont[(cont.move != 0) & (cont.after != 0)]
    return {"n": int(len(E)), "window_h": window_h, "from": min(h.index.date).isoformat(),
            "absmean": r2(E.move.abs().mean() * 100, 2), "base_absmean": r2(B.move.abs().mean() * 100, 2),
            "ratio": r2(E.move.abs().mean() / B.move.abs().mean(), 2),
            "range": r2(E.rng.mean() * 100, 2), "base_range": r2(B.rng.mean() * 100, 2),
            "up": r2((E.move > 0).mean() * 100, 0),
            "continue": r2((np.sign(cont.move) == np.sign(cont.after)).mean() * 100, 0) if len(cont) >= 5 else None,
            "n_cont": int(len(cont))}


# ================================================================ Fed funds futures (FedWatch yöntemi)
def _next_month(y, m):
    return (y + 1, 1) if m == 12 else (y, m + 1)


def fed_futures(prices, effr, today, n_meetings=4):
    """prices: {(yıl, ay): kontrat fiyatı}. FedWatch mantığı: ay ortalaması = 100 − fiyat;
    toplantı ayında, karar sonrası oranı ay ortalamasından ayrıştır. Karar ayın sonuna yakınsa
    (sonrasında <7 gün) bir sonraki ayın kontratı kullanılır."""
    import calendar
    out, pre = [], effr
    for ds, sep in sorted(FOMC_DECISIONS.items()):
        d = date.fromisoformat(ds)
        if d < today:
            continue
        if len(out) >= n_meetings:
            break
        e = d + timedelta(days=1)  # yeni oran ertesi gün geçerli
        n = calendar.monthrange(d.year, d.month)[1]
        days_after = n - e.day + 1 if e.month == d.month else 0
        if days_after < 7:
            p = prices.get(_next_month(d.year, d.month))
            if p is None:
                break
            post = 100 - p
        else:
            p = prices.get((d.year, d.month))
            if p is None:
                break
            avg, d1 = 100 - p, e.day - 1
            post = (avg * n - pre * d1) / (n - d1)
        chg = (post - pre) * 100
        steps = chg / 25
        if abs(steps) < 0.1:
            txt = "Değişiklik beklenmiyor"
        elif abs(steps) < 1:
            txt = f"%{abs(steps) * 100:.0f} olasılıkla 25 bp {'indirim' if steps < 0 else 'artırım'}"
        else:
            extra = abs(steps) - 1
            txt = (f"25 bp {'indirim' if steps < 0 else 'artırım'} fiyatlı"
                   + (f", %{extra * 100:.0f} olasılıkla 50 bp" if extra >= 0.1 else ""))
        out.append({"date": ds, "sep": sep, "rate": r2(post, 3), "chg_bp": r2(chg, 1),
                    "cum_bp": r2((post - effr) * 100, 1), "text": txt})
        pre = post
    return out


# ================================================================ COT (kurumsal pozisyonlar)
def _verdict_word(v):
    return {1: "Bullish", -1: "Bearish", 0: "Nötr"}.get(v, "—")


def cot_section(rows, cfg, inst_name):
    """rows: haftalık COT kayıtları (eski → yeni). Ana grup için net pozisyon, 3 yıllık COT endeksi (0-100),
    1 ve 4 haftalık değişim; basit karar ve Türkçe açıklama."""
    def num(r, k):
        try:
            return float(r.get(k) or 0)
        except (TypeError, ValueError):
            return 0.0

    dates = [r["report_date_as_yyyy_mm_dd"][:10] for r in rows]
    oi = np.array([num(r, "open_interest_all") for r in rows])

    def group(fields):
        lk, sk, name = fields
        net = np.array([num(r, lk) - num(r, sk) for r in rows])
        w = net[-156:]
        lo, hi = w.min(), w.max()
        idx = (net[-1] - lo) / (hi - lo) * 100 if hi > lo else 50.0
        return {"name": name, "long": int(num(rows[-1], lk)), "short": int(num(rows[-1], sk)),
                "net": int(net[-1]), "net_pct_oi": r2(net[-1] / oi[-1] * 100, 1) if oi[-1] else None,
                "chg1": int(net[-1] - net[-2]) if len(net) > 1 else None,
                "chg4": int(net[-1] - net[-5]) if len(net) > 4 else None,
                "index": r2(idx, 0), "trail": [int(x) for x in net[-26:]]}

    main, second = group(cfg["main"]), group(cfg["second"])
    i, c4 = main["index"], main["chg4"] or 0
    v = 1 if (i >= 60 and c4 > 0) else -1 if (i <= 40 and c4 < 0) else 0
    side = "net uzun (alıcı)" if main["net"] > 0 else "net kısa (satıcı)"
    trend = "artırıyor" if c4 > 0 else "azaltıyor" if c4 < 0 else "değiştirmiyor"
    lvl = ("son 3 yılın en yüksek bölgesinde" if i >= 80 else "ortalamanın üstünde" if i >= 60 else
           "son 3 yılın en düşük bölgesinde" if i <= 20 else "ortalamanın altında" if i <= 40 else "orta seviyede")
    text = (f"{main['name']} {inst_name} için {side}. Pozisyonları {lvl} (endeks {i:.0f}/100) "
            f"ve son 4 haftada {'pozisyonu ' if c4 else ''}{trend}.")
    warn = None
    if i >= 90:
        warn = "Aşırı kalabalık uzun pozisyon: tarihsel olarak burada yeni alıcı azalır, ters dönüş riski artar."
    elif i <= 10:
        warn = "Aşırı kısa pozisyon: kısa kapatma (short squeeze) kaynaklı sert yükseliş riski artar."
    return {"date": dates[-1], "dates": dates[-26:], "verdict": v, "verdict_word": _verdict_word(v), "text": text,
            "warn": warn, "main": main, "second": second, "oi": int(oi[-1])}


# ================================================================ Fed: basit karar
def fed_verdict(fed, y2_series, today):
    """Şahin (faiz artışı yönlü) = hisse ve altın için Bearish; güvercin = Bullish."""
    lvl, src = None, None
    fut = fed.get("futures") or []
    if fut:
        horizon = [m for m in fut if (date.fromisoformat(m["date"]) - today).days <= 190]
        if horizon:
            lvl, src = horizon[-1]["cum_bp"], f"futures, {len(horizon)} toplantı"
    if lvl is None and fed.get("spread2y_bp") is not None:
        lvl, src = fed["spread2y_bp"] / 2, "2Y faiz farkı"
    shift = None
    if y2_series is not None and len(y2_series.dropna()) > 6:
        s = before(y2_series.dropna(), today + timedelta(days=1))
        shift = r2((float(s.iloc[-1]) - float(s.iloc[-6])) * 100, 0)
    if lvl is None:
        return None
    a = 1 if lvl > 15 else -1 if lvl < -15 else 0
    b = 0 if shift is None else (1 if shift > 10 else -1 if shift < -10 else 0)
    hawk = a + b
    tone = "Şahin" if hawk >= 1 else "Güvercin" if hawk <= -1 else "Nötr"
    v = -1 if hawk >= 1 else 1 if hawk <= -1 else 0
    move = ("faiz artışı" if lvl > 0 else "faiz indirimi")
    t1 = (f"Piyasa önümüzdeki ~6 ayda {abs(lvl):.0f} bp {move} fiyatlıyor" if abs(lvl) >= 5
          else "Piyasa yakın vadede faiz değişikliği beklemiyor")
    t2 = ("" if shift is None or abs(shift) <= 10 else
          f"; son 1 haftada 2Y faiz {shift:+.0f} bp ile {'daha şahin' if shift > 0 else 'daha güvercin'} hale geldi")
    eff = {-1: "hisseler ve altın için baskı (Bearish)", 1: "hisseler ve altın için destek (Bullish)",
           0: "belirgin bir baskı ya da destek yok"}[v]
    return {"tone": tone, "verdict": v, "verdict_word": _verdict_word(v), "level_bp": r2(lvl, 0),
            "shift_bp": shift, "source": src, "text": f"{t1}{t2}. Fed tonu: {tone} → {eff}."}


# ================================================================ Sezonsallık: ileri bakış + ısı haritası
def seasonal_fan(df, today, years, horizon=30):
    c = before(df, today)["Close"]
    arr, paths = c.to_numpy(), []
    for y in range(today.year - years, today.year):
        try:
            anchor = pd.Timestamp(date(y, today.month, min(today.day, 28 if today.month == 2 else today.day)))
        except ValueError:
            continue
        i = c.index.searchsorted(anchor, side="left") - 1
        if 0 <= i and i + horizon < len(arr):
            paths.append((arr[i:i + horizon + 1] / arr[i] - 1) * 100)
    if len(paths) < 5:
        return None
    P = np.vstack(paths)
    return {"n": len(paths), "horizon": horizon, "avg": [r2(v, 2) for v in P.mean(0)],
            "p25": [r2(v, 2) for v in np.percentile(P, 25, axis=0)],
            "p75": [r2(v, 2) for v in np.percentile(P, 75, axis=0)]}


def seasonal_heat(df, today, years):
    c = before(df, today)["Close"]
    m = c.resample("ME").last()
    ret = m.pct_change(fill_method=None) * 100
    rows = []
    for y in range(today.year, today.year - years - 1, -1):
        r = []
        for mo in range(1, 13):
            k = ret[(ret.index.year == y) & (ret.index.month == mo)]
            ok = len(k) and not (y == today.year and mo > today.month)
            r.append(r2(k.iloc[0], 1) if ok and pd.notna(k.iloc[0]) else None)
        if any(v is not None for v in r):
            rows.append({"y": y, "r": r})
    full = [x for x in rows if x["y"] < today.year]
    avg = []
    for mo in range(12):
        vals = [x["r"][mo] for x in full if x["r"][mo] is not None]
        avg.append({"mean": r2(np.mean(vals), 2) if vals else None,
                    "up": r2(np.mean([v > 0 for v in vals]) * 100, 0) if vals else None})
    return {"rows": rows, "avg": avg, "month": today.month}


def seasonal_verdict(fw):
    f = (fw or {}).get("20")
    if not f:
        return 0, None
    v = 1 if (f["up"] >= 65 and f["mean"] > 0) else -1 if (f["up"] <= 35 and f["mean"] < 0) else 0
    return v, f"Son {f['n']} yılda sonraki 20 işlem günü: ort. {f['mean']:+.2f}%, {f['up']:.0f}% yükseliş"
