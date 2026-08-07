# logic.py
import cv2
import numpy as np
import os
import subprocess
import tempfile
from datetime import datetime
import sys
import time
import threading

class LocationDetector:
    """Lớp xử lý logic phát hiện vị trí và chuyển làng"""
    
    # ============ CẤU HÌNH FIX CỨNG ============
    TEMPLATE_PATH = r'D:\pyrac\templates\elixir_icon.png'
    THRESHOLD = 0.89
    ADB_PATH = r'D:\pyrac\adb\adb.exe'
    MATCH_METHOD = cv2.TM_CCOEFF_NORMED
    # ==========================================
    
    # Các vị trí
    LOCATION_MAIN = "main"      # Làng chính
    LOCATION_NIGHT = "night"    # Làng đêm
    LOCATION_UNKNOWN = "unknown"
    
    def __init__(self):
        """Khởi tạo với cấu hình fix cứng"""
        self.threshold = self.THRESHOLD
        self.template_path = self.TEMPLATE_PATH
        self.adb_path = self.ADB_PATH
        self.match_method = self.MATCH_METHOD
        
        self._template = None
        self._load_template()
        
        self.current_location = self.LOCATION_UNKNOWN
        self.last_confidence = 0
        self.last_screenshot_path = None
        self.is_scanning = False
        
        # Khóa để tránh xung đột thread
        self._lock = threading.Lock()
        
        self._check_adb()
    
    def _load_template(self):
        """Load template từ file cố định"""
        try:
            if not os.path.exists(self.template_path):
                print(f"[ERROR] Không tìm thấy template: {self.template_path}")
                self._template = None
                return False
            
            self._template = cv2.imread(self.template_path, cv2.IMREAD_GRAYSCALE)
            if self._template is None:
                print(f"[ERROR] Không đọc được template")
                return False
            
            print(f"[OK] Đã load template: {self.template_path}")
            print(f"[OK] Kích thước template: {self._template.shape}")
            return True
        except Exception as e:
            print(f"[ERROR] Lỗi load template: {e}")
            self._template = None
            return False
    
    def _check_adb(self):
        """Kiểm tra ADB"""
        try:
            if not os.path.exists(self.adb_path):
                print(f"[ERROR] Không tìm thấy ADB: {self.adb_path}")
                return False
            
            result = subprocess.run([self.adb_path, 'version'], 
                                   capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                print(f"[OK] ADB sẵn sàng: {self.adb_path}")
                return True
            return False
        except Exception as e:
            print(f"[ERROR] Lỗi ADB: {e}")
            return False
    
    def capture_screenshot_adb(self, device_id=None, output_path=None):
        """Chụp màn hình từ ADB"""
        try:
            if output_path is None:
                temp_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
                output_path = temp_file.name
                temp_file.close()
            
            adb_cmd = [self.adb_path]
            if device_id:
                adb_cmd.extend(['-s', device_id])
            
            screenshot_cmd = adb_cmd + ['exec-out', 'screencap', '-p']
            
            with open(output_path, 'wb') as f:
                result = subprocess.run(screenshot_cmd, stdout=f, stderr=subprocess.PIPE, timeout=10)
            
            if result.returncode != 0:
                return None
            
            if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
                self.last_screenshot_path = output_path
                return output_path
            return None
                
        except Exception as e:
            print(f"[ERROR] Lỗi chụp màn hình: {e}")
            return None
    
    def detect_location(self, image_path=None, device_id=None):
        """
        Phát hiện vị trí hiện tại
        
        Args:
            image_path: Đường dẫn ảnh (None = chụp từ ADB)
            device_id: ID thiết bị
            
        Returns:
            tuple: (location, confidence, screenshot_path)
            - location: "main", "night", hoặc "unknown"
            - confidence: Độ tin cậy (0-1)
            - screenshot_path: Đường dẫn ảnh đã chụp
        """
        with self._lock:
            if self._template is None:
                if not self._load_template():
                    return self.LOCATION_UNKNOWN, 0, None
            
            # Lấy ảnh
            if image_path is None:
                screenshot_path = self.capture_screenshot_adb(device_id)
                if screenshot_path is None:
                    return self.LOCATION_UNKNOWN, 0, None
                image_path = screenshot_path
            else:
                screenshot_path = None
            
            # Đọc ảnh
            img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
            if img is None:
                return self.LOCATION_UNKNOWN, 0, None
            
            # Kiểm tra kích thước
            if self._template.shape[0] > img.shape[0] or self._template.shape[1] > img.shape[1]:
                return self.LOCATION_UNKNOWN, 0, None
            
            # Tiền xử lý
            img = cv2.equalizeHist(img)
            template = cv2.equalizeHist(self._template)
            img = cv2.GaussianBlur(img, (3, 3), 0)
            template = cv2.GaussianBlur(template, (3, 3), 0)
            
            # So khớp
            result = cv2.matchTemplate(img, template, self.match_method)
            _, max_val, _, _ = cv2.minMaxLoc(result)
            
            self.last_confidence = max_val
            
            # Xác định vị trí
            if max_val >= self.threshold:
                location = self.LOCATION_MAIN
            else:
                location = self.LOCATION_NIGHT
            
            self.current_location = location
            
            # Log
            status = "LÀNG CHÍNH" if location == self.LOCATION_MAIN else "LÀNG ĐÊM"
            print(f"[{datetime.now().strftime('%H:%M:%S')}] {status} | Độ tin cậy: {max_val:.4f}")
            
            return location, max_val, screenshot_path
    
    def click_adb(self, x, y, device_id=None):
        """
        Click vào vị trí (x, y) trên thiết bị
        
        Args:
            x (int): Tọa độ X
            y (int): Tọa độ Y
            device_id (str): ID thiết bị
            
        Returns:
            bool: True nếu thành công
        """
        try:
            adb_cmd = [self.adb_path]
            if device_id:
                adb_cmd.extend(['-s', device_id])
            
            # Tap vào vị trí
            tap_cmd = adb_cmd + ['shell', 'input', 'tap', str(x), str(y)]
            
            result = subprocess.run(tap_cmd, capture_output=True, text=True, timeout=5)
            
            if result.returncode == 0:
                print(f"[OK] Click tại ({x}, {y})")
                return True
            else:
                print(f"[ERROR] Click thất bại: {result.stderr}")
                return False
                
        except Exception as e:
            print(f"[ERROR] Lỗi click: {e}")
            return False
    
    def wait(self, seconds):
        """Chờ đợi với log"""
        print(f"[WAIT] Chờ {seconds} giây...")
        time.sleep(seconds)
    
    def switch_village(self, target_location, device_id=None, 
                       switch_button_x=500, switch_button_y=500,
                       wait_after_click=3):
        """
        Chuyển làng với cơ chế xử lý ma trận
        
        Args:
            target_location (str): "main" hoặc "night"
            device_id (str): ID thiết bị
            switch_button_x (int): Tọa độ X của nút chuyển làng
            switch_button_y (int): Tọa độ Y của nút chuyển làng
            wait_after_click (int): Thời gian chờ sau khi click
            
        Returns:
            tuple: (success, current_location)
        """
        # 1. Xác định vị trí hiện tại
        current, confidence, _ = self.detect_location(device_id=device_id)
        
        print("\n" + "=" * 50)
        print(f"[SWITCH] Vị trí hiện tại: {current}")
        print(f"[SWITCH] Mục tiêu: {target_location}")
        print("=" * 50)
        
        # 2. Xử lý theo ma trận quyết định
        if current == target_location:
            # Đã đúng làng, không cần làm gì
            print(f"[OK] Đã ở đúng làng: {target_location}")
            return True, current
        
        # Cần chuyển làng
        print(f"[ACTION] Cần chuyển từ {current} sang {target_location}")
        
        # Click nút chuyển làng
        print(f"[CLICK] Nhấn nút chuyển làng tại ({switch_button_x}, {switch_button_y})")
        success = self.click_adb(switch_button_x, switch_button_y, device_id)
        
        if not success:
            print("[ERROR] Không thể click nút chuyển làng")
            return False, current
        
        # Chờ load
        print(f"[WAIT] Chờ {wait_after_click} giây để load...")
        self.wait(wait_after_click)
        
        # Kiểm tra lại vị trí sau khi chuyển
        new_location, new_confidence, _ = self.detect_location(device_id=device_id)
        
        if new_location == target_location:
            print(f"[OK] Đã chuyển sang {target_location} thành công!")
            return True, new_location
        else:
            print(f"[ERROR] Chuyển làng thất bại! Vẫn ở {new_location}")
            return False, new_location
    
    def farm_action(self, target_location, device_id=None):
        """
        Hành động farm theo vị trí hiện tại và mục tiêu
        
        Args:
            target_location (str): "main" hoặc "night"
            device_id (str): ID thiết bị
            
        Returns:
            dict: {
                'success': bool,
                'current_location': str,
                'target_location': str,
                'action': str,
                'confidence': float,
                'screenshot_path': str,
                'message': str
            }
        """
        print("\n" + "=" * 50)
        print(f"[FARM] Bắt đầu farm {target_location}")
        print("=" * 50)
        
        # 1. Phát hiện vị trí hiện tại
        current, confidence, screenshot = self.detect_location(device_id=device_id)
        
        if current == self.LOCATION_UNKNOWN:
            return {
                'success': False,
                'current_location': current,
                'target_location': target_location,
                'action': 'unknown',
                'confidence': confidence,
                'screenshot_path': screenshot,
                'message': 'Không xác định được vị trí'
            }
        
        # 2. Xác định hành động theo ma trận
        action = self._determine_action(current, target_location)
        
        print(f"[ACTION] Hành động: {action}")
        
        # 3. Thực thi hành động
        if action == 'farm':
            # Đã ở đúng làng, tiến hành farm
            print(f"[FARM] Bắt đầu farm {target_location}...")
            return {
                'success': True,
                'current_location': current,
                'target_location': target_location,
                'action': 'farm',
                'confidence': confidence,
                'screenshot_path': screenshot,
                'message': f'Đang farm {target_location}'
            }
        
        elif action == 'switch':
            # Cần chuyển làng
            print(f"[SWITCH] Chuyển từ {current} sang {target_location}...")
            
            # Chuyển làng (sẽ tự động kiểm tra lại)
            success, new_location = self.switch_village(
                target_location, 
                device_id,
                switch_button_x=500,
                switch_button_y=500,
                wait_after_click=3
            )
            
            if success:
                print(f"[FARM] Bắt đầu farm {target_location}...")
                return {
                    'success': True,
                    'current_location': new_location,
                    'target_location': target_location,
                    'action': 'switch_and_farm',
                    'confidence': confidence,
                    'screenshot_path': screenshot,
                    'message': f'Đã chuyển và đang farm {target_location}'
                }
            else:
                return {
                    'success': False,
                    'current_location': current,
                    'target_location': target_location,
                    'action': 'switch_failed',
                    'confidence': confidence,
                    'screenshot_path': screenshot,
                    'message': f'Chuyển làng thất bại'
                }
        
        else:
            return {
                'success': False,
                'current_location': current,
                'target_location': target_location,
                'action': 'unknown',
                'confidence': confidence,
                'screenshot_path': screenshot,
                'message': f'Hành động không xác định'
            }
    
    def _determine_action(self, current, target):
        """
        Xác định hành động dựa trên ma trận quyết định
        
        Args:
            current (str): Vị trí hiện tại ("main" hoặc "night")
            target (str): Vị trí mục tiêu ("main" hoặc "night")
            
        Returns:
            str: "farm" hoặc "switch"
        """
        if current == target:
            return 'farm'
        else:
            return 'switch'
    
    def get_config(self):
        """Lấy thông tin cấu hình"""
        return {
            'template_path': self.template_path,
            'threshold': self.threshold,
            'adb_path': self.adb_path,
            'match_method': 'TM_CCOEFF_NORMED',
            'current_location': self.current_location
        }


# ============ LỚP QUẢN LÝ FARM ============

class FarmManager:
    """Quản lý quá trình farm"""
    
    def __init__(self, detector=None):
        self.detector = detector or LocationDetector()
        self.is_running = False
        self.thread = None
        self.log_callback = None
        self.stats_callback = None
        
        # Thống kê
        self.stats = {
            'total': 0,
            'success': 0,
            'fail': 0,
            'switches': 0
        }
    
    def set_callbacks(self, log_callback=None, stats_callback=None):
        """Set callbacks"""
        self.log_callback = log_callback
        self.stats_callback = stats_callback
    
    def log(self, message):
        """Log message với callback nếu có"""
        print(message)
        if self.log_callback:
            self.log_callback(message)
    
    def update_stats(self):
        """Cập nhật stats với callback nếu có"""
        if self.stats_callback:
            self.stats_callback(self.stats)
    
    def start_farming(self, target_location, device_id=None, 
                      switch_x=500, switch_y=500, wait_time=3):
        """
        Bắt đầu farm
        
        Args:
            target_location (str): "main" hoặc "night"
            device_id (str): ID thiết bị
            switch_x (int): Tọa độ X nút chuyển làng
            switch_y (int): Tọa độ Y nút chuyển làng
            wait_time (int): Thời gian chờ sau khi chuyển làng
        """
        if self.is_running:
            self.log("⚠️ Đang chạy rồi!")
            return
        
        self.is_running = True
        self.log("=" * 50)
        target_name = "LÀNG CHÍNH" if target_location == "main" else "LÀNG ĐÊM"
        self.log(f"🚀 BẮT ĐẦU FARM {target_name}")
        self.log("=" * 50)
        
        # Reset stats
        self.stats = {'total': 0, 'success': 0, 'fail': 0, 'switches': 0}
        self.update_stats()
        
        # Chạy trong thread
        self.thread = threading.Thread(
            target=self._farming_loop,
            args=(target_location, device_id, switch_x, switch_y, wait_time)
        )
        self.thread.daemon = True
        self.thread.start()
    
    def _farming_loop(self, target_location, device_id, switch_x, switch_y, wait_time):
        """Vòng lặp farm"""
        while self.is_running:
            try:
                self.stats['total'] += 1
                
                self.log(f"\n--- Lần {self.stats['total']} ---")
                
                # Thực hiện farm action
                result = self.detector.farm_action(
                    target_location=target_location,
                    device_id=device_id
                )
                
                if result['success']:
                    self.stats['success'] += 1
                    if result['action'] == 'switch_and_farm':
                        self.stats['switches'] += 1
                    self.log(f"✅ {result['message']} (độ tin cậy: {result['confidence']:.4f})")
                else:
                    self.stats['fail'] += 1
                    self.log(f"❌ {result['message']}")
                
                # Cập nhật stats
                self.update_stats()
                
                # Chờ 5 giây trước lần tiếp theo
                for i in range(5, 0, -1):
                    if not self.is_running:
                        break
                    self.log(f"⏳ Chờ {i} giây...")
                    time.sleep(1)
                
            except Exception as e:
                self.stats['fail'] += 1
                self.log(f"❌ Lỗi: {e}")
                self.update_stats()
                time.sleep(2)
        
        self.log("\n⏹ ĐÃ DỪNG FARM")
        self.log("=" * 50)
        self.update_stats()
    
    def stop_farming(self):
        """Dừng farm"""
        self.is_running = False
        if self.thread:
            self.thread.join(timeout=2)
        self.log("⏹ Đang dừng farm...")
    
    def get_stats(self):
        """Lấy thống kê"""
        return self.stats


# ============ HÀM TIỆN ÍCH ============

def quick_check(device_id=None):
    """Kiểm tra nhanh vị trí"""
    detector = LocationDetector()
    location, confidence, _ = detector.detect_location(device_id=device_id)
    return location, confidence


if __name__ == "__main__":
    print("=" * 60)
    print("  HỆ THỐNG PHÁT HIỆN VÀ CHUYỂN LÀNG")
    print("=" * 60)
    
    # Test detector
    detector = LocationDetector()
    config = detector.get_config()
    print("\n📌 CẤU HÌNH:")
    for k, v in config.items():
        print(f"  {k}: {v}")
    
    print("\n" + "=" * 60)
    print("KIỂM TRA VỊ TRÍ")
    print("=" * 60)
    
    # Test detect location
    location, confidence, _ = detector.detect_location()
    print(f"\n📍 Vị trí hiện tại: {location}")
    print(f"📊 Độ tin cậy: {confidence:.4f}")