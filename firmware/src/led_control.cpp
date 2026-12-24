#include "led_control.h"
#include "led_config.h"

// Drive one LED on (at LED_DUTY) or off. analogWrite maps to LEDC PWM on the
// ESP32 core; LED_DUTY stays low while there are no series resistors.
static void setLed(uint8_t pin, bool on) {
  analogWrite(pin, on ? LED_DUTY : 0);
}

static void allOff() {
  for (uint8_t i = 0; i < LED_COUNT; i++) setLed(LED_PINS[i], false);
}

static void only(uint8_t pin) {
  allOff();
  setLed(pin, true);
}

void ledInit() {
  for (uint8_t i = 0; i < LED_COUNT; i++) pinMode(LED_PINS[i], OUTPUT);
  allOff();
}

void ledSelfTest() {
  const char *names[] = {"RED", "GREEN", "BLUE", "YELLOW"};
  Serial.println(">> ledSelfTest: sweep R -> G -> B -> Y");
  for (uint8_t i = 0; i < LED_COUNT; i++) {
    Serial.printf("   %s (GPIO %u)\n", names[i], LED_PINS[i]);
    only(LED_PINS[i]);
    delay(350);
  }
  only(PIN_GREEN);  delay(500);   // ok
  only(PIN_YELLOW); delay(500);   // warn
  only(PIN_RED);    delay(500);   // alert
  allOff();
  Serial.println(">> ledSelfTest: done");
}

int ledApplyState(const String &state) {
  if (state == "ok")    { only(PIN_GREEN);  return PIN_GREEN;  }
  if (state == "warn")  { only(PIN_YELLOW); return PIN_YELLOW; }
  if (state == "alert") { only(PIN_RED);    return PIN_RED;    }
  allOff();
  return -1;  // "off" / unknown
}
