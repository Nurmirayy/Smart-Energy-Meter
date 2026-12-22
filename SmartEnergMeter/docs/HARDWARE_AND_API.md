# Bağlantı ve API sözleşmesi

**ESP32-S3 GPIO:** INA219 SDA8 SCL9; butonlar 10/11/12 (INPUT_PULLUP, karşı pin GND); LED NPN 2N3904 bazlar 13/14/15 (1k seri + 10k pull-down), her LED **ayrı 330Ω** dirence sahip; DRV8833 AIN1=4, AIN2=5, STBY=6; RC522 SCK16, MOSI17, MISO18, SS21, RST7; RC522 yalnızca **3V3**.

**Güç:** Regüle 5V+ iki INA219 VIN+ girişine ayrılır; LED INA219 0x40 VIN- yalnızca LED pozitif hatlarına, motor INA219 0x41 VIN- yalnızca DRV8833 VM. Negatif besleme, tüm GND ortak. ESP32 USB beslenir, harici 5V'ı ESP32 3V3'e bağlama. DRV8833 AO1/AO2 motor uçlarına, sürücü VM/GND yakınına 100–470µF (>=10V doğru polarite) + 100nF. Kart üzerindeki `STBY` etiketinin nSLEEP işlevi olduğunu kendi modülünden doğrula.

**HTTP:**
- GET `/capabilities`: `project: O52_HTTP_FINAL` ve API özellikleri; IP Finder ve arayüz yanlış sürümü reddeder.
- GET `/auth`: `X-API-Key` başlığıyla HTTP motor kimlik doğrulamasını güvenli şekilde **motoru çalıştırmadan** test eder (403 yanlış key).
- GET `/data` veya `/status`: `schema_version:1`, `boot_id` her yeniden başlatmada yeni, `uptime_ms`, LED/motor alt nesneleri, `led_groups`, `led_count`, `motor_running`, `pwm`, `motor_remaining_ms`, `motor_duration_ms`, `fault_locked`, `fault_reason`, `event_seq`, `wifi_rssi_dbm`.
- GET `/events?after=N`: 16 olay/sayfa, son 48 olay RAM'de, `gap` ve `oldest_seq/latest_seq`, `seq` artışlı. Collector sayfaları işler ve kayıp olayları raporlar. Güç kaybından önce SQLite'a aktarılamayan olaylar kurtarılamaz.
- POST `/motor` header `X-API-Key: <same-secret>`; body `action=start&duration_s=3..20&pwm=120..180` veya `action=stop`; 200 başarılı, 400 geçersiz, 403 yanlış anahtar, 409 kilit/besleme/çalışıyor. Motor bir Wi-Fi isteği daha almadan da süre sonunda kapanır. Arduino Serial `M`, `S`, `T,...` de hata ayıklama için korunur, normal uygulama COM4 kullanmaz.
- **Kasıtlı remote fault reset yok**, RFID fiziksel.

**Örnek denetim:**

```powershell
Invoke-RestMethod http://ESP32_IP/capabilities
Invoke-RestMethod http://ESP32_IP/data
# Motoru çalıştırmadan önce dashboard'da bağlantıyı ve beslemeyi doğrula.
```

**Güvenlik:** HTTP açık metin; internet port yönlendirmesi YAPMA. UID taklit edilebilir. INA219 kısa devre sigortası değildir. Kaynak derlemesini kendi Arduino IDE'nde doğrula; yazılım güvenlik sertifikası değildir.
