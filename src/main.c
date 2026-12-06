/*
 * main.c - Điểm vào của firmware (ESP-IDF gọi app_main() sau khi FreeRTOS đã chạy).
 *
 * Nhiệm vụ: khởi tạo bus I2C dùng chung, tạo mutex và các task.
 */
#include <stdbool.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "esp_log.h"

#include "pins.h"
#include "mlx90614.h"

static const char *TAG = "main";

#define SENSOR_PERIOD_MS    250

/* Bus I2C dùng chung. Cả MLX90614 và SSD1306 đều gắn vào bus này. */
static i2c_master_bus_handle_t s_i2c_bus;

/* Mutex cho bus I2C: task cảm biến và task OLED chạy song song, nếu cả hai
 * cùng dùng bus thì một giao dịch có thể bị chen ngang. Ai muốn dùng bus thì
 * phải "cầm" mutex trước, dùng xong thì trả. */
static SemaphoreHandle_t s_i2c_mutex;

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

/*
 * Task đọc cảm biến, chu kỳ 250 ms.
 * Dùng xTaskDelayUntil (chứ không phải vTaskDelay) để chu kỳ được giữ cố định
 * tính từ lần đánh thức trước: thời gian đọc I2C không bị cộng dồn vào chu kỳ.
 */
static void sensor_task(void *arg)
{
    bool sensor_ok = false;
    bool led = false;
    TickType_t last_wake = xTaskGetTickCount();

    while (1) {
        xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(SENSOR_PERIOD_MS));

        float t_obj = 0, t_amb = 0;
        mlx90614_err_t e1, e2;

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
            continue;
        }
        e1 = mlx90614_read_object(&t_obj);
        e2 = mlx90614_read_ambient(&t_amb);
        xSemaphoreGive(s_i2c_mutex);    /* trả bus ngay sau khi đọc xong, không giữ lâu */

        /* Đảo LED trên board mỗi lần đọc: nhìn LED nháy là biết task còn sống. */
        led = !led;
        gpio_set_level(PIN_LED_BOARD, led);

        if (e1 == MLX90614_OK && e2 == MLX90614_OK) {
            ESP_LOGI(TAG, "T_obj = %6.2f C   T_amb = %6.2f C", t_obj, t_amb);
        } else {
            ESP_LOGE(TAG, "Doc loi: obj=%s amb=%s -> bo mau", mlx90614_err_str(e1), mlx90614_err_str(e2));
        }
    }
}

void app_main(void)
{
    ESP_LOGI(TAG, "Khoi dong firmware do nhiet do khong tiep xuc");

    gpio_reset_pin(PIN_LED_BOARD);
    gpio_set_direction(PIN_LED_BOARD, GPIO_MODE_OUTPUT);

    i2c_bus_init();

    /* Stack 4 KB đủ cho ESP_LOGI có định dạng số thực (printf %f tốn stack). */
    xTaskCreate(sensor_task, "sensor", 4096, NULL, 5, NULL);
}
