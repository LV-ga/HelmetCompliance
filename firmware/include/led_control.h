#pragma once
#include <Arduino.h>

// Initialise the LED GPIOs (all off).
void ledInit();

// Boot self-test: sweep R->G->B->Y then preview ok/warn/alert. Also doubles as
// the Stage-1 "edge response" demo.
void ledSelfTest();

// Apply an awareness state to the LEDs:
//   "ok"    -> green     "warn" -> yellow
//   "alert" -> red       "off"/anything else -> all off
// Returns the GPIO that was lit, or -1 if none (used for the ACK payload).
int ledApplyState(const String &state);
