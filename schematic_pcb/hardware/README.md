# Phần cứng: Thiết bị đo nhiệt độ không tiếp xúc

Mạch in tự thiết kế, **không dùng kit phát triển**. Module ESP32-C3-WROOM-02 hàn
thẳng lên PCB. Nguồn lấy từ cổng Micro-USB 5 V, hạ xuống 3,3 V bằng LD1117V33.
Mọi linh kiện được chọn để **hàn tay bằng mỏ hàn**, **ưu tiên linh kiện cắm (THT)**:

- R: 1/4 W chân dọc trục, bước 10,16 mm. Tụ gốm: chân cắm bước 5 mm. Tụ 10/22 µF: tụ hoá Ø5 mm.
- LED: 3 mm chân cắm. Ổn áp: LD1117V33 vỏ TO-220. Nút nhấn: 6x6 mm. Header: bước 2,54 mm.
- Chỉ 2 linh kiện dán: module ESP32-C3-WROOM-02 (không có bản chân cắm) và cổng
  Micro-USB Molex 105017-0001 (chân tín hiệu dán, vỏ cắm xuyên lỗ).

| File | Nội dung |
|---|---|
| `do_nhiet.kicad_pro` | Project KiCad 9 |
| `do_nhiet.kicad_sch` | Schematic, **sinh bằng** `scripts/gen_sch.py` |
| `do_nhiet_schematic.pdf` | Bản in schematic |
| `erc.rpt` | Kết quả ERC (0 lỗi, 0 cảnh báo) |
| `scripts/gen_sch.py` | Mô tả mạch bằng Python, chạy ra file `.kicad_sch` |
| `scripts/sexp.py` | Đọc/ghi S-expression, lấy symbol từ thư viện chuẩn KiCad |
| `scripts/model_3d.py`, `3d/*.wrl` | Mô hình 3D của module GY-906 và OLED cắm trên J3, J4 (xem mục "Xem 3D") |

Sinh lại schematic (**đóng file trong KiCad trước**, vì script ghi đè file):

```
"D:\KiCad\bin\python.exe" scripts\gen_sch.py
"D:\KiCad\bin\kicad-cli.exe" sch erc --severity-all do_nhiet.kicad_sch
```

> Khi đã sửa schematic bằng tay trong KiCad thì **không chạy lại script nữa**:
> file KiCad trở thành bản chính.

---

## Khối 1: Nguồn & USB

```
Micro-USB J1 --VBUS--> +5V --[C1 10uF]-- LD1117V33 U2 --> +3V3 --[C2 22uF][C3 100nF]
                                                           \--R3 1k-->LED D1-->GND
```

### Cổng Micro-USB (J1, Molex 105017-0001)

| Chân | Tên | Nối tới | Ghi chú |
|---|---|---|---|
| 1 | VBUS | +5V | Nguồn 5 V từ máy tính/cục sạc |
| 2 | D- | USB_D- → IO18 | |
| 3 | D+ | USB_D+ → IO19 | |
| 4 | ID | **để trống** (dấu X) | xem bên dưới |
| 5 | GND | GND | |
| 6 | Shield (vỏ) | GND | 4 chân vỏ cắm xuyên lỗ, giữ cổng chắc khi cắm rút |

**Vì sao chân ID để trống?** Chân ID dùng cho USB OTG, để thiết bị biết mình
đóng vai gì:

- ID nối GND: thiết bị làm **host** (cấp nguồn, điều khiển bus), ví dụ điện thoại
  cắm cáp OTG.
- ID để hở: thiết bị là **device** (nhận nguồn).

Mạch này luôn là device (cắm vào máy tính để nạp code và lấy nguồn), nên chân ID
để trống. Trên schematic có dấu "no connect" để ERC không báo lỗi.

**Vì sao không có điện trở 5,1 kΩ như cổng USB-C?** Điện trở 5,1 kΩ xuống GND
ở chân CC là cách cổng USB-C báo cho nguồn biết "tôi là thiết bị, hãy cấp 5 V".
Thiếu điện trở này thì cáp C–C không cấp điện. Micro-USB không có chân CC: VBUS
luôn có 5 V khi cắm cáp, nên không cần điện trở này.

**Vì sao vỏ nối GND?** Vỏ kim loại nối GND giúp chắn nhiễu, và dẫn tĩnh điện từ
tay hoặc cáp xuống GND thay vì đi vào chân tín hiệu.

### Ổn áp LD1117V33 (U2, vỏ TO-220)

- LD1117V33 là ổn áp tuyến tính LDO: chuyển 5 V thành 3,3 V, dòng tối đa 800 mA.
  Cùng họ và cùng thứ tự chân với AMS1117 (1 = GND, 2 = OUT, 3 = IN), nhưng vỏ
  TO-220 chân cắm, dễ hàn tay.
- Điện áp rơi khoảng 1–1,1 V. 5 V − 3,3 V = 1,7 V vẫn đủ.
- Công suất toả nhiệt: P = (5 − 3,3) × I.
  - Với I ≈ 0,3 A (ESP32-C3 đang phát WiFi, cộng OLED và cảm biến): P ≈ 0,5 W.
  - Vỏ TO-220 không gắn tản nhiệt có nhiệt trở khoảng 50 °C/W, nên nóng thêm
    khoảng 25 °C. Vẫn an toàn, không cần tản nhiệt.
- Tab kim loại của TO-220 nối với chân 2 (OUT), **không phải GND**. Đừng để tab
  chạm vỏ kim loại hay GND.

### Tụ lọc

| Tụ | Vị trí | Vai trò |
|---|---|---|
| C1 10 µF/16 V (tụ hoá) | Đầu vào U2 (+5V) | Cáp USB dài có điện cảm. Khi dòng tăng đột ngột, điện áp ở đầu cáp bị sụt; C1 là "kho điện" tại chỗ. |
| C2 22 µF/16 V (tụ hoá) | Đầu ra U2 (+3V3) | Ổn áp LDO cần tụ đầu ra đủ lớn (LD1117: ≥ 10 µF) để **vòng hồi tiếp ổn định** (không tự dao động). Tụ còn cấp dòng tức thời cho ESP32-C3. |
| C3 100 nF (tụ gốm) | Đầu ra U2 | Lọc nhiễu tần số cao. Tụ lớn có điện cảm ký sinh nên kém ở tần số cao; tụ nhỏ bù vào chỗ đó. |

> Tụ hoá có **cực tính**: chân dài / chân không có vạch là cực +, cắm vào lỗ vuông
> (pad 1). Cắm ngược có thể làm tụ phồng hoặc nổ.
>
> Ghép tụ lớn + tụ nhỏ song song: tụ lớn giữ điện áp ổn định khi dòng thay đổi
> chậm (ms), tụ nhỏ lọc nhiễu nhanh (ns, MHz).

### LED nguồn (D1 + R3)

- Dòng qua LED: I = (3,3 V − Vf) / R = (3,3 − 2,0) / 1000 ≈ **1,3 mA**.
  - Vf (sụt áp trên LED đỏ) khoảng 2 V.
  - LED 3 mm hiệu suất cao vẫn nhìn rõ ở khoảng 1 mA trong nhà. Muốn sáng hơn thì
    giảm R xuống 470 Ω (khoảng 2,8 mA).
- Không nên dùng LED xanh dương hoặc trắng với R = 1 kΩ. Vf của chúng khoảng 3 V,
  nên chỉ còn khoảng 0,3 mA, gần như không sáng. Vì vậy **D2 dùng LED vàng**
  (Vf ≈ 2 V).

---

## Khối 2: ESP32-C3-WROOM-02 (U1)

### Bảng chân module → net

Đã đối chiếu với **Table 3-1 Pin Definitions** trong datasheet Espressif
ESP32-C3-WROOM-02 v1.7, và với symbol/footprint `RF_Module:ESP32-C3-WROOM-02`
của KiCad. Ba nguồn khớp nhau.

| Chân | Tên | Chức năng (datasheet) | Net trên mạch | Nối tới |
|---|---|---|---|---|
| 1 | 3V3 | Nguồn | +3V3 | U2, C4, C5 |
| 2 | EN | Bật chip (mức cao) | EN | R4 kéo lên, C6 xuống GND, SW1 RESET |
| 3 | IO4 | GPIO4 | I2C_SDA | J3, J4, R1 (DNP) |
| 4 | IO5 | GPIO5 | I2C_SCL | J3, J4, R2 (DNP) |
| 5 | IO6 | GPIO6 | BTN_HOLD | SW3 xuống GND |
| 6 | IO7 | GPIO7 | BTN_MODE | SW4 xuống GND |
| 7 | IO8 | GPIO8, **strapping** | IO8_STRAP | R6 10k kéo lên |
| 8 | IO9 | GPIO9, **strapping** | IO9_BOOT | R5 10k kéo lên, SW2 BOOT |
| 9 | GND | Mass | GND | |
| 10 | IO10 | GPIO10 | LED_WIFI | R8 1k → D2 |
| 11 | RXD | GPIO20, U0RXD | UART_RXD | J6 chân 3 |
| 12 | TXD | GPIO21, U0TXD | UART_TXD | J6 chân 2 |
| 13 | IO18 | GPIO18, USB_D- | USB_D- | J1 chân 2 |
| 14 | IO19 | GPIO19, USB_D+ | USB_D+ | J1 chân 3 |
| 15 | IO3 | GPIO3 | *(không dùng)* | |
| 16 | IO2 | GPIO2, **strapping** | IO2_STRAP | R7 10k kéo lên |
| 17 | IO1 | GPIO1 | *(không dùng)* | |
| 18 | IO0 | GPIO0 | *(không dùng)* | |
| 19 | GND (pad đáy) | Mass, tản nhiệt | GND | |

### Tụ khối nguồn C4 10 µF + C5 100 nF

- Khi phát WiFi, ESP32-C3 kéo dòng xung khoảng 300–350 mA trong vài micro-giây.
- Đường mạch từ ổn áp U2 tới module có điện trở và điện cảm, nên không cấp kịp dòng xung.
  Điện áp sẽ bị sụt và chip có thể **reset do sụt áp (brownout)**.
- C4 cấp dòng xung tại chỗ. C5 lọc nhiễu cao tần do chip số và mạch RF sinh ra.
- Hai tụ phải đặt **sát chân 1 (3V3)**: dây càng ngắn thì điện cảm càng nhỏ,
  tụ càng phát huy tác dụng.

### Mạch EN: R4 10 kΩ + C6 1 µF + SW1 RESET

- EN = 1 thì chip chạy, EN = 0 thì chip tắt. Datasheet ghi: *không được để EN thả nổi*.
- R4 kéo EN lên 3,3 V. C6 làm EN lên **từ từ** với hằng số thời gian
  τ = R × C = 10 kΩ × 1 µF = **10 ms**.
- **Vì sao cần trễ?** Khi vừa cắm điện, điện áp 3,3 V tăng dần chứ không lên ngay.
  Nếu chip khởi động lúc nguồn chưa ổn định, nó có thể chạy sai hoặc treo.
  Tụ C6 giữ EN ở mức thấp cho tới khi nguồn đã ổn định.
  - Datasheet (Chương 4 và mục Hardware Design) gợi ý đúng R = 10 kΩ, C = 1 µF.
- **Nút RESET (SW1)** nối EN xuống GND: bấm thì chip tắt, nhả ra thì C6 nạp lại
  qua R4 và chip khởi động lại.

### Chân strapping: IO2, IO8, IO9

Chân strapping là chân mà chip **đọc mức logic đúng lúc khởi động** (khi EN vừa
lên 1) để chọn chế độ boot. Chip chốt giá trị này lại; sau đó chân mới dùng như
GPIO bình thường.

| Chế độ boot | GPIO2 | GPIO8 | GPIO9 |
|---|---|---|---|
| Chạy chương trình (SPI boot) | 1 | tuỳ ý | **1** |
| Nạp code (Joint Download: USB hoặc UART) | 1 | **1** | **0** |

- **IO9 (BOOT):**
  - Bên trong chip có điện trở kéo lên yếu, mặc định = 1, tức là chạy chương trình.
  - R5 10 kΩ kéo lên thêm cho chắc. Bấm **SW2 BOOT** kéo IO9 = 0 để vào chế độ nạp.
  - Thao tác: giữ BOOT, nhấn-nhả RESET, rồi nhả BOOT.
- **IO8:**
  - Mặc định **thả nổi** (không có điện trở kéo bên trong).
  - Chế độ nạp **bắt buộc IO8 = 1**, nên phải có R6 kéo lên.
  - Nếu IO8 bị kéo xuống (ví dụ nối LED xuống GND) thì sẽ **không nạp code được**.
- **IO2:**
  - Mặc định thả nổi. Datasheet ghi IO2 thật ra không quyết định chế độ boot,
    nhưng *khuyến nghị kéo lên để tránh nhiễu (glitch)*. Vì vậy có R7.
- **Không nối thêm gì vào IO2, IO8.** Một mạch ngoài (LED, nút, cảm biến) có thể
  kéo mức logic sai lúc khởi động, khiến chip vào nhầm chế độ.

### USB trực tiếp (IO18 = D-, IO19 = D+)

- ESP32-C3 có sẵn khối **USB Serial/JTAG** bên trong chip. Cắm cáp là máy tính
  nhận cổng COM để nạp code và xem log, không cần chip chuyển đổi
  (CH340, CP2102) như trên kit.
- USB 2.0 Full-speed (12 Mbit/s) truyền tín hiệu vi sai trên cặp D+/D-, trở
  kháng vi sai khoảng 90 Ω.
- **Khi đi dây:**
  - D+ và D- đi song song, ngắn, dài bằng nhau.
  - Không đổi lớp (không đi qua via hay khuy).
  - Mạch 2 lớp thì để mặt GND liền bên dưới. Mạch này một mặt, nên thay bằng đồng
    GND bám sát hai bên cặp dây.

### Header UART dự phòng J6

| J6 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Net | GND | UART_TXD (IO21) | UART_RXD (IO20) | +3V3 |

- Dùng khi đường USB có lỗi: nạp bằng mạch USB-UART rời, chọn mức **3,3 V**.
- Nối **chéo**: TXD của mạch → RX của USB-UART, RXD của mạch → TX của USB-UART,
  GND → GND.
- Nạp qua UART cũng phải vào chế độ nạp bằng nút BOOT + RESET.

---

## Khối 3: Ngoại vi

### Bus I2C: SDA = IO4, SCL = IO5

- I2C dùng ngõ ra **cực máng hở (open-drain)**: thiết bị chỉ **kéo xuống 0**,
  không tự đẩy lên 1. Mức 1 có được là nhờ **điện trở kéo lên**.
  - Nhờ vậy nhiều thiết bị dùng chung 2 dây mà không bị chập khi một bên xuất 0,
    bên kia xuất 1.
  - Thiếu điện trở kéo lên thì đường dây không bao giờ lên mức 1, và bus không chạy.
- R1, R2 = 4,7 kΩ là giá trị phổ biến cho 100–400 kHz.
  - Điện trở nhỏ hơn: cạnh lên nhanh hơn nhưng tốn dòng hơn.
  - Điện trở lớn hơn: cạnh lên chậm, dễ lỗi ở tốc độ cao.
- **Đánh dấu DNP (Do Not Populate, không hàn):**
  - Module GY-906 và OLED thường **đã có sẵn** điện trở kéo lên trên board module.
  - Các điện trở này mắc song song nhau. Hàn thêm R1, R2 thì tổng điện trở kéo
    lên càng nhỏ, và dòng kéo xuống càng lớn.
  - Chỉ hàn R1, R2 khi đo thấy module **không có** điện trở kéo lên.
- MLX90614 dùng giao thức SMBus, tốc độ tối đa **100 kHz**. Firmware nên chạy
  bus I2C ở 100 kHz.

### Header module

| Header | Chân 1 | Chân 2 | Chân 3 | Chân 4 | Tụ lọc |
|---|---|---|---|---|---|
| J3: GY-906 (MLX90614) | VIN (+3V3) | GND | SCL | SDA | C7 100 nF |
| J4: OLED SSD1306 | GND | VCC (+3V3) | SCL | SDA | C8 100 nF |

> ⚠ Thứ tự chân GY-906 và OLED **khác nhau tuỳ lô hàng**. Module cắm thẳng vào
> header, nên đảo VCC với GND có thể làm hỏng module. **Đối chiếu với chữ in trên
> module thật trước khi đặt mạch.** Nếu khác, sửa `GY906_PINS` / `OLED_PINS`
> trong `scripts/gen_sch.py` rồi chạy lại script.

Tụ 100 nF đặt **sát chân nguồn** của từng header. Lý do:
- Dây nối dài từ ổn áp U2 tới module có điện cảm.
- OLED và cảm biến tiêu thụ dòng theo xung, gây nhiễu trên nguồn.
- Tụ tại chỗ lọc nhiễu này trước khi nó lan ra cả mạch, nhất là nhiễu vào cảm
  biến đo nhiệt.

### Nút HOLD (SW3, IO6) và MODE (SW4, IO7)

- Nút nối GPIO **xuống GND**. Firmware bật **pull-up nội** (khoảng 45 kΩ) nên
  không cần điện trở ngoài.
  - Nhả nút: GPIO = 1. Nhấn nút: GPIO = 0 (tích cực mức thấp).
- IO6, IO7 **không phải chân strapping**, nên lỡ bấm nút lúc cắm điện cũng không
  làm chip boot sai.
- Firmware cần **chống dội phím (debounce)**, khoảng 20–50 ms.

### LED WiFi (D2 + R8, IO10)

- IO10 = 1 thì có dòng chạy qua R8 và D2 xuống GND, LED sáng.
- I ≈ (3,3 − 2,0) / 1 kΩ ≈ 1,3 mA, rất nhỏ so với khả năng cấp dòng của GPIO.

### Lỗ bắt vít H1–H4

Lỗ M3 (đường kính 3,2 mm) ở 4 góc mạch. Lỗ không mạ, không nối điện.

---

## Vùng cấm dưới anten (làm ở Bước 2)

Anten PCB của module là một đường đồng in ở đầu module. Muốn phát/thu sóng tốt
thì xung quanh anten **không được có kim loại**:

- Đồng (mặt GND, track) dưới anten **chặn và hấp thụ sóng**, làm lệch tần số
  cộng hưởng của anten. Hậu quả là sóng WiFi yếu, mất kết nối.
- Vì vậy dưới vùng anten phải có **keepout** trên **cả 2 lớp**: không đổ đồng,
  không track, không via.
- Espressif khuyến nghị đặt module **sát mép mạch, anten chìa ra ngoài mép** (hoặc
  khoét bỏ phần mạch dưới anten). Không đặt linh kiện kim loại (cổng USB, header,
  pin, vít) gần anten.
- Kích thước vùng cấm lấy theo footprint `RF_Module:ESP32-C3-WROOM-02` của KiCad,
  vẽ theo datasheet:
  - Vùng anten của module rộng 18 mm.
  - Vùng cấm mở rộng thêm **5,25 mm mỗi bên**, tổng cộng 28,5 mm.
  - Chiều dọc: từ mép trên mạch xuống tới cách tâm module 6,85 mm, tức ngay trên
    hàng chân 1 / 18.
- Trên mạch, vùng này là rule area `KEEPOUT_ANTEN` trên cả F.Cu và B.Cu: cấm đổ
  đồng, track, via và pad. Mép trên module trùng mép trên mạch, nên anten nằm sát
  mép và phía trên anten không có gì.

---

## Danh sách linh kiện (BOM)

| Ký hiệu | Giá trị | Footprint | Ghi chú |
|---|---|---|---|
| U1 | ESP32-C3-WROOM-02 | RF_Module:ESP32-C3-WROOM-02 | Có pad GND ở đáy |
| U2 | LD1117V33 | TO-220-3_Vertical | Tab = OUT |
| J1 | Micro-USB Molex 105017-0001 | USB_Micro-B_Molex-105017-0001 | Vỏ có chân xuyên lỗ |
| J3, J4 | Header cái 1x4 | PinSocket_1x04_P2.54mm_Vertical | J3: GY-906, J4: OLED |
| J6 | Header đực 1x4 | PinHeader_1x04_P2.54mm_Vertical | UART |
| C1, C4 | 10 µF/16 V, tụ hoá | CP_Radial_D5.0mm_P2.00mm | Có cực tính |
| C2 | 22 µF/16 V, tụ hoá | CP_Radial_D5.0mm_P2.00mm | Có cực tính |
| C3, C5, C7, C8 | 100 nF, tụ gốm | C_Disc_D5.0mm_W2.5mm_P5.00mm | |
| C6 | 1 µF, tụ gốm | C_Disc_D5.0mm_W2.5mm_P5.00mm | |
| R1, R2 | 4,7 kΩ 1/4 W | R_Axial_DIN0207 P10.16mm | **DNP** |
| R3, R8 | 1 kΩ 1/4 W | R_Axial_DIN0207 P10.16mm | |
| R4, R5, R6, R7 | 10 kΩ 1/4 W | R_Axial_DIN0207 P10.16mm | |
| D1 | LED đỏ 3 mm | LED_D3.0mm | Nguồn |
| D2 | LED vàng 3 mm | LED_D3.0mm | WiFi |
| SW1–SW4 | Nút 6x6 | Button_Switch_THT:SW_PUSH_6mm | RESET, BOOT, HOLD, MODE |
| H1–H4 | Lỗ M3 | MountingHole_3.2mm_M3 | |

Phụ kiện hàn lên module (không nằm trên mạch chính):
- **GY-906:** header đực 1x4 **cong 90°**, để module đứng thẳng, mắt cảm biến nhìn ra mép mạch.
- **OLED:** header đực 1x4 **thẳng** (thường kèm theo khi mua), để màn hình nằm ngang.

## Bước 2: PCB một mặt (tự gia công)

Hai script, chạy theo thứ tự. **Đóng KiCad trước khi chạy**, vì script ghi đè file `.kicad_pcb`.

| Script | Làm gì |
|---|---|
| `scripts/place_pcb.py` | Đặt linh kiện, viền mạch, vùng cấm anten, đổ đồng GND, luật thiết kế. Không đụng tới dây, nên sau khi chạy lại **phải chạy lại cả `route_pcb.py`**. |
| `scripts/route_pcb.py` | Tự đi dây (khoảng 3–20 phút). Chạy lại thì xoá dây cũ rồi đi lại từ đầu. |

```
"D:\KiCad\bin\python.exe" scripts\place_pcb.py
"D:\KiCad\bin\python.exe" scripts\route_pcb.py
"D:\KiCad\bin\kicad-cli.exe" pcb drc --severity-all do_nhiet.kicad_pcb
```

### Mạch một mặt hoạt động thế nào

| Mặt | Có gì |
|---|---|
| **Dưới (B.Cu): mặt đồng** | Toàn bộ đường mạch + mặt đồng GND. Chỉ 2 linh kiện dán hàn ở mặt này: module U1 và cổng J1. |
| **Trên** | Mọi linh kiện cắm (R, C, LED, U2, nút, header), OLED, GY-906. Chân xuyên lỗ, hàn ở mặt dưới. Dây câu (jumper) đi ở mặt này. |
| **F.Cu trong KiCad** | **Không ăn mòn.** Chỉ là bản đồ dây câu: mỗi đoạn track F.Cu là một sợi dây. |

**Linh kiện cắm là "cầu" có sẵn:** thân điện trở, tụ, nút bấm nằm ở mặt trên. Vì vậy
đường đồng ở mặt dưới chạy **lọt giữa 2 chân** của chúng được, không cần khuy:
- Điện trở 10,16 mm: giữa 2 chân lọt được 5–6 đường.
- Nút 6x6: lọt được 1 đường giữa 2 hàng chân.
- Riêng nút 6x6 còn có 2 chân cùng tên (1-1, 2-2) được nối sẵn bên trong. Nên nối
  **cả 2 chân cùng tên**, vì KiCad 9.0 không biết chúng đã thông nhau và sẽ báo thiếu kết nối.

**"Khuy" (lỗ câu dây):**
- Trong KiCad, khuy là **via 1,8 / 0,9 mm**: khoan bằng mũi 0,9 mm.
- Khi đi dây trên B.Cu mà bí (phải cắt qua đường khác):
  1. Nhấn **V** để đặt khuy. KiCad chuyển sang F.Cu.
  2. Kéo một đoạn **thẳng** tới chỗ cần nối.
  3. Nhấn **V** lần nữa để đặt khuy thứ hai và quay về B.Cu.
- DRC vẫn kiểm tra được mạch có nối đủ hay không.
- Khi hàn, câu một sợi dây đồng (dây điện trở, dây cắm breadboard) qua 2 khuy ở mặt trên.

### Luật thiết kế (cho mạch ăn mòn tại nhà)

Đề ban đầu dùng luật JLCPCB (track/khe 0,2 mm). Mạch tự làm bằng in nhiệt hoặc
phim cảm quang khó đạt mức này, nên đã nới ra:

| Mục | Giá trị |
|---|---|
| Track tối thiểu / khe hở tối thiểu | 0,4 mm / 0,4 mm |
| Net class Default (tín hiệu) | 0,5 mm |
| Net class POWER (+5V, +3V3, GND) | 0,8 mm |
| Net class USB (USB_D+, USB_D-) | 0,4 mm (bằng bề rộng pad Micro-USB) |
| Khuy (via) | 1,8 mm / lỗ 0,9 mm |
| Đồng cách mép mạch | 0,5 mm |
| Luật riêng `do_nhiet.kicad_dru` | Chân Micro-USB bước 0,65 mm, khe giữa pad chỉ 0,25 mm → cho phép khe 0,2 mm quanh J1 và vùng `USB_FANOUT`. **Không áp cho đồng đổ GND**: mảng GND vẫn cách chân J1 0,5 mm cho dễ ăn mòn. |

> ⚠ 5 chân tín hiệu của J1 có khe giữa các pad chỉ khoảng 0,25 mm. Đây là chỗ khó
> ăn mòn nhất: cần bản in sắc nét và soi kính lúp kiểm tra chạm chập sau khi ăn mòn.

### Bố trí (nhìn từ mặt trên, mạch 64 × 68 mm)

Toạ độ tính từ góc trên-trái, đơn vị mm.

- **U1:**
  - Ở mặt dưới, anten sát mép trên.
  - Nhìn từ trên xuống, module bị **lật gương**: cột chân 1–9 (3V3, EN, SDA, SCL,
    HOLD, MODE, IO8, BOOT, GND) nằm **bên phải**; cột chân 10–18 nằm bên trái.
  - Pad GND ở đáy: đã bỏ 12 lỗ 0,2 mm (không khoan nổi), thay bằng **1 lỗ 1,2 mm**.
    Từ mặt trên, đưa mỏ hàn và thiếc qua lỗ để hàn pad đáy.
    KiCad báo `lib_footprint_mismatch` vì sửa footprint này; cảnh báo đó là đúng ý.
  - Không đặt linh kiện cắm chồng lên vùng module, vì chân linh kiện sẽ đâm xuống đúng chỗ module nằm.
- **J1 Micro-USB:**
  - Mép trái, miệng cổng chìa ra mép.
  - Thứ tự chân từ trên xuống là D+, D-, VBUS, **cùng thứ tự** với chân
    IO19 (D+) và IO18 (D-) của module. Nhờ vậy cặp USB đi thẳng sang trái, không bắt chéo.
- **Cột nguồn bên trái:**
  - C1 ngay dưới J1.
  - U2 LD1117V33 đứng, 3 chân thẳng hàng dọc ở x = 6: IN trên, OUT giữa, GND dưới.
  - C2 (22 µF), C3 (100 nF) ngay cạnh chân OUT.
- **Giữa module và đường 3V3 chính:** J6 UART (nằm ngang), R7 (IO2), R8 + D2 (LED WiFi).
- **Bên phải module:**
  - C5 (100 nF) và C4 (10 µF) cạnh chân 1 (3V3), ngay ngoài vùng cấm anten.
  - R5 (IO9), R6 (IO8), R4 (EN) nằm ngang, làm "cầu" cho các đường tín hiệu lọt qua.
  - C6 và nút **RESET (SW1)** sát mép phải.
- **Cột phải, từ trên xuống:** nút **RESET (SW1)**, **MODE (SW4)**, **BOOT (SW2)**.
  BOOT nằm ngay dưới RESET để một tay giữ BOOT, tay kia nhấn RESET khi vào chế độ nạp.
- **OLED (J4) nằm ngang giữa nửa dưới mạch:**
  - Module hàn header đực **thẳng** (loại kèm theo khi mua), cắm vào J4. PCB OLED song song
    với mạch, cao khoảng 11 mm (header cái 8,5 mm + nhựa header đực 2,5 mm), màn hình hướng lên.
  - Module phủ vùng x 17,4–44,7, y 31,8–59,6. Bên dưới **chỉ có linh kiện thấp**: R1, R2 (DNP),
    R3, C8 (cao ≤ 5 mm). Không đặt tụ hoá, LED, nút hay header dưới màn hình.
  - Dãy chân ở mép **dưới** (phía cảm biến). Cầm máy chĩa cảm biến vào vật cần đo thì chữ
    trên màn hình **đúng chiều** với người cầm. Firmware không cần lật hình (`0xA1`, `0xC8`).
  - Chân 1 (GND) phía phải, nhìn từ trên xuống: đúng thứ tự GND VCC SCL SDA của module
    khi nhìn màn hình đúng chiều.
  - Trên mạch có chữ "OLED NAM NGANG TREN VUNG NAY" ở mép trên vùng màn hình.
- **Nút HOLD (SW3)** bên trái màn hình, **MODE (SW4)** bên phải: cầm máy thì hai ngón cái
  bấm được hai nút.
- **D1 + R3** (LED nguồn) bên trái, dưới nút HOLD.
- **J3 (GY-906)** sát **mép dưới**, đối diện anten. Mặt có chữ của GY-906 quay **ra mép dưới**.
  Module **đứng thẳng** nên phải hàn header đực **cong 90°**.

> ⚠ Thứ tự chân giả định: GY-906 = VIN GND SCL SDA (nhìn mặt có cảm biến, chân ở dưới),
> OLED = GND VCC SCL SDA (nhìn màn hình đúng chiều, chân ở trên). Đây là loại phổ biến.
> **Trước khi hàn, cắm thử module thật:**
> - Mắt cảm biến MLX90614 phải nhìn **ra ngoài mép dưới**.
> - Chân GND của OLED phải cắm vào **chân 1 của J4** (pad vuông, phía phải).
>
> Nếu không đúng thì thứ tự chân trên module khác với giả định. Cần sửa `GY906_PINS` /
> `OLED_PINS` trong `scripts/gen_sch.py` rồi chạy lại các script.

### Xem 3D (có cả GY-906 và OLED)

Thư viện KiCad không có mô hình 3D của module GY-906 và OLED SSD1306 0,96" loại 4 chân.
Vì vậy `scripts/model_3d.py` tự dựng 2 mô hình (file `3d/*.wrl`) rồi gắn vào footprint J3, J4:

```
python scripts\model_3d.py
```

Mở PCB Editor → **View → 3D Viewer** (Alt+3). Script chạy lại bao nhiêu lần cũng được.
`place_pcb.py` và `route_pcb.py` không xoá mô hình này. Chỉ cần chạy lại script khi
footprint J3/J4 bị nạp lại từ thư viện.

| Module | Kích thước (gần đúng) | Cách đặt trong mô hình |
|---|---|---|
| GY-906 (J3) | PCB 11,5 × 17 mm, cảm biến vỏ TO-39 Ø 9 mm | Đứng thẳng, mắt cảm biến nhìn ra mép dưới, thò ra ngoài mép mạch khoảng 5 mm |
| OLED 0,96" (J4) | PCB 27,3 × 27,8 mm, kính 26,7 × 19,3 mm | Nằm ngang trên header thẳng, cao khoảng 11 mm, màn hình hướng lên |

- Mô hình chỉ để **hình dung**. Kích thước lấy theo loại module bán phổ biến.
- GY-906 đứng thẳng (header đực cong 90°), OLED nằm ngang (header đực thẳng).
- Màn OLED vẽ đúng trang đo của firmware (dùng font trong `src/font.h`), đúng chiều đọc
  khi nhìn từ phía anten (phía người cầm).

### Đi dây: `scripts/route_pcb.py` (kết quả: 6 dây câu)

**Thuật toán (để trả lời vấn đáp):**
- Chia mạch thành **lưới ô vuông 0,25 mm**. Mỗi đường dây là một chuỗi ô liền nhau.
- **A\*** tìm đường rẻ nhất từ một chân tới chân kế tiếp.
  - Mỗi bước được cộng thêm "ước lượng khoảng cách còn lại", nên thuật toán nhắm thẳng tới đích.
  - Rẽ 45° bị phạt nhẹ, rẽ 90° bị phạt nặng hơn, cấm rẽ gắt hơn 90°.
- **Net nhiều chân** (3V3 có 19 chân): nối dần từng chân vào "cây" đã đi. Chân mới
  được nối vào điểm gần nhất của cây.
- **PathFinder (thương lượng tắc nghẽn):**
  - Vòng 1: cho phép các net đè lên nhau nhưng bị phạt.
  - Các vòng sau: chỗ nào bị tranh chấp thì tăng tiền phạt. Net nào có đường khác rẻ hơn sẽ tự né ra.
  - Lặp tới khi không còn chỗ đè. Mạch này cần 10 vòng.
- **Khoảng cách an toàn:**
  - Mỗi ô chỉ được dùng nếu cách đồng của net khác ≥ 0,4 mm, cách mép mạch ≥ 0,5 mm,
    và nằm ngoài vùng cấm anten.
  - Cộng thêm 0,1 mm bù sai số do làm tròn về lưới.
- **Khuy rất "đắt":** 1 khuy tính bằng đi vòng 20 mm, dây câu đắt gấp 3 lần đồng mặt dưới.
  Nên thuật toán chỉ dùng khuy khi không còn đường vòng nào.
- **GND cũng được đi dây (0,5 mm)**, rồi mới đổ đồng GND phủ lên. Lần đầu chỉ đổ đồng
  thì các đường tín hiệu khép kín đã nhốt 5 chân GND thành các mảng riêng. Đi dây GND
  bắt thuật toán chừa đường cho GND.
- **Vẽ tay** (toạ độ cố định trong script) ở 3 net cạnh Micro-USB (chân bước 0,65 mm, lưới 0,25 mm không đủ mịn):
  - **USB D+/D-:** dài 18,7 / 18,3 mm, không khuy, cách nhau 1,0 mm.
  - **+5V:** đi thẳng xuống theo x = 6, qua C1 vào U2.
  - Vùng `USB_FANOUT` + luật `USB toe chan` trong `do_nhiet.kicad_dru` cho phép khe 0,2 mm
    ngay chỗ 3 đường tách ra khỏi chân J1.
- Vỏ kim loại J1 nối **đặc** vào đồng GND (không thermal), cho chắc về cơ khí.

**DRC sau khi đi dây:**
- 0 lỗi khoảng cách, 0 chân chưa nối.
- Còn 4 cảnh báo silkscreen chạm mép, do U1 và J1 nằm sát mép như yêu cầu.
- Còn 1 cảnh báo footprint U1 khác thư viện, do đã sửa lỗ pad đáy (cố ý).

**6 dây câu (12 khuy):**

Bản trước (OLED đứng) chỉ có 2 dây câu. Khi OLED nằm ngang, nút HOLD, MODE phải ra hai bên
màn hình và BOOT xuống cột phải, nên nhiều đường phải cắt nhau hơn. Đã thử 4 cách xếp nút
khác (OLED xoay chân lên trên; MODE, BOOT bên trái;...), cách hiện tại ít dây câu nhất.

| Dây | Net | Khuy (x, y) mm | Dài | Vắt qua |
|---|---|---|---|---|
| 1 | I2C_SDA | (46,25; 18,25) ↔ (44,75; 42,5), gấp khúc qua (40,25; 21,5) và (44,75; 30,75) | ~30 mm | BTN_MODE, IO8, IO9 bên phải module |
| 2 | GND | (4; 24,25) ↔ (8; 24,25), giữa C1 và U2 | 4 mm | +5V (x = 6) |
| 3 | I2C_SCL | (33,25; 30,75) ↔ (31,75; 34,25), mép trên vùng OLED | 4 mm | BTN_HOLD |
| 4 | +3V3 | (19,5; 34,5) ↔ (18,5; 40,5), cạnh C3 | 6 mm | BTN_HOLD, GND |
| 5 | +3V3 | (25,75; 53,5) ↔ (23,25; 56), dưới màn hình | 3,5 mm | I2C_SCL |
| 6 | GND | (37,75; 58,25) ↔ (40,25; 60,75), cạnh J4 | 3,5 mm | I2C_SDA |

- Dây 1 gấp khúc: uốn sợi dây theo nét vẽ trên silkscreen, hoặc dùng dây có vỏ bọc nối thẳng
  2 khuy (vì nằm trên mặt linh kiện, không chạm đồng).
- Dây 3, 5, 6 nằm **dưới màn hình OLED**: hàn dây trước, cắm OLED sau. Dây nằm sát mạch nên
  không vướng (OLED cao 11 mm).
- Mỗi dây được **vẽ bằng nét trắng trên silkscreen mặt trên**, kèm số thứ tự.
  Nhìn thẳng lên mạch (hoặc bản `ban_do_day_cau_mat_tren.pdf`) là biết câu dây ở đâu.
- Khuy không được nằm dưới **thân linh kiện** (courtyard), vì linh kiện cắm vào sẽ che lỗ,
  không luồn dây được. Script cấm vùng này khi chọn chỗ đặt khuy.
- Khuy cũng không được nằm dưới **U1 và J1** (linh kiện dán ở mặt dưới): module che mất
  chỗ hàn dây ở mặt dưới, và vành đồng của khuy có thể chạm vào module.
- Hàn dây ở **mặt trên** (mặt linh kiện): luồn sợi dây đồng qua 2 khuy, hàn ở mặt dưới.
- Chỉ vẽ lại nét dây câu, giữ nguyên đường đồng:
  `"D:\KiCad\bin\python.exe" scripts\route_pcb.py --silk`

**Đường chạy dưới bụng module U1** (mặt dưới; module chiếm x 22–40, y 0–20):
- 3V3 từ chân 1 sang trái theo y = 7, chéo xuống rồi dọc x = 27,25. Một nhánh 3V3 chéo từ
  (30; 9) tới (33,5; 12,5) rồi dọc x = 33,5. Nhánh này đi sát pad GND đáy module (vẫn đủ 0,4 mm).
- GND từ pad đáy xuống dưới, quanh x ≈ 31.
- IO2 dọc x = 25.
- I2C_SCL dọc x = 37,25 và BTN_HOLD dọc x = 38,25 (y 12,5 → 20), sát cột chân phải.

Sau khi ăn mòn, **dán Kapton hoặc quét sơn cách điện** lên vùng này trước khi hàn module,
chừa lại các pad và lỗ hàn pad đáy.

### File gia công: `gerber.zip`

| File | Dùng làm gì |
|---|---|
| `in_ui_mat_dong_B.Cu.pdf` | **In để ủi / phơi.** Đen trắng, tỉ lệ 1:1, có chấm tâm lỗ khoan. In **không lật** (xem dưới). |
| `ban_do_day_cau_mat_tren.pdf` | Bản đồ mặt trên: silkscreen + 6 dây câu (F.Cu). Để cắm linh kiện và câu dây. |
| `do_nhiet.drl`, `do_nhiet-drl_map.pdf` | File khoan và sơ đồ lỗ: 88 lỗ, mũi 0,6 / 0,8 / 0,85 / 0,9 / 1,0 / 1,1 / 1,2 / 3,2 mm. |
| `*-B_Cu.gbl`, `*-F_Cu.gtl`, mask, silk, `*-Edge_Cuts.gm1`, `do_nhiet-job.gbrjob` | Gerber chuẩn, nếu sau này đặt xưởng làm (`.gbrjob` là file mô tả bộ Gerber cho xưởng). **F.Cu chỉ là bản đồ dây câu**: nếu đặt xưởng làm mạch 2 lớp thì dây câu thành đường đồng thật. |

> ⚠ **2 chân vỏ của J1 là lỗ oval 0,6 × 1,3 mm**, khoan tay không ra oval được.
> Khoan 2 lỗ tròn 0,6 mm sát nhau rồi dũa nối lại, hoặc khoan một lỗ tròn 1,0–1,3 mm.
> Vỏ J1 chủ yếu giữ chắc bằng các pad dán, nên lỗ hơi rộng cũng không sao.

**Vì sao in mặt dưới KHÔNG lật?**
- Mặt đồng ở dưới. Khi lật mạch lên để nhìn mặt đồng, hình ta thấy là **ảnh gương** của
  hình nhìn từ trên xuống.
- Ủi giấy úp mặt mực xuống đồng thì hình trên giấy cũng bị **lật gương** một lần.
- Vậy chỉ cần in đúng hình nhìn từ trên xuống, tức PDF như KiCad xuất, **không lật**.
  Quy tắc chung: lớp dưới in không lật, lớp trên in lật.
- **Kiểm tra:** trên bản in, khi đặt anten lên trên thì cổng USB phải ở **bên trái**.

Xuất lại sau khi sửa mạch:
```
"D:\KiCad\bin\kicad-cli.exe" pcb export gerbers -l B.Cu,F.Cu,B.Mask,F.Mask,B.Silkscreen,F.Silkscreen,Edge.Cuts -o gerber\ do_nhiet.kicad_pcb
"D:\KiCad\bin\kicad-cli.exe" pcb export drill --generate-map --map-format pdf -o gerber\ do_nhiet.kicad_pcb
"D:\KiCad\bin\kicad-cli.exe" pcb export pdf -l B.Cu,Edge.Cuts --black-and-white --exclude-refdes --exclude-value --drill-shape-opt 1 -o gerber\in_ui_mat_dong_B.Cu.pdf do_nhiet.kicad_pcb
"D:\KiCad\bin\kicad-cli.exe" pcb export pdf -l F.Cu,F.Silkscreen,Edge.Cuts --drill-shape-opt 1 -o gerber\ban_do_day_cau_mat_tren.pdf do_nhiet.kicad_pcb
```
rồi nén thư mục `gerber\` thành `gerber.zip`.

---

## Việc cần làm ngoài phần cứng

Firmware đang viết cho ESP32 (NodeMCU-32S). Với mạch này cần:
- Đổi board sang ESP32-C3 trong `platformio.ini`.
- Sửa `src/pins.h` theo bảng sau:

| Chức năng | GPIO |
|---|---|
| I2C SDA | IO4 |
| I2C SCL | IO5 |
| HOLD | IO6 |
| MODE | IO7 |
| LED WiFi | IO10 |
