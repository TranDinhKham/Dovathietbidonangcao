/*
 * app_state.h - Dữ liệu dùng chung giữa các task (cảm biến, OLED, web...).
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
#include <stdint.h>

/* Trạng thái mạng, để OLED và LED WiFi hiển thị */
typedef enum {
    NET_CONNECTING = 0,     /* đang thử kết nối STA (10 s đầu) */
    NET_STA,                /* đã vào WiFi, có IP từ router */
    NET_STA_LOST,           /* đã từng có IP nhưng bị rớt, đang kết nối lại */
    NET_AP,                 /* tự phát WiFi "DoNhiet-ESP32" */
} net_mode_t;

typedef struct {
    float    t_obj;         /* nhiệt độ vật mới nhất, °C */
    float    t_amb;         /* nhiệt độ môi trường mới nhất, °C */
    int64_t  ms;            /* thời điểm lấy mẫu, ms kể từ khi khởi động */
    bool     valid;         /* false nếu chưa có mẫu tốt hoặc cảm biến lỗi liên tục */
    uint32_t err_streak;    /* số lần đọc lỗi liên tiếp */

    net_mode_t net_mode;
    char       ip[16];      /* "192.168.100.200" dài nhất 15 ký tự + '\0' */
} app_snapshot_t;

void app_state_init(void);

/* Task cảm biến gọi khi đọc được một mẫu tốt */
void app_state_push_sample(float t_obj, float t_amb, int64_t ms);

/* Task cảm biến gọi khi mẫu bị lỗi (I2C/PEC/FLAG) */
void app_state_report_error(void);

/* Module wifi gọi khi trạng thái mạng thay đổi */
void app_state_set_net(net_mode_t mode, const char *ip);

/* Chép trạng thái hiện tại ra *out */
void app_state_get(app_snapshot_t *out);
