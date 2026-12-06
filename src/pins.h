/*
 * pins.h - Gom TOÀN BỘ chân GPIO và địa chỉ phần cứng vào một chỗ.
 *
 * Vì sao: khi đổi dây hoặc đổi board chỉ cần sửa file này, không phải lục
 * từng file .c. Khi vấn đáp cũng dễ chỉ ra "chân nào nối vào đâu".
 */
#pragma once

#include "driver/gpio.h"

/* ---------- Bus I2C (dùng chung cho MLX90614 và SSD1306) ----------
 * GPIO21/22 là chân I2C mặc định quen thuộc trên ESP32 DevKit/NodeMCU-32S.
 * Thực ra ESP32 cho phép đưa I2C ra gần như chân nào (qua GPIO matrix),
 * nhưng dùng chân quen thuộc thì dễ đối chiếu sơ đồ. */
#define PIN_I2C_SDA         GPIO_NUM_21
#define PIN_I2C_SCL         GPIO_NUM_22

/* MLX90614 chỉ hỗ trợ SMBus tối đa 100 kHz, mà 2 thiết bị chung một bus
 * nên cả bus phải chạy theo thiết bị chậm nhất -> 100 kHz. */
#define I2C_FREQ_HZ         100000

/* Địa chỉ 7 bit (chưa dịch trái, chưa có bit R/W) */
#define MLX90614_I2C_ADDR   0x5A    /* GY-906 mặc định xuất xưởng */
#define SSD1306_I2C_ADDR    0x3C    /* OLED 128x64 loại phổ biến (chân SA0 = GND) */

/* ---------- LED ----------
 * GPIO2 là LED xanh có sẵn trên NodeMCU-32S. Lưu ý GPIO2 là chân strapping
 * (phải ở mức thấp/thả nổi lúc vào chế độ nạp), nhưng nối LED kéo xuống thì
 * không ảnh hưởng nên vẫn dùng được. */
#define PIN_LED_BOARD       GPIO_NUM_2
#define PIN_LED_WIFI        GPIO_NUM_25

/* ---------- Nút nhấn ----------
 * Nút nối từ chân xuống GND, dùng pull-up nội: nhả = mức 1, nhấn = mức 0.
 * Chọn GPIO32/33 vì chúng có điện trở pull-up nội. (GPIO34-39 thì KHÔNG có
 * pull-up nội và chỉ là input, nên không dùng cho nút được nếu không có trở ngoài.) */
#define PIN_BTN_HOLD        GPIO_NUM_32
#define PIN_BTN_MODE        GPIO_NUM_33
