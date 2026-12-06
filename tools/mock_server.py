"""
mock_server.py - Server GIẢ LẬP ESP32 để thử trang web trên máy tính, không cần board.

Phục vụ đúng các đường dẫn như firmware:
  GET /                  -> src/data/index.html
  GET /chart.umd.min.js  -> src/data/chart.umd.min.js.gz (kèm Content-Encoding: gzip)
  GET /api/history       -> lịch sử giả
  WS  /ws                -> mỗi 500 ms gửi JSON giống firmware; nhận lệnh "reset_minmax"

Chỉ dùng thư viện chuẩn của Python (tự cài đặt bắt tay WebSocket theo RFC 6455).
Đây là công cụ phát triển chạy trên máy tính, KHÔNG nằm trong firmware.

Cách chạy (từ thư mục gốc project):  python tools/mock_server.py   rồi mở http://localhost:8000
Gõ phím H + Enter trong cửa sổ này để bật/tắt HOLD giả.
"""
import base64
import hashlib
import json
import math
import os
import random
import socket
import struct
import threading
import time

PORT = 8000
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "data")
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"   # hằng số cố định trong RFC 6455

T0 = time.time() - 600          # giả như "ESP32" đã chạy được 10 phút
state = {"hold": False, "t_hold": None, "t_min": None, "t_max": None}
lock = threading.Lock()


def now_ms():
    return int((time.time() - T0) * 1000)


def fake_temp(ms):
    """Nhiệt độ vật dao động quanh 33 °C, thỉnh thoảng nhảy lên như khi đưa tay lại gần."""
    t = ms / 1000.0
    obj = 30 + 3 * math.sin(t / 20) + (4 if int(t / 15) % 3 == 0 else 0) + random.uniform(-0.1, 0.1)
    amb = 28 + 0.3 * math.sin(t / 120) + random.uniform(-0.02, 0.02)
    return round(obj, 2), round(amb, 2)


def sample():
    ms = now_ms()
    obj, amb = fake_temp(ms)
    with lock:
        state["t_min"] = obj if state["t_min"] is None else min(state["t_min"], obj)
        state["t_max"] = obj if state["t_max"] is None else max(state["t_max"], obj)
        d = {"t_obj": obj, "t_amb": amb, "ms": ms, "hold": state["hold"], "valid": True,
             "t_min": state["t_min"], "t_max": state["t_max"]}
        if state["hold"]:
            d["t_hold"] = state["t_hold"]
    return d


def history():
    """600 mẫu, mỗi mẫu cách nhau 500 ms, kết thúc ngay trước thời điểm hiện tại."""
    end = now_ms() - (now_ms() % 500)
    rows = []
    for i in range(600, 0, -1):
        ms = end - i * 500
        obj, amb = fake_temp(ms)
        rows.append([ms, obj, amb])
    return {"period_ms": 500, "samples": rows}


def ws_send_text(conn, text):
    data = text.encode()
    header = bytes([0x81])                       # FIN=1, opcode=1 (text)
    if len(data) < 126:
        header += bytes([len(data)])             # server -> client: KHÔNG che (mask)
    else:
        header += bytes([126]) + struct.pack(">H", len(data))
    conn.sendall(header + data)


def ws_recv(conn):
    """Đọc 1 frame từ trình duyệt (luôn có mask). Trả về (opcode, payload)."""
    h = conn.recv(2)
    if len(h) < 2:
        return None, None
    opcode, n = h[0] & 0x0F, h[1] & 0x7F
    if n == 126:
        n = struct.unpack(">H", conn.recv(2))[0]
    elif n == 127:
        n = struct.unpack(">Q", conn.recv(8))[0]
    mask = conn.recv(4)
    payload = b""
    while len(payload) < n:
        payload += conn.recv(n - len(payload))
    return opcode, bytes(b ^ mask[i % 4] for i, b in enumerate(payload))


def handle_ws(conn, headers):
    key = headers.get("sec-websocket-key", "")
    accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
    conn.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                  "Connection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n" % accept).encode())
    print("[ws] client ket noi")
    alive = [True]

    def reader():
        while alive[0]:
            try:
                op, data = ws_recv(conn)
            except OSError:
                break
            if op is None or op == 8:            # 8 = close
                break
            if op == 1 and data == b"reset_minmax":
                with lock:
                    state["t_min"] = state["t_max"] = None
                print("[ws] reset Min/Max")
        alive[0] = False

    threading.Thread(target=reader, daemon=True).start()
    try:
        while alive[0]:
            ws_send_text(conn, json.dumps(sample()))
            time.sleep(0.5)
    except OSError:
        pass
    alive[0] = False
    print("[ws] client ngat")


def send_file(conn, path, ctype, gzip=False):
    body = open(path, "rb").read()
    extra = "Content-Encoding: gzip\r\n" if gzip else ""
    conn.sendall(("HTTP/1.1 200 OK\r\nContent-Type: %s\r\n%sContent-Length: %d\r\n"
                  "Connection: close\r\n\r\n" % (ctype, extra, len(body))).encode() + body)


def handle(conn):
    try:
        req = b""
        while b"\r\n\r\n" not in req:
            chunk = conn.recv(1024)
            if not chunk:
                return
            req += chunk
        lines = req.decode(errors="replace").split("\r\n")
        method, path, _ = lines[0].split(" ", 2)
        headers = {k.strip().lower(): v.strip() for k, v in
                   (l.split(":", 1) for l in lines[1:] if ":" in l)}
        print("[http]", method, path)
        if path == "/ws" and headers.get("upgrade", "").lower() == "websocket":
            handle_ws(conn, headers)
        elif path == "/":
            send_file(conn, os.path.join(ROOT, "index.html"), "text/html; charset=utf-8")
        elif path == "/chart.umd.min.js":
            send_file(conn, os.path.join(ROOT, "chart.umd.min.js.gz"), "application/javascript", gzip=True)
        elif path == "/api/history":
            body = json.dumps(history()).encode()
            conn.sendall(("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n"
                          "Connection: close\r\n\r\n" % len(body)).encode() + body)
        else:
            conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
    except (OSError, ValueError):
        pass
    finally:
        conn.close()


def keyboard():
    while True:
        if input().strip().lower() == "h":
            with lock:
                state["hold"] = not state["hold"]
                state["t_hold"] = fake_temp(now_ms())[0] if state["hold"] else None
            print("HOLD =", state["hold"], state["t_hold"])


def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", PORT))
    srv.listen(8)
    print("Mock ESP32 tai http://localhost:%d  (go H + Enter de bat/tat HOLD)" % PORT)
    threading.Thread(target=keyboard, daemon=True).start()
    while True:
        conn, _ = srv.accept()
        threading.Thread(target=handle, args=(conn,), daemon=True).start()


if __name__ == "__main__":
    main()
