#pragma once
#include <WiFi.h>
#include <WiFiClientSecure.h>

void initWiFi();      // connect (DHCP); restarts on timeout
void maintainWiFi();  // call in loop(): reconnect if the link drops
void setupTime();     // NTP sync (needed for TLS cert validation)
String ntpTimestampNow();  // "YYYY-MM-DD HH:MM:SS" or "UPTIME <s>s" fallback

extern const char *ssid;
extern const char *password;
