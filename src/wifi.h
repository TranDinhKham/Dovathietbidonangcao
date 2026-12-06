/*
 * wifi.h - Kết nối WiFi: thử STA trước, không được thì phát AP riêng.
 */
#pragma once

/* Tên và mật khẩu mạng do thiết bị tự phát khi không vào được WiFi.
 * Mật khẩu WPA2 phải từ 8 ký tự trở lên. */
#define WIFI_AP_SSID        "DoNhiet-ESP32"
#define WIFI_AP_PASSWORD    "12345678"

/*
 * Khởi tạo WiFi. Hàm này CHẶN (block) tối đa CONFIG_DONHIET_WIFI_TIMEOUT_MS (10 s)
 * trong lúc chờ STA kết nối, nên gọi sau khi đã tạo task cảm biến/OLED để màn hình
 * vẫn chạy trong lúc chờ. Kết quả (chế độ + IP) được ghi vào app_state.
 */
void wifi_start(void);
