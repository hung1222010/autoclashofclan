import os
import subprocess
import threading
import time
import shutil
from datetime import datetime

import cv2
import numpy as np


# ================================================================
# CẤU HÌNH
# ================================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Nếu có adb/adb.exe trong thư mục project thì ưu tiên dùng
_default_adb_local = os.path.join(BASE_DIR, "adb", "adb.exe")

if os.path.exists(_default_adb_local):
    _default_adb = _default_adb_local
else:
    # Nếu không có thì dùng adb trong PATH hoặc biến môi trường ADB_PATH
    _default_adb = os.environ.get("ADB_PATH", "adb")


# ------------------------------------------------------------
# Đọc config an toàn
# Nếu không có config.py thì dùng giá trị mặc định
# ------------------------------------------------------------
try:
    import config
except ImportError:
    config = None


def _cfg(name, default):
    """
    Lấy giá trị từ config.py nếu có.
    Nếu không có thì trả về default.
    """
    if config is None:
        return default
    return getattr(config, name, default)


# ------------------------------------------------------------
# Đường dẫn ADB
# ------------------------------------------------------------
ADB_PATH = str(_cfg("ADB_PATH", _default_adb) or _default_adb)


# ------------------------------------------------------------
# Template phát hiện làng chính / làng đêm
# ------------------------------------------------------------
_default_template_main = os.path.join(BASE_DIR, "templates", "elixir_icon.png")
_default_template_night = os.path.join(BASE_DIR, "templates", "elixir_icon_n.png")

TEMPLATE_MAIN = str(_cfg("TEMPLATE_MAIN", _default_template_main) or _default_template_main)
TEMPLATE_NIGHT = str(_cfg("TEMPLATE_NIGHT", _default_template_night) or _default_template_night)


# ------------------------------------------------------------
# Ngưỡng phát hiện làng
# ------------------------------------------------------------
THRESHOLD = float(_cfg("THRESHOLD", 0.89) or 0.89)


# ------------------------------------------------------------
# Tọa độ fallback cũ
# Mặc định sẽ không dùng fallback click nếu ENABLE_FALLBACK_CLICK = False
# ------------------------------------------------------------
SWITCH_X = int(_cfg("SWITCH_X", 500) or 500)
SWITCH_Y = int(_cfg("SWITCH_Y", 500) or 500)


# ------------------------------------------------------------
# Thời gian chờ
# ------------------------------------------------------------
WAIT_AFTER_SWITCH = int(_cfg("WAIT_AFTER_SWITCH", 3) or 3)
WAIT_AFTER_SWIPE = float(_cfg("WAIT_AFTER_SWIPE", 2.0) or 2.0)
FARM_INTERVAL = float(_cfg("FARM_INTERVAL", 5) or 5)


# ------------------------------------------------------------
# Template nút chuyển làng
# ------------------------------------------------------------
_default_template_main_to_night = os.path.join(BASE_DIR, "templates", "main_to_night.png")
_default_template_night_to_main = os.path.join(BASE_DIR, "templates", "night_to_main.png")

TEMPLATE_MAIN_TO_NIGHT = str(
    _cfg("TEMPLATE_MAIN_TO_NIGHT", _default_template_main_to_night)
    or _default_template_main_to_night
)

TEMPLATE_NIGHT_TO_MAIN = str(
    _cfg("TEMPLATE_NIGHT_TO_MAIN", _default_template_night_to_main)
    or _default_template_night_to_main
)


# ------------------------------------------------------------
# Swipe config
# Main -> Night: vuốt từ trái sang phải
# Night -> Main: vuốt từ trên xuống
# ------------------------------------------------------------
SWIPE_MAIN_TO_NIGHT = _cfg("SWIPE_MAIN_TO_NIGHT", (172, 662, 372, 662, 1000))
SWIPE_NIGHT_TO_MAIN = _cfg("SWIPE_NIGHT_TO_MAIN", (1421, 288, 1421, 588, 1000))


def _normalize_swipe(value, default):
    """
    Chuẩn hóa swipe config thành tuple hợp lệ.
    Chấp nhận:
        (x1, y1, x2, y2)
        (x1, y1, x2, y2, duration)
    """
    try:
        value = tuple(value)
        if len(value) in (4, 5):
            return value
    except Exception:
        pass
    return default


SWIPE_MAIN_TO_NIGHT = _normalize_swipe(
    SWIPE_MAIN_TO_NIGHT,
    (172, 662, 372, 662, 1000)
)

SWIPE_NIGHT_TO_MAIN = _normalize_swipe(
    SWIPE_NIGHT_TO_MAIN,
    (1421, 288, 1421, 588, 1000)
)


# ------------------------------------------------------------
# Thời gian tìm nút chuyển làng
# ------------------------------------------------------------
FIND_TIMEOUT = float(_cfg("FIND_TIMEOUT", 8.0) or 8.0)
FIND_INTERVAL = float(_cfg("FIND_INTERVAL", 0.35) or 0.35)


# ------------------------------------------------------------
# Threshold riêng cho 2 nút chuyển làng
#
# Theo log bạn gửi:
# main_to_night.png đạt khoảng 0.7589
# nên mình giảm mặc định về 0.70 để dễ click.
#
# night_to_main.png đang mượt nên giữ 0.80.
# ------------------------------------------------------------
BUTTON_THRESHOLD = float(_cfg("BUTTON_THRESHOLD", 0.80) or 0.80)

BUTTON_MAIN_TO_NIGHT_THRESHOLD = float(
    _cfg("BUTTON_MAIN_TO_NIGHT_THRESHOLD", 0.70)
    or 0.70
)

BUTTON_NIGHT_TO_MAIN_THRESHOLD = float(
    _cfg("BUTTON_NIGHT_TO_MAIN_THRESHOLD", 0.80)
    or 0.80
)


# ------------------------------------------------------------
# Có cho phép fallback click tọa độ cũ hay không?
# Mặc định là False để tránh click sai vào (500, 500)
# ------------------------------------------------------------
ENABLE_FALLBACK_CLICK = bool(_cfg("ENABLE_FALLBACK_CLICK", False))


# ================================================================
# LOCATION DETECTOR
# ================================================================

class LocationDetector:
    """
    Lớp xử lý:
    - Phát hiện đang ở làng chính hay làng đêm
    - Click ADB
    - Swipe ADB
    - Tìm nút chuyển làng bằng template matching
    - Chuyển làng
    """

    LOCATION_MAIN = "main"
    LOCATION_NIGHT = "night"
    LOCATION_UNKNOWN = "unknown"

    def __init__(self):
        self.adb_path = str(ADB_PATH)
        self._resolve_adb()

        # Template để phát hiện làng hiện tại
        self.template_main_path = str(TEMPLATE_MAIN)
        self.template_night_path = str(TEMPLATE_NIGHT)

        # Template để tìm nút chuyển làng
        self.template_main_to_night_path = str(TEMPLATE_MAIN_TO_NIGHT)
        self.template_night_to_main_path = str(TEMPLATE_NIGHT_TO_MAIN)

        # Ngưỡng phát hiện làng
        self.threshold = float(THRESHOLD)

        # Ngưỡng riêng cho từng nút chuyển làng
        self.button_threshold = float(BUTTON_THRESHOLD)

        self.button_main_to_night_threshold = float(
            BUTTON_MAIN_TO_NIGHT_THRESHOLD
        )

        self.button_night_to_main_threshold = float(
            BUTTON_NIGHT_TO_MAIN_THRESHOLD
        )

        # Cho phép fallback click tọa độ cũ hay không
        self.enable_fallback_click = bool(ENABLE_FALLBACK_CLICK)

        # Phương pháp so khớp
        self.match_method = cv2.TM_CCOEFF_NORMED

        # Tọa độ fallback
        self.switch_x = int(SWITCH_X)
        self.switch_y = int(SWITCH_Y)

        # Thời gian chờ
        self.wait_after_switch = int(WAIT_AFTER_SWITCH)
        self.wait_after_swipe = float(WAIT_AFTER_SWIPE)
        self.find_timeout = float(FIND_TIMEOUT)
        self.find_interval = float(FIND_INTERVAL)

        # Swipe config
        self.swipe_main_to_night = SWIPE_MAIN_TO_NIGHT
        self.swipe_night_to_main = SWIPE_NIGHT_TO_MAIN

        # Ảnh template
        self._template_main = None
        self._template_night = None
        self._image_cache = {}

        # Trạng thái
        self.current_location = self.LOCATION_UNKNOWN
        self.last_confidence = 0.0
        self.last_main_score = 0.0
        self.last_night_score = 0.0
        self.last_screenshot = None

        # Lock để tránh race condition
        self._lock = threading.Lock()

        # Khởi tạo ban đầu
        self._load_templates()
        self._check_adb()

    # ------------------------------------------------------------
    # ADB / PATH
    # ------------------------------------------------------------

    def _resolve_adb(self):
        """
        Nếu ADB_PATH không phải đường dẫn file tồn tại,
        thử tìm trong PATH bằng shutil.which.
        """
        try:
            if os.path.exists(self.adb_path):
                return

            found = shutil.which(self.adb_path)
            if found:
                self.adb_path = found
        except Exception:
            pass

    def _check_adb(self):
        """
        Kiểm tra ADB có chạy không.
        """
        try:
            result = self._run_adb(["version"], timeout=5)

            if result.returncode == 0:
                print(f"[OK] ADB sẵn sàng: {self.adb_path}")
                return True

            stderr_text = result.stderr.decode(errors="ignore").strip()
            print(f"[ERROR] ADB không phản hồi: {stderr_text}")
            return False

        except FileNotFoundError:
            print(f"[ERROR] Không tìm thấy ADB: {self.adb_path}")
            return False

        except Exception as e:
            print(f"[ERROR] Lỗi kiểm tra ADB: {e}")
            return False

    def _run_adb(self, args, device_id=None, timeout=15):
        """
        Chạy lệnh ADB, trả về CompletedProcess.
        Output dạng bytes để an toàn cho screenshot.
        """
        cmd = [self.adb_path]

        if device_id:
            cmd.extend(["-s", str(device_id)])

        cmd.extend(args)

        return subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout
        )

    # ------------------------------------------------------------
    # LOAD TEMPLATE
    # ------------------------------------------------------------

    def _ensure_color_image(self, img):
        """
        Đảm bảo ảnh có 3 kênh màu BGR.
        Nếu ảnh grayscale thì chuyển sang BGR.
        Nếu ảnh có alpha thì bỏ alpha.
        """
        if img is None:
            return None

        if len(img.shape) == 2:
            return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)

        if len(img.shape) == 3 and img.shape[2] == 4:
            return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)

        return img

    def _load_image(self, path):
        """
        Load ảnh màu và cache lại.
        """
        if not path:
            return None

        path = str(path)

        if path in self._image_cache:
            return self._image_cache[path]

        if not os.path.exists(path):
            return None

        img = cv2.imread(path, cv2.IMREAD_COLOR)

        if img is None:
            return None

        img = self._ensure_color_image(img)

        if img is not None:
            self._image_cache[path] = img

        return img

    def _load_templates(self):
        """
        Load template phát hiện làng chính / làng đêm.
        """
        ok_main = self._load_template(self.template_main_path, "main")
        ok_night = self._load_template(self.template_night_path, "night")
        return ok_main and ok_night

    def _load_template(self, path, kind):
        """
        Load một template.
        kind: "main" hoặc "night"
        """
        img = self._load_image(path)

        if img is None:
            print(f"[ERROR] Không load được template {kind}: {path}")
            return False

        if kind == "main":
            self._template_main = img
        else:
            self._template_night = img

        print(f"[OK] Đã load template {kind}: {path} | size={img.shape}")
        return True

    # ------------------------------------------------------------
    # SCREENSHOT
    # ------------------------------------------------------------

    def capture_screenshot_color(self, device_id=None):
        """
        Chụp màn hình qua ADB, decode trực tiếp từ RAM.
        Trả về ảnh màu BGR.
        """
        try:
            result = self._run_adb(
                ["exec-out", "screencap", "-p"],
                device_id=device_id,
                timeout=15
            )

            if result.returncode != 0 or not result.stdout:
                print("[ERROR] Không chụp được màn hình qua ADB")
                return None

            img = cv2.imdecode(
                np.frombuffer(result.stdout, dtype=np.uint8),
                cv2.IMREAD_COLOR
            )

            if img is None:
                print("[ERROR] Không decode được ảnh screenshot")
                return None

            img = self._ensure_color_image(img)
            self.last_screenshot = img
            return img

        except Exception as e:
            print(f"[ERROR] Lỗi chụp màn hình: {e}")
            return None

    def capture_screenshot_gray(self, device_id=None):
        """
        Hàm tương thích với code cũ.
        Hiện tại trả về ảnh màu, không còn dùng grayscale.
        """
        return self.capture_screenshot_color(device_id)

    # ------------------------------------------------------------
    # TEMPLATE MATCHING
    # ------------------------------------------------------------

    def _match_template_loc(self, screen, template):
        """
        So khớp template, trả về:
            (score, max_loc)
        """
        if screen is None or template is None:
            return 0.0, None

        screen = self._ensure_color_image(screen)
        template = self._ensure_color_image(template)

        if screen is None or template is None:
            return 0.0, None

        template_h, template_w = template.shape[:2]
        screen_h, screen_w = screen.shape[:2]

        if template_h > screen_h or template_w > screen_w:
            print("[WARN] Template lớn hơn ảnh màn hình")
            return 0.0, None

        try:
            result = cv2.matchTemplate(
                screen,
                template,
                self.match_method
            )

            _, max_val, _, max_loc = cv2.minMaxLoc(result)
            return float(max_val), max_loc

        except cv2.error as e:
            print(f"[MATCH ERROR] {e}")
            return 0.0, None

    def _match_template(self, screen, template):
        """
        Chỉ trả về score.
        """
        score, _ = self._match_template_loc(screen, template)
        return score

    # ------------------------------------------------------------
    # DETECT LOCATION
    # ------------------------------------------------------------

    def detect_location(self, device_id=None, screenshot=None, image_path=None):
        """
        Phát hiện vị trí hiện tại.

        Trả về:
            (location, confidence, screenshot)
        """
        with self._lock:
            if screenshot is None:
                if image_path:
                    screenshot = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
                    screenshot = self._ensure_color_image(screenshot)
                else:
                    screenshot = self.capture_screenshot_color(device_id)

            if screenshot is None:
                self.current_location = self.LOCATION_UNKNOWN
                self.last_confidence = 0.0
                self.last_main_score = 0.0
                self.last_night_score = 0.0
                return self.LOCATION_UNKNOWN, 0.0, None

            screenshot = self._ensure_color_image(screenshot)

            # Nếu template chưa load được thì thử load lại
            if self._template_main is None and self._template_night is None:
                self._load_templates()

            main_score = self._match_template(screenshot, self._template_main)
            night_score = self._match_template(screenshot, self._template_night)

            confidence = max(main_score, night_score)

            if main_score >= self.threshold and main_score >= night_score:
                location = self.LOCATION_MAIN
            elif night_score >= self.threshold and night_score > main_score:
                location = self.LOCATION_NIGHT
            else:
                location = self.LOCATION_UNKNOWN

            self.last_main_score = main_score
            self.last_night_score = night_score
            self.last_confidence = confidence
            self.current_location = location
            self.last_screenshot = screenshot

            print(
                f"[{datetime.now().strftime('%H:%M:%S')}] "
                f"location={location} | "
                f"main={main_score:.4f} | "
                f"night={night_score:.4f}"
            )

            return location, confidence, screenshot

    # ------------------------------------------------------------
    # CLICK / SWIPE
    # ------------------------------------------------------------

    def click_adb(self, x, y, device_id=None):
        """
        Click/tap vào tọa độ (x, y).
        """
        try:
            result = self._run_adb(
                ["shell", "input", "tap", str(int(x)), str(int(y))],
                device_id=device_id,
                timeout=5
            )

            if result.returncode == 0:
                print(f"[OK] Click tại ({x}, {y})")
                return True

            stderr_text = result.stderr.decode(errors="ignore").strip()
            print(f"[ERROR] Click thất bại: {stderr_text}")
            return False

        except Exception as e:
            print(f"[ERROR] Lỗi click: {e}")
            return False

    def swipe_adb(self, x1, y1, x2, y2, duration=1000, device_id=None):
        """
        Vuốt màn hình bằng ADB.
        """
        try:
            result = self._run_adb(
                [
                    "shell",
                    "input",
                    "swipe",
                    str(int(x1)),
                    str(int(y1)),
                    str(int(x2)),
                    str(int(y2)),
                    str(int(duration)),
                ],
                device_id=device_id,
                timeout=10
            )

            if result.returncode == 0:
                print(
                    f"[OK] Swipe từ ({x1}, {y1}) đến ({x2}, {y2}) "
                    f"trong {duration}ms"
                )
                return True

            stderr_text = result.stderr.decode(errors="ignore").strip()
            print(f"[ERROR] Swipe thất bại: {stderr_text}")
            return False

        except Exception as e:
            print(f"[ERROR] Lỗi swipe: {e}")
            return False

    def _swipe_from_tuple(self, coords, device_id=None):
        """
        Swipe từ tuple cấu hình.
        coords có thể là:
            (x1, y1, x2, y2, duration)
        hoặc:
            (x1, y1, x2, y2)
        """
        try:
            coords = tuple(coords)

            if len(coords) >= 5:
                x1, y1, x2, y2, duration = coords[:5]
            elif len(coords) == 4:
                x1, y1, x2, y2 = coords
                duration = 1000
            else:
                print(f"[ERROR] Swipe config không hợp lệ: {coords}")
                return False

            return self.swipe_adb(x1, y1, x2, y2, duration, device_id)

        except Exception as e:
            print(f"[ERROR] Lỗi swipe_from_tuple: {e}")
            return False

    # ------------------------------------------------------------
    # FIND BUTTON AND CLICK
    # ------------------------------------------------------------

    def find_and_click_button(
        self,
        template_path,
        device_id=None,
        timeout=None,
        interval=None,
        threshold=None
    ):
        """
        Tìm một nút trên màn hình bằng template matching.
        Nếu thấy thì click vào tâm của nút.

        Có log điểm từng lần để tiện theo dõi.
        """
        if timeout is None:
            timeout = self.find_timeout

        if interval is None:
            interval = self.find_interval

        if threshold is None:
            threshold = self.button_threshold

        timeout = float(timeout)
        interval = float(interval)
        threshold = float(threshold)

        template = self._load_image(template_path)

        if template is None:
            print(f"[WARN] Không tìm thấy template nút: {template_path}")
            return False

        end_time = time.time() + timeout
        best_score = 0.0
        template_name = os.path.basename(template_path)
        attempt = 0

        while time.time() < end_time:
            attempt += 1

            screen = self.capture_screenshot_color(device_id)

            if screen is not None:
                score, loc = self._match_template_loc(screen, template)

                best_score = max(best_score, score)

                print(
                    f"[BUTTON] {template_name} | "
                    f"lần {attempt} | "
                    f"score={score:.4f} / threshold={threshold:.2f}"
                )

                if score >= threshold and loc is not None:
                    th, tw = template.shape[:2]
                    x = loc[0] + tw // 2
                    y = loc[1] + th // 2

                    print(
                        f"[NAV] Tìm thấy {template_name} | "
                        f"score={score:.4f} | "
                        f"vị trí=({x}, {y})"
                    )

                    # Chờ nhẹ để nút ổn định trước khi click
                    time.sleep(0.2)

                    if self.click_adb(x, y, device_id):
                        return True
            else:
                print(
                    f"[BUTTON] {template_name} | "
                    f"lần {attempt} | "
                    f"không chụp được màn hình"
                )

            time.sleep(interval)

        print(
            f"[NAV ERROR] Không tìm thấy {template_name} sau {timeout}s. "
            f"Score cao nhất: {best_score:.4f} / threshold={threshold:.2f}"
        )

        return False

    # ------------------------------------------------------------
    # SWITCH VILLAGE
    # ------------------------------------------------------------

    def switch_village(
        self,
        target_location,
        device_id=None,
        switch_button_x=None,
        switch_button_y=None,
        wait_after_click=None,
        current_location=None,
    ):
        """
        Chuyển làng.

        Logic:
        - Nếu đang ở main và muốn sang night:
            + swipe trái sang phải
            + tìm main_to_night.png và click
        - Nếu đang ở night và muốn về main:
            + swipe từ trên xuống
            + tìm night_to_main.png và click

        Trả về:
            (success, new_location)
        """
        x = self.switch_x if switch_button_x is None else int(switch_button_x)
        y = self.switch_y if switch_button_y is None else int(switch_button_y)
        wait_time = self.wait_after_switch if wait_after_click is None else int(wait_after_click)

        if current_location is None:
            current_location, _, _ = self.detect_location(device_id=device_id)

        print("\n" + "=" * 50)
        print(f"[SWITCH] Vị trí hiện tại: {current_location}")
        print(f"[SWITCH] Mục tiêu: {target_location}")
        print("=" * 50)

        if current_location == target_location:
            print(f"[OK] Đã ở đúng làng: {target_location}")
            return True, current_location

        if current_location == self.LOCATION_UNKNOWN:
            print("[WARN] Vị trí unknown. Không tự chuyển để tránh bấm sai.")
            return False, current_location

        button_clicked = False

        # Main -> Night
        if current_location == self.LOCATION_MAIN and target_location == self.LOCATION_NIGHT:
            print("[SWITCH] Main -> Night: vuốt trái sang phải")
            self._swipe_from_tuple(self.swipe_main_to_night, device_id)
            time.sleep(self.wait_after_swipe)

            print(
                f"[SWITCH] Đang tìm nút main_to_night.png | "
                f"threshold={self.button_main_to_night_threshold:.2f}"
            )

            button_clicked = self.find_and_click_button(
                self.template_main_to_night_path,
                device_id=device_id,
                threshold=self.button_main_to_night_threshold
            )

        # Night -> Main
        elif current_location == self.LOCATION_NIGHT and target_location == self.LOCATION_MAIN:
            print("[SWITCH] Night -> Main: vuốt từ trên xuống")
            self._swipe_from_tuple(self.swipe_night_to_main, device_id)
            time.sleep(self.wait_after_swipe)

            print(
                f"[SWITCH] Đang tìm nút night_to_main.png | "
                f"threshold={self.button_night_to_main_threshold:.2f}"
            )

            button_clicked = self.find_and_click_button(
                self.template_night_to_main_path,
                device_id=device_id,
                threshold=self.button_night_to_main_threshold
            )

        else:
            print(f"[ERROR] Cặp chuyển làng không hỗ trợ: {current_location} -> {target_location}")
            button_clicked = False

        # Nếu không tìm được nút bằng ảnh
        if not button_clicked:
            if not self.enable_fallback_click:
                print("[WARN] Không tìm thấy nút chuyển làng bằng ảnh.")
                print("[WARN] Fallback click đang tắt. Không click tọa độ cũ.")
                return False, current_location

            print("[FALLBACK] Không tìm thấy nút chuyển làng bằng ảnh.")
            print(f"[FALLBACK] Click tọa độ cũ: ({x}, {y})")

            if not self.click_adb(x, y, device_id):
                print("[ERROR] Không thể click nút chuyển làng")
                return False, current_location

        # Chờ giao diện ổn định
        self.wait(wait_time)

        # Kiểm tra lại vị trí mới
        new_location, _, _ = self.detect_location(device_id=device_id)
        success = new_location == target_location

        if success:
            print(f"[OK] Đã chuyển sang {target_location}")
        else:
            print(f"[ERROR] Chuyển làng thất bại, vị trí mới: {new_location}")

        return success, new_location

    # ------------------------------------------------------------
    # FARM ACTION
    # ------------------------------------------------------------

    def farm_action(
        self,
        target_location,
        device_id=None,
        switch_x=None,
        switch_y=None,
        wait_time=None,
    ):
        """
        Một action farm theo logic:
        - Chụp màn hình
        - Xác định vị trí hiện tại
        - Nếu đúng làng thì farm
        - Nếu khác làng thì chuyển làng

        Trả về dict kết quả.
        """
        screenshot = self.capture_screenshot_color(device_id)

        if screenshot is None:
            return {
                "success": False,
                "current_location": self.LOCATION_UNKNOWN,
                "target_location": target_location,
                "action": "screenshot_failed",
                "confidence": 0.0,
                "main_score": 0.0,
                "night_score": 0.0,
                "message": "Không chụp được màn hình",
            }

        current_location, confidence, _ = self.detect_location(
            device_id=device_id,
            screenshot=screenshot
        )

        base = {
            "current_location": current_location,
            "target_location": target_location,
            "confidence": confidence,
            "main_score": self.last_main_score,
            "night_score": self.last_night_score,
        }

        if current_location == self.LOCATION_UNKNOWN:
            return {
                **base,
                "success": False,
                "action": "unknown",
                "message": "Không xác định được vị trí",
            }

        if current_location == target_location:
            return {
                **base,
                "success": True,
                "action": "farm",
                "message": f"Đang ở đúng {target_location}",
            }

        success, new_location = self.switch_village(
            target_location=target_location,
            device_id=device_id,
            switch_button_x=switch_x,
            switch_button_y=switch_y,
            wait_after_click=wait_time,
            current_location=current_location,
        )

        base["current_location"] = new_location
        base["confidence"] = self.last_confidence
        base["main_score"] = self.last_main_score
        base["night_score"] = self.last_night_score

        if success:
            return {
                **base,
                "success": True,
                "action": "switch_and_farm",
                "message": f"Đã chuyển sang {target_location}",
            }

        return {
            **base,
            "success": False,
            "action": "switch_failed",
            "message": "Chuyển làng thất bại",
        }

    # ------------------------------------------------------------
    # UTILS
    # ------------------------------------------------------------

    def wait(self, seconds):
        """
        Chờ có log.
        """
        print(f"[WAIT] Chờ {seconds} giây...")
        time.sleep(seconds)

    def get_config(self):
        """
        Lấy cấu hình hiện tại để hiển thị lên GUI.
        """
        return {
            "adb_path": self.adb_path,
            "template_main": self.template_main_path,
            "template_night": self.template_night_path,
            "template_main_to_night": self.template_main_to_night_path,
            "template_night_to_main": self.template_night_to_main_path,
            "threshold": self.threshold,
            "button_threshold": self.button_threshold,
            "button_main_to_night_threshold": self.button_main_to_night_threshold,
            "button_night_to_main_threshold": self.button_night_to_main_threshold,
            "enable_fallback_click": self.enable_fallback_click,
            "match_method": "TM_CCOEFF_NORMED",
            "current_location": self.current_location,
            "last_main_score": self.last_main_score,
            "last_night_score": self.last_night_score,
        }


# ================================================================
# FARM MANAGER
# ================================================================

class FarmManager:
    """
    Quản lý vòng lặp farm trong thread riêng.
    """

    def __init__(self, detector=None):
        self.detector = detector or LocationDetector()
        self.is_running = False
        self.stop_event = threading.Event()
        self.thread = None

        self.log_callback = None
        self.stats_callback = None

        self._stats_lock = threading.Lock()
        self.stats = self._initial_stats()

    @staticmethod
    def _initial_stats():
        return {
            "total": 0,
            "success": 0,
            "fail": 0,
            "switches": 0,
        }

    def set_callbacks(self, log_callback=None, stats_callback=None):
        """
        Set callback log và stats cho GUI.
        """
        self.log_callback = log_callback
        self.stats_callback = stats_callback

    def log(self, message):
        """
        Log ra console và GUI nếu có callback.
        """
        print(message)

        if self.log_callback:
            try:
                self.log_callback(message)
            except Exception:
                pass

    def _emit_stats(self):
        """
        Gửi stats về GUI.
        """
        if self.stats_callback:
            try:
                with self._stats_lock:
                    stats_copy = dict(self.stats)
                self.stats_callback(stats_copy)
            except Exception:
                pass

    def _increase_stat(self, key, amount=1):
        """
        Tăng stats thread-safe.
        """
        with self._stats_lock:
            self.stats[key] += amount

    def start_farming(
        self,
        target_location,
        device_id=None,
        switch_x=None,
        switch_y=None,
        wait_time=None,
    ):
        """
        Bắt đầu farm trong thread riêng.
        """
        if self.is_running:
            self.log("[WARN] Farm đang chạy rồi!")
            return

        self.is_running = True
        self.stop_event.clear()

        with self._stats_lock:
            self.stats = self._initial_stats()

        self._emit_stats()

        target_name = "LÀNG CHÍNH" if target_location == "main" else "LÀNG ĐÊM"

        self.log("=" * 50)
        self.log(f"BẮT ĐẦU FARM {target_name}")
        self.log(f"Device: {device_id or 'auto'}")
        self.log("=" * 50)

        self.thread = threading.Thread(
            target=self._farming_loop,
            args=(target_location, device_id, switch_x, switch_y, wait_time),
            daemon=True,
        )
        self.thread.start()

    def _interruptible_sleep(self, seconds):
        """
        Ngủ nhưng có thể dừng sớm bằng stop_event.
        """
        end_time = time.time() + seconds

        while time.time() < end_time and not self.stop_event.is_set():
            time.sleep(0.2)

    def _farming_loop(
        self,
        target_location,
        device_id,
        switch_x,
        switch_y,
        wait_time,
    ):
        """
        Vòng lặp farm.
        """
        while not self.stop_event.is_set():
            try:
                self._increase_stat("total")

                with self._stats_lock:
                    total = self.stats["total"]

                self.log(f"--- Lần {total} ---")

                result = self.detector.farm_action(
                    target_location=target_location,
                    device_id=device_id,
                    switch_x=switch_x,
                    switch_y=switch_y,
                    wait_time=wait_time,
                )

                if self.stop_event.is_set():
                    break

                if result.get("success"):
                    self._increase_stat("success")

                    if result.get("action") == "switch_and_farm":
                        self._increase_stat("switches")

                    self.log(
                        f"[OK] {result.get('message')} | "
                        f"main={result.get('main_score', 0):.4f} | "
                        f"night={result.get('night_score', 0):.4f}"
                    )
                else:
                    self._increase_stat("fail")

                    self.log(
                        f"[FAIL] {result.get('message')} | "
                        f"main={result.get('main_score', 0):.4f} | "
                        f"night={result.get('night_score', 0):.4f}"
                    )

                self._emit_stats()
                self._interruptible_sleep(FARM_INTERVAL)

            except Exception as e:
                self._increase_stat("fail")
                self._emit_stats()
                self.log(f"[ERROR] Lỗi vòng lặp farm: {e}")
                self._interruptible_sleep(2)

        self.log("ĐÃ DỪNG FARM")
        self.is_running = False
        self._emit_stats()

    def stop_farming(self):
        """
        Dừng farm.
        """
        self.stop_event.set()
        self.is_running = False

        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=3)

        self.log("Đang dừng farm...")

    def get_stats(self):
        """
        Lấy thống kê hiện tại.
        """
        with self._stats_lock:
            return dict(self.stats)


# ================================================================
# QUICK CHECK
# ================================================================

def quick_check(device_id=None):
    """
    Kiểm tra nhanh vị trí hiện tại.
    """
    detector = LocationDetector()
    return detector.detect_location(device_id=device_id)


# ================================================================
# CHẠY THỬ
# ================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("  HỆ THỐNG PHÁT HIỆN VÀ CHUYỂN LÀNG")
    print("=" * 60)

    detector = LocationDetector()
    cfg = detector.get_config()

    print("\nCẤU HÌNH:")
    for k, v in cfg.items():
        print(f"  {k}: {v}")

    print("\n" + "=" * 60)
    print("KIỂM TRA VỊ TRÍ")
    print("=" * 60)

    location, confidence, _ = detector.detect_location()

    print(f"\nVị trí hiện tại: {location}")
    print(f"Độ tin cậy: {confidence:.4f}")
    print(f"Main score: {detector.last_main_score:.4f}")
    print(f"Night score: {detector.last_night_score:.4f}")