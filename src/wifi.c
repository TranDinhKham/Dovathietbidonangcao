/*
 * wifi.c - Quản lý WiFi theo mô hình sự kiện (event) của ESP-IDF.
 *
 * Luồng chạy:
 *   1. Bật STA, gọi esp_wifi_connect().
 *   2. Chờ bit "đã có IP" trong event group, tối đa 10 s.
 *      Trong lúc chờ, nếu bị DISCONNECTED (sai mật khẩu, router chưa sẵn sàng...)
 *      thì handler tự gọi connect lại.
 *   3. Có IP  -> ở chế độ STA. Nếu sau này rớt mạng thì tiếp tục tự kết nối lại.
 *      Hết 10 s -> tắt STA, chuyển sang AP "DoNhiet-ESP32", IP 192.168.4.1.
 *
 * Vì sao dùng event group: driver WiFi chạy trong task riêng của IDF và báo kết quả
 * qua sự kiện (callback). Event group là cách chuẩn của FreeRTOS để một task
 * "ngủ chờ" một điều kiện do task khác bật lên, có timeout, không phải vòng lặp hỏi liên tục.
 */
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_log.h"
#include "esp_mac.h"       /* macro MACSTR/MAC2STR để in địa chỉ MAC */
#include "nvs_flash.h"
#include "driver/gpio.h"
#include "sdkconfig.h"

#include "wifi.h"
#include "pins.h"
#include "app_state.h"

static const char *TAG = "wifi";

#define BIT_GOT_IP  BIT0

static EventGroupHandle_t s_events;
static esp_netif_t *s_netif_sta;
static esp_netif_t *s_netif_ap;

/* Chỉ cho phép tự kết nối lại khi đang ở chế độ STA. Sau khi đã chuyển sang AP
 * thì sự kiện STA_DISCONNECTED (phát ra khi ta chủ động dừng STA) phải bị bỏ qua. */
static volatile bool s_sta_mode = true;

/* ---------------- LED báo WiFi (GPIO25) ----------------
 * Đang kết nối: nháy nhanh 5 Hz | STA có IP: sáng liên tục | AP: nháy chậm 1 Hz
 * Dùng esp_timer (timer phần mềm) chu kỳ 100 ms thay vì tạo thêm một task,
 * vì việc này rất nhẹ, tạo task riêng sẽ tốn ít nhất vài KB stack. */
static void led_timer_cb(void *arg)
{
    static uint32_t tick = 0;
    tick++;
    app_snapshot_t st;
    app_state_get(&st);

    int level;
    switch (st.net_mode) {
    case NET_STA:        level = 1; break;
    case NET_AP:         level = (tick / 5) % 2; break;  /* 500 ms sáng, 500 ms tắt */
    default:             level = tick % 2; break;        /* 100 ms sáng, 100 ms tắt */
    }
    gpio_set_level(PIN_LED_WIFI, level);
}

static void ip_to_str(esp_netif_t *netif, char *out, size_t len)
{
    esp_netif_ip_info_t info;
    if (esp_netif_get_ip_info(netif, &info) == ESP_OK) {
        snprintf(out, len, IPSTR, IP2STR(&info.ip));
    } else {
        snprintf(out, len, "?");
    }
}

static void event_handler(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        if (!s_sta_mode) {
            return;
        }
        wifi_event_sta_disconnected_t *ev = (wifi_event_sta_disconnected_t *)data;
        /* Mã reason giúp debug: 15/204 thường là sai mật khẩu, 201 là không thấy SSID */
        ESP_LOGW(TAG, "Mat ket noi STA (reason %d), thu lai...", ev->reason);
        xEventGroupClearBits(s_events, BIT_GOT_IP);
        app_snapshot_t st;
        app_state_get(&st);
        /* Đã từng có IP mà bị rớt -> báo "mất kết nối"; chưa từng có -> vẫn "đang kết nối" */
        app_state_set_net(st.net_mode == NET_STA || st.net_mode == NET_STA_LOST ? NET_STA_LOST
                                                                               : NET_CONNECTING, "");
        esp_wifi_connect();
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        if (!s_sta_mode) {
            return;     /* có IP muộn đúng lúc vừa chuyển sang AP: bỏ qua */
        }
        ip_event_got_ip_t *ev = (ip_event_got_ip_t *)data;
        char ip[16];
        snprintf(ip, sizeof(ip), IPSTR, IP2STR(&ev->ip_info.ip));
        ESP_LOGI(TAG, "Da ket noi STA, IP = %s", ip);
        app_state_set_net(NET_STA, ip);
        xEventGroupSetBits(s_events, BIT_GOT_IP);
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_AP_STACONNECTED) {
        wifi_event_ap_staconnected_t *ev = (wifi_event_ap_staconnected_t *)data;
        ESP_LOGI(TAG, "Thiet bi " MACSTR " vao AP", MAC2STR(ev->mac));
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_AP_STADISCONNECTED) {
        wifi_event_ap_stadisconnected_t *ev = (wifi_event_ap_stadisconnected_t *)data;
        ESP_LOGI(TAG, "Thiet bi " MACSTR " roi AP", MAC2STR(ev->mac));
    }
}

/*
 * Giới hạn công suất phát (tuỳ chọn trong menuconfig, mặc định TẮT).
 * Vì sao cần: khi phát WiFi, ESP32-C3 hút dòng đỉnh > 300 mA trong vài ms. Trên PCB
 * tự làm, nếu LDO 3.3 V hoặc tụ lọc yếu thì điện áp sụt dưới ngưỡng brownout
 * (~2.4-2.6 V) -> chip tự reset, log có dòng "Brownout detector was triggered".
 * Phát yếu hơn thì dòng đỉnh nhỏ hơn. Đổi lại tầm phủ sóng giảm, trong phòng lab vẫn đủ.
 * Phải gọi SAU esp_wifi_start() (API yêu cầu vậy), và gọi lại mỗi lần start WiFi.
 * Nếu vẫn brownout ngay lúc WiFi khởi động (trước khi kịp gọi hàm này) thì giảm thêm
 * mục Component config -> PHY -> "Max WiFi TX power" trong menuconfig.
 */
static void apply_tx_power_limit(void)
{
#if CONFIG_DONHIET_WIFI_LIMIT_TX_POWER
    /* Đơn vị của API là 0.25 dBm, nên dBm x 4 */
    int8_t q = (int8_t)(CONFIG_DONHIET_WIFI_MAX_TX_POWER_DBM * 4);
    esp_err_t err = esp_wifi_set_max_tx_power(q);
    int8_t actual = 0;
    esp_wifi_get_max_tx_power(&actual);
    ESP_LOGW(TAG, "Gioi han cong suat phat: dat %d dBm -> thuc te %.2f dBm (%s)",
             CONFIG_DONHIET_WIFI_MAX_TX_POWER_DBM, actual / 4.0, esp_err_to_name(err));
#endif
}

static void start_ap(void)
{
    wifi_config_t cfg = { 0 };
    strncpy((char *)cfg.ap.ssid, WIFI_AP_SSID, sizeof(cfg.ap.ssid));
    strncpy((char *)cfg.ap.password, WIFI_AP_PASSWORD, sizeof(cfg.ap.password));
    cfg.ap.ssid_len = strlen(WIFI_AP_SSID);
    cfg.ap.channel = 1;
    cfg.ap.max_connection = 4;              /* đủ cho vài điện thoại xem cùng lúc */
    cfg.ap.authmode = WIFI_AUTH_WPA2_PSK;

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_AP));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &cfg));
    ESP_ERROR_CHECK(esp_wifi_start());
    apply_tx_power_limit();

    /* Netif AP mặc định của ESP-IDF dùng IP tĩnh 192.168.4.1 và tự bật DHCP server
     * cấp IP 192.168.4.x cho điện thoại. Đọc lại IP thật từ netif để hiển thị. */
    char ip[16];
    ip_to_str(s_netif_ap, ip, sizeof(ip));
    app_state_set_net(NET_AP, ip);
    ESP_LOGI(TAG, "Da phat AP \"%s\" (mat khau \"%s\"), IP = %s", WIFI_AP_SSID, WIFI_AP_PASSWORD, ip);
}

void wifi_start(void)
{
    /* WiFi driver lưu dữ liệu hiệu chuẩn RF trong NVS (vùng flash key-value),
     * nên NVS phải được khởi tạo trước. Nếu phân vùng NVS bị đầy hoặc khác phiên bản
     * (ví dụ vừa nạp firmware khác) thì xoá đi và khởi tạo lại. */
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);

    gpio_reset_pin(PIN_LED_WIFI);
    gpio_set_direction(PIN_LED_WIFI, GPIO_MODE_OUTPUT);
    const esp_timer_create_args_t targs = { .callback = led_timer_cb, .name = "wifi_led" };
    esp_timer_handle_t led_timer;
    ESP_ERROR_CHECK(esp_timer_create(&targs, &led_timer));
    ESP_ERROR_CHECK(esp_timer_start_periodic(led_timer, 100 * 1000));   /* đơn vị µs */

    s_events = xEventGroupCreate();
    ESP_ERROR_CHECK(esp_netif_init());                  /* khởi tạo stack TCP/IP (lwIP) */
    ESP_ERROR_CHECK(esp_event_loop_create_default());   /* vòng lặp sự kiện hệ thống */
    s_netif_sta = esp_netif_create_default_wifi_sta();
    s_netif_ap = esp_netif_create_default_wifi_ap();

    wifi_init_config_t init_cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init_cfg));
    /* Lưu cấu hình WiFi trong RAM thay vì flash: cấu hình luôn lấy từ Kconfig mỗi lần
     * khởi động, không cần ghi flash (giảm hao mòn flash, tránh dùng cấu hình cũ). */
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));

    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, event_handler, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, event_handler, NULL));

    app_state_set_net(NET_CONNECTING, "");

    if (strlen(CONFIG_DONHIET_WIFI_SSID) == 0) {
        ESP_LOGW(TAG, "Chua cau hinh SSID (menuconfig) -> phat AP luon");
        s_sta_mode = false;
        start_ap();
        return;
    }

    wifi_config_t sta = { 0 };
    strncpy((char *)sta.sta.ssid, CONFIG_DONHIET_WIFI_SSID, sizeof(sta.sta.ssid));
    strncpy((char *)sta.sta.password, CONFIG_DONHIET_WIFI_PASSWORD, sizeof(sta.sta.password));
    /* Chấp nhận cả mạng không mật khẩu lẫn WPA/WPA2/WPA3 (ngưỡng thấp nhất = OPEN) */
    sta.sta.threshold.authmode = WIFI_AUTH_OPEN;

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &sta));
    ESP_ERROR_CHECK(esp_wifi_start());   /* -> sự kiện STA_START -> handler gọi connect */
    apply_tx_power_limit();
    ESP_LOGI(TAG, "Dang ket noi \"%s\" (cho toi da %d ms)...", CONFIG_DONHIET_WIFI_SSID,
             CONFIG_DONHIET_WIFI_TIMEOUT_MS);

    EventBits_t bits = xEventGroupWaitBits(s_events, BIT_GOT_IP, pdFALSE, pdTRUE,
                                           pdMS_TO_TICKS(CONFIG_DONHIET_WIFI_TIMEOUT_MS));
    if (bits & BIT_GOT_IP) {
        /* Tắt tiết kiệm điện modem: mặc định STA ngủ giữa các beacon nên gói tin
         * WebSocket bị trễ hàng trăm ms. Thiết bị cắm USB nên không cần tiết kiệm. */
        esp_wifi_set_ps(WIFI_PS_NONE);
        return;
    }

    ESP_LOGW(TAG, "Khong ket noi duoc sau %d ms -> chuyen sang AP", CONFIG_DONHIET_WIFI_TIMEOUT_MS);
    s_sta_mode = false;          /* đặt TRƯỚC khi stop để handler không connect lại */
    esp_wifi_disconnect();
    esp_wifi_stop();
    start_ap();
}
