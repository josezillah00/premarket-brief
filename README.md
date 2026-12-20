# Pre-Market Brief

NQ, ES ve altın (GC) için her sabah otomatik üretilen makro brifing. Saatler New York saati.

**Ne gösterir**
- **Takvim:** Sadece ABD kırmızı (high impact) ve gri (tatil) haberler, beklenti/önceki değerler, canlı geri sayım. NYSE tatil ve erken kapanış günleri.
- **Makro ortam (Risk-On / Nötr / Risk-Off):** 6 şeffaf bileşen (trend, VIX seviyesi, VIX vade yapısı, dolar, faiz şoku). Ayrıca 2010'dan beri bu rejimlerden sonra ertesi gün ve 5 gün içinde ne olduğu, istatistiksel anlamlılık işaretiyle birlikte.
- **Beklenen hareket:** VXN/VIX/GVZ'den hesaplanan 1σ günlük hareket ve ±0.5/1/1.5/2σ seviyeleri (önceki kapanış ve 00:00 açılışı bazlı). Son 5 yılda bu σ'nın gerçekte ne kadar tuttuğunu gösteren kalibrasyon.
- **Seviyeler:** PDH/PDL, PWH/PWL, önceki ay, Asya/Londra yüksek-düşük, gece yarısı ve 08:30 açılışları.
- **SuperFib bölgeleri:** Aylık (×3), haftalık (×2) ve günlük (×1) barların Fib projeksiyonlarının üst üste yığıldığı destek/direnç bölgeleri; fiyat merdiveni, yoğunluk profili ve sıralı tablo. [nq-superfib-levels](https://nq-superfib-levels.vercel.app/) ile aynı yöntem, her çalıştırmada son kapanmış barlarla yeniden hesaplanır (NQ/ES/GC).
- **Fed:** Politika faizi, sonraki FOMC, tahvil faizlerinden türetilmiş kaba fiyatlama.
- **Sezonsallık:** Bu ayın 15 yıllık ortalaması (yıl yıl), haftanın günü etkisi, sonraki 5/20 işlem günü, yıllık sezonsal eğri.
- **Haber günü istatistikleri:** FOMC, CPI, NFP, PPI, PCE, GDP ve perakende satış günlerinde normal güne göre kaç kat hareket olduğu.

- **Basit okuma:** Her enstrüman için Makro / Fed / Kurumsallar (COT) / Sezonsallık satırlarında Bullish–Bearish–Nötr ve tek cümlelik gerekçe.
- **Kurumsallar (COT):** CFTC'nin haftalık raporundan kurumsal fonların ve hedge fonların pozisyonu, 3 yıllık endeks ve sade Türkçe açıklama.

Hiçbir bölüm "al/sat" demez; her sayının arkasında örnek sayısı (n) ve tarih aralığı yazar.

## Kurulum (bir kez, ~10 dakika)

1. **Repo oluştur:** GitHub'da yeni bir **public** repo aç (ör. `premarket-brief`). Bu klasördeki her şeyi yükle (`.github` klasörü dahil).
2. **FRED anahtarı (ücretsiz, önerilir):** https://fred.stlouisfed.org/docs/api/api_key.html adresinden hesap açıp API key al.
   Repo → **Settings → Secrets and variables → Actions → New repository secret**. Ad: `FRED_API_KEY`, değer: anahtar.
   (Anahtar olmadan da çalışır, ama haber günü istatistiklerinde yalnızca FOMC görünür.)
3. **Yazma izni:** Settings → Actions → General → *Workflow permissions* → **Read and write permissions** → Save.
4. **Sayfayı aç:** Settings → Pages → Source: **Deploy from a branch**, Branch: `main`, klasör: **/docs** → Save.
5. **İlk çalıştırma:** Actions sekmesi → **Daily brief** → **Run workflow**. 1–2 dakika sürer.
   Bittiğinde site `https://KULLANICI-ADIN.github.io/REPO-ADI/` adresinde açılır (ilk yayın birkaç dakika sürebilir).

Sonrasında hafta içi her sabah kendiliğinden güncellenir. Ayrıca pazar akşamı haftanın ön izlemesi üretilir. Geçmiş brifingler sağ üstteki menüden açılabilir.

## TradingView indikatörü (canlı seviyeler)
`tradingview/premarket_levels.pine` sitedeki σ bantlarını, PDH/PDL, PWH/PWL, Asya/Londra aralıklarını ve gece yarısı açılışını kendi grafiğinde canlı çizer.
TradingView → alttaki **Pine Editor** → dosyanın içeriğini yapıştır → **Add to chart**. NQ/ES/GC'de volatilite endeksi otomatik seçilir (VXN/VIX/GVZ). 1 saatlik ve altı grafiklerde kullan.
Not: σ, önceki günün kapanmış volatilite değeriyle hesaplanır; 18:00–24:00 arası bir önceki günün değeri görünebilir, gece yarısından itibaren siteyle aynıdır.

## Notlar
- Veriler: Yahoo Finance (fiyat, VIX ailesi), FRED (faizler, yayın takvimi), Forex Factory haftalık takvim beslemesi, federalreserve.gov (FOMC tarihleri), nyse.com (tatiller). FOMC ve NYSE tarihleri `bias/config.py` içinde; 2028 takvimi açıklanınca oraya eklenmeli.
- Bir kaynak çökerse sadece o bölüm boş kalır; sayfanın altındaki **Veri durumu** kartı neyin gelmediğini gösterir. Hiç fiyat verisi gelmezse dosyalar güncellenmez ve eski brifing yerinde kalır.
- GitHub, 60 gün boyunca hiç commit olmayan repolarda zamanlanmış işleri durdurabilir. Bu iş her gün commit attığı için normalde sorun olmaz; durursa Actions sekmesinden yeniden etkinleştirmek yeterli.
- Yerel deneme: `pip install -r requirements.txt && python -m bias.build`, ardından `docs` klasöründe `python -m http.server` çalıştırıp `localhost:8000` adresini aç.
- Kodu çevrimdışı test etmek için: `python -m tests.fixture` (rastgele örnek veri üretir, sayfada "ÖRNEK VERİ" uyarısı çıkar).
