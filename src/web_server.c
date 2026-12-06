/*
 * web_server.c - Web server chạy ngay trên ESP32.
 *
 * Các file web (index.html, Chart.js) được NHÚNG vào firmware lúc build: linker biến
 * mỗi file thành một mảng byte trong flash, có 2 ký hiệu _start/_end đánh dấu đầu/cuối.
 * Vì sao nhúng thay vì dùng SPIFFS/LittleFS: chỉ cần nạp 1 file firmware, không phải
 * nạp thêm ảnh hệ thống file, và không thể có chuyện firmware và trang web lệch phiên bản.
 */
#include <string.h>
#include "esp_http_server.h"
#include "esp_log.h"

#include "web_server.h"

static const char *TAG = "web";

/* Tên ký hiệu do build system sinh ra từ tên file: mọi ký tự không phải chữ/số
 * đổi thành '_'. Ví dụ "chart.umd.min.js.gz" -> _binary_chart_umd_min_js_gz_start */
extern const char index_html_start[] asm("_binary_index_html_start");
extern const char index_html_end[]   asm("_binary_index_html_end");
extern const uint8_t chart_gz_start[] asm("_binary_chart_umd_min_js_gz_start");
extern const uint8_t chart_gz_end[]   asm("_binary_chart_umd_min_js_gz_end");

static httpd_handle_t s_server = NULL;

/* GET / : trả trang chính */
static esp_err_t index_get(httpd_req_t *req)
{
    httpd_resp_set_type(req, "text/html; charset=utf-8");
    /* no-cache: trình duyệt luôn hỏi lại server, để sau khi nạp firmware mới
     * thì trang mới hiện ngay, không bị dùng bản cũ trong cache. */
    httpd_resp_set_hdr(req, "Cache-Control", "no-cache");
    /* EMBED_TXTFILES tự thêm 1 byte '\0' ở cuối, nên độ dài thật phải trừ 1 */
    return httpd_resp_send(req, index_html_start, index_html_end - index_html_start - 1);
}

/* GET /chart.umd.min.js : trả Chart.js đã nén gzip */
static esp_err_t chart_get(httpd_req_t *req)
{
    httpd_resp_set_type(req, "application/javascript");
    /* Báo cho trình duyệt biết nội dung là gzip -> trình duyệt tự giải nén.
     * ESP32 chỉ gửi nguyên mảng byte, không tốn CPU nén/giải nén. */
    httpd_resp_set_hdr(req, "Content-Encoding", "gzip");
    /* File thư viện không đổi giữa các lần tải trang -> cho cache 1 ngày,
     * tải lại trang sẽ không phải truyền lại ~70 KB qua WiFi. */
    httpd_resp_set_hdr(req, "Cache-Control", "public, max-age=86400");
    return httpd_resp_send(req, (const char *)chart_gz_start, chart_gz_end - chart_gz_start);
}

/* Trình duyệt tự xin /favicon.ico. Trả 204 (không có nội dung) để khỏi in log lỗi 404. */
static esp_err_t favicon_get(httpd_req_t *req)
{
    httpd_resp_set_status(req, "204 No Content");
    return httpd_resp_send(req, NULL, 0);
}

void web_server_start(void)
{
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    /* Khi hết chỗ cho kết nối mới (mặc định tối đa 7 socket) thì đóng kết nối cũ
     * ít dùng nhất, tránh điện thoại mở nhiều tab làm server từ chối kết nối mới. */
    cfg.lru_purge_enable = true;

    esp_err_t err = httpd_start(&s_server, &cfg);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "Khong khoi dong duoc HTTP server: %s", esp_err_to_name(err));
        return;
    }

    static const httpd_uri_t uris[] = {
        { .uri = "/",                  .method = HTTP_GET, .handler = index_get },
        { .uri = "/chart.umd.min.js",  .method = HTTP_GET, .handler = chart_get },
        { .uri = "/favicon.ico",       .method = HTTP_GET, .handler = favicon_get },
    };
    for (size_t i = 0; i < sizeof(uris) / sizeof(uris[0]); i++) {
        httpd_register_uri_handler(s_server, &uris[i]);
    }
    ESP_LOGI(TAG, "HTTP server da chay o cong %d", cfg.server_port);
}
