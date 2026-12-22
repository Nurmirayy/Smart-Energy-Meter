# O52 Smart Energy Meter Dashboard and Alerts — HTTP FINAL

**Tek ana sürüm | ESP32-S3 Wi-Fi / HTTP | Streamlit | SQLite + Excel | düzenlenebilir kod | BAT yok.**

Bu proje, dersin `O52` Implementation / Smart Utilities temasına göre hazırlanmıştır: *Measure/simulate electrical load and notify of unusual consumption safely*. Değerlendirme: **reading error, event latency, alert precision**. Akademik teslimin asgari gereksinimleri: sensing, connectivity, processing, visualization/actuation; mimari ve teknoloji kararlarının gerekçesi; deney sonuçları. Kodlar ve test altyapısı hazırdır; **gerçek donanımda uçtan uca çalışma ve deneyler henüz yapılmış kabul edilmez**.

## Sistem mimarisi

`LED / Motor -> ayrı INA219 0x40/0x41 -> ESP32-S3 (koruma, LED zamanlayıcı, RFID, motor PWM) -> Wi-Fi HTTP -> Python collector -> SQLite -> Excel -> Streamlit grafik, IP Finder, HTTP Motor Start/Stop`.

**USB COM4 motor kontrolünde KULLANILMIYOR.** Yalnızca Arduino yükleme/Serial Monitor için kullanılabilir.

## Özellikler

- 3 buton, LED1 / LED2 / LED3+4, tekrar basınca 10 saniyelik süre yenileme, dört LED isteğinde koruma kilidi.
- Motor: ESP32 tarafında **3–20 saniye**, **PWM 120–180**, start/stop HTTP; üç saniyelik eski sınırlama kaldırıldı. Motor kilitliyse veya başlangıç besleme gerilimi 4.5–5.5 V değilse başlatma reddedilir.
- INA219: LED ve motorun gerilim, akım, elektriksel giriş gücü, birikimli enerji ölçümleri; **RPM sensörü yok**, gerçek RPM gösterilmez. İki gerçek takometre ölçümüyle açık çevrim hedef-RPM/PWM tahmini yapılabilir.
- Firmware yerel koruma ve süreyi Wi-Fi olmadan da uygular. Güvenlik eşiği 600mA/250ms ve 3.0V/150ms **deneysel/ön ayar**, donanım koruması değildir.
- RFID: Admin UID `E2:2F:3C:02` güvenli koşullarda reset; diğer kart `43:F9:53:2D` reddedilir. UID klonlanabilir, eğitim demonstrasyonudur. **Uzaktan reset yolu yok**.
- API: `GET /data`, `/status`, `/capabilities`, `/auth`, `/events?after=n`; `POST /motor` zorunlu `X-API-Key`, `action=start&pwm=120&duration_s=3` veya `action=stop`.
- Streamlit: otomatik canlı izleme, özel ağ IP Finder (yanlış O52 firmware'ini reddeder), doğrulanmış IP kaydetme, HTTP motor, elektriksel uyarı eşikleri, zaman aralığına göre SQLite, Excel/CSV, PNG grafikler, isteğe bağlı kayda başlat/durdur ve bütün kaydı Excel indirme.
- Collector: bağımsız süreç, Wi-Fi üzerinden ölçüm+olay toplama; SQLite tek kaynak. 30 saniyede bir Excel kopya; kesintide tekrar bağlanma, yeniden başlama ve ring-buffer kayıp raporu. 48 olay RAM halkası; taşan olaylar geri getirilemez.

## Kurulum (Windows PowerShell 5.1, Python 3.12; `tzdata` Windows tarih filtresi için kurulur)

### 1) Arduino firmware

1. `firmware/O52_HTTP_Final/config.example.h` dosyasını aynı dizinde `config.h` olarak kopyala.
2. `O52_WIFI_SSID`, `O52_WIFI_PASSWORD` ve **en az 16 karakterlik rastgele** `O52_API_KEY` alanlarını doldur. `config.h` dosyasını kimseyle paylaşma.
3. Arduino IDE'de `O52_HTTP_Final.ino` aç. Kart `ESP32S3 Dev Module`; Arduino-ESP32 core 3.x ve `Adafruit INA219`, `Adafruit BusIO`, `MFRC522` kütüphanelerini kur. Harici 5V kapalıyken yükle.
4. Seri ekran (115200): `[READY]`, `[WIFI] CONNECTED`, `ESP32 IP` değerlerini doğrula. Donanımın kutuplarını/kablolarını, RFID ve iki INA219 adresini kontrol ettikten sonra regüle düşük gerilimli beslemeyi aç. **Motoru sıkıştırma veya kısa devre testi yapma.**

### 2) Python / Streamlit

Proje klasöründe PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`config/config.example.json` dosyasını `config/config.json` olarak kopyala; `esp32_url` IP ve **firmware ile aynı** API key'i gir. Kopyalamayı arayüz de ilk açılışta yapabilir fakat key girmen gerekir. `config.json` dosyasını da paylaşma.

İlk HTTP denetimi:

```powershell
Invoke-RestMethod http://ESP32_IP/capabilities
Invoke-RestMethod http://ESP32_IP/data
```

Terminal 1 (sürekli toplayıcı):

```powershell
.\.venv\Scripts\python.exe python\collector.py --verbose
```

Terminal 2 (arayüz):

```powershell
.\.venv\Scripts\python.exe -m streamlit run python\app.py
```

Donanıma dokunmayan HTTP/anahtar doğrulama testi: `.\.venv\Scripts\python.exe python\smoke_test.py`.

Tarayıcıda `http://localhost:8501` aç; `Find ESP32 automatically` > `Use discovered address` > `Test connection` > `Save verified address`. Test **yeni `O52_HTTP_FINAL` firmware'ini ve `/auth` ile doğru API key'i** doğrular; eski `/data` firmware'ini ve yanlış anahtarı reddeder. Sonra motor süresi ve PWM'i seç, önce **3 saniye PWM120** test et. Motorun normal yük altında besleme düşümünü kontrol et. Sonra kademeli süre artır.

### 3) Kayıt, Excel ve analiz

Collector çalıştığı sürece SQLite sürekli kaydeder (`data/o52_final.db`), kayıt başlat düğmesine bağlı değildir. `Excel Graph Recording` ile başlangıç ve bitiş arasında ayrı kaydı otomatik XLSX olarak yenileyebilirsin. `Download all records · Excel` geçmişin tamamını verir; `SQLite Date-Range Explorer` Türkiye yerel tarihleriyle filtreleyip Excel, CSV ve PNG indirir.

Sonuçları dışarı almak için:

```powershell
.\.venv\Scripts\python.exe python\export_analysis.py
.\.venv\Scripts\python.exe -m pytest tests -q
```

**Dosya düzenleme:** firmware `.ino`, arayüz `python/app.py`, veri toplama `python/collector.py`, HTTP+SQLite `python/o52_core.py`, Excel `python/exports.py`, IP Finder `python/ip_finder.py`, tarih filtresi `python/date_reports.py`. Tamamı düzenlenebilir kaynak.

## Sınırlar ve güvenlik

- INA219 **motor sürücüsü besleme girişini** ölçer; mil hızı, tork, verimlilik veya gerçek motor sargı akımı ölçmez. PWM=120/180 RPM değildir. Hız ifadeleri yalnızca PWM seviyesidir; gerçek RPM kalibrasyon için harici takometre gerekir.
- ESP32 tarafında zaman aşımı ve yazılımsal alarm bulunur; bunlar **donanım aşırı akım sigortası ve kısa devre koruması değildir**. Daha önce motor çalışırken ortak 5V hattında ~1V düşüm görüldü; güç kaynağının CV/CC ve kablo temasını kontrol et.
- API key HTTP üzerinde açık iletilir; **yalnızca güvenilir yerel Wi-Fi**, internete yönlendirme yok. Evin/okulun izolasyonlu ağı farklı ise bağlantı olmayabilir. RFID UID doğrulaması taklit edilebilir.
- Grafik, kayıt ve altyapı kodları tamam olsa da ders raporunun `reading error`, `event latency`, `alert precision`, reliability ve enerji optimizasyon **gerçek deney sonuçları** ancak ölçülüp kaydedildikten sonra doldurulabilir. Doküman: `docs/EXPERIMENTS_AND_RUBRIC.md`.
- İki eski veritabanı karışmasın diye `data/energy_legacy.db` yalnızca arşivdir; yeni ölçümler için yeni SQLite otomatik yaratılır.
