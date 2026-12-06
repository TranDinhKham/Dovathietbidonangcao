/*
 * main.c - Điểm vào của firmware (ESP-IDF gọi app_main() sau khi FreeRTOS đã chạy).
 *
 * Nhiệm vụ: khởi tạo bus I2C dùng chung, tạo mutex và các task.
 */
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_system.h"     /* esp_get_free_heap_size */

#include "pins.h"
#include "mlx90614.h"
#include "ssd1306.h"
#include "app_state.h"
#include "wifi.h"
#include "web_server.h"

static const char *TAG = "main";

#define SENSOR_PERIOD_MS    250
#define OLED_PERIOD_MS      250

/* Bus I2C dùng chung. Cả MLX90614 và SSD1306 đều gắn vào bus này. */
static i2c_master_bus_handle_t s_i2c_bus;

/* Mutex cho bus I2C: task cảm biến và task OLED chạy song song, nếu cả hai
 * cùng dùng bus thì một giao dịch có thể bị chen ngang. Ai muốn dùng bus thì
 * phải "cầm" mutex trước, dùng xong thì trả. */
static SemaphoreHandle_t s_i2c_mutex;

/* Giữ handle các task để in mức dùng stack định kỳ (xem cuối app_main) */
static TaskHandle_t s_task_sensor, s_task_oled, s_task_buttons;

static void i2c_bus_init(void)
{
    i2c_master_bus_config_t cfg = {
        .i2c_port = I2C_NUM_0,
        .sda_io_num = PIN_I2C_SDA,
        .scl_io_num = PIN_I2C_SCL,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        /* Bỏ qua xung nhiễu ngắn hơn 7 chu kỳ clock của module I2C - giá trị khuyến nghị của IDF. */
        .glitch_ignore_cnt = 7,
        /* Bật pull-up nội làm "dự phòng". Module GY-906 và OLED thường đã có
         * điện trở kéo lên 4.7k-10k; pull-up nội (~45k) yếu nhưng không gây hại. */
        .flags.enable_internal_pullup = true,
    };
    ESP_ERROR_CHECK(i2c_new_master_bus(&cfg, &s_i2c_bus));
    s_i2c_mutex = xSemaphoreCreateMutex();
    ESP_LOGI(TAG, "Bus I2C: SDA=%d SCL=%d, %d Hz", PIN_I2C_SDA, PIN_I2C_SCL, I2C_FREQ_HZ);
}

/* Kết quả một lần đọc cảm biến */
typedef enum {
    SENSOR_OK,          /* có mẫu tốt */
    SENSOR_ERROR,       /* đọc lỗi (I2C/PEC/cờ lỗi) -> bỏ mẫu */
    SENSOR_NOT_READY,   /* chưa khởi tạo được cảm biến, chưa có gì để báo */
} sensor_result_t;

#ifdef SIMULATE_SENSOR
/*
 * CHẾ ĐỘ GIẢ LẬP (bật bằng build_flags = -DSIMULATE_SENSOR trong platformio.ini).
 * Không đụng tới I2C/MLX90614; sinh số liệu giả để thử web, WebSocket, đồ thị,
 * HOLD, Min/Max, lịch sử khi chưa có mạch. Dữ liệu giả đi qua ĐÚNG đường của dữ liệu
 * thật (app_state_push_sample) nên mọi phần phía sau chạy y hệt.
 *  - Nhiệt độ vật: 35 °C ± 4 °C theo sóng sin chu kỳ 60 s (nằm trong 30..40 °C),
 *    cộng nhiễu ±0.15 °C cho giống cảm biến thật.
 *  - Nhiệt độ môi trường: ~28 °C, thay đổi rất chậm.
 * Vì sao là #ifdef (lúc biên dịch) chứ không phải biến lúc chạy: bản firmware thật
 * hoàn toàn không chứa code giả lập, không thể vô tình bật nhầm khi bảo vệ đồ án.
 */
#include <math.h>
#include "esp_random.h"

/* Nhiễu ngẫu nhiên đều trong [-amp, +amp] (esp_random dùng bộ sinh số ngẫu nhiên phần cứng) */
static float noise(float amp)
{
    return ((float)(esp_random() % 2001) / 1000.0f - 1.0f) * amp;
}

static sensor_result_t sensor_read(float *t_obj, float *t_amb)
{
    const float two_pi = 6.2831853f;
    float t = (float)(esp_timer_get_time() / 1000) / 1000.0f;   /* giây kể từ khởi động */
    *t_obj = 35.0f + 4.0f * sinf(two_pi * t / 60.0f) + noise(0.15f);
    *t_amb = 28.0f + 0.3f * sinf(two_pi * t / 300.0f) + noise(0.03f);
    return SENSOR_OK;
}

#else
/* CHẾ ĐỘ THẬT: đọc MLX90614 qua bus I2C dùng chung (phải cầm mutex bus) */
static sensor_result_t sensor_read(float *t_obj, float *t_amb)
{
    static bool sensor_ok = false;

    xSemaphoreTake(s_i2c_mutex, portMAX_DELAY);
    if (!sensor_ok) {
        /* Nếu lúc khởi động cảm biến chưa cắm/lỏng dây thì thử lại,
         * nhưng chỉ khoảng 2 giây một lần để không spam log. */
        static int retry = 0;
        if (retry-- <= 0) {
            sensor_ok = (mlx90614_init(s_i2c_bus, MLX90614_I2C_ADDR, I2C_FREQ_HZ) == MLX90614_OK);
            retry = 2000 / SENSOR_PERIOD_MS;
        }
        xSemaphoreGive(s_i2c_mutex);
        return SENSOR_NOT_READY;
    }
    mlx90614_err_t e1 = mlx90614_read_object(t_obj);
    mlx90614_err_t e2 = mlx90614_read_ambient(t_amb);
    xSemaphoreGive(s_i2c_mutex);    /* trả bus ngay sau khi đọc xong, không giữ lâu */

    if (e1 != MLX90614_OK || e2 != MLX90614_OK) {
        ESP_LOGE(TAG, "Doc loi: obj=%s amb=%s -> bo mau", mlx90614_err_str(e1), mlx90614_err_str(e2));
        return SENSOR_ERROR;
    }
    return SENSOR_OK;
}
#endif

/*
 * Task đọc cảm biến, chu kỳ 250 ms.
 * Dùng xTaskDelayUntil (chứ không phải vTaskDelay) để chu kỳ được giữ cố định
 * tính từ lần đánh thức trước: thời gian đọc I2C không bị cộng dồn vào chu kỳ.
 */
static void sensor_task(void *arg)
{
#ifdef SIMULATE_SENSOR
    ESP_LOGW(TAG, "*** CHE DO GIA LAP CAM BIEN: khong doc MLX90614, so lieu la GIA ***");
#endif
    TickType_t last_wake = xTaskGetTickCount();
    int log_div = 0;

    while (1) {
        xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(SENSOR_PERIOD_MS));

        float t_obj = 0, t_amb = 0;
        sensor_result_t r = sensor_read(&t_obj, &t_amb);

        if (r == SENSOR_OK) {
            /* esp_timer_get_time() tính bằng micro giây kể từ khi khởi động */
            app_state_push_sample(t_obj, t_amb, esp_timer_get_time() / 1000);
        } else if (r == SENSOR_ERROR) {
            /* Chỉ cần MỘT trong hai giá trị lỗi là bỏ cả mẫu, để t_obj và t_amb luôn
             * đi cùng một thời điểm (không ghép giá trị mới với giá trị cũ). */
            app_state_report_error();
        }

        /* In log mỗi 2 giây thay vì mỗi 250 ms để Serial Monitor không bị trôi quá nhanh */
        if (++log_div >= 2000 / SENSOR_PERIOD_MS) {
            log_div = 0;
            if (r == SENSOR_OK) {
                ESP_LOGI(TAG, "T_obj = %6.2f C   T_amb = %6.2f C", t_obj, t_amb);
            }
        }
    }
}

/* ---------------------------------------------------------------------------
 * CÁC HÀM VẼ OLED. Màn hình đo (trang 1) có bố cục 128x64:
 *   y = 0..15  : dòng trạng thái (WiFi / IP)
 *   y = 16..47 : nhiệt độ vật, số to 16x32, 1 chữ số thập phân + "°C"
 *   y = 48..63 : nhiệt độ môi trường, chữ nhỏ
 * Chỉ hiện 1 chữ số thập phân vì sai số MLX90614 cỡ ±0.5 °C: chữ số thứ hai
 * chỉ là nhiễu, nhảy liên tục làm khó đọc. (Web vẫn hiển thị 2 số lẻ.)
 * ------------------------------------------------------------------------- */
/* Dòng trạng thái mạng: rộng tối đa 16 ký tự (128 px / 8 px) */
static void draw_status_line(const app_snapshot_t *st)
{
    char buf[24];
    switch (st->net_mode) {
    case NET_STA:
        /* IP dài nhất 15 ký tự; chỉ thêm tiền tố "STA " khi còn đủ chỗ */
        snprintf(buf, sizeof(buf), strlen(st->ip) <= 12 ? "STA %s" : "%s", st->ip);
        break;
    case NET_AP:
        snprintf(buf, sizeof(buf), strlen(st->ip) <= 13 ? "AP %s" : "%s", st->ip);
        break;
    case NET_STA_LOST:
        snprintf(buf, sizeof(buf), "WiFi: mat mang");
        break;
    default:
        snprintf(buf, sizeof(buf), "WiFi: ket noi..");
        break;
    }
    ssd1306_draw_text(0, 0, buf, false);
}

static void draw_measure_page(const app_snapshot_t *st)
{
    char buf[24];

    draw_status_line(st);

    /* Khi HOLD: số to hiện giá trị đã chụp lại, đứng yên dù cảm biến vẫn đọc tiếp.
     * (Bản thân HOLD chỉ bật được khi đang có số đo hợp lệ.) */
    if (st->hold) {
        snprintf(buf, sizeof(buf), "%.1f", st->t_hold);
    } else if (st->valid) {
        snprintf(buf, sizeof(buf), "%.1f", st->t_obj);
    } else {
        snprintf(buf, sizeof(buf), "--.-");
    }
    int x = ssd1306_draw_big(0, 16, buf);
    /* "°C" chữ nhỏ, đặt ngang đầu chữ số to (giống cách viết nhiệt độ thông thường).
     * Nét chữ số to bắt đầu ở y = 16 + 6; font nhỏ có 2 hàng trống phía trên -> y = 20. */
    ssd1306_draw_text(x, 20, SSD1306_DEG "C", false);

    if (st->hold) {
        /* Nhãn HOLD chữ đảo màu ở góc phải. Số dài nhất "-70.0"/"380.0" + "°C" chiếm
         * 5*16 + 16 = 96 px, nên nhãn rộng 32 px đặt ở x = 96 vừa khít 128 px. */
        ssd1306_draw_text(96, 24, "HOLD", true);
    }

    if (st->valid) {
        snprintf(buf, sizeof(buf), "Amb %.1f" SSD1306_DEG "C", st->t_amb);
    } else {
        snprintf(buf, sizeof(buf), "Loi cam bien");
    }
    int xa = ssd1306_draw_text(0, 48, buf, false);
#ifdef SIMULATE_SENSOR
    /* Nhãn SIM đảo màu: nhìn màn hình là biết số liệu đang là GIẢ LẬP */
    ssd1306_draw_text(xa + 8, 48, "SIM", true);
#else
    (void)xa;
#endif
}

/* Trang 2: Min/Max nhiệt độ vật kể từ lần reset gần nhất */
static void draw_minmax_page(const app_snapshot_t *st)
{
    char buf[24];

    ssd1306_draw_text(0, 0, "MIN/MAX T.vat", false);
    if (st->minmax_valid) {
        snprintf(buf, sizeof(buf), "Min %6.1f" SSD1306_DEG "C", st->t_min);
        ssd1306_draw_text(0, 16, buf, false);
        snprintf(buf, sizeof(buf), "Max %6.1f" SSD1306_DEG "C", st->t_max);
        ssd1306_draw_text(0, 32, buf, false);
    } else {
        ssd1306_draw_text(0, 16, "Min    --.-", false);
        ssd1306_draw_text(0, 32, "Max    --.-", false);
    }
    ssd1306_draw_text(0, 48, "Giu MODE: reset", false);
}

/*
 * Task cập nhật OLED. Vẽ vào framebuffer KHÔNG cần mutex bus (chỉ là RAM riêng
 * của task này); chỉ lúc ssd1306_update() gửi qua I2C mới cầm mutex.
 */
static void oled_task(void *arg)
{
    bool oled_ok = false;
    TickType_t last_wake = xTaskGetTickCount();

    /* SSD1306 cần ~100 ms sau khi cấp nguồn mới nhận lệnh ổn định */
    vTaskDelay(pdMS_TO_TICKS(100));

    while (1) {
        xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(OLED_PERIOD_MS));

        if (!oled_ok) {
            static int retry = 0;
            if (retry-- > 0) {
                continue;
            }
            retry = 2000 / OLED_PERIOD_MS;
            xSemaphoreTake(s_i2c_mutex, portMAX_DELAY);
            /* Dò địa chỉ trước (probe không in lỗi): chưa cắm OLED thì chỉ báo MỘT lần,
             * không để driver in lỗi NACK mỗi 2 s - hữu ích khi chạy giả lập không có mạch. */
            bool present = (i2c_master_probe(s_i2c_bus, SSD1306_I2C_ADDR, 50) == ESP_OK);
            if (present) {
                oled_ok = (ssd1306_init(s_i2c_bus, SSD1306_I2C_ADDR, I2C_FREQ_HZ) == ESP_OK);
            }
            xSemaphoreGive(s_i2c_mutex);
            static bool warned = false;
            if (!present && !warned) {
                ESP_LOGW(TAG, "Khong thay OLED tai 0x%02X, se thu lai moi 2 s (khong bao nua)",
                         SSD1306_I2C_ADDR);
                warned = true;
            }
            if (!oled_ok) {
                continue;
            }
        }

        app_snapshot_t st;
        app_state_get(&st);

        ssd1306_clear();
        if (st.page == PAGE_MINMAX) {
            draw_minmax_page(&st);
        } else {
            draw_measure_page(&st);
        }

        xSemaphoreTake(s_i2c_mutex, portMAX_DELAY);
        esp_err_t err = ssd1306_update();
        xSemaphoreGive(s_i2c_mutex);
        if (err != ESP_OK) {
            ESP_LOGE(TAG, "Gui khung hinh OLED loi: %s -> khoi tao lai", esp_err_to_name(err));
            oled_ok = false;
        }
    }
}

/* ---------------------------------------------------------------------------
 * NÚT NHẤN
 *
 * Chống dội (debounce) bằng cách lấy mẫu định kỳ + bộ đếm:
 *   Tiếp điểm cơ khí khi nhấn/nhả bị "nảy" vài ms, đọc thấy 0-1-0-1 liên tục.
 *   Task đọc chân mỗi 10 ms; chỉ khi đọc thấy mức MỚI liên tiếp DEBOUNCE_COUNT lần
 *   (4 x 10 ms = 40 ms) mới công nhận trạng thái nút đã đổi.
 * Vì sao không dùng ngắt GPIO: lúc nảy, ngắt sẽ bắn hàng chục lần và vẫn phải
 * thêm timer để lọc. Quét 10 ms đơn giản, dễ giải thích và tốn CPU không đáng kể.
 * ------------------------------------------------------------------------- */
#define BUTTON_PERIOD_MS    10
#define DEBOUNCE_COUNT      4
#define LONG_PRESS_MS       1000

typedef struct {
    gpio_num_t pin;
    bool pressed;           /* trạng thái đã lọc dội: true = đang nhấn */
    uint8_t cnt;            /* số lần liên tiếp đọc thấy mức khác trạng thái hiện tại */
    uint32_t held_ms;       /* đã giữ được bao lâu */
    bool long_fired;        /* đã xử lý "giữ lâu" trong lần nhấn này chưa */
} button_t;

/* Cập nhật 1 nút; trả về true đúng một lần khi trạng thái (đã lọc) thay đổi */
static bool button_update(button_t *b)
{
    bool raw_pressed = (gpio_get_level(b->pin) == 0);   /* pull-up: nhấn = mức 0 */
    if (raw_pressed == b->pressed) {
        b->cnt = 0;                 /* đọc giống trạng thái cũ -> huỷ đếm */
    } else if (++b->cnt >= DEBOUNCE_COUNT) {
        b->cnt = 0;
        b->pressed = raw_pressed;   /* ổn định đủ lâu -> công nhận */
        if (b->pressed) {
            /* Chỉ xoá khi BẮT ĐẦU nhấn. Lúc nhả vẫn giữ nguyên để nơi gọi còn biết
             * lần nhấn vừa kết thúc có phải là giữ lâu hay không. */
            b->held_ms = 0;
            b->long_fired = false;
        }
        return true;
    }
    if (b->pressed) {
        b->held_ms += BUTTON_PERIOD_MS;
    }
    return false;
}

static void button_task(void *arg)
{
    button_t hold = { .pin = PIN_BTN_HOLD };
    button_t mode = { .pin = PIN_BTN_MODE };

    /* Cấu hình 2 chân nút: input + pull-up nội (nút nối xuống GND) */
    gpio_config_t io = {
        .pin_bit_mask = (1ULL << PIN_BTN_HOLD) | (1ULL << PIN_BTN_MODE),
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&io));

    TickType_t last_wake = xTaskGetTickCount();
    while (1) {
        xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(BUTTON_PERIOD_MS));

        /* HOLD: tác dụng ngay khi NHẤN xuống (phản hồi nhanh, không cần chờ nhả) */
        if (button_update(&hold) && hold.pressed) {
            bool on = app_state_toggle_hold();
            ESP_LOGI(TAG, "Nut HOLD -> %s", on ? "GIU gia tri" : "bo giu");
        }

        /* MODE có 2 chức năng nên phải phân biệt nhấn ngắn / giữ lâu:
         *  - Giữ đủ 1 s: reset Min/Max NGAY lúc đủ 1 s (người dùng thấy hiệu ứng mà
         *    không phải đoán lúc nào nhả), và đánh dấu để lúc nhả không chuyển trang.
         *  - Nhấn ngắn: chỉ biết chắc là "ngắn" khi đã NHẢ ra trước 1 s, nên
         *    chuyển trang được xử lý lúc nhả. */
        bool changed = button_update(&mode);
        if (mode.pressed && !mode.long_fired && mode.held_ms >= LONG_PRESS_MS) {
            mode.long_fired = true;
            app_state_reset_minmax();
            ESP_LOGI(TAG, "Giu MODE > 1 s -> reset Min/Max");
        }
        if (changed && !mode.pressed && !mode.long_fired) {
            app_state_next_page();
            ESP_LOGI(TAG, "Nut MODE -> doi trang OLED");
        }
    }
}

void app_main(void)
{
    ESP_LOGI(TAG, "Khoi dong firmware do nhiet do khong tiep xuc");

    app_state_init();
    i2c_bus_init();

    /*
     * ESP32-C3 chỉ có MỘT nhân CPU, nên tại mỗi thời điểm chỉ một task chạy; scheduler
     * luôn chọn task SẴN SÀNG có ưu tiên cao nhất. Thứ tự ưu tiên vì vậy quyết định
     * ai được phục vụ trước khi nhiều việc đến cùng lúc:
     *   (hệ thống ESP-IDF: WiFi 23, esp_timer 22, lwIP/TCP-IP 18 - luôn cao hơn)
     *   buttons 6 > sensor 5 > httpd 4 (đặt trong web_server.c) > oled 3
     * - buttons cao nhất: mỗi lần chỉ chạy vài µs, nhưng cần đúng nhịp 10 ms để chống dội.
     * - sensor trên httpd: một client web chậm (gửi /api/history 15 KB) không được làm
     *   lệch nhịp lấy mẫu 250 ms.
     * - oled thấp nhất: màn hình cập nhật trễ vài chục ms không ai nhận ra.
     * Không task nào bị "đói" CPU, vì mọi task đều ngủ (xTaskDelayUntil, chờ I2C/socket)
     * phần lớn thời gian. Giao dịch I2C dùng ngắt nên 92 ms gửi khung OLED không chiếm CPU.
     * Không dùng xTaskCreatePinnedToCore: chip một nhân thì không có gì để ghim.
     *
     * Stack 4 KB đủ cho snprintf/ESP_LOG có số thực (%f tốn stack); task nút chỉ cần 3 KB.
     * Con số thật được in định kỳ ở vòng lặp cuối hàm này để kiểm chứng trên board.
     */
    xTaskCreate(button_task, "buttons", 3072, NULL, 6, &s_task_buttons);
    xTaskCreate(sensor_task, "sensor", 4096, NULL, 5, &s_task_sensor);
    xTaskCreate(oled_task, "oled", 4096, NULL, 3, &s_task_oled);

    /* WiFi khởi động SAU khi tạo task để trong lúc chờ kết nối (tới 10 s)
     * màn hình và cảm biến vẫn hoạt động bình thường. */
    wifi_start();
    web_server_start();

    /*
     * Tận dụng luôn task của app_main (nếu return thì ESP-IDF xoá task này) để in
     * tình trạng bộ nhớ mỗi 30 s:
     *  - heap còn trống, và mức thấp nhất từng xuống tới (nếu tụt dần = rò rỉ bộ nhớ);
     *  - "high water mark": phần stack CHƯA BAO GIỜ bị dùng của từng task. Còn dưới
     *    ~500 byte là nguy cơ tràn stack, nên tăng kích thước khi tạo task.
     */
    while (1) {
        vTaskDelay(pdMS_TO_TICKS(30000));
        TaskHandle_t httpd = xTaskGetHandle("httpd");
        ESP_LOGI(TAG, "Heap trong: %lu B (thap nhat %lu B) | stack con du: sensor %u, oled %u, "
                 "buttons %u, httpd %u B",
                 (unsigned long)esp_get_free_heap_size(), (unsigned long)esp_get_minimum_free_heap_size(),
                 (unsigned)uxTaskGetStackHighWaterMark(s_task_sensor),
                 (unsigned)uxTaskGetStackHighWaterMark(s_task_oled),
                 (unsigned)uxTaskGetStackHighWaterMark(s_task_buttons),
                 httpd ? (unsigned)uxTaskGetStackHighWaterMark(httpd) : 0u);
    }
}
