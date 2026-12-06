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

/*
 * Ring buffer (bộ đệm vòng) cho lịch sử.
 * Mảng cố định HISTORY_LEN phần tử; s_hist_head là vị trí sẽ ghi mẫu TIẾP THEO.
 * Ghi xong thì head tiến lên 1, tới cuối mảng thì quay về 0 và ĐÈ lên mẫu cũ nhất.
 * Ưu điểm so với "dịch mảng": thêm mẫu chỉ tốn O(1), không phải chép 600 phần tử;
 * bộ nhớ cố định (600 x 12 byte = 7.2 KB), không cấp phát động nên không phân mảnh heap.
 */
static history_sample_t s_hist[HISTORY_LEN];
static size_t s_hist_head = 0;
static size_t s_hist_count = 0;          /* số mẫu đang có, tối đa HISTORY_LEN */
static int64_t s_hist_last_ms = -HISTORY_PERIOD_MS;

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

    /* Min/Max tính trên giá trị THẬT, kể cả khi đang HOLD */
    if (!s_state.minmax_valid) {
        s_state.t_min = s_state.t_max = t_obj;
        s_state.minmax_valid = true;
    } else {
        if (t_obj < s_state.t_min) s_state.t_min = t_obj;
        if (t_obj > s_state.t_max) s_state.t_max = t_obj;
    }

    /* Cảm biến đọc mỗi 250 ms nhưng lịch sử chỉ lưu mỗi 500 ms (cùng nhịp WebSocket)
     * để 600 mẫu phủ được 5 phút. So theo thời gian thay vì đếm "mỗi mẫu thứ 2" để
     * vẫn đúng khi có mẫu lỗi bị bỏ. Trừ 50 ms dung sai cho độ lệch nhịp của task. */
    if (ms - s_hist_last_ms >= HISTORY_PERIOD_MS - 50) {
        s_hist[s_hist_head] = (history_sample_t){ .ms = (uint32_t)ms, .t_obj = t_obj, .t_amb = t_amb };
        s_hist_head = (s_hist_head + 1) % HISTORY_LEN;
        if (s_hist_count < HISTORY_LEN) {
            s_hist_count++;
        }
        s_hist_last_ms = ms;
    }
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

bool app_state_toggle_hold(void)
{
    xSemaphoreTake(s_mutex, portMAX_DELAY);
    if (s_state.hold) {
        s_state.hold = false;
    } else if (s_state.valid) {
        /* Chỉ cho HOLD khi đang có số đo hợp lệ, không thì không có gì để giữ */
        s_state.hold = true;
        s_state.t_hold = s_state.t_obj;
    }
    bool now = s_state.hold;
    xSemaphoreGive(s_mutex);
    return now;
}

void app_state_reset_minmax(void)
{
    xSemaphoreTake(s_mutex, portMAX_DELAY);
    /* Không đặt min = max = 0 (sai nếu nhiệt độ thật > 0); thay vào đó đánh dấu
     * "chưa có giá trị", mẫu kế tiếp sẽ trở thành cả Min lẫn Max. */
    s_state.minmax_valid = false;
    xSemaphoreGive(s_mutex);
}

void app_state_next_page(void)
{
    xSemaphoreTake(s_mutex, portMAX_DELAY);
    s_state.page = (oled_page_t)((s_state.page + 1) % PAGE_COUNT);
    xSemaphoreGive(s_mutex);
}

void app_state_get(app_snapshot_t *out)
{
    xSemaphoreTake(s_mutex, portMAX_DELAY);
    *out = s_state;     /* chép nguyên struct: nhanh, giữ khoá rất ngắn */
    xSemaphoreGive(s_mutex);
}

size_t app_state_get_history(history_sample_t *out, size_t max)
{
    xSemaphoreTake(s_mutex, portMAX_DELAY);
    size_t n = s_hist_count < max ? s_hist_count : max;
    /* Mẫu cũ nhất nằm ở (head - count), tính vòng. Cộng thêm HISTORY_LEN trước khi
     * lấy phần dư để không bao giờ ra số âm. */
    size_t start = (s_hist_head + HISTORY_LEN - n) % HISTORY_LEN;
    for (size_t i = 0; i < n; i++) {
        out[i] = s_hist[(start + i) % HISTORY_LEN];
    }
    xSemaphoreGive(s_mutex);
    return n;
}
