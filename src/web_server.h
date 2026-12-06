/*
 * web_server.h - HTTP server (esp_http_server): trang web, Chart.js, WebSocket, API lịch sử.
 */
#pragma once

/* Khởi động server ở cổng 80. Gọi sau wifi_start() (cần stack TCP/IP đã chạy). */
void web_server_start(void);
