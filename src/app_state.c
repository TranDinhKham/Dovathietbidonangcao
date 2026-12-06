/*
 * app_state.c - Cài đặt dữ liệu dùng chung, bảo vệ bằng mutex.
 */
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "app_state.h"

/* Lỗi liên tiếp quá ngưỡng này (4 x 250 ms = 1 s) thì coi dữ liệu không còn tin cậy.
 * Không đánh dấu lỗi ngay lần đầu vì thỉnh thoảng một mẫu sai PEC do nhiễu là bình thường. */
#define ERR_STREAK_INVALID  4

static SemaphoreHandle_t s_mutex;
static app_snapshot_t s_state;

void app_state_init(void)
{
    /* Dùng mutex (không dùng binary semaphore) vì mutex có cơ chế kế thừa ưu tiên
     * (priority inheritance): tránh việc task ưu tiên thấp giữ khoá làm task ưu tiên
     * cao bị kẹt lâu (priority inversion). */
    s_mutex = xSemaphoreCreateMutex();
    memset(&s_state, 0, sizeof(s_state));
}

void app_state_push_sample(float t_obj, float t_amb, int64_t ms)
{
    xSemaphoreTake(s_mutex, portMAX_DELAY);
    s_state.t_obj = t_obj;
    s_state.t_amb = t_amb;
    s_state.ms = ms;
    s_state.valid = true;
    s_state.err_streak = 0;
    xSemaphoreGive(s_mutex);
}

void app_state_report_error(void)
{
    xSemaphoreTake(s_mutex, portMAX_DELAY);
    s_state.err_streak++;
    if (s_state.err_streak >= ERR_STREAK_INVALID) {
        s_state.valid = false;
    }
    xSemaphoreGive(s_mutex);
}

void app_state_set_net(net_mode_t mode, const char *ip)
{
    xSemaphoreTake(s_mutex, portMAX_DELAY);
    s_state.net_mode = mode;
    strlcpy(s_state.ip, ip, sizeof(s_state.ip));    /* strlcpy luôn kết thúc chuỗi bằng '\0' */
    xSemaphoreGive(s_mutex);
}

void app_state_get(app_snapshot_t *out)
{
    xSemaphoreTake(s_mutex, portMAX_DELAY);
    *out = s_state;     /* chép nguyên struct: nhanh, giữ khoá rất ngắn */
    xSemaphoreGive(s_mutex);
}
