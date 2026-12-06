/*
 * ssd1306.c - Driver SSD1306 tối giản.
 *
 * Tổ chức bộ nhớ hiển thị của SSD1306 (GDDRAM):
 *   - 64 hàng được chia thành 8 "page", mỗi page cao 8 hàng.
 *   - Mỗi byte là 1 CỘT dọc 8 điểm ảnh trong 1 page, bit 0 ở trên cùng.
 *   - Tổng 128 cột x 8 page = 1024 byte.
 * Framebuffer trong RAM được sắp y hệt, nên update chỉ cần gửi nguyên mảng.
 */
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "ssd1306.h"
#include "font.h"

static const char *TAG = "ssd1306";

/* Byte điều khiển đầu mỗi giao dịch I2C cho SSD1306 biết phần sau là gì:
 *   0x00 = các byte tiếp theo là LỆNH,  0x40 = các byte tiếp theo là DỮ LIỆU ảnh. */
#define CTRL_CMD    0x00
#define CTRL_DATA   0x40

#define FB_SIZE     (SSD1306_WIDTH * SSD1306_HEIGHT / 8)

/* 1024 byte gửi ở 100 kHz mất khoảng 1025*9/100000 ≈ 92 ms, nên timeout phải lớn hơn thế. */
#define OLED_TIMEOUT_MS 200

static i2c_master_dev_handle_t s_dev = NULL;

/* Mẹo: cấp phát dư 1 byte ĐẦU để chứa sẵn byte điều khiển 0x40.
 * Khi update chỉ cần gửi s_tx một lần, không phải copy 1024 byte sang mảng khác
 * hay chia làm nhiều giao dịch. s_fb trỏ vào phần ảnh thật sự. */
static uint8_t s_tx[1 + FB_SIZE];
static uint8_t *const s_fb = &s_tx[1];

/* Bản sao khung hình đã gửi lần trước. Nếu khung mới giống hệt thì không gửi lại:
 * mỗi lần gửi chiếm bus ~92 ms, mà khi nhiệt độ đứng yên hoặc đang HOLD thì màn
 * hình không đổi -> tiết kiệm thời gian bus cho cảm biến. Đổi lại tốn thêm 1 KB RAM. */
static uint8_t s_last[FB_SIZE];
static bool s_force = true;     /* lần update đầu tiên luôn gửi */

/* Gửi một chuỗi lệnh trong MỘT giao dịch: [0x00, lệnh1, lệnh2, ...] */
static esp_err_t send_cmds(const uint8_t *cmds, size_t n)
{
    uint8_t buf[32];
    if (n + 1 > sizeof(buf)) {
        return ESP_ERR_INVALID_SIZE;
    }
    buf[0] = CTRL_CMD;
    memcpy(&buf[1], cmds, n);
    return i2c_master_transmit(s_dev, buf, n + 1, OLED_TIMEOUT_MS);
}

esp_err_t ssd1306_init(i2c_master_bus_handle_t bus, uint8_t addr, uint32_t scl_hz)
{
    /* Chỉ thêm thiết bị vào bus một lần: nếu init lỗi và được gọi lại (thử lại)
     * thì không tạo thêm handle trùng địa chỉ. */
    if (s_dev == NULL) {
        i2c_device_config_t cfg = {
            .dev_addr_length = I2C_ADDR_BIT_LEN_7,
            .device_address  = addr,
            .scl_speed_hz    = scl_hz,
        };
        esp_err_t err = i2c_master_bus_add_device(bus, &cfg, &s_dev);
        if (err != ESP_OK) {
            return err;
        }
    }

    /* Chuỗi khởi tạo chuẩn cho module 128x64 dùng bơm điện áp (charge pump) nội.
     * Giá trị lấy theo datasheet SSD1306 (mục "Application Example"). */
    static const uint8_t init_seq[] = {
        0xAE,       /* tắt hiển thị trong lúc cấu hình */
        0xD5, 0x80, /* tần số dao động / chia clock: giá trị mặc định khuyến nghị */
        0xA8, 0x3F, /* multiplex = 64 hàng (0x3F = 63) */
        0xD3, 0x00, /* không dịch dọc */
        0x40,       /* dòng bắt đầu = 0 */
        0x8D, 0x14, /* BẬT charge pump: module không có nguồn 7-12V ngoài nên bắt buộc */
        0x20, 0x00, /* chế độ địa chỉ NGANG: ghi hết 128 cột thì tự xuống page sau,
                       nhờ vậy gửi 1024 byte liên tục là phủ kín màn hình */
        0xA1,       /* lật ngang (cột 127 -> SEG0) cho đúng chiều module thường gặp */
        0xC8,       /* quét COM từ dưới lên: lật dọc, đi cặp với 0xA1 */
        0xDA, 0x12, /* cấu hình chân COM cho màn 64 hàng */
        0x81, 0xCF, /* độ tương phản */
        0xD9, 0xF1, /* thời gian pre-charge (cho charge pump nội) */
        0xDB, 0x40, /* mức VCOMH */
        0xA4,       /* hiển thị theo nội dung RAM */
        0xA6,       /* không đảo màu */
        0xAF,       /* bật hiển thị */
    };
    esp_err_t err = send_cmds(init_seq, sizeof(init_seq));
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "Khoi tao OLED loi: %s (kiem tra dia chi 0x%02X, day noi)", esp_err_to_name(err), addr);
        return err;
    }

    s_tx[0] = CTRL_DATA;
    s_force = true;     /* sau khi (re)init, nội dung trên màn không xác định -> phải gửi */
    ssd1306_clear();
    ESP_LOGI(TAG, "OLED san sang tai 0x%02X", addr);
    return ssd1306_update();
}

void ssd1306_clear(void)
{
    memset(s_fb, 0, FB_SIZE);
}

void ssd1306_set_pixel(int x, int y, bool on)
{
    /* Bỏ qua điểm ngoài màn để các hàm vẽ không bao giờ ghi tràn mảng */
    if (x < 0 || x >= SSD1306_WIDTH || y < 0 || y >= SSD1306_HEIGHT) {
        return;
    }
    /* Page = y/8, bit trong byte = y%8 (bit 0 ở trên) */
    uint8_t *p = &s_fb[(y / 8) * SSD1306_WIDTH + x];
    uint8_t mask = (uint8_t)(1u << (y % 8));
    if (on) {
        *p |= mask;
    } else {
        *p &= (uint8_t)~mask;
    }
}

void ssd1306_fill_rect(int x, int y, int w, int h, bool on)
{
    for (int j = y; j < y + h; j++) {
        for (int i = x; i < x + w; i++) {
            ssd1306_set_pixel(i, j, on);
        }
    }
}

/*
 * Font lưu theo HÀNG (mỗi byte = 1 hàng ngang, bit 7 = trái) cho dễ đọc,
 * còn màn hình lưu theo CỘT. Vì vậy vẽ từng điểm qua set_pixel để "xoay" dữ liệu.
 * Cách này chậm hơn copy thẳng byte, nhưng mỗi khung hình chỉ vài trăm điểm,
 * mất vài chục micro giây - không đáng kể so với 92 ms gửi I2C.
 */
int ssd1306_draw_text(int x, int y, const char *s, bool invert)
{
    for (; *s; s++) {
        uint8_t c = (uint8_t)*s;
        if (c < FONT8X16_FIRST || c > FONT8X16_LAST) {
            c = '?';
        }
        const uint8_t *g = FONT8X16[c - FONT8X16_FIRST];
        for (int row = 0; row < 16; row++) {
            for (int col = 0; col < 8; col++) {
                bool bit = (g[row] >> (7 - col)) & 1;
                ssd1306_set_pixel(x + col, y + row, bit != invert);
            }
        }
        x += 8;
    }
    return x;
}

int ssd1306_draw_big(int x, int y, const char *s)
{
    static const char chars[] = FONT_BIG_CHARS;
    for (; *s; s++) {
        const char *pos = strchr(chars, *s);
        if (pos != NULL) {
            const uint8_t *g = FONT_BIG[pos - chars];
            for (int row = 0; row < 32; row++) {
                /* Mỗi hàng 16 điểm = 2 byte: ghép lại thành 1 số 16 bit, bit 15 = trái */
                uint16_t bits = (uint16_t)((g[row * 2] << 8) | g[row * 2 + 1]);
                for (int col = 0; col < 16; col++) {
                    ssd1306_set_pixel(x + col, y + row, (bits >> (15 - col)) & 1);
                }
            }
        }
        x += 16;
    }
    return x;
}

esp_err_t ssd1306_update(void)
{
    if (s_dev == NULL) {
        return ESP_ERR_INVALID_STATE;
    }
    if (!s_force && memcmp(s_last, s_fb, FB_SIZE) == 0) {
        return ESP_OK;  /* không có gì thay đổi */
    }
    /* Đặt lại vùng ghi = toàn màn (cột 0..127, page 0..7) để con trỏ ghi của
     * SSD1306 quay về góc trên trái, phòng khi lần trước bị gián đoạn giữa chừng. */
    static const uint8_t window[] = { 0x21, 0, SSD1306_WIDTH - 1, 0x22, 0, 7 };
    esp_err_t err = send_cmds(window, sizeof(window));
    if (err == ESP_OK) {
        err = i2c_master_transmit(s_dev, s_tx, sizeof(s_tx), OLED_TIMEOUT_MS);
    }
    if (err == ESP_OK) {
        memcpy(s_last, s_fb, FB_SIZE);
        s_force = false;
    } else {
        s_force = true; /* gửi hỏng giữa chừng -> lần sau gửi lại toàn bộ */
    }
    return err;
}
