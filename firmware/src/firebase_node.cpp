#include "firebase_node.h"
#include "net.h"
#include "node_config.h"
#include "led_control.h"
#include <Arduino.h>

static String uid;
static String statusPath, commandPath, ackPath;
static unsigned long lastBeat = 0;
static String lastState = "off";

static void fbProcess(AsyncResult &r);
static void onCommand(AsyncResult &r);
static void publishAck(const String &cmdId, const String &state, int gpio);

void initFirebaseNode() {
  Serial.println("\n>> initFirebaseNode(): authenticating...");
  initializeApp(aClient, app, getAuth(user_auth), fbProcess, "authTask");
  app.getApp<RealtimeDatabase>(Database);
  Database.url(DATABASE_URL);

  unsigned long t0 = millis();
  while (!app.ready() && millis() - t0 < 15000) { delay(100); Serial.print('.'); }
  if (!app.ready()) {
    Serial.println("\n>> initFirebaseNode(): auth timed out!");
    return;
  }

  uid = app.getUid().c_str();
  Serial.printf("\n>> initFirebaseNode(): User UID: %s\n", uid.c_str());

  // All node data lives under helmet/<uid>/nodes/<NODE_ID> (matches the rules).
  String base = String("helmet/") + uid + "/nodes/" + NODE_ID;
  statusPath  = base + "/status";
  commandPath = base + "/command";
  ackPath     = base + "/ack";
  Serial.println(">> status  path: " + statusPath);
  Serial.println(">> command path: " + commandPath);
  Serial.println(">> ack     path: " + ackPath);

  // Stream (SSE) the command node; onCommand fires on every change.
  Database.get(streamClient, commandPath.c_str(), onCommand, true);
  Serial.println(">> listening for commands (write {\"state\":\"alert\",\"cmd_id\":\"t1\"} there)...");
}

// Fires on command-node changes. SSE payload looks like:
//   event: put
//   data: {"path":"/","data":{"state":"alert","cmd_id":"t1","ts":"..."}}
static void onCommand(AsyncResult &r) {
  if (!r.available()) return;  // also fires for stream connect/keepalive events
  String raw = String(r.c_str());
  if (raw.indexOf("keep-alive") >= 0) return;   // stream heartbeat, ignore quietly
  Serial.println(">> [cmd] raw event: " + raw); // DEBUG: shows the exact SSE payload

  int di = raw.indexOf("data:");
  if (di == -1) return;
  String jsonData = raw.substring(di + 5);
  jsonData.trim();
  if (jsonData == "null" || jsonData.indexOf("\"data\":null") >= 0) return;  // empty command node

  FirebaseJson json;
  if (!json.setJsonData(jsonData)) { Serial.println(">> [cmd] payload not JSON, skip"); return; }

  String state, cmdId;
  FirebaseJsonData v;

  // Shape A: event wrapper {"path":"/","data":{...}}  (whole object written)
  FirebaseJsonData d;
  if (json.get(d, "data")) {
    FirebaseJson inner;
    if (inner.setJsonData(d.stringValue)) {       // data is an object
      if (inner.get(v, "state"))  state = v.stringValue;
      if (inner.get(v, "cmd_id")) cmdId = v.stringValue;
    }
    // Shape B: single-field patch {"path":"/state","data":"alert"}
    if (state.length() == 0) {
      FirebaseJsonData p;
      if (json.get(p, "path") && p.stringValue.endsWith("state")) {
        state = d.stringValue;                    // data is the scalar value
      }
    }
  }

  // Shape C: payload IS the command object {"state":"alert","cmd_id":"t1"}
  if (state.length() == 0) {
    if (json.get(v, "state"))  state = v.stringValue;
    if (json.get(v, "cmd_id")) cmdId = v.stringValue;
  }

  if (state.length() == 0) { Serial.println(">> [cmd] no 'state' here, ignoring"); return; }

  Serial.println(">> command state = " + state + (cmdId.length() ? ("  cmd_id=" + cmdId) : ""));
  int gpio = ledApplyState(state);
  lastState = state;
  publishAck(cmdId, state, gpio);
}

static void publishAck(const String &cmdId, const String &state, int gpio) {
  FirebaseJson j;
  j.set("ack_of", cmdId.length() ? cmdId : String("(none)"));
  j.set("ts", ntpTimestampNow());
  j.set("applied_state", state);
  j.set("applied_gpio", gpio);
  String body; j.toString(body);
  Serial.println(">> ACK -> " + body);
  Database.update<object_t>(aClient, ackPath, object_t(body), fbProcess, "ack");
}

void firebaseNode_loop() {
  if (!app.ready()) return;
  unsigned long now = millis();
  if (now - lastBeat < HEARTBEAT_MS) return;
  lastBeat = now;

  FirebaseJson j;
  j.set("node_id", String(NODE_ID));
  j.set("zone_id", String(ZONE_ID));
  j.set("fw", String(FW_VERSION));
  j.set("uptime_s", (int)(millis() / 1000));
  j.set("rssi", (int)WiFi.RSSI());
  j.set("ts", ntpTimestampNow());
  j.set("applied_state", lastState);
  String body; j.toString(body);
  Database.update<object_t>(aClient, statusPath, object_t(body), fbProcess, "status");
}

// Generic async-result logger (events / errors / payloads). Never logs the
// authTask payload (it carries the ID/refresh tokens).
static void fbProcess(AsyncResult &r) {
  if (!r.isResult()) return;
  String id = r.uid();
  if (r.isEvent())
    Firebase.printf(">> evt[%s] %s (%d)\n", id.c_str(), r.eventLog().message().c_str(), r.eventLog().code());
  if (r.isError())
    Firebase.printf(">> err[%s] %s (%d)\n", id.c_str(), r.error().message().c_str(), r.error().code());
  if (r.available() && id != "authTask")
    Firebase.printf(">> ok[%s] %s\n", id.c_str(), r.c_str());
}
