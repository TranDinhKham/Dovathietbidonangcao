/*
 * mlx90614.h - Driver cảm biến nhiệt hồng ngoại MLX90614 (module GY-906).
 *
 * Cảm biến giao tiếp bằng SMBus (một biến thể của I2C): mỗi lần đọc gửi 1 byte
 * "lệnh" (= địa chỉ ô nhớ), rồi repeated start, đọc 3 byte: LSB, MSB, PEC.
 */
#pragma once

#include "driver/i2c_master.h"

/* Mã lỗi riêng của driver. Tách rõ từng loại để khi debug nhìn log là biết
 * lỗi do dây/địa chỉ (I2C), do nhiễu đường truyền (PEC) hay do chính cảm biến báo lỗi (FLAG). */
typedef enum {
    MLX90614_OK = 0,
    MLX90614_ERR_ARG,       /* tham số sai hoặc chưa gọi init */
    MLX90614_ERR_I2C,       /* lỗi bus: không ACK (sai địa chỉ, lỏng dây), timeout... */
    MLX90614_ERR_PEC,       /* checksum CRC-8 không khớp -> dữ liệu bị hỏng trên đường truyền */
    MLX90614_ERR_FLAG,      /* bit 15 của dữ liệu = 1: cảm biến tự báo giá trị không hợp lệ */
} mlx90614_err_t;

/* Gắn cảm biến vào bus I2C đã tạo sẵn và kiểm tra nó có trả lời không. */
mlx90614_err_t mlx90614_init(i2c_master_bus_handle_t bus, uint8_t addr, uint32_t scl_hz);

/* Nhiệt độ vật (vùng cảm biến "nhìn" thấy), thanh ghi RAM 0x07, đơn vị °C */
mlx90614_err_t mlx90614_read_object(float *temp_c);

/* Nhiệt độ môi trường (nhiệt độ thân chip), thanh ghi RAM 0x06, đơn vị °C */
mlx90614_err_t mlx90614_read_ambient(float *temp_c);

/* Đổi mã lỗi thành chuỗi để in log */
const char *mlx90614_err_str(mlx90614_err_t err);
