"""
gzip_web.py - Nen Chart.js truoc khi nhung vao firmware.

Vi sao nen: chart.umd.min.js ~208 KB, nen gzip con ~70 KB -> ton it flash hon va
truyen qua WiFi nhanh hon gap ~3 lan. Trinh duyet tu giai nen khi server tra header
"Content-Encoding: gzip", nen ESP32 khong phai giai nen gi ca.

mtime=0: file .gz giong het nhau moi lan chay -> git khong bao thay doi gia.
Cach chay (tu thu muc goc project):  python tools/gzip_web.py
"""
import gzip

SRC = "src/data/chart.umd.min.js"
data = open(SRC, "rb").read()
out = gzip.compress(data, compresslevel=9, mtime=0)
open(SRC + ".gz", "wb").write(out)
print("%s: %d -> %d byte (%.0f%%)" % (SRC, len(data), len(out), 100.0 * len(out) / len(data)))
