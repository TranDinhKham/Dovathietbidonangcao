/*
 * main.c - Điểm vào của firmware (ESP-IDF gọi app_main() sau khi khởi động FreeRTOS).
 */
#include "esp_log.h"

static const char *TAG = "main";

void app_main(void)
{
    ESP_LOGI(TAG, "Khoi dong firmware do nhiet do");
}
