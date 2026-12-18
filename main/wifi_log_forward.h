#ifndef WIFI_LOG_FORWARD_H
#define WIFI_LOG_FORWARD_H

// Mirrors ESP_LOG output to a LAN UDP broadcast while keeping the normal
// console output. Lines logged before Wi-Fi is up are held in a ring buffer
// and sent once an IP is obtained. Enabled by CONFIG_WIFI_LOG_FORWARD.
//
// Call once, as early as possible in app_main(). Safe to call when the
// feature is disabled (it does nothing).
void WifiLogForwardStart();

#endif  // WIFI_LOG_FORWARD_H
