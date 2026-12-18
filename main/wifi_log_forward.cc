#include "wifi_log_forward.h"

#include <sdkconfig.h>

#if CONFIG_WIFI_LOG_FORWARD

#include <atomic>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include <string>

#include <esp_event.h>
#include <esp_heap_caps.h>
#include <esp_log.h>
#include <esp_mac.h>
#include <esp_netif.h>
#include <esp_wifi.h>
#include <fcntl.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <lwip/sockets.h>

// Design notes
// - The vprintf hook runs in whatever task logged. It only formats into one of
//   a few static slots and copies the bytes into a ring buffer under a
//   spinlock; it never blocks, allocates or touches the network.
// - A priority-1 task drains the ring and sends UDP broadcasts with
//   MSG_DONTWAIT. While Wi-Fi is down it just lets the ring fill; when the
//   ring is full the oldest bytes are overwritten and a marker is sent later.
// - Credentials are masked by the sender task before anything leaves the chip.
//   The USB console output is not modified.

namespace {

constexpr const char* kTag = "WifiLogFwd";
constexpr size_t kSlotCount = 4;
constexpr size_t kSlotSize = 512;     // longest single log call kept intact
constexpr size_t kPayloadMax = 1200;  // log bytes per datagram (before masking)
constexpr size_t kDatagramMax = 1460;
constexpr uint32_t kPacketGapMs = 20;  // pacing for the boot backlog

vprintf_like_t s_original_vprintf = nullptr;

// Ring buffer, written by any task, read by the sender task.
portMUX_TYPE s_ring_mux = portMUX_INITIALIZER_UNLOCKED;
char* s_ring = nullptr;
size_t s_ring_cap = 0;
size_t s_ring_head = 0;  // next write
size_t s_ring_tail = 0;  // next read
size_t s_ring_used = 0;
uint32_t s_dropped_bytes = 0;  // overwritten or lost since last read

// Formatting slots so the hook adds no large stack frame to the caller.
char s_slots[kSlotCount][kSlotSize];
std::atomic<bool> s_slot_busy[kSlotCount];

// Subnet broadcast address in network byte order; 0 means not connected.
std::atomic<uint32_t> s_broadcast_addr{0};

char s_device_id[5] = "0000";

void RingWrite(const char* data, size_t len) {
    taskENTER_CRITICAL(&s_ring_mux);
    if (len > s_ring_cap) {
        s_dropped_bytes += len - s_ring_cap;
        data += len - s_ring_cap;
        len = s_ring_cap;
    }
    size_t free_space = s_ring_cap - s_ring_used;
    if (len > free_space) {
        size_t drop = len - free_space;
        s_ring_tail = (s_ring_tail + drop) % s_ring_cap;
        s_ring_used -= drop;
        s_dropped_bytes += drop;
    }
    size_t first = s_ring_cap - s_ring_head;
    if (first > len) {
        first = len;
    }
    memcpy(s_ring + s_ring_head, data, first);
    memcpy(s_ring, data + first, len - first);
    s_ring_head = (s_ring_head + len) % s_ring_cap;
    s_ring_used += len;
    taskEXIT_CRITICAL(&s_ring_mux);
}

// Pops up to max bytes. Returns the count and the bytes dropped before them.
size_t RingRead(char* out, size_t max, uint32_t* dropped) {
    taskENTER_CRITICAL(&s_ring_mux);
    size_t len = s_ring_used < max ? s_ring_used : max;
    size_t first = s_ring_cap - s_ring_tail;
    if (first > len) {
        first = len;
    }
    memcpy(out, s_ring + s_ring_tail, first);
    memcpy(out + first, s_ring, len - first);
    s_ring_tail = (s_ring_tail + len) % s_ring_cap;
    s_ring_used -= len;
    *dropped = s_dropped_bytes;
    s_dropped_bytes = 0;
    taskEXIT_CRITICAL(&s_ring_mux);
    return len;
}

int ForwardVprintf(const char* fmt, va_list args) {
    for (size_t i = 0; i < kSlotCount; i++) {
        bool expected = false;
        if (!s_slot_busy[i].compare_exchange_strong(expected, true, std::memory_order_acquire)) {
            continue;
        }
        va_list copy;
        va_copy(copy, args);
        int n = vsnprintf(s_slots[i], kSlotSize, fmt, copy);
        va_end(copy);
        if (n > 0) {
            size_t len = static_cast<size_t>(n);
            if (len >= kSlotSize) {
                len = kSlotSize - 1;
                s_slots[i][len - 1] = '\n';  // keep line framing when truncated
            }
            RingWrite(s_slots[i], len);
        }
        s_slot_busy[i].store(false, std::memory_order_release);
        break;
    }
    return s_original_vprintf(fmt, args);
}

void OnNetworkEvent(void*, esp_event_base_t base, int32_t id, void* data) {
    if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        auto* event = static_cast<ip_event_got_ip_t*>(data);
        uint32_t ip = event->ip_info.ip.addr;
        uint32_t mask = event->ip_info.netmask.addr;
        s_broadcast_addr.store(ip | ~mask);
    } else {
        s_broadcast_addr.store(0);
    }
}

// Replaces the text after `key` with *** up to the first terminator found
// (or end of line). Terminators are tried in order.
void MaskAfter(std::string& line, const char* key, std::initializer_list<const char*> terminators) {
    size_t pos = line.find(key);
    if (pos == std::string::npos) {
        return;
    }
    size_t start = pos + strlen(key);
    size_t end = std::string::npos;
    for (const char* t : terminators) {
        size_t p = line.find(t, start);
        if (p != std::string::npos && (end == std::string::npos || p < end)) {
            end = p;
        }
    }
    if (end == std::string::npos) {
        end = line.size();
        while (end > start && (line[end - 1] == '\n' || line[end - 1] == '\r')) {
            end--;
        }
    }
    if (end > start) {
        line.replace(start, end - start, "***");
    }
}

void MaskAll(std::string& line, const std::string& secret) {
    if (secret.empty()) {
        return;
    }
    size_t pos = 0;
    while ((pos = line.find(secret, pos)) != std::string::npos) {
        line.replace(pos, secret.size(), "***");
        pos += 3;
    }
}

struct Secrets {
    std::string ssid;
    std::string password;
};

void LoadSecrets(Secrets& secrets) {
    wifi_config_t cfg = {};
    if (esp_wifi_get_config(WIFI_IF_STA, &cfg) != ESP_OK) {
        return;
    }
    char ssid[sizeof(cfg.sta.ssid) + 1] = {};
    char password[sizeof(cfg.sta.password) + 1] = {};
    memcpy(ssid, cfg.sta.ssid, sizeof(cfg.sta.ssid));
    memcpy(password, cfg.sta.password, sizeof(cfg.sta.password));
    // Very short values would mask unrelated text; keyword rules still apply.
    secrets.ssid = strlen(ssid) >= 3 ? ssid : "";
    secrets.password = strlen(password) >= 4 ? password : "";
    memset(&cfg, 0, sizeof(cfg));
    memset(password, 0, sizeof(password));
}

// Masks Wi-Fi names and passwords in one log line. Keys cover the messages in
// main/ and esp-wifi-connect that print an SSID or a password.
void RedactLine(std::string& line, const Secrets& secrets) {
    MaskAll(line, secrets.password);
    MaskAll(line, secrets.ssid);
    static const char* const kHints[] = {
        "SSID",   "ssid",   "assword",   "PASSWORD",     "Found AP: ", "Reconnecting ",
        "onnect", " for: ", "compare [", "channel for ", "连接 "};
    bool hinted = false;
    for (const char* hint : kHints) {
        if (line.find(hint) != std::string::npos) {
            hinted = true;
            break;
        }
    }
    if (!hinted) {
        return;  // fast path for ordinary lines
    }
    MaskAfter(line, "Password: ", {});
    MaskAfter(line, "password: ", {});
    MaskAfter(line, "PASSWORD : ", {});
    MaskAfter(line, "PASSWORD: ", {});
    MaskAfter(line, "Found AP: ", {", RSSI"});
    MaskAfter(line, "SSID: ", {", Password", ", RSSI"});
    MaskAfter(line, "SSID ", {" already exists", " channel"});
    MaskAfter(line, "with SSID ", {});
    MaskAfter(line, "Reconnecting ", {" (attempt"});
    MaskAfter(line, "Connected to WiFi ", {", channel"});
    MaskAfter(line, "compare [", {});
    MaskAfter(line, "credentials for: ", {});
    MaskAfter(line, "connection to: ", {});
    MaskAfter(line, "channel for ", {": "});
    MaskAfter(line, "WiFi connecting to ", {});
    MaskAfter(line, "Connected to WiFi: ", {});
    MaskAfter(line, "connected with ", {", aid"});
    MaskAfter(line, "ShowNotification: 连接 ", {"..."});
    MaskAfter(line, "ShowNotification: 已连接 ", {});
}

// Masks every complete line in [data, data+len) and appends to out.
void AppendRedacted(std::string& out, const char* data, size_t len, const Secrets& secrets) {
    std::string line;
    size_t start = 0;
    while (start < len) {
        const char* nl = static_cast<const char*>(memchr(data + start, '\n', len - start));
        size_t end = nl ? static_cast<size_t>(nl - data) + 1 : len;
        line.assign(data + start, end - start);
        RedactLine(line, secrets);
        out += line;
        start = end;
    }
}

void SenderTask(void*) {
    // The default event loop is created during board init; wait for it.
    while (esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, OnNetworkEvent, nullptr) !=
           ESP_OK) {
        vTaskDelay(pdMS_TO_TICKS(500));
    }
    esp_event_handler_register(IP_EVENT, IP_EVENT_STA_LOST_IP, OnNetworkEvent, nullptr);
    esp_event_handler_register(WIFI_EVENT, WIFI_EVENT_STA_DISCONNECTED, OnNetworkEvent, nullptr);

    static char staging[kPayloadMax];
    size_t staged = 0;  // bytes carried over (partial line) at the front of staging
    uint32_t pending_dropped = 0;
    std::string packet;
    bool packet_ready = false;
    uint32_t seq = 0;
    uint32_t sent_to = 0;
    int sock = -1;
    Secrets secrets;

    while (true) {
        uint32_t bcast = s_broadcast_addr.load();
        if (bcast == 0) {
            if (sock >= 0) {
                close(sock);
                sock = -1;
            }
            vTaskDelay(pdMS_TO_TICKS(500));
            continue;
        }
        if (sock < 0 || bcast != sent_to) {
            if (sock >= 0) {
                close(sock);
            }
            sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
            if (sock < 0) {
                vTaskDelay(pdMS_TO_TICKS(1000));
                continue;
            }
            int yes = 1;
            setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));
            int ttl = 1;  // never leave the local network
            setsockopt(sock, IPPROTO_IP, IP_TTL, &ttl, sizeof(ttl));
            fcntl(sock, F_SETFL, fcntl(sock, F_GETFL, 0) | O_NONBLOCK);
            sent_to = bcast;
            LoadSecrets(secrets);
        }

        if (!packet_ready) {
            uint32_t dropped = 0;
            size_t got = RingRead(staging + staged, kPayloadMax - staged, &dropped);
            pending_dropped += dropped;
            size_t total = staged + got;
            if (total == 0) {
                vTaskDelay(pdMS_TO_TICKS(50));
                continue;
            }
            // Send complete lines only, unless one line fills the whole buffer.
            size_t send_len = total;
            const char* last_nl = nullptr;
            for (size_t i = total; i > 0; i--) {
                if (staging[i - 1] == '\n') {
                    last_nl = staging + i - 1;
                    break;
                }
            }
            if (last_nl) {
                send_len = static_cast<size_t>(last_nl - staging) + 1;
            } else if (total < kPayloadMax) {
                staged = total;
                vTaskDelay(pdMS_TO_TICKS(50));
                continue;
            }

            char header[48];
            snprintf(header, sizeof(header), "XZLOG1 %s %lu\n", s_device_id,
                     static_cast<unsigned long>(seq));
            packet = header;
            if (pending_dropped) {
                char note[64];
                snprintf(note, sizeof(note), "W (wifi-log) %lu bytes dropped, buffer was full\n",
                         static_cast<unsigned long>(pending_dropped));
                packet += note;
                pending_dropped = 0;
            }
            AppendRedacted(packet, staging, send_len, secrets);
            if (packet.size() > kDatagramMax) {
                packet.resize(kDatagramMax);
            }
            staged = total - send_len;
            memmove(staging, staging + send_len, staged);
            packet_ready = true;
        }

        sockaddr_in to = {};
        to.sin_family = AF_INET;
        to.sin_port = htons(CONFIG_WIFI_LOG_FORWARD_PORT);
        to.sin_addr.s_addr = bcast;
        int r = sendto(sock, packet.data(), packet.size(), MSG_DONTWAIT,
                       reinterpret_cast<sockaddr*>(&to), sizeof(to));
        if (r >= 0) {
            packet_ready = false;
            seq++;
            vTaskDelay(pdMS_TO_TICKS(kPacketGapMs));
        } else {
            // EAGAIN/ENOMEM or link trouble: keep the packet and retry later.
            vTaskDelay(pdMS_TO_TICKS(200));
        }
    }
}

}  // namespace

void WifiLogForwardStart() {
    if (s_ring) {
        return;
    }
    size_t cap = CONFIG_WIFI_LOG_FORWARD_BUFFER_SIZE;
    s_ring = static_cast<char*>(heap_caps_malloc(cap, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
    if (!s_ring) {
        cap = 4096;  // no PSRAM: keep a small internal buffer
        s_ring = static_cast<char*>(heap_caps_malloc(cap, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
    }
    if (!s_ring) {
        ESP_LOGE(kTag, "No memory for log buffer");
        return;
    }
    s_ring_cap = cap;

    uint8_t mac[6] = {};
    if (esp_read_mac(mac, ESP_MAC_WIFI_STA) == ESP_OK) {
        snprintf(s_device_id, sizeof(s_device_id), "%02X%02X", mac[4], mac[5]);
    }

    if (xTaskCreate(SenderTask, "wifi_log", 4096, nullptr, 1, nullptr) != pdPASS) {
        ESP_LOGE(kTag, "Failed to start sender task");
        return;
    }
    s_original_vprintf = esp_log_set_vprintf(ForwardVprintf);
    ESP_LOGI(kTag, "Forwarding logs to UDP broadcast port %d, device %s, buffer %u bytes",
             CONFIG_WIFI_LOG_FORWARD_PORT, s_device_id, static_cast<unsigned>(cap));
}

#else

void WifiLogForwardStart() {}

#endif  // CONFIG_WIFI_LOG_FORWARD
