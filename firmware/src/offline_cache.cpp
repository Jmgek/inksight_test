#include "offline_cache.h"
#include <LittleFS.h>

static const char *CACHE_FILE = "/cache.bmp";
static bool fsReady = false;

bool cacheInit() {
    if (!LittleFS.begin(true)) {  // true = format on failure
        Serial.println("LittleFS mount failed");
        return false;
    }
    fsReady = true;
    Serial.println("LittleFS ready");
    return true;
}

bool cacheSave(const uint8_t *buf, int len) {
    if (!fsReady) return false;
    File f = LittleFS.open(CACHE_FILE, "w");
    if (!f) {
        Serial.println("Cache write failed: cannot open file");
        return false;
    }
    size_t written = f.write(buf, len);
    f.close();
    Serial.printf("Cache saved: %d bytes\n", written);
    return (int)written == len;
}

bool cacheLoad(uint8_t *buf, int len) {
    if (!fsReady) return false;
    File f = LittleFS.open(CACHE_FILE, "r");
    if (!f) {
        Serial.println("No cache file found");
        return false;
    }
    size_t read = f.readBytes((char *)buf, len);
    f.close();
    Serial.printf("Cache loaded: %d bytes\n", read);
    return (int)read == len;
}

bool cacheExists() {
    if (!fsReady) return false;
    return LittleFS.exists(CACHE_FILE);
}

bool cacheReceiveFromSerial(uint8_t *buf, int len) {
    if (!fsReady) {
        Serial.println("[CACHE] FS not ready");
        return false;
    }

    Serial.println("==============================================");
    Serial.printf("[CACHE] Waiting for %d bytes on USB Serial...\n", len);
    Serial.println("[CACHE] Send raw 1-bit bitmap (e.g. via Python script)");
    Serial.println("==============================================");

    // Flush any stale serial data
    while (Serial.available()) Serial.read();

    unsigned long start = millis();
    int received = 0;

    while (millis() - start < 120000) {  // 2 minute timeout
        while (Serial.available() && received < len) {
            buf[received++] = Serial.read();
        }
        if (received >= len) break;
        delay(1);
    }

    if (received < len) {
        Serial.printf("[CACHE] Timeout: got %d / %d bytes\n", received, len);
        return false;
    }

    File f = LittleFS.open(CACHE_FILE, "w");
    if (!f) {
        Serial.println("[CACHE] Cannot open file for writing");
        return false;
    }
    size_t written = f.write(buf, len);
    f.close();
    Serial.printf("[CACHE] Saved %d bytes, rebooting...\n", written);

    delay(500);
    ESP.restart();
    return true;  // never reached
}
