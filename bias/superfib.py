"""NQ SuperFib haritası (nq-superfib-levels.vercel.app ile aynı yöntem).

Her tamamlanmış günlük / haftalık / aylık bar 48 Fib seviyesi yansıtır:
  aralığın %50'si, high'ın 0.5×–6× üstü ve low'un 0.25×–6× altı (çeyrek adımlarla).
Pencereler: günlük 30/60/90 gün, haftalık 1/2/3 yıl, aylık 4/5/6 yıl. Kısa pencerelerdeki bar
3 kata kadar sayılır (yeni barlar daha ağır).
Her fiyatta ±%0.15 içindeki seviyeler (yakın olan daha çok) zaman dilimine göre ayrı sayılır,
o zaman diliminin ±%10 bant ortalamasıyla z-skoru alınır.
Güç = 3·max(zAylık,0) + 2·max(zHaftalık,0) + 1·max(zGünlük,0). Bölgeler = en az %0.30 aralıklı tepe noktaları.
Yalnızca tamamlanmış barlar kullanılır.
"""
import numpy as np
import pandas as pd

WEIGHTS = {"M": 3.0, "W": 2.0, "D": 1.0}
BAND_PCT = 10.0
TOL_PCT = 0.15
SEP_PCT = 0.30
TICK = 0.25
CHIP_Z = 1.0          # "dolu çip": o zaman dilimi kendi ortalamasının belirgin üstünde
MAX_ZONES = 30

ABOVE = np.arange(0.5, 6.0001, 0.25)   # high + k·aralık
BELOW = np.arange(0.25, 6.0001, 0.25)  # low − k·aralık
MONTHS_TR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def _resample(df, rule):
    g = df.resample(rule)
    out = pd.DataFrame({"Open": g["Open"].first(), "High": g["High"].max(), "Low": g["Low"].min(),
                        "Close": g["Close"].last(), "first": g["Close"].apply(lambda s: s.index.min())})
    return out.dropna(subset=["Close"])


def completed_bars(daily, as_of):
    """as_of (dahil) tarihine kadar kapanmış günlük/haftalık/aylık barlar."""
    d = daily[daily.index <= pd.Timestamp(as_of)][["Open", "High", "Low", "Close"]].dropna()
    # Yahoo, pazar akşamı açılan (henüz bitmemiş) seansı hafta sonu tarihiyle verebiliyor → at
    d = d[d.index.dayofweek < 5]
    as_of = d.index[-1]
    nxt = as_of + pd.offsets.BDay(1)
    # Hafta/ay, son günlük bar o dönemin son işlem günü değilse henüz kapanmamıştır → at
    w = _resample(d, "W-FRI")
    if nxt.to_period("W-FRI") == as_of.to_period("W-FRI"):
        w = w.iloc[:-1]
    m = _resample(d, "ME")
    if nxt.month == as_of.month:
        m = m.iloc[:-1]
    return d, w, m


def _mult(age_days, w1, w2, w3):
    return 3 if age_days <= w1 else 2 if age_days <= w2 else 1 if age_days <= w3 else 0


def _label(tf, ts):
    if tf == "M":
        return f"{MONTHS_TR[ts.month - 1]} {ts.year}"
    if tf == "W":
        return f"{ts.day:02d} {MONTHS_TR[ts.month - 1]} {ts.year} haftası"
    return f"{ts.day:02d} {MONTHS_TR[ts.month - 1]} {ts.year}"


def project(bars, tf, as_of):
    """(fiyat, ağırlık, bar_id, oran_metni) dizileri."""
    px, wt, bid, txt, labels = [], [], [], [], []
    for i, (ts, r) in enumerate(bars.iterrows()):
        if tf == "D":
            age = (as_of - ts).days
            mul = _mult(age, 30, 60, 90)
        elif tf == "W":
            age = (as_of - ts).days
            mul = _mult(age, 365, 730, 1095)
        else:
            age = (as_of - ts).days
            mul = _mult(age, 4 * 365 + 31, 5 * 365 + 31, 6 * 365 + 31)
        if not mul:
            continue
        H, L = float(r["High"]), float(r["Low"])
        R = H - L
        if R <= 0:
            continue
        lab = _label(tf, ts)
        b = len(labels)
        labels.append(lab)
        lv = [(L + 0.5 * R, "aralığın %50'si")]
        lv += [(H + k * R, f"high + {k:.2f}× aralık") for k in ABOVE]
        lv += [(L - k * R, f"low − {k:.2f}× aralık") for k in BELOW]
        for p, t in lv:
            px.append(p), wt.append(mul), bid.append(b), txt.append(t)
    return np.array(px), np.array(wt, float), np.array(bid), txt, labels


def _density(grid, px, wt, tol):
    """Üçgen çekirdek: |grid−seviye| < tol ise ağırlık·(1 − mesafe/tol)."""
    out = np.zeros_like(grid)
    # seviye sayısı az (birkaç bin) — her seviyenin katkısını ızgaraya ekle
    step = grid[1] - grid[0]
    g0 = grid[0]
    for p, w in zip(px, wt):
        i0 = max(int(np.ceil((p - tol - g0) / step)), 0)
        i1 = min(int(np.floor((p + tol - g0) / step)), len(grid) - 1)
        if i1 < i0:
            continue
        seg = grid[i0:i1 + 1]
        out[i0:i1 + 1] += w * (1 - np.abs(seg - p) / tol)
    return out


def superfib(daily, as_of=None, max_zones=MAX_ZONES, recent=30, tick=TICK):
    if as_of is None:
        as_of = daily.index[-1]
    d, w, m = completed_bars(daily, as_of)
    as_of = d.index[-1]
    last = d.iloc[-1]
    close = float(last["Close"])
    lo_b, hi_b = close * (1 - BAND_PCT / 100), close * (1 + BAND_PCT / 100)
    tol = close * TOL_PCT / 100
    grid = np.arange(np.floor(lo_b / tick) * tick, hi_b + tick, tick)

    tfs = {}
    for tf, bars in (("M", m), ("W", w), ("D", d)):
        px, wt, bid, txt, labels = project(bars, tf, as_of)
        inband = (px >= lo_b - tol) & (px <= hi_b + tol)
        dens = _density(grid, px[inband], wt[inband], tol)
        mu, sd = dens.mean(), dens.std() or 1.0
        tfs[tf] = {"px": px, "bid": bid, "txt": txt, "labels": labels, "dens": dens, "z": (dens - mu) / sd,
                   "bars": int(len(set(bid[(px >= lo_b) & (px <= hi_b)]))),
                   "levels": int(((px >= lo_b) & (px <= hi_b)).sum())}

    score = sum(WEIGHTS[t] * np.maximum(tfs[t]["z"], 0) for t in tfs)
    # yerel tepeler, güçlüden zayıfa, en az %0.30 aralıklı
    peak = np.r_[False, (score[1:-1] >= score[:-2]) & (score[1:-1] > score[2:]), False] & (score > 0)
    cand = np.where(peak)[0]
    cand = cand[np.argsort(-score[cand])]
    sep = close * SEP_PCT / 100
    chosen = []
    for i in cand:
        if all(abs(grid[i] - grid[j]) >= sep for j in chosen):
            chosen.append(i)
        if len(chosen) >= max_zones:
            break

    zones = []
    for rank, i in enumerate(chosen, 1):
        p = float(grid[i])
        z = {"px": round(round(p / tick) * tick, 2), "score": round(float(score[i]), 2), "dist_pct": round((p / close - 1) * 100, 2),
             "side": "resistance" if p > close else "support", "rank": rank}
        parts = {}
        for t, T in tfs.items():
            near = np.abs(T["px"] - p) <= tol / 2   # bölge genişliği = tol
            z["z" + t] = round(float(T["z"][i]), 2)
            z["n" + t] = int(len(set(T["bid"][near])))
            parts[t] = WEIGHTS[t] * max(float(T["z"][i]), 0)
            idx = np.where(near)[0]
            idx = idx[np.argsort(np.abs(T["px"][idx] - p))][:1]
            z["src" + t] = [{"bar": T["labels"][T["bid"][k]], "ratio": T["txt"][k], "px": round(float(T["px"][k]), 2)}
                            for k in idx]
        z["lead"] = max(parts, key=parts.get)
        z["tfs"] = "".join(t for t in ("M", "W", "D") if z["z" + t] >= CHIP_Z)
        zones.append(z)

    # yoğunluk profili (sayfadaki grafik için ~500 nokta)
    stepn = max(len(grid) // 260, 1)
    prof = {"px": [round(float(x), 2) for x in grid[::stepn]]}
    for t, T in tfs.items():
        prof[t] = [round(float(x), 1) for x in T["dens"][::stepn]]
    rec = d.iloc[-recent:]
    return {
        "as_of": as_of.date().isoformat(), "close": round(close, 2), "high": round(float(last["High"]), 2),
        "low": round(float(last["Low"]), 2),
        "band_pct": BAND_PCT, "tol_pct": TOL_PCT, "zone_width": round(tol, 1), "weights": WEIGHTS,
        "bars": {t: tfs[t]["bars"] for t in tfs}, "n_levels": {t: tfs[t]["levels"] for t in tfs},
        "levels": zones, "profile": prof,
        "recent": [{"d": ts.date().isoformat(), "o": round(float(r.Open), 2), "h": round(float(r.High), 2),
                    "l": round(float(r.Low), 2), "c": round(float(r.Close), 2)} for ts, r in rec.iterrows()],
    }
