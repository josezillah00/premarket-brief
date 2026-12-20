"""Günlük brifingi üretir: docs/data/latest.json + docs/data/archive/YYYY-MM-DD.json

Kullanım:  python -m bias.build            (canlı veri)
           FRED_API_KEY=... python -m bias.build
"""
import json
import logging
import os
import sys
import traceback
from datetime import date, datetime, timedelta
from pathlib import Path

from . import analysis as A
from . import sources as S
from . import superfib as SF
from .config import (COT, EVENT_ORDER, EVENT_TYPES, FOMC_DECISIONS, FRED_SERIES, FUT_MONTH_CODES, INSTRUMENTS,
                     MACRO_YAHOO, MONTHS_TR, NY, REGIME_SINCE, SCHEDULED, SEASONAL_YEARS, STATS_SINCE, TIER1,
                     WEEKDAYS_TR)

log = logging.getLogger("bias")
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "data"


class Ctx:
    def __init__(self):
        self.errors, self.sources = [], {}

    def run(self, name, fn, *a, **k):
        try:
            v = fn(*a, **k)
            self.sources[name] = "ok"
            return v
        except Exception as e:  # noqa: BLE001
            self.sources[name] = "hata"
            self.errors.append(f"{name}: {type(e).__name__}: {e}")
            log.warning("%s başarısız: %s", name, e)
            if os.environ.get("BIAS_DEBUG"):
                traceback.print_exc()
            return None


def fetch_all(ctx, api_key, today):
    data = {"daily": {}, "intraday": {}, "hourly": {}, "vol": {}, "macro": {}, "fred": {}, "events": {},
            "calendar": [], "zq": {}, "cot": {}}
    for k, cfg in INSTRUMENTS.items():
        df = ctx.run(f"Yahoo {cfg['yahoo']}", S.yahoo_daily, cfg["yahoo"])
        data["daily"][k] = df
        data["intraday"][k] = ctx.run(f"Yahoo {cfg['yahoo']} 15m", S.yahoo_intraday, cfg["yahoo"])
        data["hourly"][k] = ctx.run(f"Yahoo {cfg['yahoo']} 1h", S.yahoo_intraday, cfg["yahoo"], "60m", "730d", "2y")
    for name, (ysym, fsid) in MACRO_YAHOO.items():
        df = ctx.run(f"Yahoo {ysym}", S.yahoo_daily, ysym)
        s = df["Close"] if df is not None else None
        if s is None and fsid:
            s = ctx.run(f"FRED {fsid}", S.fred_series, fsid, api_key=api_key)
        data["macro"][name] = s
    for k, cfg in INSTRUMENTS.items():
        data["vol"][k] = data["macro"].get(cfg["vol_name"])
        if data["vol"][k] is None:
            data["vol"][k] = ctx.run(f"FRED {cfg['vol_fred']}", S.fred_series, cfg["vol_fred"], api_key=api_key)
    for sid in FRED_SERIES:
        data["fred"][sid] = ctx.run(f"FRED {sid}", S.fred_series, sid, api_key=api_key)
    # FRED gelmezse faizler için Yahoo yedeği (değerler yüzde cinsinden)
    for sid, ysym in (("DGS10", "^TNX"), ("DTB3", "^IRX"), ("DGS2", "2YY=F")):
        if data["fred"].get(sid) is None:
            df = ctx.run(f"Yahoo {ysym} (yedek {sid})", S.yahoo_daily, ysym, "2015-01-01")
            if df is not None:
                s = df["Close"]
                data["fred"][sid] = s / 10 if s.iloc[-250:].median() > 20 else s
    cal = ctx.run("Forex Factory takvim", S.ff_calendar, "thisweek")
    data["calendar"] = cal or []
    if api_key:
        for k in EVENT_ORDER:
            rid = EVENT_TYPES[k]["fred_release"]
            if rid:
                data["events"][k] = ctx.run(f"FRED takvim {k}", S.fred_release_dates, rid, api_key)
    for k, extra in SCHEDULED.items():
        data["events"][k] = sorted(set(data["events"].get(k) or []) | set(extra))
    data["events"]["FOMC"] = sorted(FOMC_DECISIONS)
    for k, cfg in COT.items():
        data["cot"][k] = ctx.run(f"CFTC COT {k}", S.cot_history, cfg["kind"], cfg["codes"])
    # Fed funds futures: önümüzdeki 7 ayın kontratları
    y, m = today.year, today.month
    start = (today - timedelta(days=20)).isoformat()
    for _ in range(7):
        sym = f"ZQ{FUT_MONTH_CODES[m - 1]}{y % 100:02d}.CBT"
        p = ctx.run(f"Yahoo {sym}", S.yahoo_last, sym, start)
        if p is not None and 90 < p < 100:
            data["zq"][(y, m)] = p
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return data


def section(ctx, name, fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception as e:  # noqa: BLE001
        ctx.errors.append(f"[bölüm] {name}: {type(e).__name__}: {e}")
        log.warning("bölüm %s başarısız: %s", name, e)
        if os.environ.get("BIAS_DEBUG"):
            traceback.print_exc()
        return None


def build_calendar(raw, events, today):
    rows = A.parse_calendar(raw)
    tk = today.isoformat()
    today_rows = [r for r in rows if r["date"] == tk]
    week_rows = [r for r in rows if r["date"] > tk]
    status = A.market_status(today)
    # Takvimde olmayan haftalar için FRED'in planlı yayın tarihleri + FOMC
    upcoming = []
    horizon = (today + timedelta(days=45)).isoformat()
    seen = {(r["date"], r["kind"]) for r in rows if r["kind"]}
    for k, dates in events.items():
        if not dates:
            continue
        for d in dates:
            if tk < d <= horizon and (d, k) not in seen:
                upcoming.append({"date": d, "time": EVENT_TYPES[k]["time"], "kind": k,
                                 "title": EVENT_TYPES[k]["name"],
                                 "sep": FOMC_DECISIONS.get(d) if k == "FOMC" else None})
    upcoming.sort(key=lambda r: (r["date"], r["time"]))
    if not raw:
        # Takvim yoksa: bugünkü planlı yayınları (FOMC + FRED) yedek olarak kullan
        for k, dates in events.items():
            if dates and tk in dates:
                today_rows.append({"title": EVENT_TYPES[k]["name"] + " (planlı)", "impact": "High", "date": tk,
                                   "time": EVENT_TYPES[k]["time"], "kind": k, "forecast": None, "previous": None,
                                   "ts": datetime.fromisoformat(f"{tk}T{EVENT_TYPES[k]['time']}").replace(tzinfo=NY).isoformat()})
        today_rows.sort(key=lambda r: r["time"] or "")
    intensity = A.day_intensity(today_rows, status)
    if not raw and intensity["level"] < 2 and status["status"] == "open":
        intensity = {"level": None, "label": "Bilinmiyor — takvim alınamadı"}
    return {"today": today_rows, "week": week_rows, "upcoming": upcoming[:14], "status": status,
            "intensity": intensity,
            "kinds_today": sorted({r["kind"] for r in today_rows if r["kind"]}, key=EVENT_ORDER.index),
            "has_feed": bool(raw)}


def build_events(daily, events, today, hourly=None):
    out = {}
    for k in EVENT_ORDER:
        dates = events.get(k)
        if not dates:
            continue
        per = {}
        since = STATS_SINCE if k != "FOMC" else "2021-01-01"
        for inst, df in daily.items():
            if df is not None:
                per[inst] = A.event_study(A.before(df, today), dates, since)
        react = {}
        for inst, h in (hourly or {}).items():
            if h is not None:
                react[inst] = A.event_reaction(h, dates, EVENT_TYPES[k]["time"], today)
        out[k] = {"name": EVENT_TYPES[k]["name"], "time": EVENT_TYPES[k]["time"], "since": since, "stats": per,
                  "reaction": react}
    return out


def build_snapshot(macro, fred):
    rows = []

    def add(key, label, s, kind="level", note=None):
        if s is not None and len(s.dropna()) > 5:
            rows.append(A.snapshot_row(key, label, s, kind, note))

    add("VIX", "VIX (S&P 30g implied vol)", macro.get("VIX"))
    add("VIX9D", "VIX9D (9 günlük)", macro.get("VIX9D"))
    add("VIX3M", "VIX3M (3 aylık)", macro.get("VIX3M"))
    add("VXN", "VXN (Nasdaq vol)", macro.get("VXN"))
    add("GVZ", "GVZ (altın vol)", macro.get("GVZ"))
    add("DXY", "DXY (dolar endeksi)", macro.get("DXY"))
    add("US2Y", "ABD 2Y faiz", fred.get("DGS2"), "rate")
    add("US10Y", "ABD 10Y faiz", fred.get("DGS10"), "rate")
    if fred.get("DGS2") is not None and fred.get("DGS10") is not None:
        s = (fred["DGS10"] - fred["DGS2"]).dropna()
        add("2s10s", "2s10s eğrisi (10Y−2Y)", s, "rate")
    add("HY", "High-yield kredi spreadi", fred.get("BAMLH0A0HYM2"), "rate",
        "Yükselmesi = kredi piyasasında stres")
    add("WTI", "Ham petrol (WTI)", macro.get("WTI"))
    return rows


def build_board(b):
    """Basit okuma tablosu: her faktör için enstrüman başına Bullish / Bearish / Nötr."""
    insts = list(INSTRUMENTS)
    rows = []
    reg = b.get("regime") or {}
    if reg.get("label"):
        rv = {"Risk-On": 1, "Risk-Off": -1}.get(reg["label"], 0)
        rows.append({"key": "regime", "name": "Makro ortam",
                     "cells": {k: ({"v": rv, "why": f"{reg['label']} ({reg['score']:+d}/{reg['max']})"} if k != "GC"
                                   else {"v": None, "why": "Altına doğrudan uygulanmaz"}) for k in insts}})
    fv = (b.get("fed") or {}).get("verdict")
    if fv:
        rows.append({"key": "fed", "name": "Fed", "cells": {k: {"v": fv["verdict"], "why": f"Fed tonu {fv['tone']}"}
                                                           for k in insts}})
    cot = b.get("cot") or {}
    if cot:
        rows.append({"key": "cot", "name": "Kurumsallar (COT)",
                     "cells": {k: ({"v": cot[k]["verdict"], "why": f"endeks {cot[k]['main']['index']:.0f}/100, 4 hafta "
                                    + f"{cot[k]['main']['chg4'] or 0:+,}".replace(",", ".") + " kontrat"}
                                   if cot.get(k) else {"v": None, "why": "veri yok"}) for k in insts}})
    sz = b.get("seasonality") or {}
    cells = {}
    for k in insts:
        v, why = A.seasonal_verdict((sz.get(k) or {}).get("forward"))
        cells[k] = {"v": v if why else None, "why": why or "veri yok"}
    rows.append({"key": "season", "name": "Sezonsallık (20 gün)", "cells": cells})
    tally = {k: {"bull": sum(1 for r in rows if r["cells"][k]["v"] == 1),
                 "bear": sum(1 for r in rows if r["cells"][k]["v"] == -1)} for k in insts}
    return {"rows": rows, "tally": tally}


def build_summary(b):
    out = []
    cal, reg, exp, ev = b.get("calendar"), b.get("regime"), b.get("expected") or {}, b.get("events") or {}
    if cal:
        st = cal["status"]
        if st["status"] != "open":
            out.append(st["text"] + ".")
        timed = [r for r in cal["today"] if r["time"]]
        if timed:
            groups = {}
            for r in timed:
                groups.setdefault((r["time"], r["kind"] or r["title"]), r)
            parts = [f"{t} {EVENT_TYPES[k]['name'] if k in EVENT_TYPES else k}" for (t, k) in groups]
            out.append("Bugün kırmızı haber: " + ", ".join(parts) + " (NY saati).")
        elif st["status"] == "open" and cal["has_feed"]:
            out.append("Bugün ABD için kırmızı haber yok.")
        elif not cal["has_feed"]:
            out.append("Ekonomik takvim alınamadı — haber listesi eksik olabilir, Forex Factory'den kontrol et.")
        for k in cal["kinds_today"]:
            s = (ev.get(k) or {}).get("stats", {}).get("NQ") or {}
            if s.get("ratio"):
                out.append(f"Geçmişte {EVENT_TYPES[k]['name']} günlerinde NQ normal günlerin "
                           f"{s['ratio']:.1f} katı hareket etti (ort. ±%{s['absmean']}, n={s['n']}).")
    if reg and reg.get("label"):
        h = (reg.get("history") or {}).get("NQ", {})
        lab = h.get(reg["label"], {}).get("d1", {})
        base = h.get("all", {}).get("d1", {})
        txt = f"Makro ortam: {reg['label']} (skor {reg['score']:+d}/{reg['max']})."
        if lab.get("up") is not None and base.get("up") is not None:
            sig = "" if lab.get("significant") else " — fark istatistiksel olarak anlamlı değil"
            txt += (f" Bu rejimde NQ ertesi gün %{lab['up']:.0f} yukarı kapandı "
                    f"(tüm günler: %{base['up']:.0f}, n={lab['n']}){sig}.")
        out.append(txt)
    e = exp.get("NQ")
    if e:
        out.append(f"NQ beklenen günlük hareket ±%{e['sigma_pct']:.2f} ≈ ±{e['sigma_pts']:.0f} puan "
                   f"({e['iv_name']} {e['iv']:.1f}).")
    sf = (b.get("superfib") or {}).get("NQ")
    if sf and sf.get("levels"):
        major = [z for z in sf["levels"] if z["rank"] <= 12]
        up = min((z for z in major if z["px"] > sf["close"]), key=lambda z: z["px"], default=None)
        dn = max((z for z in major if z["px"] < sf["close"]), key=lambda z: z["px"], default=None)
        parts = [f"{t} {z['px']:.2f} ({z['dist_pct']:+.2f}%, sıra #{z['rank']})" for t, z in (("direnç", up), ("destek", dn)) if z]
        if parts:
            out.append(f"NQ SuperFib en yakın güçlü bölgeler ({sf['as_of']} kapanışı): " + ", ".join(parts) + ".")
    fed = b.get("fed") or {}
    if fed.get("verdict"):
        out.append(fed["verdict"]["text"])
    c = (b.get("cot") or {}).get("NQ")
    if c:
        out.append(f"COT ({c['date']}): {c['text']}")
    nx = fed.get("next")
    if nx:
        if nx["days"] == 0:
            out.append("Bugün FOMC kararı: 14:00 açıklama, 14:30 basın toplantısı.")
        elif nx["days"] <= 7:
            out.append(f"Sonraki FOMC kararı {nx['days']} gün sonra ({nx['date']}).")
    return out


def build(today=None, data=None, api_key=None):
    now = datetime.now(NY)
    if today is None:
        # 17:00 NY sonrası (CME seans kapanışı) bir sonraki işlem gününün brifingi hazırlanır
        today = now.date() + (timedelta(days=1) if now.hour >= 17 else timedelta(0))
        while today.weekday() >= 5:
            today += timedelta(days=1)
    ctx = Ctx()
    if data is None:
        data = fetch_all(ctx, api_key, today)
    b = {"version": 1, "generated_at": now.isoformat(timespec="minutes"), "date": today.isoformat(),
         "weekday": WEEKDAYS_TR[today.weekday()],
         "date_text": f"{today.day} {MONTHS_TR[today.month - 1]} {today.year}, {WEEKDAYS_TR[today.weekday()]}",
         "has_fred_key": bool(api_key) or bool(data.get("events", {}).get("CPI"))}

    b["calendar"] = section(ctx, "takvim", build_calendar, data["calendar"], data["events"], today)
    b["snapshot"] = section(ctx, "makro tablo", build_snapshot, data["macro"], data["fred"])

    es = data["daily"].get("ES")
    if es is not None:
        C, raw = A.regime_frame(es["Close"], data["macro"].get("VIX"), data["macro"].get("VIX3M"),
                                data["macro"].get("DXY"), data["fred"].get("DGS10"))
        closes = {k: (df["Close"] if df is not None else None) for k, df in data["daily"].items()}
        b["regime"] = section(ctx, "rejim", A.regime_section, C, raw, closes, today, REGIME_SINCE)

    b["expected"], b["levels"], b["seasonality"], b["superfib"] = {}, {}, {}, {}
    for k, cfg in INSTRUMENTS.items():
        df, iv, intr = data["daily"].get(k), data["vol"].get(k), data["intraday"].get(k)
        if df is not None and iv is not None:
            b["expected"][k] = section(ctx, f"beklenen hareket {k}", A.expected_move, df, iv, today, cfg, intr)
        if df is not None or intr is not None:
            b["levels"][k] = section(ctx, f"seviyeler {k}", A.key_levels, intr, df, today, cfg)
        if df is not None:
            b["superfib"][k] = section(ctx, f"superfib {k}", SF.superfib, A.before(df, today), tick=cfg["tick"])
        if df is not None:
            sz = section(ctx, f"sezonsallık {k}", A.seasonality, df, today, SEASONAL_YEARS)
            if sz is not None:
                sz.pop("curve", None)
                sz["fan"] = section(ctx, f"sezon yolu {k}", A.seasonal_fan, df, today, SEASONAL_YEARS)
                sz["heat"] = section(ctx, f"ısı haritası {k}", A.seasonal_heat, df, today, SEASONAL_YEARS)
            b["seasonality"][k] = sz
    b["fed"] = section(ctx, "fed", A.fed_section, data["fred"], today)
    if b["fed"] and b["fed"].get("effr") is not None and data.get("zq"):
        b["fed"]["futures"] = section(ctx, "fed futures", A.fed_futures, data["zq"], b["fed"]["effr"], today)
    if b["fed"]:
        b["fed"]["verdict"] = section(ctx, "fed kararı", A.fed_verdict, b["fed"], data["fred"].get("DGS2"), today)
    b["cot"] = {}
    for k, rows in (data.get("cot") or {}).items():
        if rows:
            b["cot"][k] = section(ctx, f"COT {k}", A.cot_section, rows, COT[k], k)
    b["board"] = section(ctx, "basit okuma", build_board, b)
    b["events"] = section(ctx, "olay istatistikleri", build_events, data["daily"], data["events"], today,
                          data.get("hourly"))
    b["summary"] = section(ctx, "özet", build_summary, b) or []
    b["instruments"] = {k: v["name"] for k, v in INSTRUMENTS.items()}
    b["status"] = {"sources": ctx.sources, "errors": ctx.errors}
    return b


def write(b):
    (OUT / "archive").mkdir(parents=True, exist_ok=True)
    txt = json.dumps(b, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    (OUT / "latest.json").write_text(txt, encoding="utf-8")
    (OUT / "archive" / f"{b['date']}.json").write_text(txt, encoding="utf-8")
    days = sorted(p.stem for p in (OUT / "archive").glob("*.json"))
    (OUT / "archive" / "index.json").write_text(json.dumps(days[::-1][:400]), encoding="utf-8")
    return len(txt)


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    b = build(api_key=os.environ.get("FRED_API_KEY") or None)
    ok = sum(1 for v in b["status"]["sources"].values() if v == "ok")
    log.info("kaynak ok %d/%d, hata %d", ok, len(b["status"]["sources"]), len(b["status"]["errors"]))
    for e in b["status"]["errors"]:
        log.info("  - %s", e)
    # Fiyat verisinin hiçbiri gelmediyse yazma; eski brifing yerinde kalsın
    if all(b["status"]["sources"].get(f"Yahoo {c['yahoo']}") != "ok" for c in INSTRUMENTS.values()):
        log.error("Hiçbir fiyat verisi alınamadı — dosyalar güncellenmedi")
        sys.exit(1)
    log.info("yazıldı: %d bayt", write(b))


if __name__ == "__main__":
    main()
