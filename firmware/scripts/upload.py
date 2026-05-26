#!/usr/bin/env python3
"""
Upload a 1-bit image to InkSight ESP32-C3 for local-only display mode.

Usage:
  python upload.py <serial_port> <image_file>

  serial_port  - e.g. COM3 (Windows), /dev/ttyACM0 (Linux), /dev/cu.usbmodem* (macOS)
  image_file   - BMP file (1-bit, 400x300) or raw 1-bit binary (15000 bytes)

Examples:
  python upload.py COM3 preview.bmp
  python upload.py /dev/ttyACM0 raw_image.bin

How it works:
  1. If the file is a BMP, strips the header and converts from BMP row stride
     (52 bytes/row) to packed rows (50 bytes/row for 400px width).
  2. If the file is exactly 15000 bytes, sends it directly as raw data.
  3. Sends the 15000-byte packed bitmap over USB serial.
  4. The ESP32 saves it to flash and reboots, displaying the image.
"""

import sys
import struct
import time

import serial


def bmp_to_raw(bmp_data: bytes) -> bytes:
    """Extract packed 1-bit pixel data from a BMP file."""
    if len(bmp_data) < 14:
        raise ValueError("File too small to be a BMP")

    # BMP header
    if bmp_data[0:2] != b"BM":
        raise ValueError("Not a BMP file (missing 'BM' magic)")

    pixel_offset = struct.unpack_from("<I", bmp_data, 10)[0]
    width = struct.unpack_from("<i", bmp_data, 18)[0]
    height = struct.unpack_from("<i", bmp_data, 22)[0]
    bpp = struct.unpack_from("<H", bmp_data, 28)[0]

    print(f"BMP: {width}x{height}, {bpp} bpp, pixel offset={pixel_offset}")

    if width != 400 or height != 300:
        raise ValueError(f"Expected 400x300 image, got {width}x{height}")
    if bpp != 1:
        raise ValueError(f"Expected 1-bit BMP, got {bpp} bpp")

    pixel_data = bmp_data[pixel_offset:]
    row_stride = (width // 8 + 3) & ~3   # BMP row stride (4-byte aligned)
    row_bytes = width // 8                 # packed row bytes
    expected = row_stride * height

    if len(pixel_data) < expected:
        raise ValueError(
            f"Pixel data too short: {len(pixel_data)} < {expected}"
        )

    # Convert from BMP (bottom-up, padded rows) to raw (packed rows)
    # Keep bottom-up order (same as what ESP32 expects)
    raw = bytearray(row_bytes * height)
    for y in range(height):
        src_off = y * row_stride
        dst_off = y * row_bytes
        raw[dst_off : dst_off + row_bytes] = pixel_data[
            src_off : src_off + row_bytes
        ]

    return bytes(raw)


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)

    port = sys.argv[1]
    filepath = sys.argv[2]

    with open(filepath, "rb") as f:
        data = f.read()

    print(f"Read {len(data)} bytes from {filepath}")

    # Determine format
    if len(data) == 15000:
        print("Detected raw 1-bit bitmap (15000 bytes), sending directly")
        raw = data
    elif data[:2] == b"BM":
        print("Detected BMP file, converting...")
        raw = bmp_to_raw(data)
        if len(raw) != 15000:
            raise ValueError(f"Conversion error: expected 15000 bytes, got {len(raw)}")
    else:
        raise ValueError(
            "Unknown format: file is not a BMP and not exactly 15000 bytes.\n"
            "Expected a 1-bit BMP file (400x300) or a raw 15000-byte bitmap."
        )

    print(f"Opening serial port {port}...")
    ser = serial.Serial(port, baudrate=115200, timeout=5)

    # Wait for ESP32 to be ready
    print("Waiting for ESP32 ready prompt...")
    start = time.time()
    while time.time() - start < 15:
        line = ser.readline().decode("utf-8", errors="replace").strip()
        if line:
            print(f"  ESP32: {line}")
        if "Waiting for" in line and "bytes on USB Serial" in line:
            print("ESP32 is ready, sending image data...")
            break
    else:
        print("Timeout waiting for ESP32 prompt. Is the device connected and in local mode?")
        ser.close()
        sys.exit(1)

    # Send raw image data
    ser.write(raw)
    ser.flush()
    print(f"Sent {len(raw)} bytes")

    # Wait for confirmation
    time.sleep(2)
    while ser.in_waiting:
        line = ser.readline().decode("utf-8", errors="replace").strip()
        if line:
            print(f"  ESP32: {line}")

    ser.close()
    print("Done! ESP32 should reboot and display the image.")


if __name__ == "__main__":
    main()
