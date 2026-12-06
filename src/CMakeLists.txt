# Thư mục src/ là component "main" của project.
# Liệt kê nguồn rõ ràng (không dùng GLOB) để biết chính xác file nào được biên dịch.
idf_component_register(
    SRCS "main.c" "app_state.c" "mlx90614.c" "ssd1306.c" "wifi.c" "web_server.c"
    INCLUDE_DIRS "."
    # Nhúng file web vào firmware (phải khai báo trùng với platformio.ini)
    EMBED_TXTFILES "data/index.html"
    EMBED_FILES "data/chart.umd.min.js.gz"
)
