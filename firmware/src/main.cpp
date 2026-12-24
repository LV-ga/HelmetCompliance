/*
 * Helmet Compliance Mapping -- ESP32 firmware
 * Milestone 2: Wi-Fi + Firebase.
 *
 *   - authenticates to Firebase (email/password user)
 *   - publishes a status heartbeat to  helmet/<uid>/nodes/<NODE_ID>/status
 *   - subscribes (SSE) to              helmet/<uid>/nodes/<NODE_ID>/command
 *       -> drives the awareness LED (ok=green / warn=yellow / alert=red / off)
 *   - acknowledges each command to     helmet/<uid>/nodes/<NODE_ID>/ack
 *
 * The PC server will write commands later; for now you can test the whole loop
 * by writing a command object in the Firebase console (see README).
 *
 * SAFETY: LEDs are still driven at low PWM duty (no series resistors yet).
 */

#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>

#include "secrets.h"
#include "node_config.h"
#include "led_control.h"
#include "net.h"
#include "firebase_node.h"
#include "google_root_ca.h"

// Wi-Fi credentials (from secrets.h)
const char *ssid = WIFI_SSID;
const char *password = WIFI_PASSWORD;

// Firebase credentials (from secrets.h)
const char *Web_API_KEY = FIREBASE_WEB_API_KEY;
const char *DATABASE_URL = FIREBASE_DATABASE_URL;
const char *USER_EMAIL = FIREBASE_USER_EMAIL;
const char *USER_PASSWORD = FIREBASE_USER_PASSWORD;

// Secure clients: one for requests, one dedicated to the SSE stream.
WiFiClientSecure ssl_client, stream_sslClient;
AsyncClientClass aClient(ssl_client), streamClient(stream_sslClient);

// Firebase auth + database objects.
UserAuth user_auth(Web_API_KEY, USER_EMAIL, USER_PASSWORD);
FirebaseApp app;
RealtimeDatabase Database;

void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\n>> Helmet node (Milestone 2: Wi-Fi + Firebase)");

  ledInit();
  ledSelfTest();  // quick boot sweep + ok/warn/alert preview

  initWiFi();
  setupTime();  // TLS needs real time to validate the Google certs

  ssl_client.setCACert(GOOGLE_ROOT_CA);
  ssl_client.setTimeout(60000);
  ssl_client.setHandshakeTimeout(5);
  stream_sslClient.setCACert(GOOGLE_ROOT_CA);
  stream_sslClient.setTimeout(60000);
  stream_sslClient.setHandshakeTimeout(5);

  initFirebaseNode();
}

void loop() {
  maintainWiFi();
  app.loop();            // keeps auth fresh + pumps async tasks (incl. the stream)
  firebaseNode_loop();   // periodic heartbeat
}
