/*
 * web_server.c - Web server chạy ngay trên ESP32.
 *
 * Các file web (index.html, Chart.js) được NHÚNG vào firmware lúc build: linker biến
 * mỗi file thành một mảng byte trong flash, có 2 ký hiệu _start/_end đánh dấu đầu/cuối.
 * Vì sao nhúng thay vì dùng SPIFFS/LittleFS: chỉ cần nạp 1 file firmware, không phải
 * nạp thêm ảnh hệ thống file, và không thể có chuyện firmware và trang web lệch phiên bản.
 */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "esp_http_server.h"
#include "esp_timer.h"
#include "esp_log.h"

#include "web_server.h"
#include "app_state.h"

static const char *TAG = "web";

/* Tên ký hiệu do build system sinh ra từ tên file: mọi ký tự không phải chữ/số
 * đổi thành '_'. Ví dụ "chart.umd.min.js.gz" -> _binary_chart_umd_min_js_gz_start */
extern const char index_html_start[] asm("_binary_index_html_start");
extern const char index_html_end[]   asm("_binary_index_html_end");
extern const uint8_t chart_gz_start[] asm("_binary_chart_umd_min_js_gz_start");
extern const uint8_t chart_gz_end[]   asm("_binary_chart_umd_min_js_gz_end");

static httpd_handle_t s_server = NULL;

/* Chu kỳ đẩy dữ liệu qua WebSocket */
#define WS_PUSH_PERIOD_MS   500
/* Số kết nối tối đa của server; cũng là cỡ mảng khi lấy danh sách client */
#define MAX_SOCKETS         7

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

/* ======================== WebSocket ========================
 *
 * Vì sao dùng WebSocket thay vì cho trang web hỏi (polling) GET /api mỗi 500 ms:
 *  - một kết nối TCP mở sẵn, server chủ động đẩy dữ liệu -> không tốn bắt tay HTTP
 *    và header lặp lại mỗi lần, độ trễ thấp;
 *  - hai chiều: trang web gửi lệnh ngược lại (ví dụ reset Min/Max) trên cùng kết nối.
 */

/* Handler của /ws. Được gọi 1 lần với method GET (lúc bắt tay xong) và sau đó
 * mỗi khi client gửi một frame lên. */
static esp_err_t ws_handler(httpd_req_t *req)
{
    if (req->method == HTTP_GET) {
        ESP_LOGI(TAG, "Client WebSocket moi, fd=%d", httpd_req_to_sockfd(req));
        return ESP_OK;
    }

    /* Gọi lần 1 với max_len = 0 chỉ để biết độ dài và loại frame; lệnh hợp lệ rất ngắn
     * nên đọc vào mảng 65 byte trên stack, khỏi cấp phát động (malloc) */
    httpd_ws_frame_t frame = { 0 };
    esp_err_t err = httpd_ws_recv_frame(req, &frame, 0);
    if (err != ESP_OK) {
        return err;
    }
    if (frame.type != HTTPD_WS_TYPE_TEXT || frame.len == 0 || frame.len > 64) {
        return ESP_OK;  /* chỉ nhận lệnh dạng chữ, ngắn; bỏ qua mọi thứ khác */
    }
    char cmd[65] = { 0 };
    frame.payload = (uint8_t *)cmd;
    err = httpd_ws_recv_frame(req, &frame, frame.len);
    if (err != ESP_OK) {
        return err;
    }
    ESP_LOGI(TAG, "Lenh tu web: %s", cmd);
    if (strcmp(cmd, "reset_minmax") == 0) {
        app_state_reset_minmax();
    }
    return ESP_OK;
}

/* Tạo chuỗi JSON từ trạng thái hiện tại. Viết tay bằng snprintf thay vì dùng thư viện
 * cJSON: cấu trúc cố định, ngắn, không cần cấp phát động. */
static int build_json(char *buf, size_t len)
{
    app_snapshot_t st;
    app_state_get(&st);

    /* t_obj luôn là giá trị THẬT; khi HOLD thì thêm t_hold là giá trị đang giữ.
     * Min/Max chưa có (vừa reset) thì gửi null để trang web hiện "--.--". */
    char hold_part[32] = "";
    if (st.hold) {
        snprintf(hold_part, sizeof(hold_part), ",\"t_hold\":%.2f", st.t_hold);
    }
    char minmax_part[48];
    if (st.minmax_valid) {
        snprintf(minmax_part, sizeof(minmax_part), "\"t_min\":%.2f,\"t_max\":%.2f", st.t_min, st.t_max);
    } else {
        snprintf(minmax_part, sizeof(minmax_part), "\"t_min\":null,\"t_max\":null");
    }
    /* Chế độ giả lập: thêm "sim":true để trang web ghi rõ số liệu là GIẢ */
#ifdef SIMULATE_SENSOR
#define JSON_SIM_FIELD ",\"sim\":true"
#else
#define JSON_SIM_FIELD ""
#endif
    return snprintf(buf, len,
                    "{\"t_obj\":%.2f,\"t_amb\":%.2f,\"ms\":%lld,\"hold\":%s%s,%s,\"valid\":%s"
                    JSON_SIM_FIELD "}",
                    st.t_obj, st.t_amb, (long long)st.ms, st.hold ? "true" : "false",
                    hold_part, minmax_part, st.valid ? "true" : "false");
}

/*
 * GET /api/history : lịch sử 600 mẫu, dạng
 *   {"period_ms":500,"samples":[[ms,t_obj,t_amb],[...],...]}
 * Dùng mảng con [ms,obj,amb] thay vì {"ms":..,"t_obj":..} để JSON ngắn hơn gần một nửa
 * (600 mẫu x ~25 byte ≈ 15 KB).
 *
 * Vì sao gửi từng đoạn (chunked) thay vì ghép cả chuỗi 15 KB rồi gửi một lần:
 * chỉ cần bộ đệm nhỏ 1 KB, RAM không tăng vọt khi nhiều điện thoại cùng tải trang.
 */
static esp_err_t history_get(httpd_req_t *req)
{
    /* Chép lịch sử ra bản sao riêng (7.2 KB) rồi mới gửi: nếu vừa giữ mutex vừa gửi
     * qua WiFi (có thể mất hàng trăm ms) thì task cảm biến bị chặn suốt thời gian đó.
     * Cấp phát động vì stack của task HTTP server chỉ có 4 KB. */
    history_sample_t *hist = malloc(HISTORY_LEN * sizeof(history_sample_t));
    if (hist == NULL) {
        return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "Het bo nho");
    }
    size_t n = app_state_get_history(hist, HISTORY_LEN);

    httpd_resp_set_type(req, "application/json");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");

    char buf[1024];
    int len = snprintf(buf, sizeof(buf), "{\"period_ms\":%d,\"samples\":[", HISTORY_PERIOD_MS);
    esp_err_t err = ESP_OK;
    for (size_t i = 0; i < n && err == ESP_OK; i++) {
        len += snprintf(buf + len, sizeof(buf) - len, "%s[%lu,%.2f,%.2f]", i ? "," : "",
                        (unsigned long)hist[i].ms, hist[i].t_obj, hist[i].t_amb);
        /* Một mẫu dài tối đa ~40 byte; còn dưới 64 byte trống thì gửi đoạn này đi */
        if (len > (int)sizeof(buf) - 64) {
            err = httpd_resp_send_chunk(req, buf, len);
            len = 0;
        }
    }
    free(hist);
    if (err == ESP_OK) {
        len += snprintf(buf + len, sizeof(buf) - len, "]}");
        err = httpd_resp_send_chunk(req, buf, len);
    }
    if (err == ESP_OK) {
        err = httpd_resp_send_chunk(req, NULL, 0);    /* đoạn rỗng = báo kết thúc phản hồi */
    }
    return err;
}

/*
 * Hàm này chạy BÊN TRONG task của HTTP server (được xếp hàng bằng httpd_queue_work).
 * Vì sao không gửi thẳng từ timer: httpd_ws_send_frame_async không an toàn khi gọi
 * từ task khác trong lúc server đang tự xử lý socket đó. Đưa việc gửi vào chính task
 * server thì mọi thao tác trên socket diễn ra tuần tự, không cần khoá thêm.
 */
static void ws_broadcast_work(void *arg)
{
    char json[192];     /* JSON dài nhất (đủ mọi trường, số âm) khoảng 125 byte */
    int n = build_json(json, sizeof(json));
    if (n <= 0 || n >= (int)sizeof(json)) {
        return;
    }

    httpd_ws_frame_t frame = {
        .type = HTTPD_WS_TYPE_TEXT,
        .payload = (uint8_t *)json,
        .len = (size_t)n,
        .final = true,
    };

    size_t count = MAX_SOCKETS;
    int fds[MAX_SOCKETS];
    if (httpd_get_client_list(s_server, &count, fds) != ESP_OK) {
        return;
    }
    for (size_t i = 0; i < count; i++) {
        /* Danh sách gồm cả kết nối HTTP thường (đang tải trang); chỉ gửi cho WebSocket */
        if (httpd_ws_get_fd_info(s_server, fds[i]) != HTTPD_WS_CLIENT_WEBSOCKET) {
            continue;
        }
        if (httpd_ws_send_frame_async(s_server, fds[i], &frame) != ESP_OK) {
            /* Client đã mất (tắt WiFi điện thoại, đóng tab...) -> đóng phiên để giải phóng socket */
            ESP_LOGW(TAG, "Gui WS loi fd=%d -> dong ket noi", fds[i]);
            httpd_sess_trigger_close(s_server, fds[i]);
        }
    }
}

/* esp_timer gọi mỗi 500 ms: chỉ xếp hàng công việc rồi trả về ngay (callback timer
 * phải ngắn vì mọi esp_timer dùng chung một task). */
static void ws_push_timer_cb(void *arg)
{
    if (s_server != NULL) {
        httpd_queue_work(s_server, ws_broadcast_work, NULL);
    }
}

void web_server_start(void)
{
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    /* Khi hết chỗ cho kết nối mới (mặc định tối đa 7 socket) thì đóng kết nối cũ
     * ít dùng nhất, tránh điện thoại mở nhiều tab làm server từ chối kết nối mới. */
    cfg.lru_purge_enable = true;
    cfg.max_open_sockets = MAX_SOCKETS;
    /* Mặc định httpd có ưu tiên 5, bằng task cảm biến. ESP32-C3 chỉ một nhân, nên hạ
     * xuống 4: khi đang gửi trang/lịch sử cho client chậm, task cảm biến vẫn được
     * chạy trước, giữ đúng nhịp 250 ms. (Xem bảng ưu tiên trong main.c.) */
    cfg.task_priority = 4;

    esp_err_t err = httpd_start(&s_server, &cfg);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "Khong khoi dong duoc HTTP server: %s", esp_err_to_name(err));
        return;
    }

    static const httpd_uri_t uris[] = {
        { .uri = "/",                  .method = HTTP_GET, .handler = index_get },
        { .uri = "/chart.umd.min.js",  .method = HTTP_GET, .handler = chart_get },
        { .uri = "/favicon.ico",       .method = HTTP_GET, .handler = favicon_get },
        { .uri = "/api/history",       .method = HTTP_GET, .handler = history_get },
        { .uri = "/ws",                .method = HTTP_GET, .handler = ws_handler,
          .is_websocket = true },
    };
    for (size_t i = 0; i < sizeof(uris) / sizeof(uris[0]); i++) {
        httpd_register_uri_handler(s_server, &uris[i]);
    }
    ESP_LOGI(TAG, "HTTP server da chay o cong %d", cfg.server_port);

    const esp_timer_create_args_t targs = { .callback = ws_push_timer_cb, .name = "ws_push" };
    esp_timer_handle_t timer;
    ESP_ERROR_CHECK(esp_timer_create(&targs, &timer));
    ESP_ERROR_CHECK(esp_timer_start_periodic(timer, WS_PUSH_PERIOD_MS * 1000));
}
