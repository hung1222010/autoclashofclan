import os
import re
import subprocess
from typing import Dict, List

try:
    from config import ADB_PATH
except ImportError:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    ADB_PATH = os.path.join(BASE_DIR, "adb", "adb.exe")


class ADBScanner:
    """Lớp quét và quản lý thiết bị ADB"""

    def __init__(self, adb_path=None):
        self.adb_path = adb_path or ADB_PATH
        self.devices: List[Dict[str, str]] = []

    def _run(self, args, device_id=None, timeout=10):
        cmd = [self.adb_path]

        if device_id:
            cmd.extend(["-s", device_id])

        cmd.extend(args)

        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout
        )

    def is_available(self) -> bool:
        """Kiểm tra ADB có sẵn sàng không"""
        if not os.path.exists(self.adb_path):
            print(f"[ERROR] Không tìm thấy ADB: {self.adb_path}")
            return False

        try:
            result = self._run(["version"], timeout=5)
            if result.returncode == 0:
                print(f"[OK] ADB sẵn sàng: {self.adb_path}")
                return True

            print(f"[ERROR] ADB không phản hồi: {result.stderr}")
            return False
        except Exception as e:
            print(f"[ERROR] Lỗi kiểm tra ADB: {e}")
            return False

    def scan_devices(self) -> List[Dict[str, str]]:
        """Quét các thiết bị Android đang kết nối qua ADB"""
        devices = []

        try:
            # Khởi động ADB server, nếu lỗi thì bỏ qua
            try:
                self._run(["start-server"], timeout=5)
            except Exception:
                pass

            result = self._run(["devices", "-l"], timeout=10)

            if result.returncode != 0:
                print(f"[ERROR] Lỗi adb devices: {result.stderr}")
                return []

            lines = result.stdout.strip().splitlines()

            for line in lines[1:]:
                line = line.strip()
                if not line:
                    continue

                parts = line.split()
                if len(parts) < 2:
                    continue

                device_id = parts[0]
                status = parts[1]

                device = {
                    "id": device_id,
                    "status": status,
                    "model": "Unknown",
                    "android_version": "Unknown",
                    "is_emulator": self._is_emulator(device_id),
                }

                device = self._parse_device_details(line, device)

                if status == "device":
                    device = self._get_device_details(device_id, device)

                devices.append(device)

            self.devices = devices
            print(f"[OK] Đã tìm thấy {len(devices)} thiết bị")
            return devices

        except subprocess.TimeoutExpired:
            print("[ERROR] Timeout khi quét thiết bị ADB")
            return []
        except Exception as e:
            print(f"[ERROR] Lỗi quét thiết bị ADB: {e}")
            return []

    def _parse_device_details(self, line: str, device: Dict) -> Dict:
        """Parse thông tin chi tiết từ dòng adb devices -l"""
        model = re.search(r"model:([^\s]+)", line)
        if model:
            device["model"] = model.group(1)

        product = re.search(r"product:([^\s]+)", line)
        if product:
            device["product"] = product.group(1)

        return device

    def _get_device_details(self, device_id: str, device: Dict) -> Dict:
        """Lấy thêm model và Android version từ thiết bị"""
        try:
            result = self._run(
                ["shell", "getprop", "ro.product.model"],
                device_id=device_id,
                timeout=5
            )
            if result.returncode == 0 and result.stdout.strip():
                device["model"] = result.stdout.strip()

            result = self._run(
                ["shell", "getprop", "ro.build.version.release"],
                device_id=device_id,
                timeout=5
            )
            if result.returncode == 0 and result.stdout.strip():
                device["android_version"] = result.stdout.strip()

        except Exception:
            pass

        return device

    def _is_emulator(self, device_id: str) -> bool:
        """Kiểm tra xem thiết bị có phải emulator không"""
        return device_id.startswith("emulator-") or "emulator" in device_id.lower()

    def get_online_devices(self) -> List[Dict[str, str]]:
        """Lấy danh sách thiết bị đang online"""
        if not self.devices:
            self.scan_devices()

        return [d for d in self.devices if d.get("status") == "device"]

    def restart_adb_server(self) -> bool:
        """Khởi động lại ADB server"""
        try:
            print("[DEBUG] Kill ADB server...")
            self._run(["kill-server"], timeout=5)

            print("[DEBUG] Start ADB server...")
            self._run(["start-server"], timeout=5)

            return True
        except Exception as e:
            print(f"[ERROR] Lỗi restart ADB: {e}")
            return False


def print_device_info():
    """In thông tin thiết bị ra console"""
    scanner = ADBScanner()
    devices = scanner.scan_devices()

    if not devices:
        print("\n[ERROR] Không tìm thấy thiết bị nào!")
        print("\nHãy kiểm tra:")
        print("1. Emulator đã được bật chưa?")
        print("2. USB Debugging đã bật chưa?")
        print("3. Đường dẫn ADB trong scan.py hoặc config.py đã đúng chưa?")
        return

    print(f"\n=== Thiết bị ADB ({len(devices)}) ===")
    print("-" * 70)

    for device in devices:
        status_icon = "[ON]" if device["status"] == "device" else "[OFF]"
        device_type = "Emulator" if device.get("is_emulator") else "Physical"

        print(f"{status_icon} {device_type} | {device['id']}")
        print(f"   Status: {device['status']}")
        print(f"   Model: {device.get('model', 'Unknown')}")
        print(f"   Android: {device.get('android_version', 'Unknown')}")
        print("-" * 70)


if __name__ == "__main__":
    print_device_info()
    input("\nNhấn Enter để thoát...")