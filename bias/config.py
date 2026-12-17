"""Sabit ayarlar: enstrümanlar, takvimler, olay tipleri.

Tarihler resmi kaynaklardan alındı (Aralık 2026):
- FOMC: federalreserve.gov/monetarypolicy/fomccalendars.htm  (karar günü = toplantının 2. günü)
- NYSE tatilleri: nyse.com/markets/hours-calendars
"""
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")

# Ana enstrümanlar. vol = o piyasanın implied volatilite endeksi.
INSTRUMENTS = {
    "NQ": {"name": "Nasdaq 100 (NQ)", "yahoo": "NQ=F", "vol_yahoo": "^VXN", "vol_fred": "VXNCLS",
           "vol_name": "VXN", "fred_fallback": "NASDAQ100", "tick": 0.25, "decimals": 2},
    "ES": {"name": "S&P 500 (ES)", "yahoo": "ES=F", "vol_yahoo": "^VIX", "vol_fred": "VIXCLS",
           "vol_name": "VIX", "fred_fallback": "SP500", "tick": 0.25, "decimals": 2},
    "GC": {"name": "Altın (GC)", "yahoo": "GC=F", "vol_yahoo": "^GVZ", "vol_fred": "GVZCLS",
           "vol_name": "GVZ", "fred_fallback": None, "tick": 0.1, "decimals": 1},
}

# Makro tablo (Yahoo). FRED yedeği olanlar yanında.
MACRO_YAHOO = {
    "VIX": ("^VIX", "VIXCLS"),
    "VIX9D": ("^VIX9D", None),
    "VIX3M": ("^VIX3M", "VXVCLS"),
    "VXN": ("^VXN", "VXNCLS"),
    "GVZ": ("^GVZ", "GVZCLS"),
    "DXY": ("DX-Y.NYB", None),
    "WTI": ("CL=F", "DCOILWTICO"),
}

# FRED serileri (anahtarsız CSV)
FRED_SERIES = {
    "DGS2": "2Y faiz", "DGS10": "10Y faiz", "DTB3": "3 aylık T-bill",
    "EFFR": "Efektif fed funds", "DFEDTARU": "Fed üst bant", "DFEDTARL": "Fed alt bant",
    "BAMLH0A0HYM2": "High-yield kredi spreadi",
}

# FOMC karar günleri (toplantının ikinci günü, saat 14:00 NY). * = SEP (dot plot) toplantısı
FOMC_DECISIONS = {
    "2021-01-27": False, "2021-03-17": True, "2021-04-28": False, "2021-06-16": True,
    "2021-07-28": False, "2021-09-22": True, "2021-11-03": False, "2021-12-15": True,
    "2022-01-26": False, "2022-03-16": True, "2022-05-04": False, "2022-06-15": True,
    "2022-07-27": False, "2022-09-21": True, "2022-11-02": False, "2022-12-14": True,
    "2023-02-01": False, "2023-03-22": True, "2023-05-03": False, "2023-06-14": True,
    "2023-07-26": False, "2023-09-20": True, "2023-11-01": False, "2023-12-13": True,
    "2024-01-31": False, "2024-03-20": True, "2024-05-01": False, "2024-06-12": True,
    "2024-07-31": False, "2024-09-18": True, "2024-11-07": False, "2024-12-18": True,
    "2025-01-29": False, "2025-03-19": True, "2025-05-07": False, "2025-06-18": True,
    "2025-07-30": False, "2025-09-17": True, "2025-10-29": False, "2025-12-10": True,
    "2026-01-28": False, "2026-03-18": True, "2026-04-29": False, "2026-06-17": True,
    "2026-07-29": False, "2026-09-16": True, "2026-10-28": False, "2026-12-09": True,
    # 2027: Fed'e göre bir önceki toplantıda kesinleşene kadar geçici
    "2027-01-27": False, "2027-03-17": True, "2027-04-28": False, "2027-06-09": True,
    "2027-07-28": False, "2027-09-15": True, "2027-10-27": False, "2027-11-17": True,
}

NYSE_CLOSED = {
    "2026-01-01": "Yılbaşı", "2026-01-19": "Martin Luther King Günü", "2026-02-16": "Washington Doğum Günü",
    "2026-04-03": "Kutsal Cuma", "2026-05-25": "Memorial Day", "2026-06-19": "Juneteenth",
    "2026-07-03": "Bağımsızlık Günü (gözlenen)", "2026-09-07": "Labor Day", "2026-11-26": "Şükran Günü",
    "2026-12-25": "Noel",
    "2027-01-01": "Yılbaşı", "2027-01-18": "Martin Luther King Günü", "2027-02-15": "Washington Doğum Günü",
    "2027-03-26": "Kutsal Cuma", "2027-05-31": "Memorial Day", "2027-06-18": "Juneteenth (gözlenen)",
    "2027-07-05": "Bağımsızlık Günü (gözlenen)", "2027-09-06": "Labor Day", "2027-11-25": "Şükran Günü",
    "2027-12-24": "Noel (gözlenen)",
}
NYSE_EARLY_CLOSE = {  # 13:00 NY kapanış
    "2026-11-27": "Şükran Günü ertesi", "2026-12-24": "Noel arifesi", "2027-11-26": "Şükran Günü ertesi",
}

# Olay tipleri. fred_release = geçmiş/gelecek yayın tarihleri için FRED release id.
# match = Forex Factory başlığında aranacak ifadeler (küçük harf).
EVENT_TYPES = {
    "FOMC":   {"name": "FOMC faiz kararı", "time": "14:00", "fred_release": None,
               "match": ["fomc statement", "federal funds rate", "fomc press conference", "fomc economic projections"]},
    "CPI":    {"name": "CPI (enflasyon)", "time": "08:30", "fred_release": 10, "match": ["cpi"]},
    "NFP":    {"name": "NFP (tarım dışı istihdam)", "time": "08:30", "fred_release": 50,
               "match": ["non-farm", "unemployment rate", "average hourly earnings"]},
    "PPI":    {"name": "PPI (üretici fiyatları)", "time": "08:30", "fred_release": 46, "match": ["ppi"]},
    "PCE":    {"name": "PCE (kişisel gelir/harcama)", "time": "08:30", "fred_release": 54,
               "match": ["pce", "personal spending", "personal income"]},
    "GDP":    {"name": "GDP (büyüme)", "time": "08:30", "fred_release": 53, "match": ["gdp"]},
    "RETAIL": {"name": "Perakende satışlar", "time": "08:30", "fred_release": 9, "match": ["retail sales"]},
}
# Sınıflandırma sırası önemli: önce FOMC (ör. "FOMC Meeting Minutes" FOMC kararı DEĞİLDİR, ayrıca ele alınır)
EVENT_ORDER = ["FOMC", "CPI", "NFP", "PPI", "PCE", "GDP", "RETAIL"]

# Resmi BLS yayın takvimi (bls.gov/schedule/news_release, Aralık 2026). FRED tarihleriyle birleştirilir.
SCHEDULED = {
    "NFP": ["2026-11-06", "2026-12-04", "2027-01-08", "2027-02-05", "2027-03-05", "2027-04-02", "2027-05-07",
            "2027-06-04", "2027-07-02", "2027-08-06", "2027-09-03", "2027-10-08", "2027-11-05", "2027-12-03"],
    "CPI": ["2026-11-10", "2026-12-10", "2027-01-13", "2027-02-11", "2027-03-10", "2027-04-13", "2027-05-12",
            "2027-06-10", "2027-07-14", "2027-08-11", "2027-09-14", "2027-10-14", "2027-11-10", "2027-12-10"],
    "PPI": ["2026-11-13", "2026-12-15", "2027-01-14", "2027-02-12", "2027-03-12", "2027-04-14", "2027-05-13",
            "2027-06-11", "2027-07-15", "2027-08-10", "2027-09-10", "2027-10-15", "2027-11-12", "2027-12-15"],
}

# Fed funds futures (CBOT) ay kodları — Yahoo sembolü: ZQ{kod}{yy}.CBT
FUT_MONTH_CODES = "FGHJKMNQUVXZ"

# Bu olaylar günü "yüksek riskli" yapar
TIER1 = {"FOMC", "CPI", "NFP"}

STATS_SINCE = "2014-01-01"     # olay istatistikleri için başlangıç
REGIME_SINCE = "2010-01-01"    # rejim istatistikleri için başlangıç
SEASONAL_YEARS = 15

WEEKDAYS_TR = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
MONTHS_TR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
             "Eylül", "Ekim", "Kasım", "Aralık"]

# CFTC COT: kontrat kodları (önce konsolide, sonra E-mini) ve izlenecek gruplar
COT = {
    "NQ": {"kind": "tff", "codes": ["20974+", "209742"],
           "main": ("asset_mgr_positions_long", "asset_mgr_positions_short", "Kurumsal fonlar (asset manager)"),
           "second": ("lev_money_positions_long", "lev_money_positions_short", "Hedge fonlar (leveraged funds)")},
    "ES": {"kind": "tff", "codes": ["13874+", "13874A"],
           "main": ("asset_mgr_positions_long", "asset_mgr_positions_short", "Kurumsal fonlar (asset manager)"),
           "second": ("lev_money_positions_long", "lev_money_positions_short", "Hedge fonlar (leveraged funds)")},
    "GC": {"kind": "disagg", "codes": ["088691"],
           "main": ("m_money_positions_long_all", "m_money_positions_short_all", "Hedge fonlar (managed money)"),
           "second": ("prod_merc_positions_long", "prod_merc_positions_short", "Üreticiler / ticari (producer)")},
}
