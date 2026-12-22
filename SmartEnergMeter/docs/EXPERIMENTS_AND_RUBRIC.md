# O52 Ders İsterleri ve Gerçek Deney Planı

Kaynak: `IoT_Project_Topics_Research_Implementation_2026.xlsx`, `All Projects` satır O52 ve `Project Details` kurs dokümanı.

| İster | Kod karşılığı | Kanıt / kalan görev |
|---|---|---|
| Smart utilities / düşük voltajlı demo | 5V LED + 5V motor, INA219 0x40/0x41 | Devre fotoğrafı, bağlantı şeması, besleme CV/CC |
| Sensing | I²C iki sensör / sampleSensors | Referans DMM ile ölçüm hatası |
| Connectivity | ESP32 Wi-Fi/HTTP `/data`, `/motor`, `/events` | IP bulma, HTTP başarı ve bağlantı kesintisi testleri |
| Data processing | ESP32 kurallar, 3–20s otomatik kapanma, Python ingestion | Olay örneği, alarm TP/FP/FN/TN |
| Visualization/actuation | Streamlit, grafikli dashboard, Excel ve HTTP motor | Ekran görüntüleri ve fiziksel yük tepkisi |
| Architecture/decisions | Ayrı I²C kanallar, RFID reset, event ring, bağımsız collector | Kararların gerekçesi ve limitleri |
| Reading error | `reference_readings` ve `export_analysis.py` | 10+ DMM eşleştirilmiş ölçüm / durum; MAE ve % hata |
| Event latency | Firmware `uptime_ms` + log, manuel harici enstrümantasyon | Gerçek event-to-off için osiloskop veya senkron iki kanal testi; HTTP yanıt gecikmesi tek başına yeterli değil |
| Alert precision | `ground_truth` etiketli olaylar, TP FP FN TN | Normal/yüksek durumlarda kontrollü pozitif ve negatif testler; precision/recall/F1 |
| Reliability | `collector_log` hata kayıtları, `event_seq`, `boot_id` | Wi-Fi kesintisi, reboot, halka taşması, başarısız istem |
| Power usage | W, Wh, LED/motor ayrı enerji | Aynı servis talebiyle LED timeout vs referans, PWM testleri; tüketim yalnız yükler |

## Deney dizisi

1. **A1 Kalibrasyon:** LED kapalı, 1 LED, 2 LED, 3 LED ve motor boşta PWM120, 150, 180. DMM ile besleme/akım karşılaştırmasını `Add reference multimeter reading` alanına gir. 4 LED politika nedeniyle aynı anda stabil halde yanmaz; sınır aşımı olayını ayrıca incele.
2. **A2 Motor kontrolü:** Her PWM 120/150/180 için 3s test; kablo/besleme normal olduğunda 5s, 10s, 20s testlerine kademeli geç. Üç saniye sonrası eski test normal; yeni firmware 20s sınırı yerel uygular. Sıcaklık/koruma eşiğini kaydet. Kasıtlı stall/kısa devre yapma.
3. **A3 LED zamanlayıcı:** Her buton 10s, yenileme, dört LED politika hatası; yetkisiz kart reddi, yetkili kartla güvenli reset; tarihli olay CSV.
4. **A4 Dayanıklılık:** Collector çalışırken ağ kesilmesi/geri gelmesi, ESP32 reset; SQLite sayıları, `EVENT_GAP` sayısı, enerji sayaçlarının boot bazında sıfırlanması. Yüklerin yerel zamanlayıcılarını doğrula.
5. **A5 Alarm precision:** `ground_truth` içine beklenen ve gözlenen alarmları gerçek fiziksel veya **benzetilmiş yazılım** koşullarını ayrı belirterek etiketle. TP/FP/FN/TN, precision, recall, F1; belirsiz paydalarda N/A.
6. **A6 Latency:** HTTP istek yanıt süresi ağ gecikmesini verir, fiziksel algılama/kapama süresi değildir. Gerçek süre için senkron tetikleme + osiloskopla yük akımı/anahtarlama geçişi ölç. Ölçmeden bir gecikme sonucu raporlama.
7. **A7 Optimizasyon:** Aynı koşullarda LED süreyle kapama vs kasıtlı kontrollü alternatif referans; enerji tasarrufu = 100*(E_ref-E_policy)/E_ref. Hizmet kalitesi farkını yaz.

## Rapor düzeni

Abstract → Introduction → 10 ilgili çalışma karşılaştırması → Requirements / design rationale → Circuit & IoT architecture → Firmware state machine & security → Database / dashboard → Experimental setup → Results (MAE, latency, precision, reliability, power) → Limitations → Conclusion → References (IEEE/APA) → appendices (screenshots, raw records, source ZIP).

**Önemli:** Proje dokümanında *Practical Implementation* için çalışan prototip, mimari ve deneysel sonuç şarttır; **30 makale şartı Research option** içindir. Bu projede önceki çalışma planımıza göre 10 çalışma başlangıç karşılaştırması tutulmuştur. Bunların sonuçları gözden geçirilmeden sayısal iddia kurma.
