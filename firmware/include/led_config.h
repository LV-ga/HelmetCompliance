#pragma once
// LED wiring + drive configuration for the Helmet Compliance node.
//
// Breadboard: 4 LEDs (Red, Green, Blue, Yellow), ** NO resistors yet **.
// Until you add ~220-330 ohm series resistors, we drive each LED with a LOW
// PWM duty so the AVERAGE current stays small. This REDUCES risk; it does not
// make resistor-free wiring correct. Add resistors as soon as you can, then
// you can raise LED_DUTY toward 255 for full brightness.

#include <Arduino.h>

// --- Pin map (safe general-purpose output GPIOs on the ESP32 dev board) ---
// Change these to match how you plugged the LEDs into the breadboard.
static const uint8_t PIN_RED    = 16;  // alert
static const uint8_t PIN_GREEN  = 17;  // ok / compliant
static const uint8_t PIN_BLUE   = 18;  // info / heartbeat
static const uint8_t PIN_YELLOW = 19;  // warn

// Order used by the self-test sweep: R, G, B, Y
static const uint8_t LED_PINS[] = { PIN_RED, PIN_GREEN, PIN_BLUE, PIN_YELLOW };
static const uint8_t LED_COUNT  = sizeof(LED_PINS) / sizeof(LED_PINS[0]);

// --- Drive strength ---
// 8-bit PWM (0..255). Keep LOW while there are no resistors.
// ~20/255 is about 8% average. Red/Yellow (low forward voltage) are the most
// sensitive, so do not raise this until resistors are in place.
static const uint8_t LED_DUTY = 20;
