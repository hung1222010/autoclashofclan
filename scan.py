# scan.py
import subprocess
import re
import os
from typing import List, Dict, Optional

# Đường dẫn ADB
ADB_PATH = r'D:\pyrac\adb\adb.exe'

class ADBScanner:
    """Lớp quét và quản lý thiết bị ADB"""
    
    def __init__(self, adb_path=None):
        if adb_path is None:
            adb_path = ADB_PATH
        self.adb_path = adb_path
        self.devices = []
        print(f"[DEBUG] ADB Path: {self.adb_path}")
        self._check_adb_available()
    
    def _check_adb_available(self):
        """Kiểm tra ADB có sẵn sàng không"""
        try:
            # Kiểm tra file tồn tại
            if not os.path.exists(self.adb_path):
                print(f"[ERROR] Không tìm thấy ADB tại: {self.adb_path}")
                return False
            
            result = subprocess.run([self.adb_path, 'version'], 
                                   capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                print(f"[OK] ADB sẵn sàng tại: {self.adb_path}")
                return True
            else:
                print(f"[ERROR] ADB không phản hồi: {result.stderr}")
                return False
        except Exception as e:
            print(f"[ERROR] Lỗi kiểm tra ADB: {e}")
            return False
    
    def scan_devices(self) -> List[Dict[str, str]]:
        """Quét các thiết bị Android đang kết nối qua ADB"""
        devices = []
        
        try:
            # Khởi động ADB server
            print("[DEBUG] Khởi động ADB server...")
            subprocess.run([self.adb_path, 'start-server'], 
                          capture_output=True, timeout=5)
            
            # Lấy danh sách thiết bị
            print("[DEBUG] Quét thiết bị...")
            result = subprocess.run([self.adb_path, 'devices', '-l'], 
                                   capture_output=True, text=True, timeout=10)
            
            if result.returncode != 0:
                print(f"[ERROR] Lỗi ADB devices: {result.stderr}")
                return []
            
            print("[DEBUG] Output ADB devices:")
            print(result.stdout)
            
            # Parse output
            lines = result.stdout.strip().split('\n')
            for line in lines[1:]:  # Bỏ dòng header
                if not line.strip():
                    continue
                
                parts = line.split()
                if len(parts) >= 2:
                    device_id = parts[0]
                    status = parts[1]
                    
                    device_info = {
                        'id': device_id,
                        'status': status,
                        'model': 'Unknown',
                        'android_version': 'Unknown',
                        'is_emulator': self._is_emulator(device_id)
                    }
                    
                    # Lấy thêm thông tin
                    if '-l' in ' '.join(parts):
                        device_info = self._parse_device_details(line, device_info)
                    
                    if status == 'device':
                        device_info = self._get_device_details(device_id, device_info)
                    
                    devices.append(device_info)
                    print(f"[DEBUG] Tìm thấy device: {device_id} - {status}")
            
            self.devices = devices
            print(f"[OK] Đã tìm thấy {len(devices)} thiết bị")
            return devices
            
        except subprocess.TimeoutExpired:
            print("[ERROR] Timeout khi quét thiết bị ADB")
            return []
        except Exception as e:
            print(f"[ERROR] Lỗi khi quét thiết bị ADB: {e}")
            return []
    
    def _parse_device_details(self, line: str, device_info: Dict) -> Dict:
        """Parse thông tin chi tiết"""
        try:
            model_match = re.search(r'model:([^\s]+)', line)
            if model_match:
                device_info['model'] = model_match.group(1)
            
            product_match = re.search(r'product:([^\s]+)', line)
            if product_match:
                device_info['product'] = product_match.group(1)
                
        except Exception:
            pass
        
        return device_info
    
    def _get_device_details(self, device_id: str, device_info: Dict) -> Dict:
        """Lấy thông tin chi tiết từ thiết bị"""
        try:
            # Lấy model
            result = subprocess.run(
                [self.adb_path, '-s', device_id, 'shell', 'getprop', 'ro.product.model'],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0 and result.stdout.strip():
                device_info['model'] = result.stdout.strip()
            
            # Lấy Android version
            result = subprocess.run(
                [self.adb_path, '-s', device_id, 'shell', 'getprop', 'ro.build.version.release'],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0 and result.stdout.strip():
                device_info['android_version'] = result.stdout.strip()
                
        except Exception:
            pass
        
        return device_info
    
    def _is_emulator(self, device_id: str) -> bool:
        """Kiểm tra xem thiết bị có phải là emulator không"""
        return device_id.startswith('emulator-') or 'emulator' in device_id.lower()
    
    def get_online_devices(self) -> List[Dict[str, str]]:
        """Lấy danh sách thiết bị đang online"""
        if not self.devices:
            self.scan_devices()
        return [d for d in self.devices if d['status'] == 'device']
    
    def restart_adb_server(self) -> bool:
        """Khởi động lại ADB server"""
        try:
            print("[DEBUG] Kill ADB server...")
            subprocess.run([self.adb_path, 'kill-server'], 
                          capture_output=True, timeout=5)
            print("[DEBUG] Start ADB server...")
            subprocess.run([self.adb_path, 'start-server'], 
                          capture_output=True, timeout=5)
            return True
        except Exception as e:
            print(f"[ERROR] Lỗi restart ADB: {e}")
            return False


# ============ HÀM TIỆN ÍCH ============

def print_device_info():
    """In thông tin thiết bị ra console"""
    scanner = ADBScanner()
    devices = scanner.scan_devices()
    
    if not devices:
        print("\n❌ Không tìm thấy thiết bị nào!")
        print("\nHãy kiểm tra:")
        print("1. Emulator đã được bật chưa?")
        print("2. USB Debugging đã bật chưa?")
        print("3. Chạy lệnh: D:\\pyrac\\adb\\adb.exe devices")
        return
    
    print(f"\n=== Thiết bị ADB ({len(devices)}) ===")
    print("-" * 70)
    for device in devices:
        status_icon = "🟢" if device['status'] == 'device' else "🔴"
        emulator_icon = "📱" if device.get('is_emulator') else "📲"
        print(f"{status_icon} {emulator_icon} {device['id']}")
        print(f"   Status: {device['status']}")
        print(f"   Model: {device.get('model', 'Unknown')}")
        print(f"   Android: {device.get('android_version', 'Unknown')}")
        print("-" * 70)


if __name__ == "__main__":
    print_device_info()
    input("\nNhấn Enter để thoát...")