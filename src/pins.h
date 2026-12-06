/*
 * pins.h - Gom TOÀN BỘ chân GPIO và địa chỉ phần cứng vào một chỗ.
 * Phần cứng: module ESP32-C3-WROOM-02 trên PCB tự làm.
 *
 * Vì sao: khi đổi dây hoặc đổi board chỉ cần sửa file này, không phải lục
 * từng file .c. Khi vấn đáp cũng dễ chỉ ra "chân nào nối vào đâu".
 *
 * Cuối file có các kiểm tra lúc BIÊN DỊCH (_Static_assert): nếu ai đó gán nhầm một
 * chức năng vào chân bị cấm, `pio run` báo lỗi ngay, không phải đợi nạp xong mới thấy
 * mạch không khởi động hoặc mất cổng USB.
 */
#pragma once

#include "sdkconfig.h"
#include "driver/gpio.h"

/* Bảng chân dưới đây chỉ đúng cho ESP32-C3. Build nhầm chip khác thì dừng ngay. */
#if !CONFIG_IDF_TARGET_ESP32C3
#error "pins.h nay danh cho ESP32-C3 (board = esp32-c3-devkitm-1 trong platformio.ini)"
#endif

/* ---------- Bus I2C (dùng chung cho MLX90614 và SSD1306) ----------
 * ESP32-C3 đưa I2C ra chân bất kỳ qua GPIO matrix, nên chọn GPIO4/5 cho tiện đi dây.
 * GPIO4-7 cũng là các chân JTAG (MTMS/MTDI/MTCK/MTDO), nhưng mặc định C3 gỡ lỗi JTAG
 * qua cổng USB tích hợp, nên các chân này rảnh để dùng như GPIO thường. */
#define PIN_I2C_SDA         GPIO_NUM_4
#define PIN_I2C_SCL         GPIO_NUM_5

/* MLX90614 chỉ hỗ trợ SMBus tối đa 100 kHz, mà 2 thiết bị chung một bus
 * nên cả bus phải chạy theo thiết bị chậm nhất -> 100 kHz. */
#define I2C_FREQ_HZ         100000

/* Địa chỉ 7 bit (chưa dịch trái, chưa có bit R/W) */
#define MLX90614_I2C_ADDR   0x5A    /* GY-906 mặc định xuất xưởng */
#define SSD1306_I2C_ADDR    0x3C    /* OLED 128x64 loại phổ biến (chân SA0 = GND) */

/* ---------- Nút nhấn ----------
 * Nút nối từ chân xuống GND, dùng pull-up nội: nhả = mức 1, nhấn = mức 0. */
#define PIN_BTN_HOLD        GPIO_NUM_6
#define PIN_BTN_MODE        GPIO_NUM_7

/* ---------- LED ----------
 * Chỉ còn LED báo WiFi. Mạch mới không có LED "trên board" như NodeMCU. */
#define PIN_LED_WIFI        GPIO_NUM_10

/* =====================================================================
 * KIỂM TRA LÚC BIÊN DỊCH: không cho gán chức năng vào các chân bị cấm
 *
 *  - GPIO2, GPIO8, GPIO9: chân STRAPPING. Chip đọc mức của chúng đúng lúc reset để
 *    quyết định chế độ khởi động (GPIO9 = nút BOOT: mức 0 -> vào chế độ nạp).
 *    Mạch đã kéo lên 10 kΩ; nếu nối nút/LED/I2C vào, mức lúc reset có thể sai
 *    -> chip vào chế độ nạp hoặc không khởi động.
 *  - GPIO11..17: trong module WROOM-02 nối vào chip flash SPI bên trong (GPIO11 là
 *    nguồn VDD_SPI). Đụng vào là firmware không đọc được flash -> treo.
 *  - GPIO18, GPIO19: đường D-/D+ của USB Serial/JTAG, dùng để nạp code và xem log.
 *    Dùng làm GPIO là mất cổng USB.
 *  - GPIO20, GPIO21: UART0 (RX/TX) để dự phòng nạp/xem log khi USB có vấn đề.
 * ===================================================================== */
#define PIN_IS_STRAPPING(p)  ((p) == 2 || (p) == 8 || (p) == 9)
#define PIN_IS_FLASH(p)      ((p) >= 11 && (p) <= 17)
#define PIN_IS_USB(p)        ((p) == 18 || (p) == 19)
#define PIN_IS_UART0(p)      ((p) == 20 || (p) == 21)

/* #p biến tên macro thành chuỗi, để thông báo lỗi nói rõ chân nào bị gán sai */
#define PIN_CHECK(p)                                                                  \
    _Static_assert((p) >= 0 && (p) <= 21, #p ": ESP32-C3 chi co GPIO0..21");          \
    _Static_assert(!PIN_IS_STRAPPING(p), #p ": GPIO2/8/9 la chan strapping, cam dung"); \
    _Static_assert(!PIN_IS_FLASH(p), #p ": GPIO11-17 noi flash trong module, cam dung"); \
    _Static_assert(!PIN_IS_USB(p), #p ": GPIO18/19 la USB (nap code + log), cam dung");  \
    _Static_assert(!PIN_IS_UART0(p), #p ": GPIO20/21 la UART0 du phong, cam dung")

PIN_CHECK(PIN_I2C_SDA);
PIN_CHECK(PIN_I2C_SCL);
PIN_CHECK(PIN_BTN_HOLD);
PIN_CHECK(PIN_BTN_MODE);
PIN_CHECK(PIN_LED_WIFI);

/* Không được có hai chức năng dùng chung một chân */
_Static_assert(PIN_I2C_SDA != PIN_I2C_SCL && PIN_I2C_SDA != PIN_BTN_HOLD &&
               PIN_I2C_SDA != PIN_BTN_MODE && PIN_I2C_SDA != PIN_LED_WIFI &&
               PIN_I2C_SCL != PIN_BTN_HOLD && PIN_I2C_SCL != PIN_BTN_MODE &&
               PIN_I2C_SCL != PIN_LED_WIFI && PIN_BTN_HOLD != PIN_BTN_MODE &&
               PIN_BTN_HOLD != PIN_LED_WIFI && PIN_BTN_MODE != PIN_LED_WIFI,
               "pins.h: co hai chuc nang dung chung mot chan");
