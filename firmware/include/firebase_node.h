#pragma once
#include <Arduino.h>

#define ENABLE_USER_AUTH
#define ENABLE_DATABASE
#include <FirebaseClient.h>
#include <FirebaseJson.h>

// Authenticate, resolve the UID, build the node paths, and subscribe (SSE) to
// the command node. Call once in setup() after WiFi + NTP + CA are ready.
void initFirebaseNode();

// Call in loop(): publishes the periodic status heartbeat.
void firebaseNode_loop();

// Shared Firebase objects (defined in main.cpp).
extern FirebaseApp app;
extern AsyncClientClass aClient, streamClient;
extern RealtimeDatabase Database;
extern UserAuth user_auth;
extern const char *DATABASE_URL;
