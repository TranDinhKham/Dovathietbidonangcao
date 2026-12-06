/*
 * mlx90614.c - Driver MLX90614 dùng driver I2C mới của ESP-IDF >= 5.2 (driver/i2c_master.h).
 *
 * Ghi chú: driver này KHÔNG tự khoá bus. Việc chia sẻ bus với OLED do tầng gọi
 * (task trong main.c) đảm bảo bằng mutex, để driver đơn giản và tái sử dụng được.
 */
#include "mlx90614.h"
#include "esp_log.h"

static const char *TAG = "mlx90614";

/* Địa chỉ ô nhớ RAM trong MLX90614 (theo datasheet, bảng RAM). */
#define MLX_RAM_TA      0x06    /* nhiệt độ môi trường (ambient) */
#define MLX_RAM_TOBJ1   0x07    /* nhiệt độ vật, cảm biến hồng ngoại số 1 */

/* Thời gian tối đa chờ một giao dịch I2C. 3 byte ở 100 kHz chỉ mất < 1 ms,
 * để 50 ms là dư nhưng vẫn đủ nhỏ để task không bị treo lâu khi rút dây. */
#define MLX_TIMEOUT_MS  50

static i2c_master_dev_handle_t s_dev = NULL;
static uint8_t s_addr = 0;

/*
 * CRC-8 với đa thức x^8 + x^2 + x + 1 (0x07), giá trị đầu 0 - đúng chuẩn PEC của SMBus.
 * Tính từng bit: dịch trái, nếu bit bị đẩy ra là 1 thì XOR với đa thức.
 * Không dùng bảng tra 256 byte vì mỗi lần chỉ tính 5 byte, tốc độ không đáng kể.
 */
static uint8_t crc8_smbus(const uint8_t *data, size_t len)
{
    uint8_t crc = 0x00;
    for (size_t i = 0; i < len; i++) {
        crc ^= data[i];
        for (int b = 0; b < 8; b++) {
            crc = (crc & 0x80) ? (uint8_t)((crc << 1) ^ 0x07) : (uint8_t)(crc << 1);
        }
    }
    return crc;
}

mlx90614_err_t mlx90614_init(i2c_master_bus_handle_t bus, uint8_t addr, uint32_t scl_hz)
{
    if (bus == NULL) {
        return MLX90614_ERR_ARG;
    }

    /* Thử "gọi tên" địa chỉ trên bus trước: nếu không ai ACK thì báo lỗi ngay
     * cho dễ hiểu (thường là sai dây SDA/SCL hoặc module chưa cấp nguồn). */
    if (i2c_master_probe(bus, addr, MLX_TIMEOUT_MS) != ESP_OK) {
        ESP_LOGE(TAG, "Khong thay MLX90614 o dia chi 0x%02X (kiem tra day SDA/SCL, nguon 3.3V)", addr);
        return MLX90614_ERR_I2C;
    }

    i2c_device_config_t cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address  = addr,
        .scl_speed_hz    = scl_hz,
    };
    if (i2c_master_bus_add_device(bus, &cfg, &s_dev) != ESP_OK) {
        ESP_LOGE(TAG, "Khong them duoc thiet bi vao bus");
        return MLX90614_ERR_I2C;
    }
    s_addr = addr;
    ESP_LOGI(TAG, "Da ket noi MLX90614 tai 0x%02X", addr);
    return MLX90614_OK;
}

/* Đọc 1 ô nhớ RAM và đổi sang °C. Hai hàm public chỉ khác nhau ở địa chỉ ô nhớ. */
static mlx90614_err_t read_temp(uint8_t reg, float *temp_c)
{
    if (s_dev == NULL || temp_c == NULL) {
        return MLX90614_ERR_ARG;
    }

    uint8_t rx[3];  /* rx[0] = LSB, rx[1] = MSB, rx[2] = PEC */

    /* transmit_receive = START, addr+W, reg, REPEATED START, addr+R, đọc 3 byte, STOP.
     * Phải dùng repeated start (không được STOP giữa chừng) vì theo SMBus
     * "Read Word", nếu có STOP thì cảm biến coi như giao dịch đã kết thúc. */
    esp_err_t err = i2c_master_transmit_receive(s_dev, &reg, 1, rx, sizeof(rx), MLX_TIMEOUT_MS);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "Loi I2C khi doc 0x%02X: %s", reg, esp_err_to_name(err));
        return MLX90614_ERR_I2C;
    }

    /* PEC được tính trên TẤT CẢ các byte đã xuất hiện trên bus, kể cả byte địa chỉ:
     *   [addr<<1 | W] [reg] [addr<<1 | R] [LSB] [MSB]
     * Nên phải tự dựng lại đúng chuỗi đó rồi mới so sánh. */
    uint8_t pec_buf[5] = {
        (uint8_t)(s_addr << 1),         /* bit R/W = 0: ghi */
        reg,
        (uint8_t)((s_addr << 1) | 1),   /* bit R/W = 1: đọc */
        rx[0],
        rx[1],
    };
    uint8_t pec = crc8_smbus(pec_buf, sizeof(pec_buf));
    if (pec != rx[2]) {
        ESP_LOGE(TAG, "Sai PEC o 0x%02X: tinh 0x%02X, nhan 0x%02X -> bo mau", reg, pec, rx[2]);
        return MLX90614_ERR_PEC;
    }

    uint16_t raw = (uint16_t)((rx[1] << 8) | rx[0]);

    /* Bit 15 = cờ lỗi theo datasheet; giá trị nhiệt hợp lệ chỉ dùng 15 bit thấp. */
    if (raw & 0x8000) {
        ESP_LOGE(TAG, "Cam bien bao loi (bit 15) o 0x%02X, raw=0x%04X", reg, raw);
        return MLX90614_ERR_FLAG;
    }

    /* Mỗi đơn vị = 0.02 K, nên T(K) = raw * 0.02; trừ 273.15 để ra °C. */
    *temp_c = (float)raw * 0.02f - 273.15f;
    return MLX90614_OK;
}

mlx90614_err_t mlx90614_read_object(float *temp_c)
{
    return read_temp(MLX_RAM_TOBJ1, temp_c);
}

mlx90614_err_t mlx90614_read_ambient(float *temp_c)
{
    return read_temp(MLX_RAM_TA, temp_c);
}

const char *mlx90614_err_str(mlx90614_err_t err)
{
    switch (err) {
    case MLX90614_OK:       return "OK";
    case MLX90614_ERR_ARG:  return "ERR_ARG";
    case MLX90614_ERR_I2C:  return "ERR_I2C";
    case MLX90614_ERR_PEC:  return "ERR_PEC";
    case MLX90614_ERR_FLAG: return "ERR_FLAG";
    default:                return "ERR_?";
    }
}
