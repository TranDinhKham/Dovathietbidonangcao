/*
 * ssd1306.h - Driver OLED SSD1306 128x64 qua I2C, tự viết, tối giản.
 *
 * Ý tưởng: mọi hàm vẽ chỉ sửa một "framebuffer" 1024 byte trong RAM (không đụng bus).
 * Chỉ ssd1306_update() mới gửi cả khung hình xuống màn qua I2C.
 * => Phần vẽ không cần khoá bus; chỉ lúc update mới cần cầm mutex I2C.
 */
#pragma once

#include <stdbool.h>
#include "driver/i2c_master.h"
#include "esp_err.h"

#define SSD1306_WIDTH   128
#define SSD1306_HEIGHT  64

/* Mã 127 trong font.h là dấu độ. Viết "\x7f" "C" (2 chuỗi tách rời) chứ KHÔNG viết "\x7fC",
 * vì C sẽ đọc \x7fC thành MỘT ký tự hex 0x7FC (escape \x ăn hết các chữ số hex phía sau). */
#define SSD1306_DEG     "\x7f"

esp_err_t ssd1306_init(i2c_master_bus_handle_t bus, uint8_t addr, uint32_t scl_hz);

/* Xoá framebuffer (chưa gửi xuống màn) */
void ssd1306_clear(void);

void ssd1306_set_pixel(int x, int y, bool on);
void ssd1306_fill_rect(int x, int y, int w, int h, bool on);

/* Chữ font 8x16. invert = true: chữ tối trên nền sáng (dùng cho nhãn HOLD).
 * Trả về toạ độ x ngay sau chuỗi để vẽ nối tiếp. */
int ssd1306_draw_text(int x, int y, const char *s, bool invert);

/* Số to 16x32, chỉ có các ký tự "0123456789.- ". Ký tự khác bị bỏ qua (vẽ ô trống). */
int ssd1306_draw_big(int x, int y, const char *s);

/* Gửi framebuffer xuống màn. Người gọi phải đang giữ mutex bus I2C. */
esp_err_t ssd1306_update(void);
