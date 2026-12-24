#include "net.h"
#include <Arduino.h>

static const char *ntpServer = "pool.ntp.org";
static const long  gmtOffset_sec = 8 * 3600;   // Taiwan = UTC+8
static const int   daylightOffset_sec = 0;
static const unsigned long WIFI_CONNECT_TIMEOUT_MS = 30000;

void initWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(ssid, password);
  Serial.print("\n>> initWiFi(): connecting");
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED) {
    if (millis() - t0 > WIFI_CONNECT_TIMEOUT_MS) {
      Serial.println("\n>> initWiFi(): timed out, restarting...");
      ESP.restart();
    }
    Serial.print('.');
    delay(1000);
  }
  Serial.println("\n>> initWiFi(): connected, IP " + WiFi.localIP().toString());
}

void maintainWiFi() {
  static unsigned long lastCheck = 0;
  if (WiFi.status() == WL_CONNECTED || millis() - lastCheck < 15000) return;
  lastCheck = millis();
  Serial.println("\n>> maintainWiFi(): link lost, reconnecting...");
  WiFi.reconnect();
}

void setupTime() {
  configTime(gmtOffset_sec, daylightOffset_sec, ntpServer, "time.google.com");
  Serial.print("\n>> setupTime(): requesting NTP time");
  struct tm t;
  int tries = 0;
  while (!getLocalTime(&t, 1000) && tries < 10) { Serial.print('.'); tries++; }
  if (tries >= 10) {
    Serial.println("\n>> setupTime(): NTP failed (will retry in background)");
  } else {
    char buf[32];
    strftime(buf, sizeof(buf), "%Y-%m-%d %H:%M:%S", &t);
    Serial.printf("\n>> setupTime(): time = %s\n", buf);
  }
}

String ntpTimestampNow() {
  struct tm t;
  if (getLocalTime(&t, 0)) {  // 0 = never block loop() waiting for NTP
    char buf[32];
    strftime(buf, sizeof(buf), "%Y-%m-%d %H:%M:%S", &t);
    return String(buf);
  }
  char buf[32];
  snprintf(buf, sizeof(buf), "UPTIME %lus", millis() / 1000);
  return String(buf);
}
