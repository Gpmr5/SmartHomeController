"""Read a Sensirion SHT31 over the Raspberry Pi's Linux I²C interface."""

from time import sleep


MEASURE = (0x24, 0x00)
MEASUREMENT_SECONDS = .020


class SensorError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def crc8(data):
    check = 0xFF
    for byte in data:
        check ^= byte
        for _ in range(8):
            check = ((check << 1) ^ 0x31) & 0xFF if check & 0x80 else (check << 1) & 0xFF
    return check


def decode_reading(raw):
    if len(raw) != 6:
        raise SensorError("short_read", "SHT31-ийн 6 байтын хариу бүрэн ирсэнгүй.")
    if crc8(raw[:2]) != raw[2] or crc8(raw[3:5]) != raw[5]:
        raise SensorError("crc_error", "SHT31-ийн хэмжилтийн шалгах код таарсангүй.")
    temperature_raw = int.from_bytes(raw[:2], "big")
    humidity_raw = int.from_bytes(raw[3:5], "big")
    temperature = -45 + 175 * temperature_raw / 65535
    humidity = 100 * humidity_raw / 65535
    return round(temperature, 2), round(humidity, 2)


def read_sht31(bus_number, address):
    try:
        from smbus2 import SMBus, i2c_msg
    except ImportError as error:
        raise SensorError("dependency_missing", "smbus2 суулгаагүй байна. requirements.txt-ийг суулгана уу.") from error

    path = f"/dev/i2c-{bus_number}"
    try:
        bus = SMBus(bus_number)
    except FileNotFoundError as error:
        raise SensorError("i2c_not_found", f"I²C төхөөрөмж олдсонгүй ({path}).") from error
    except PermissionError as error:
        raise SensorError("i2c_permission_denied", f"I²C төхөөрөмжийг унших эрх алга ({path}).") from error
    except OSError as error:
        raise SensorError("i2c_unavailable", f"I²C төхөөрөмжийг нээж чадсангүй ({path}).") from error

    try:
        with bus:
            bus.i2c_rdwr(i2c_msg.write(address, MEASURE))
            sleep(MEASUREMENT_SECONDS)
            message = i2c_msg.read(address, 6)
            bus.i2c_rdwr(message)
            return decode_reading(bytes(message))
    except OSError as error:
        raise SensorError("sensor_unavailable", f"SHT31 мэдрэгч хариулсангүй ({path}, 0x{address:02x}).") from error
