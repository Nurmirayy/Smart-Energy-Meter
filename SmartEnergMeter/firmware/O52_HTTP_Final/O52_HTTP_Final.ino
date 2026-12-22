
#include <Arduino.h>
#include <Wire.h>
#include <SPI.h>
#include <MFRC522.h>
#include <Adafruit_INA219.h>
#include <math.h>
#include <WiFi.h>
#include <WebServer.h>
#include "config.h"

// ==========================================
// O52 SMART ENERGY METER
// LED + MOTOR + DUAL INA219 + RFID
// ESP32-S3
// ==========================================

// ---------- WIFI: SET YOUR OWN 2.4 GHz NETWORK ----------
// Only change the two values below. Do not send passwords in chat.
const char* WIFI_SSID = O52_WIFI_SSID;
const char* WIFI_PASSWORD = O52_WIFI_PASSWORD;

WebServer webServer(80);
uint32_t lastWifiRetry = 0;
wl_status_t previousWifiStatus = WL_IDLE_STATUS;
uint32_t bootId = 0;
uint32_t eventSeq = 0;
static const uint8_t EVENT_CAP = 48;
struct StoredEvent {uint32_t seq, ms; String code; float ledMA, motorMA, motorV;};
StoredEvent eventRing[EVENT_CAP];


// Existing physical safety controls below are unchanged.

// ---------- INA219 ----------
const uint8_t SDA_PIN = 8;
const uint8_t SCL_PIN = 9;

Adafruit_INA219 inaLED(0x40);
Adafruit_INA219 inaMotor(0x41);

// ---------- LED BUTTONS ----------
const uint8_t BUTTON_PINS[3] = {10, 11, 12};
const uint8_t LED_PINS[3] = {13, 14, 15};

const uint32_t LED_TIME_MS = 10000;
const uint32_t DEBOUNCE_MS = 40;

bool ledOn[3] = {false, false, false};
uint32_t ledStarted[3] = {0, 0, 0};

bool buttonRaw[3] = {HIGH, HIGH, HIGH};
bool buttonStable[3] = {HIGH, HIGH, HIGH};
uint32_t buttonChanged[3] = {0, 0, 0};

// ---------- MOTOR ----------
const uint8_t AIN1 = 4;
const uint8_t AIN2 = 5;
const uint8_t STBY = 6;

// Variable motor control. Values are PWM duty, NOT measured motor RPM.
const uint8_t MOTOR_PWM_DEFAULT = 120;
const uint8_t MOTOR_PWM_MIN = 120;
const uint8_t MOTOR_PWM_MAX = 180;
const uint32_t MOTOR_RUN_MIN_MS = 3000;
const uint32_t MOTOR_RUN_MAX_MS = 20000;
uint8_t activeMotorPWM = MOTOR_PWM_DEFAULT;
uint32_t activeMotorRunMs = MOTOR_RUN_MIN_MS;
String motorCommandBuffer = "";

// Initial experimental limits.
// These are NOT certified hardware safety ratings.
const float CURRENT_LIMIT_MA = 600.0f;
const uint32_t CURRENT_HOLD_MS = 250;

const float LOW_VOLTAGE_V = 3.0f;
const uint32_t VOLTAGE_HOLD_MS = 150;

const float MIN_START_V = 4.5f;
const float MAX_START_V = 5.5f;

bool motorRunning = false;
uint32_t motorStarted = 0;

bool overCurrentActive = false;
uint32_t overCurrentStarted = 0;

bool lowVoltageActive = false;
uint32_t lowVoltageStarted = 0;

// ---------- RFID ----------
const uint8_t RFID_SCK = 16;
const uint8_t RFID_MOSI = 17;
const uint8_t RFID_MISO = 18;
const uint8_t RFID_SS = 21;
const uint8_t RFID_RST = 7;

MFRC522 rfid(RFID_SS, RFID_RST);

// FIRST CARD = AUTHORIZED
const byte ADMIN_UID[] = {
  0xE2, 0x2F, 0x3C, 0x02
};

// SECOND CARD = UNAUTHORIZED TEST CARD
const byte TEST_UID[] = {
  0x43, 0xF9, 0x53, 0x2D
};

// ---------- SYSTEM ----------
bool faultLocked = false;
String faultReason = "NONE";

// ---------- MEASUREMENTS ----------
struct Measurement {
  float voltage;
  float currentMA;
  float powerW;
  float energyWh;
};

Measurement led = {0, 0, 0, 0};
Measurement motor = {0, 0, 0, 0};

const uint32_t SAMPLE_MS = 100;
const uint32_t PRINT_MS = 500;
const uint32_t HEALTH_MS = 500;

uint32_t lastSample = 0;
uint32_t lastPrint = 0;
uint32_t lastHealth = 0;
uint32_t lastEnergy = 0;

// ==========================================
// WIFI: IP DISCOVERY AND READ-ONLY HTTP DATA
// ==========================================

void sendO52Data() {
  // Matches the dual-INA219 dashboard /data format.
  // USB/Serial measurements and physical safety logic stay unchanged.
  const int activeCount = (ledOn[0] ? 1 : 0) +
                          (ledOn[1] ? 1 : 0) +
                          (ledOn[2] ? 2 : 0);
  String json = "{\"schema_version\":1";
  json += ",\"boot_id\":" + String(bootId);
  json += ",\"uptime_ms\":" + String(millis());
  json += ",\"event_seq\":" + String(eventSeq);
  json += ",\"led\":{\"voltage_v\":" + String(led.voltage, 3);
  json += ",\"current_ma\":" + String(led.currentMA, 2);
  json += ",\"power_w\":" + String(led.powerW, 6);
  json += ",\"energy_wh\":" + String(led.energyWh, 9);
  json += ",\"valid\":true}";
  json += ",\"motor\":{\"voltage_v\":" + String(motor.voltage, 3);
  json += ",\"current_ma\":" + String(motor.currentMA, 2);
  json += ",\"power_w\":" + String(motor.powerW, 6);
  json += ",\"energy_wh\":" + String(motor.energyWh, 9);
  json += ",\"valid\":true}";
  json += ",\"led_groups\":[";
  for (int k = 0; k < 3; ++k) {
    if (k) json += ",";
    json += ledOn[k] ? "true" : "false";
  }
  json += "]";
  json += ",\"led_count\":" + String(activeCount);
  json += ",\"motor_running\":" + String(motorRunning ? "true" : "false");
  json += ",\"pwm\":" + String(motorRunning ? activeMotorPWM : 0);
  json += ",\"motor_duration_ms\":" + String(activeMotorRunMs);
  json += ",\"motor_remaining_ms\":" + String(motorRunning ? max(0L, (long)activeMotorRunMs - (long)(millis()-motorStarted)) : 0L);
  json += ",\"fault_locked\":" + String(faultLocked ? "true" : "false");
  json += ",\"fault_reason\":\"" + faultReason + "\"";
  json += ",\"wifi_rssi_dbm\":" + String(WiFi.RSSI());
  json += ",\"total_load_power_w\":" + String(led.powerW + motor.powerW, 6);
  json += ",\"total_load_energy_wh\":" + String(led.energyWh + motor.energyWh, 9);
  json += "}";
  webServer.sendHeader("Cache-Control", "no-store");
  webServer.send(200, "application/json", json);
}


// ----- HTTP control (local LAN only) -----
// The server never exposes remote RFID reset or LED on/off.
void startMotor(uint8_t requestedPWM, uint32_t requestedDurationMs);
void stopMotor();
void eventLog(const String &name);
bool sensorOnline(uint8_t address);
void triggerFault(const String &reason);

bool requestAuthorized() {
  const String secret=String(O52_API_KEY);
  const String supplied=webServer.header("X-API-Key");
  if(secret.length()<16 || secret=="REPLACE_WITH_RANDOM_16_OR_MORE_CHARS" || supplied!=secret) {
    webServer.send(403,"application/json","{\"error\":\"UNAUTHORIZED_API_KEY\"}");
    return false;
  }
  return true;
}

void handleAuthHttp() {
  if(!requestAuthorized())return;
  webServer.send(200,"application/json","{\"ok\":true,\"access\":\"motor_http\"}");
}

void handleMotorHttp() {
  if(!requestAuthorized())return;
  String action=webServer.arg("action");
  if(action=="stop") {
    bool wasRunning=motorRunning;
    stopMotor();
    if(wasRunning)eventLog("MOTOR_MANUAL_STOP_HTTP");
    webServer.send(200,"application/json","{\"ok\":true,\"status\":\"STOPPED\"}");
    return;
  }
  if(action!="start") {
    webServer.send(400,"application/json","{\"error\":\"INVALID_ACTION\"}");return;
  }
  String secondsText=webServer.arg("duration_s");
  String pwmText=webServer.arg("pwm");
  if(secondsText.length()==0 || pwmText.length()==0) {
    webServer.send(400,"application/json","{\"error\":\"MISSING_PARAMETERS\"}");return;
  }
  for(size_t i=0;i<secondsText.length();i++)if(secondsText[i]<'0'||secondsText[i]>'9') {
    webServer.send(400,"application/json","{\"error\":\"BAD_DURATION\"}");return;
  }
  for(size_t i=0;i<pwmText.length();i++)if(pwmText[i]<'0'||pwmText[i]>'9') {
    webServer.send(400,"application/json","{\"error\":\"BAD_PWM\"}");return;
  }
  long duration=secondsText.toInt(),pwm=pwmText.toInt();
  if(duration<3||duration>20||pwm<120||pwm>180){
    webServer.send(400,"application/json","{\"error\":\"OUT_OF_RANGE\"}");return;
  }
  if(faultLocked){
    webServer.send(409,"application/json","{\"error\":\"FAULT_LOCKED\"}");return;
  }
  if(motorRunning){
    webServer.send(409,"application/json","{\"error\":\"MOTOR_ALREADY_RUNNING\"}");return;
  }
  if(!sensorOnline(0x41)){
    triggerFault("MOTOR_SENSOR_LOST");
    webServer.send(409,"application/json","{\"error\":\"MOTOR_SENSOR_LOST\"}");return;
  }
  float voltage=inaMotor.getBusVoltage_V();
  if(!isfinite(voltage)||voltage<MIN_START_V||voltage>MAX_START_V){
    webServer.send(409,"application/json","{\"error\":\"INVALID_MOTOR_SUPPLY\"}");return;
  }
  startMotor((uint8_t)pwm,(uint32_t)duration*1000UL);
  if(!motorRunning){
    webServer.send(409,"application/json","{\"error\":\"MOTOR_NOT_STARTED\"}");return;
  }
  String response="{\"ok\":true,\"status\":\"RUNNING\",\"pwm\":"+String(activeMotorPWM);
  response+=",\"duration_s\":"+String(duration)+"}";
  webServer.send(200,"application/json",response);
}

void handleEventsHttp() {
  uint32_t after=(uint32_t)webServer.arg("after").toInt();
  uint32_t oldest=eventSeq>=EVENT_CAP?eventSeq-EVENT_CAP+1:(eventSeq?1:0);
  bool gap=oldest!=0 && after<oldest-1;
  // Paged 16 events to avoid large String allocations and blocking local safety.
  String payload="{\"boot_id\":"+String(bootId)+",\"latest_seq\":"+String(eventSeq);
  payload+=",\"oldest_seq\":"+String(oldest)+",\"gap\":"+String(gap?"true":"false")+",\"events\":[";
  uint8_t count=0;
  for(uint32_t seq=oldest;seq>0 && seq<=eventSeq && count<16;seq++){
    if(seq<=after)continue;
    const StoredEvent &e=eventRing[(seq-1)%EVENT_CAP];
    if(e.seq!=seq)continue;
    if(count++)payload+=",";
    payload+="{\"seq\":"+String(e.seq)+",\"uptime_ms\":"+String(e.ms);
    payload+=",\"code\":\""+e.code+"\",\"led_current_ma\":"+String(e.ledMA,2);
    payload+=",\"motor_current_ma\":"+String(e.motorMA,2);
    payload+=",\"motor_voltage_v\":"+String(e.motorV,3)+"}";
  }
  payload+="]}";
  webServer.sendHeader("Cache-Control","no-store");
  webServer.send(200,"application/json",payload);
}

void handleCapabilities() {
  webServer.sendHeader("Cache-Control", "no-store");
  webServer.send(200,"application/json",
   "{\"project\":\"O52_HTTP_FINAL\",\"schema_version\":1,\"http_motor\":true,"
   "\"http_events\":true,\"motor_pwm_min\":120,\"motor_pwm_max\":180,"
   "\"motor_duration_min_s\":3,\"motor_duration_max_s\":20,\"rfid_reset\":\"physical_only\"}");
}

void initWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD); // non-blocking: LED/motor/RFID continue
  lastWifiRetry = millis();
  previousWifiStatus = WiFi.status();
  webServer.on("/data", HTTP_GET, sendO52Data);
  webServer.on("/status", HTTP_GET, sendO52Data);
  webServer.on("/events", HTTP_GET, handleEventsHttp);
  webServer.on("/capabilities", HTTP_GET, handleCapabilities);
  webServer.on("/motor", HTTP_POST, handleMotorHttp);
  webServer.on("/auth", HTTP_GET, handleAuthHttp);
  const char* watchedHeaders[] = {"X-API-Key"};
  webServer.collectHeaders(watchedHeaders, 1);
  webServer.begin();
  Serial.println("[WIFI] Connecting to configured 2.4 GHz network...");
}

void serviceWiFi() {
  wl_status_t status = WiFi.status();
  if (status == WL_CONNECTED && previousWifiStatus != WL_CONNECTED) {
    Serial.print("[WIFI] CONNECTED | ESP32 IP: ");
    Serial.println(WiFi.localIP());
    Serial.print("[WIFI] DATA URL: http://");
    Serial.print(WiFi.localIP());
    Serial.println("/data");
  } else if (status != WL_CONNECTED && previousWifiStatus == WL_CONNECTED) {
    Serial.println("[WIFI] DISCONNECTED. Local controls remain available.");
  }
  previousWifiStatus = status;
  if (status != WL_CONNECTED && (uint32_t)(millis() - lastWifiRetry) >= 15000) {
    lastWifiRetry = millis();
    Serial.printf("[WIFI] Not connected, status=%d, retrying...\n", (int)status);
    WiFi.disconnect();
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  }
  if (status == WL_CONNECTED) webServer.handleClient();
}

// ==========================================
// HELPERS
// ==========================================

void eventLog(const String &name) {
  ++eventSeq;
  StoredEvent &e = eventRing[(eventSeq-1) % EVENT_CAP];
  e.seq=eventSeq; e.ms=millis(); e.code=name;
  e.ledMA=led.currentMA; e.motorMA=motor.currentMA; e.motorV=motor.voltage;
  Serial.print("[EVENT] ");
  Serial.print(millis());
  Serial.print(" ms | ");
  Serial.println(name);
}

bool sensorOnline(uint8_t address) {
  Wire.beginTransmission(address);
  return Wire.endTransmission() == 0;
}

void stopMotor() {
  digitalWrite(STBY, LOW);
  analogWrite(AIN1, 0);
  digitalWrite(AIN2, LOW);

  motorRunning = false;
  overCurrentActive = false;
  lowVoltageActive = false;
}

void turnOffAllLEDs() {
  for (int i = 0; i < 3; i++) {
    ledOn[i] = false;
    ledStarted[i] = 0;
    digitalWrite(LED_PINS[i], LOW);
  }
}

void updateLEDOutputs() {
  for (int i = 0; i < 3; i++) {
    digitalWrite(
      LED_PINS[i],
      (!faultLocked && ledOn[i]) ? HIGH : LOW
    );
  }
}

// ==========================================
// FAULT PROTECTION
// ==========================================

void triggerFault(const String &reason) {
  if (faultLocked) return;

  faultLocked = true;

  // Stop loads immediately.
  stopMotor();
  turnOffAllLEDs();

  faultReason = reason;

  eventLog("FAULT_" + reason);

  Serial.println();
  Serial.println("=========================");
  Serial.println("     FAULT LOCKED");
  Serial.print("Reason: ");
  Serial.println(reason);
  Serial.println("Loads: OFF");
  Serial.println("Reset requires ADMIN RFID.");
  Serial.println("=========================");
}

bool safeToReset() {
  if (!sensorOnline(0x40) ||
      !sensorOnline(0x41)) {
    Serial.println(
      "[RESET DENIED] Sensor communication error."
    );
    return false;
  }

  // Both load requests must remain OFF.
  if (motorRunning) return false;

  for (int i = 0; i < 3; i++) {
    if (digitalRead(BUTTON_PINS[i]) == LOW ||
        buttonStable[i] == LOW) {
      Serial.println(
        "[RESET DENIED] Release all buttons."
      );
      return false;
    }
  }

  float voltage = inaMotor.getBusVoltage_V();

  if (!isfinite(voltage) ||
      voltage < MIN_START_V ||
      voltage > MAX_START_V) {
    Serial.println(
      "[RESET DENIED] Check 5V power supply."
    );
    return false;
  }

  return true;
}

void authorizedReset() {
  if (!faultLocked) {
    eventLog("RFID_ADMIN_NO_FAULT");
    return;
  }

  if (!safeToReset()) {
    eventLog("RFID_RESET_DENIED_UNSAFE");
    return;
  }

  stopMotor();
  turnOffAllLEDs();

  faultReason = "NONE";
  faultLocked = false;

  eventLog("RFID_AUTHORIZED_RESET");
  Serial.println("[SYSTEM] Fault lock removed.");
  Serial.println("[SYSTEM] All loads remain OFF.");
}

// ==========================================
// RFID AUTHENTICATION
// ==========================================

bool uidMatches(
  const byte *expected,
  byte expectedSize
) {
  if (rfid.uid.size != expectedSize) {
    return false;
  }

  for (byte i = 0; i < expectedSize; i++) {
    if (rfid.uid.uidByte[i] != expected[i]) {
      return false;
    }
  }

  return true;
}

void checkRFID() {
  if (!rfid.PICC_IsNewCardPresent()) return;
  if (!rfid.PICC_ReadCardSerial()) return;

  Serial.print("[RFID] UID: ");

  for (byte i = 0; i < rfid.uid.size; i++) {
    if (rfid.uid.uidByte[i] < 16) {
      Serial.print("0");
    }

    Serial.print(rfid.uid.uidByte[i], HEX);

    if (i + 1 < rfid.uid.size) {
      Serial.print(":");
    }
  }

  Serial.println();

  bool admin = uidMatches(
    ADMIN_UID, sizeof(ADMIN_UID)
  );

  bool testCard = uidMatches(
    TEST_UID, sizeof(TEST_UID)
  );

  if (admin) {
    eventLog("RFID_ADMIN_ACCEPTED");
    authorizedReset();
  } else {
    eventLog("RFID_ACCESS_DENIED");

    if (testCard) {
      Serial.println("[RFID] Known test card.");
    } else {
      Serial.println("[RFID] Unknown card.");
    }

    Serial.println("[RFID] Reset not permitted.");
  }

  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();
}

// ==========================================
// LED BUTTON CONTROL
// ==========================================

void onButtonPressed(int index) {
  if (faultLocked) {
    eventLog("BUTTON_BLOCKED");
    return;
  }

  ledOn[index] = true;
  ledStarted[index] = millis();

  eventLog(
    "BUTTON_" + String(index + 1) +
    "_TIMER_REFRESHED"
  );

  // 1 + 1 + 2 = four LEDs.
  if (ledOn[0] && ledOn[1] && ledOn[2]) {
    triggerFault("LED_LOAD_LIMIT");
    return;
  }

  updateLEDOutputs();
}

void readButtons() {
  uint32_t now = millis();

  for (int i = 0; i < 3; i++) {
    bool raw = digitalRead(BUTTON_PINS[i]);

    if (raw != buttonRaw[i]) {
      buttonRaw[i] = raw;
      buttonChanged[i] = now;
    }

    if ((uint32_t)(now - buttonChanged[i])
        >= DEBOUNCE_MS) {

      if (raw != buttonStable[i]) {
        buttonStable[i] = raw;

        if (raw == LOW) {
          onButtonPressed(i);
        }
      }
    }
  }
}

void updateLEDTimers() {
  if (faultLocked) return;

  uint32_t now = millis();

  for (int i = 0; i < 3; i++) {
    if (ledOn[i] &&
        (uint32_t)(now - ledStarted[i])
        >= LED_TIME_MS) {

      ledOn[i] = false;

      eventLog(
        "LED_GROUP_" + String(i + 1) +
        "_TIMEOUT"
      );
    }
  }

  updateLEDOutputs();
}

// ==========================================
// MOTOR CONTROL
// ==========================================

void startMotor(uint8_t requestedPWM = MOTOR_PWM_DEFAULT, uint32_t requestedDurationMs = MOTOR_RUN_MIN_MS) {
  if (requestedPWM < MOTOR_PWM_MIN || requestedPWM > MOTOR_PWM_MAX ||
      requestedDurationMs < MOTOR_RUN_MIN_MS || requestedDurationMs > MOTOR_RUN_MAX_MS) {
    Serial.println("[MOTOR] REJECTED_INVALID_PARAMETERS");
    return;
  }
  if (faultLocked) {
    Serial.println("[MOTOR] Blocked by fault.");
    return;
  }

  if (motorRunning) {
    Serial.println("[MOTOR] Already running.");
    return;
  }

  if (!sensorOnline(0x41)) {
    triggerFault("MOTOR_SENSOR_LOST");
    return;
  }

  float voltage = inaMotor.getBusVoltage_V();

  if (!isfinite(voltage) ||
      voltage < MIN_START_V ||
      voltage > MAX_START_V) {
    Serial.println(
      "[MOTOR] Start denied: supply voltage."
    );
    return;
  }

  overCurrentActive = false;
  lowVoltageActive = false;

  digitalWrite(AIN2, LOW);
  activeMotorPWM = requestedPWM;
  activeMotorRunMs = requestedDurationMs;
  analogWrite(AIN1, activeMotorPWM);
  digitalWrite(STBY, HIGH);

  motorRunning = true;
  motorStarted = millis();

  eventLog("MOTOR_STARTED");
  Serial.printf("[MOTOR] RUNNING PWM=%u DURATION_MS=%lu\n",
                activeMotorPWM, (unsigned long)activeMotorRunMs);
}

void updateMotorTimeout() {
  if (!motorRunning) return;

  if ((uint32_t)(millis() - motorStarted)
      >= activeMotorRunMs) {

    stopMotor();
    eventLog("MOTOR_AUTO_STOP");
  }
}

// ==========================================
// INA219 READING
// ==========================================

bool readINA(
  Adafruit_INA219 &sensor,
  Measurement &result
) {
  float voltage = sensor.getBusVoltage_V();
  float current = sensor.getCurrent_mA();

  if (!isfinite(voltage) ||
      !isfinite(current)) {
    return false;
  }

  result.voltage = voltage;
  result.currentMA = current;

  float positiveCurrent = max(0.0f, current);

  result.powerW =
    voltage * positiveCurrent / 1000.0f;

  return true;
}

void sampleSensors() {
  uint32_t now = millis();

  if ((uint32_t)(now - lastSample)
      < SAMPLE_MS) return;

  lastSample = now;

  if (!readINA(inaLED, led) ||
      !readINA(inaMotor, motor)) {
    triggerFault("SENSOR_READ_ERROR");
    return;
  }

  if (lastEnergy != 0) {
    float hours =
      (uint32_t)(now - lastEnergy) /
      3600000.0f;

    if (hours <= 1.0f / 3600.0f) {
      led.energyWh += led.powerW * hours;
      motor.energyWh += motor.powerW * hours;
    }
  }

  lastEnergy = now;
}

// ==========================================
// MOTOR PROTECTION
// ==========================================

void checkMotorSafety() {
  if (!motorRunning || faultLocked) return;

  uint32_t now = millis();

  if (motor.currentMA > CURRENT_LIMIT_MA) {
    if (!overCurrentActive) {
      overCurrentActive = true;
      overCurrentStarted = now;
    } else if (
      (uint32_t)(now - overCurrentStarted)
      >= CURRENT_HOLD_MS
    ) {
      triggerFault("MOTOR_OVERCURRENT");
      return;
    }
  } else {
    overCurrentActive = false;
  }

  if (motor.voltage < LOW_VOLTAGE_V) {
    if (!lowVoltageActive) {
      lowVoltageActive = true;
      lowVoltageStarted = now;
    } else if (
      (uint32_t)(now - lowVoltageStarted)
      >= VOLTAGE_HOLD_MS
    ) {
      triggerFault("MOTOR_UNDERVOLTAGE");
      return;
    }
  } else {
    lowVoltageActive = false;
  }
}

void checkSensors() {
  uint32_t now = millis();

  if ((uint32_t)(now - lastHealth)
      < HEALTH_MS) return;

  lastHealth = now;

  if (!sensorOnline(0x40) ||
      !sensorOnline(0x41)) {
    triggerFault("INA219_COMMUNICATION");
  }
}

// ==========================================
// SERIAL COMMANDS
// ==========================================

// Valid serial protocol: T,<seconds>,<pwm>\n ; S ; M (legacy 3s / PWM120) ; R denied.
// Stop commands are processed immediately, even with incomplete T input.
void handleMotorLine(const String &line) {
  if (!line.startsWith("T,")) {
    Serial.println("[MOTOR] REJECTED_UNKNOWN_COMMAND");
    return;
  }
  int comma = line.indexOf(',', 2);
  if (comma < 0) { Serial.println("[MOTOR] REJECTED_BAD_FORMAT"); return; }
  String durationText = line.substring(2, comma);
  String pwmText = line.substring(comma+1);
  if (durationText.length() == 0 || pwmText.length() == 0) {
    Serial.println("[MOTOR] REJECTED_BAD_FORMAT"); return;
  }
  for (size_t i=0;i<durationText.length();i++) {
    if (durationText[i]<'0' || durationText[i]>'9') {
      Serial.println("[MOTOR] REJECTED_BAD_FORMAT"); return;
    }
  }
  for (size_t i=0;i<pwmText.length();i++) {
    if (pwmText[i]<'0' || pwmText[i]>'9') {
      Serial.println("[MOTOR] REJECTED_BAD_FORMAT"); return;
    }
  }
  long seconds = durationText.toInt();
  long pwm = pwmText.toInt();
  if (seconds < 3 || seconds > 20 || pwm < MOTOR_PWM_MIN || pwm > MOTOR_PWM_MAX) {
    Serial.println("[MOTOR] REJECTED_RANGE"); return;
  }
  startMotor((uint8_t)pwm, (uint32_t)seconds * 1000UL);
}

void checkSerial() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == 'S' || c == 's') {
      motorCommandBuffer = "";
      stopMotor();
      eventLog("MOTOR_MANUAL_STOP");
      continue;
    }
    if (c == 'R' || c == 'r') {
      // Do not allow UART reset; only RFID can clear the fault latch.
      Serial.println("[DENIED] Use authorized RFID to reset.");
      continue;
    }
    if (c == 'M' || c == 'm') {
      // Legacy compatibility: do not start on single M inside a T line.
      if (motorCommandBuffer.length() == 0) startMotor();
      continue;
    }
    if (c == '\n' || c == '\r') {
      if (motorCommandBuffer.length()) handleMotorLine(motorCommandBuffer);
      motorCommandBuffer = "";
      continue;
    }
    if (motorCommandBuffer.length() < 40) motorCommandBuffer += c;
    else { motorCommandBuffer = ""; Serial.println("[MOTOR] REJECTED_TOO_LONG"); }
  }
}

// ==========================================
// DISPLAY
// ==========================================

void printStatus() {
  uint32_t now = millis();

  if ((uint32_t)(now - lastPrint)
      < PRINT_MS) return;

  lastPrint = now;

  int count =
    (ledOn[0] ? 1 : 0) +
    (ledOn[1] ? 1 : 0) +
    (ledOn[2] ? 2 : 0);

  Serial.println();
  Serial.println("========== O52 ==========");

  Serial.print("LED count: ");
  Serial.println(count);

  Serial.print("LED Voltage: ");
  Serial.print(led.voltage, 3);
  Serial.println(" V");

  Serial.print("LED Current: ");
  Serial.print(led.currentMA, 2);
  Serial.println(" mA");

  Serial.print("LED Power: ");
  Serial.print(led.powerW, 5);
  Serial.println(" W");

  Serial.print("Motor: ");
  Serial.println(
    motorRunning ? "RUNNING" : "STOPPED"
  );

  Serial.print("Motor Voltage: ");
  Serial.print(motor.voltage, 3);
  Serial.println(" V");

  Serial.print("Motor Current: ");
  Serial.print(motor.currentMA, 2);
  Serial.println(" mA");

  Serial.print("Motor Power: ");
  Serial.print(motor.powerW, 5);
  Serial.println(" W");

  Serial.print("Total Load Power: ");
  Serial.print(
    led.powerW + motor.powerW, 5
  );
  Serial.println(" W");

  Serial.print("LED Energy: ");
  Serial.print(led.energyWh, 7);
  Serial.println(" Wh");

  Serial.print("Motor Energy: ");
  Serial.print(motor.energyWh, 7);
  Serial.println(" Wh");

  Serial.print("Status: ");
  Serial.println(
    faultLocked ? "FAULT_LOCKED" : "NORMAL"
  );

  Serial.print("Reason: ");
  Serial.println(faultReason);

  Serial.println("=========================");
}

// ==========================================
// SETUP
// ==========================================

void setup() {
  // Outputs start LOW.
  digitalWrite(STBY, LOW);
  pinMode(STBY, OUTPUT);

  digitalWrite(AIN1, LOW);
  pinMode(AIN1, OUTPUT);

  digitalWrite(AIN2, LOW);
  pinMode(AIN2, OUTPUT);

  for (int i = 0; i < 3; i++) {
    digitalWrite(LED_PINS[i], LOW);
    pinMode(LED_PINS[i], OUTPUT);

    pinMode(BUTTON_PINS[i], INPUT_PULLUP);

    buttonRaw[i] = digitalRead(BUTTON_PINS[i]);
    buttonStable[i] = buttonRaw[i];
    buttonChanged[i] = millis();
  }

  Serial.begin(115200);
  delay(1000);
  bootId=esp_random(); if(bootId==0)bootId=1;

  Wire.begin(SDA_PIN, SCL_PIN);
  Wire.setClock(100000);

  if (!inaLED.begin(&Wire) ||
      !inaMotor.begin(&Wire)) {

    stopMotor();
    turnOffAllLEDs();

    Serial.println(
      "[ERROR] INA219 initialization failed."
    );

    while (true) delay(1000);
  }

  inaLED.setCalibration_32V_2A();
  inaMotor.setCalibration_32V_2A();

  analogWriteResolution(AIN1, 8);
  analogWriteFrequency(AIN1, 1000);
  analogWrite(AIN1, 0);

  // RFID initialization.
  pinMode(RFID_SS, OUTPUT);
  digitalWrite(RFID_SS, HIGH);

  SPI.begin(
    RFID_SCK,
    RFID_MISO,
    RFID_MOSI,
    RFID_SS
  );

  rfid.PCD_Init();
  delay(100);

  byte version = rfid.PCD_ReadRegister(
    MFRC522::VersionReg
  );

  Serial.print("[RFID] Version: 0x");
  Serial.println(version, HEX);

  if (version == 0x00 || version == 0xFF) {
    stopMotor();
    turnOffAllLEDs();

    Serial.println(
      "[ERROR] RFID reader not responding."
    );

    while (true) delay(1000);
  }

  stopMotor();
  turnOffAllLEDs();

  Serial.println();
  Serial.println("O52 SMART ENERGY METER");
  Serial.println("[OK] INA219 LED: 0x40");
  Serial.println("[OK] INA219 MOTOR: 0x41");
  Serial.println("[OK] RFID initialized");
  Serial.println("[OK] Loads OFF");

  Serial.println("COMMANDS:");
  Serial.println("M = Motor 3s / PWM120 legacy test");
  Serial.println("T,3..20,120..180 followed by newline = variable run");
  Serial.println("S = Stop motor");
  Serial.println("R = Denied; use RFID");

  Serial.println("SYSTEM READY");
  eventLog("BOOT");
  initWiFi();
}

// ==========================================
// LOOP
// ==========================================

void loop() {
  checkSerial();

  readButtons();
  updateLEDTimers();

  checkSensors();
  sampleSensors();

  checkMotorSafety();
  updateMotorTimeout();

  checkRFID();
  printStatus();
  serviceWiFi();

  delay(2);
}
