# Thư mục src/ là component "main" của project.
# Liệt kê nguồn rõ ràng (không dùng GLOB) để biết chính xác file nào được biên dịch.
idf_component_register(
    SRCS "main.c" "app_state.c" "mlx90614.c" "ssd1306.c" "wifi.c"
    INCLUDE_DIRS "."
)
