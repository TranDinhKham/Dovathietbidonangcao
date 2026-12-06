/*
 * app_state.h - Dữ liệu dùng chung giữa các task (cảm biến, OLED, nút, web...).
 *
 * Vì sao gom vào một module: nhiều task cùng đọc/ghi một biến là nguồn lỗi kinh điển
 * (race condition - ví dụ OLED đọc t_obj mới nhưng t_amb cũ). Ở đây MỌI truy cập
 * đều đi qua các hàm bên dưới, và các hàm này đều khoá mutex bên trong.
 *
 * Kiểu "snapshot": task muốn đọc thì gọi app_state_get() để CHÉP toàn bộ struct ra
 * biến cục bộ (trong lúc giữ mutex rất ngắn), rồi thả mutex và dùng bản sao thoải mái.
 * Như vậy task OLED vẽ chậm cũng không chặn task cảm biến.
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Lịch sử: 600 mẫu, mỗi mẫu cách nhau 500 ms -> 5 phút gần nhất */
#define HISTORY_LEN         600
#define HISTORY_PERIOD_MS   500

/* Trạng thái mạng, để OLED và LED WiFi hiển thị */
typedef enum {
    NET_CONNECTING = 0,     /* đang thử kết nối STA (10 s đầu) */
    NET_STA,                /* đã vào WiFi, có IP từ router */
    NET_STA_LOST,           /* đã từng có IP nhưng bị rớt, đang kết nối lại */
    NET_AP,                 /* tự phát WiFi "DoNhiet-ESP32" */
} net_mode_t;

/* Trang hiển thị trên OLED, chuyển bằng nút MODE */
typedef enum {
    PAGE_MEASURE = 0,       /* trang 1: đo realtime */
    PAGE_MINMAX,            /* trang 2: Min/Max nhiệt độ vật */
    PAGE_COUNT,
} oled_page_t;

typedef struct {
    float    t_obj;         /* nhiệt độ vật mới nhất (giá trị THẬT), °C */
    float    t_amb;         /* nhiệt độ môi trường mới nhất, °C */
    int64_t  ms;            /* thời điểm lấy mẫu, ms kể từ khi khởi động */
    bool     valid;         /* false nếu chưa có mẫu tốt hoặc cảm biến lỗi liên tục */
    uint32_t err_streak;    /* số lần đọc lỗi liên tiếp */

    bool     hold;          /* đang giữ giá trị (nút HOLD) */
    float    t_hold;        /* giá trị nhiệt độ vật đang được giữ */

    bool     minmax_valid;  /* false ngay sau khi reset, cho tới khi có mẫu đầu tiên */
    float    t_min, t_max;  /* Min/Max nhiệt độ vật kể từ lần reset gần nhất */

    oled_page_t page;

    net_mode_t net_mode;
    char       ip[16];      /* "192.168.100.200" dài nhất 15 ký tự + '\0' */
} app_snapshot_t;

/* Một mẫu trong lịch sử */
typedef struct {
    uint32_t ms;            /* 32 bit đủ cho ~49 ngày chạy liên tục, đỡ tốn RAM hơn 64 bit */
    float    t_obj;
    float    t_amb;
} history_sample_t;

void app_state_init(void);

/* Task cảm biến gọi khi đọc được một mẫu tốt: cập nhật giá trị, Min/Max, lịch sử */
void app_state_push_sample(float t_obj, float t_amb, int64_t ms);

/* Task cảm biến gọi khi mẫu bị lỗi (I2C/PEC/FLAG) */
void app_state_report_error(void);

/* Module wifi gọi khi trạng thái mạng thay đổi */
void app_state_set_net(net_mode_t mode, const char *ip);

/* Nút HOLD: bật thì chụp lại t_obj hiện tại, bấm lần nữa thì thả. Trả về trạng thái mới. */
bool app_state_toggle_hold(void);

/* Giữ nút MODE > 1 s, hoặc lệnh "reset_minmax" từ web */
void app_state_reset_minmax(void);

/* Nhấn nhả nút MODE: sang trang OLED kế tiếp */
void app_state_next_page(void);

/* Chép trạng thái hiện tại ra *out */
void app_state_get(app_snapshot_t *out);

/* Chép lịch sử ra mảng out (tối đa max mẫu), thứ tự từ CŨ đến MỚI. Trả về số mẫu đã chép. */
size_t app_state_get_history(history_sample_t *out, size_t max);
