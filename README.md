# Thiết bị đo nhiệt độ không tiếp xúc, hiển thị đồ thị lên web

Đồ án môn học. Module **ESP32-C3-WROOM-02** (RISC-V, 1 nhân, flash 4 MB) hàn trên PCB tự làm, đọc cảm biến hồng ngoại **MLX90614** (GY-906). Kết quả hiện trên **OLED SSD1306** và trên **trang web** do chính ESP32 phục vụ: số đo realtime qua WebSocket, đồ thị Chart.js, xuất CSV.

- Firmware viết bằng **C trên ESP-IDF** (5.5, qua PlatformIO). Không dùng Arduino.
- Không dùng thư viện ngoài, trừ **Chart.js** cho trang web. Chart.js được nhúng sẵn trong firmware nên vẫn chạy khi không có Internet (chế độ AP).

---

## 1. Phần cứng và sơ đồ chân

| Chức năng | GPIO | Ghi chú |
|---|---|---|
| I2C SDA | **GPIO4** | MLX90614 (0x5A) và OLED (0x3C) dùng chung bus, 100 kHz |
| I2C SCL | **GPIO5** | |
| Nút HOLD | **GPIO6** | nút nối xuống GND, dùng pull-up nội |
| Nút MODE | **GPIO7** | nút nối xuống GND, dùng pull-up nội |
| LED WiFi | **GPIO10** | LED + điện trở xuống GND (mức 1 = sáng) |
| USB D- / D+ | GPIO18 / GPIO19 | cổng Micro-USB (J1): nạp code + xem log |
| UART0 RX / TX | GPIO20 / GPIO21 | dự phòng, không dùng việc khác |

Toàn bộ chân được khai báo trong [src/pins.h](src/pins.h).

### Vì sao phải tránh một số chân (hay bị hỏi khi vấn đáp)

| Chân | Lý do không dùng |
|---|---|
| **GPIO2, GPIO8, GPIO9** | **Chân strapping.** Ngay lúc reset, chip đọc mức của các chân này để chọn chế độ khởi động. GPIO9 chính là nút BOOT: mức 0 lúc reset thì vào chế độ nạp, mức 1 thì chạy firmware. GPIO8 phải ở mức 1 khi nạp qua UART. Mạch đã kéo các chân này lên 10 kΩ. Nếu nối nút, LED hay I2C vào, mức lúc reset có thể bị kéo sai, khiến chip tự vào chế độ nạp hoặc không khởi động. |
| **GPIO11–17** | Trong module WROOM-02, các chân này nối vào chip flash SPI bên trong (GPIO11 là nguồn VDD_SPI). Dùng vào việc khác thì chip không đọc được firmware. |
| **GPIO18, GPIO19** | D-/D+ của bộ **USB Serial/JTAG** có sẵn trong chip. Mạch không có CH340 nên đây là đường duy nhất để nạp và xem log qua USB. Dùng làm GPIO là mất cổng USB. |
| **GPIO20, GPIO21** | UART0, giữ làm đường nạp/log dự phòng khi USB có vấn đề. |

Firmware **tự kiểm tra lúc biên dịch**. Cuối `pins.h` có các `_Static_assert`: nếu ai đó gán nhầm một chức năng vào chân bị cấm, hoặc gán 2 chức năng vào cùng một chân, `pio run` báo lỗi ngay, ví dụ:

```
error: static assertion failed: "PIN_BTN_HOLD: GPIO2/8/9 la chan strapping, cam dung"
```

GPIO4–7 cũng là các chân JTAG (MTMS/MTDI/MTCK/MTDO). Tuy vậy, mặc định ESP32-C3 gỡ lỗi JTAG qua chính cổng USB, nên các chân này dùng như GPIO thường được.

---

## 2. Build và nạp firmware

### Cài đặt
VS Code với extension **PlatformIO IDE**. Lần build đầu PlatformIO tự tải ESP-IDF và toolchain RISC-V, mất khá lâu.

### Cấu hình WiFi (không ghi mật khẩu vào code)
```
pio run -t menuconfig
```
Vào menu **"Do nhiet - Cau hinh WiFi"** và nhập:
- **SSID** và **mật khẩu** mạng WiFi. Để trống SSID thì thiết bị phát AP ngay.
- Thời gian chờ kết nối STA (mặc định 10 000 ms).
- **Giới hạn công suất phát** (mặc định tắt). Xem mục 6.

Giá trị được lưu trong `sdkconfig.esp32c3`. File này đã có trong `.gitignore` nên mật khẩu không bị đẩy lên git.

### Build
```
pio run
```

### Nạp lần đầu cho board ESP32-C3 tự làm
1. Cắm cáp **Micro-USB** (cổng J1 trên PCB, có dây dữ liệu, không phải cáp chỉ sạc) vào máy tính. Windows 10/11 nhận bộ USB Serial/JTAG của chip thành một cổng **COM** mà không cần cài driver.
2. **Nếu máy không nhận cổng COM**, ví dụ chip đang chạy một firmware làm treo USB hoặc đã dùng nhầm GPIO18/19:
   giữ nút **BOOT**, nhấn rồi nhả **RESET**, sau đó nhả **BOOT**.
   Chip sẽ vào chế độ nạp của ROM (GPIO9 = 0 lúc reset), và cổng COM xuất hiện.
3. Nạp:
   ```
   pio run -t upload
   ```
4. Nếu vừa vào chế độ nạp bằng tay ở bước 2, nạp xong hãy nhấn **RESET** một lần để chạy firmware.

**Các lần sau** không cần bấm nút nữa: `pio run -t upload` tự đưa chip vào chế độ nạp và reset qua USB Serial/JTAG.

### Xem log
```
pio device monitor
```
Log (`ESP_LOGI`/`ESP_LOGE`) đi qua cùng cổng USB vì có cấu hình `CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y` trong [sdkconfig.defaults](sdkconfig.defaults). Mỗi 30 s firmware in heap còn trống và phần stack còn dư của từng task, để kiểm tra không task nào sắp tràn stack.

### Bảng phân vùng flash
App khoảng 950 KB. Với phân vùng app mặc định 1 MB của ESP-IDF, app đã chiếm **92,7%**, chỉ còn khoảng 75 KB dư, thêm tính năng là tràn. Vì vậy project dùng bảng riêng [partitions.csv](partitions.csv) cho flash 4 MB (chỉ 1 app, không OTA):

| Tên | Loại | Kích thước | Dùng để |
|---|---|---|---|
| nvs | data | 24 KB | WiFi lưu dữ liệu hiệu chuẩn RF |
| phy_init | data | 4 KB | dữ liệu khởi tạo RF |
| factory | app | 3 MB | firmware |

---

## 3. Chế độ giả lập cảm biến (khi chưa có mạch)

Trong [platformio.ini](platformio.ini), bỏ dấu `;` ở dòng:
```
;build_flags = -DSIMULATE_SENSOR
```
rồi build lại.

Khi bật, firmware **không đọc MLX90614** mà sinh nhiệt độ vật giả dao động trong khoảng 30–40 °C (có nhiễu nhỏ) và nhiệt độ môi trường khoảng 28 °C. Dữ liệu giả đi đúng đường dữ liệu thật (`app_state`), nên web, WebSocket, đồ thị, HOLD, Min/Max và lịch sử đều chạy y hệt. OLED và nút vẫn hoạt động nếu có nối. **Mặc định chế độ này TẮT.**

Để không nhầm số giả với số thật khi trình diễn:
- OLED hiện nhãn **SIM** đảo màu cạnh dòng nhiệt độ môi trường.
- JSON WebSocket có thêm `"sim":true`, và dòng trạng thái trên web ghi **"DỮ LIỆU GIẢ LẬP"**.
- Log in cảnh báo `CHE DO GIA LAP CAM BIEN` khi khởi động.

Bản build thường hoàn toàn không chứa code giả lập (chọn bằng `#ifdef` lúc biên dịch), nên không thể vô tình bật nhầm.

Muốn build thử bản giả lập mà không sửa file: `PLATFORMIO_BUILD_FLAGS=-DSIMULATE_SENSOR pio run` (Git Bash).

Nếu chưa cắm OLED, log chỉ báo **một lần** `Khong thay OLED tai 0x3C` rồi âm thầm thử lại mỗi 2 s.

### Thử trang web mà không cần ESP32
```
python tools/mock_server.py
```
Sau đó mở http://localhost:8000. Đây là server giả lập chỉ dùng thư viện chuẩn của Python. Nó phục vụ đúng các đường dẫn và đúng định dạng JSON như firmware. Gõ `H` rồi Enter trong cửa sổ đó để bật/tắt HOLD giả.

---

## 4. Sử dụng

### Kết nối
- **Có WiFi (chế độ STA):** nhập SSID/mật khẩu trong menuconfig. Sau khi kết nối, dòng đầu OLED hiện `STA 192.168.x.y`. Mở `http://192.168.x.y` trên điện thoại hoặc máy tính cùng mạng.
- **Không vào được WiFi sau 10 s (chế độ AP):** thiết bị tự phát WiFi **`DoNhiet-ESP32`**, mật khẩu **`12345678`**. Điện thoại kết nối vào rồi mở **http://192.168.4.1**.
- Không dùng mDNS (`.local`) vì từ ESP-IDF 5.0 mDNS là component ngoài. Địa chỉ IP luôn hiện trên OLED.

### LED WiFi (GPIO10)
| LED | Ý nghĩa |
|---|---|
| nháy nhanh (5 Hz) | đang kết nối STA |
| sáng liên tục | đã vào WiFi (STA) |
| nháy chậm (1 Hz) | đang phát AP |

### Nút trên thiết bị
| Nút | Thao tác | Tác dụng |
|---|---|---|
| HOLD | nhấn | giữ cố định số đo trên OLED (hiện nhãn **HOLD**), nhấn lần nữa để bỏ giữ |
| MODE | nhấn ngắn | chuyển trang OLED: *Đo realtime* ↔ *Min/Max* |
| MODE | giữ > 1 s | reset Min/Max |

Trong lúc HOLD, cảm biến **vẫn đo**: Min/Max, lịch sử và đồ thị web vẫn dùng giá trị thật.

### Trang web
- **Hai ô số lớn:** nhiệt độ vật và nhiệt độ môi trường (2 chữ số thập phân). Khi HOLD, ô nhiệt độ vật hiện giá trị đang giữ kèm nhãn HOLD, còn đồ thị vẫn vẽ giá trị thật.
- **Min/Max** của nhiệt độ vật, kèm nút **Reset Min/Max** (lệnh gửi qua WebSocket).
- **Đồ thị** 2 đường, giữ 120 điểm gần nhất (1 phút). Trục X là thời gian kể từ khi ESP32 khởi động (phút:giây).
- **Tạm dừng / Tiếp tục:** đóng băng đồ thị để xem kỹ. Dữ liệu vẫn được nhận, khi tiếp tục đồ thị được bù đủ điểm.
- **Xoá đồ thị:** xoá dữ liệu đã nhận trên trình duyệt.
- **Xuất CSV:** tạo file ngay trên trình duyệt từ toàn bộ dữ liệu đã nhận (tối đa 1 giờ), gồm các cột giờ, thời gian hoạt động, t_obj, t_amb.
- **Tải lại trang:** đồ thị được vẽ lại từ lịch sử 5 phút lưu trong ESP32 (`/api/history`).
- **Mất kết nối:** dòng trạng thái chuyển đỏ, trang tự kết nối lại sau 2 s và lấp khoảng trống bằng lịch sử.
- Bố cục tự xếp thành 1 cột trên điện thoại.

---

## 5. Luồng dữ liệu từ cảm biến đến trình duyệt

```
 MLX90614 ──I2C (SMBus, 100 kHz)──┐
                                  │  sensor_task (250 ms)
                                  │   - đọc RAM 0x07 (vật), 0x06 (môi trường)
                                  │   - kiểm tra PEC (CRC-8), sai thì bỏ mẫu
                                  ▼
                         ┌──────────────────┐
     button_task ───────►│    app_state     │◄── wifi (trạng thái mạng, IP)
     (HOLD, MODE)        │ (bảo vệ = mutex) │
                         │  - giá trị mới   │
                         │  - HOLD, Min/Max │
                         │  - ring buffer   │
                         │    600 mẫu/0.5 s │
                         └────────┬─────────┘
          snapshot (chép nhanh)   │             snapshot
            ┌─────────────────────┼──────────────────────┐
            ▼                     ▼                      ▼
     oled_task (250 ms)    esp_timer 500 ms       GET /api/history
     vẽ framebuffer        → httpd_queue_work      (JSON, gửi chunk)
     → I2C → SSD1306       → JSON → WebSocket /ws          │
                                  │                        │
                                  ▼                        ▼
                         Trình duyệt: ô số, đồ thị Chart.js, CSV
```

1. **Đọc cảm biến.** `sensor_task` đọc MLX90614 mỗi 250 ms. Mỗi lần đọc: ghi 1 byte lệnh (địa chỉ ô RAM), *repeated start*, đọc 3 byte LSB, MSB, PEC. PEC là CRC-8 (đa thức 0x07) tính trên cả byte địa chỉ. Nếu PEC sai hoặc cờ lỗi bit 15 bằng 1 thì bỏ mẫu. Công thức đổi: `T = raw × 0.02 − 273.15 (°C)`.
2. **Dữ liệu dùng chung.** Mẫu tốt được ghi vào `app_state`: giá trị mới nhất, Min/Max, và cứ 500 ms một mẫu vào **ring buffer** 600 phần tử (5 phút). Mọi task khác đọc bằng cách **chép snapshot** trong lúc giữ mutex rất ngắn, rồi thả mutex và dùng bản sao.
3. **OLED.** `oled_task` vẽ vào framebuffer 1024 byte trong RAM (không cần bus), rồi mới cầm **mutex I2C** để gửi cả khung hình trong một giao dịch. Khung hình không đổi thì không gửi lại.
4. **WebSocket.** Một esp_timer mỗi 500 ms xếp việc vào task của HTTP server (`httpd_queue_work`). Ở đó dựng JSON và gửi cho mọi client WebSocket:
   ```json
   {"t_obj":36.52,"t_amb":28.10,"ms":123456,"hold":true,"t_hold":36.40,"t_min":30.12,"t_max":37.05,"valid":true}
   ```
   `t_obj` luôn là giá trị thật. `t_hold` chỉ có khi đang HOLD. `t_min`/`t_max` là `null` ngay sau khi reset.
5. **Trình duyệt.** Trang cập nhật ô số, thêm điểm vào đồ thị, lưu bản ghi để xuất CSV. Khi mở trang hoặc kết nối lại, trang gọi `GET /api/history`:
   ```json
   {"period_ms":500,"samples":[[ms,t_obj,t_amb], ...]}
   ```

### Các URL của web server
| URL | Nội dung |
|---|---|
| `GET /` | `index.html` (nhúng trong firmware) |
| `GET /chart.umd.min.js` | Chart.js 4.6.2 nén gzip, header `Content-Encoding: gzip` |
| `GET /api/history` | lịch sử 600 mẫu |
| `WS /ws` | server đẩy JSON mỗi 500 ms; client gửi lệnh `reset_minmax` |

### Task FreeRTOS (ESP32-C3 chỉ có **1 nhân**, nên thứ tự ưu tiên quyết định ai được chạy trước)
| Task | Ưu tiên | Chu kỳ | Lý do |
|---|---|---|---|
| Hệ thống: WiFi / esp_timer / lwIP | 23 / 22 / 18 | — | của ESP-IDF, luôn cao hơn task ứng dụng |
| `buttons` | 6 | 10 ms | rất ngắn; phải quét đúng nhịp để chống dội chính xác |
| `sensor` | 5 | 250 ms | lấy mẫu đúng nhịp quan trọng hơn hiển thị |
| `httpd` (web server) | 4 | theo yêu cầu | một client web chậm không được làm lệch nhịp lấy mẫu |
| `oled` | 3 | 250 ms | màn hình cập nhật trễ vài chục ms không sao |

Không task nào bị "đói" CPU, vì mọi task đều ngủ (`xTaskDelayUntil`, chờ I2C/socket) phần lớn thời gian. Giao dịch I2C dùng ngắt nên 92 ms gửi khung OLED không chiếm CPU.

**Hai mutex:**
- `app_state` mutex bảo vệ dữ liệu dùng chung.
- `i2c_mutex` để sensor và OLED không dùng bus cùng lúc.

---

## 6. Ghi chú phần cứng tự làm: sụt áp khi phát WiFi (brownout)

Lúc phát WiFi, ESP32-C3 có thể hút dòng đỉnh hơn 300 mA. Nếu LDO 3.3 V hoặc tụ lọc trên PCB yếu, điện áp sụt và chip tự reset. Log khi đó có dòng `Brownout detector was triggered`. Cách xử lý:

1. Phần cứng (đúng gốc rễ): tụ ≥ 10 µF + 100 nF sát chân 3V3 của module; LDO chịu được ≥ 500 mA.
2. Phần mềm: `pio run -t menuconfig` → **Do nhiet - Cau hinh WiFi** → bật **Gioi han cong suat phat WiFi** và đặt mức, ví dụ 15 dBm. Firmware sẽ gọi `esp_wifi_set_max_tx_power()`. Công suất phát thấp hơn thì dòng đỉnh nhỏ hơn, đổi lại tầm phủ sóng giảm, nhưng trong phòng lab vẫn đủ.

---

## 7. Cấu trúc thư mục

```
platformio.ini          cấu hình build (chip, flash, nhúng file web, SIMULATE_SENSOR)
sdkconfig.defaults      cấu hình ESP-IDF mặc định (WebSocket, log USB, flash DIO, phân vùng)
partitions.csv          bảng phân vùng flash 4 MB
src/
  main.c                khởi tạo bus I2C, các task: cảm biến, OLED, nút
  pins.h                sơ đồ chân + kiểm tra chân cấm lúc biên dịch
  app_state.c/.h        dữ liệu dùng chung, mutex, ring buffer lịch sử
  mlx90614.c/.h         driver cảm biến (SMBus, PEC)
  ssd1306.c/.h, font.h  driver OLED tự viết + font 8x16 và số to 16x32
  wifi.c/.h             STA -> AP sau 10 s, LED WiFi, giới hạn công suất phát
  web_server.c/.h       HTTP, WebSocket, /api/history
  Kconfig.projbuild     menu cấu hình WiFi trong menuconfig
  data/index.html       trang web (CSS + JS viết thẳng trong file)
  data/chart.umd.min.js(.gz)  Chart.js 4.6.2 (MIT) + bản nén để nhúng
tools/
  gen_font.py           sinh src/font.h từ font DejaVu Sans Mono
  gzip_web.py           nén Chart.js thành .gz
  mock_server.py        server giả lập ESP32 để thử trang web trên máy tính
```

---

## 8. Giấy phép thành phần bên ngoài
- **Chart.js 4.6.2:** giấy phép MIT, xem [src/data/chart.js.LICENSE.md](src/data/chart.js.LICENSE.md). Tải từ npm, đã đối chiếu mã sha512 integrity.
- **Font:** bitmap sinh từ *DejaVu Sans Mono* (giấy phép Bitstream Vera/DejaVu, cho phép chuyển thể).
