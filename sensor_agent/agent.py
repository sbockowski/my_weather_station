import datetime as dt
import time

import board
from adafruit_bme280 import basic as adafruit_bme280
import httpx

from config import settings

MAX_CONSECUTIVE_SENSOR_ERRORS = 3


def log(msg: str) -> None:
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{now}] {msg}", flush=True)


def init_bme280():
    """Initialize I2C bus and BME280 sensor instance."""
    i2c = board.I2C()
    return adafruit_bme280.Adafruit_BME280_I2C(i2c, address=0x76)


def get_ready_sensor():
    """Retry sensor initialization until it succeeds."""
    while True:
        try:
            sensor = init_bme280()
            log("BME280 sensor detected successfully.")
            return sensor
        except Exception as e:
            log(f"Sensor initialization failed: {e}. Retrying in {settings.interval_seconds}s...")
            time.sleep(settings.interval_seconds)


def read_sensor(sensor) -> dict[str, float]:
    """Read temperature, humidity, and pressure from BME280."""
    return {
        "temperature": round(float(sensor.temperature), 2),
        "humidity": round(float(sensor.relative_humidity), 2),
        "pressure": round(float(sensor.pressure), 2),
    }


def main() -> None:
    """Main execution loop reading sensor data and sending it to API."""
    log("Starting BME280 measurement agent...")
    sensor = get_ready_sensor()
    consecutive_sensor_errors = 0

    with httpx.Client(timeout=10.0) as client:
        while True:
            try:
                payload = read_sensor(sensor)
                consecutive_sensor_errors = 0
            except Exception as e:
                consecutive_sensor_errors += 1
                log(
                    f"Sensor reading error ({consecutive_sensor_errors}/{MAX_CONSECUTIVE_SENSOR_ERRORS}): {e}"
                )

                if consecutive_sensor_errors >= MAX_CONSECUTIVE_SENSOR_ERRORS:
                    log("Too many consecutive sensor errors. Reinitializing BME280...")
                    sensor = get_ready_sensor()
                    consecutive_sensor_errors = 0

                time.sleep(settings.interval_seconds)
                continue

            try:
                response = client.post(str(settings.api_url), json=payload)
                response.raise_for_status()
                log(
                    f"Measurement sent: T={payload['temperature']}°C, "
                    f"H={payload['humidity']}%, P={payload['pressure']}hPa"
                )
            except httpx.RequestError as exc:
                log(f"API connection error: {exc}")
            except httpx.HTTPStatusError as exc:
                log(
                    f"Server returned HTTP error {exc.response.status_code}: "
                    f"{exc.response.text}"
                )
            except Exception as exc:
                log(f"Unexpected API error: {exc}")

            time.sleep(settings.interval_seconds)


if __name__ == "__main__":
    main()