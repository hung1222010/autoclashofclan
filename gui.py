import subprocess
import threading
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext

from logic import LocationDetector, FarmManager

# Nếu thiếu scan.py thì vẫn không crash GUI
try:
    from scan import ADBScanner
except ImportError:
    ADBScanner = None

# Nếu thiếu config.py thì dùng giá trị mặc định
try:
    from config import SWITCH_X, SWITCH_Y, WAIT_AFTER_SWITCH
except ImportError:
    SWITCH_X = 500
    SWITCH_Y = 500
    WAIT_AFTER_SWITCH = 3


class TabbedApp(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title("Auto Farm Tool")
        self.geometry("980x760")
        self.minsize(920, 700)

        # Khởi tạo core
        self.detector = LocationDetector()
        self.farm_manager = FarmManager(self.detector)
        self.farm_manager.set_callbacks(
            log_callback=self.log_message,
            stats_callback=self.update_stats,
        )

        self.devices = []
        self.is_farming = False
        self._task_running = False

        # Grip resize
        self.sizegrip = ttk.Sizegrip(self)
        self.sizegrip.pack(side="bottom", anchor="se")

        # Notebook tabs
        self.notebook = ttk.Notebook(self)
        self.farm_tab = ttk.Frame(self.notebook)
        self.scan_tab = ttk.Frame(self.notebook)

        self.notebook.add(self.farm_tab, text="Farm")
        self.notebook.add(self.scan_tab, text="Scan ADB")
        self.notebook.pack(fill="both", expand=True, padx=8, pady=8)

        self.setup_farm_tab(self.farm_tab)
        self.setup_scan_tab(self.scan_tab)

        # Xử lý khi đóng cửa sổ
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Kiểm tra ban đầu
        self.after(300, self.check_adb_status)
        self.after(700, self.refresh_devices)

    # ============================================================
    # HELPERS
    # ============================================================

    def run_in_thread(self, func, *args, **kwargs):
        """
        Chạy hàm trong thread riêng.
        """
        thread = threading.Thread(
            target=func,
            args=args,
            kwargs=kwargs,
            daemon=True
        )
        thread.start()
        return thread

    def ui(self, func, *args, **kwargs):
        """
        Đưa một hàm về main thread của Tkinter.
        """
        try:
            self.after(0, lambda: func(*args, **kwargs))
        except Exception:
            pass

    def _append_text(self, widget, message):
        """
        Thêm text vào widget scrolledtext.
        """
        try:
            widget.insert("end", f"{message}\n")
            widget.see("end")
        except Exception:
            pass

    def log_message(self, message):
        """
        Log an toàn cho farm log.
        """
        if not hasattr(self, "farm_log_text"):
            return

        self.ui(self._append_text, self.farm_log_text, message)

    def adb_log(self, message):
        """
        Log an toàn cho ADB log.
        """
        if not hasattr(self, "adb_log_text"):
            return

        self.ui(self._append_text, self.adb_log_text, message)

    def update_stats(self, stats):
        """
        Cập nhật thống kê từ FarmManager.
        """
        if not isinstance(stats, dict):
            return

        text = (
            f"Tổng: {stats.get('total', 0)} | "
            f"Thành công: {stats.get('success', 0)} | "
            f"Thất bại: {stats.get('fail', 0)} | "
            f"Chuyển làng: {stats.get('switches', 0)}"
        )

        self.ui(self._set_stats_text, text)

    def _set_stats_text(self, text):
        """
        Set text cho stats label.
        """
        if hasattr(self, "stats_label"):
            try:
                self.stats_label.config(text=text)
            except Exception:
                pass

    def get_selected_device(self):
        """
        Lấy device đang được chọn.
        """
        device_id = self.device_var.get().strip()

        if device_id:
            return device_id

        online = [
            d["id"]
            for d in self.devices
            if d.get("status") == "device"
        ]

        return online[0] if online else None

    def _set_task_done(self):
        """
        Đánh dấu là tác vụ ADB đã chạy xong.
        """
        self._task_running = False

    def on_closing(self):
        """
        Xử lý khi đóng cửa sổ.
        """
        try:
            if self.is_farming or self.farm_manager.is_running:
                self.farm_manager.stop_farming()
        except Exception:
            pass

        self.destroy()

    # ============================================================
    # TAB FARM
    # ============================================================

    def setup_farm_tab(self, parent):
        main = ttk.Frame(parent, padding=15)
        main.pack(fill="both", expand=True)

        title = ttk.Label(
            main,
            text="AUTO FARM",
            font=("Arial", 18, "bold")
        )
        title.pack(pady=8)

        # Chọn thiết bị
        device_frame = ttk.LabelFrame(main, text="Thiết bị", padding=10)
        device_frame.pack(fill="x", pady=8)

        self.device_var = tk.StringVar()

        self.device_combo = ttk.Combobox(
            device_frame,
            textvariable=self.device_var,
            state="readonly",
            width=35
        )
        self.device_combo.pack(side="left", padx=5)

        ttk.Button(
            device_frame,
            text="Làm mới thiết bị",
            command=self.refresh_devices
        ).pack(side="left", padx=5)

        # Mục tiêu
        target_frame = ttk.LabelFrame(main, text="Mục tiêu", padding=10)
        target_frame.pack(fill="x", pady=8)

        self.target_var = tk.StringVar(value="main")

        ttk.Radiobutton(
            target_frame,
            text="Làng Chính",
            variable=self.target_var,
            value="main"
        ).pack(side="left", padx=20)

        ttk.Radiobutton(
            target_frame,
            text="Làng Đêm",
            variable=self.target_var,
            value="night"
        ).pack(side="left", padx=20)

        # Điều khiển
        control_frame = ttk.Frame(main)
        control_frame.pack(pady=12)

        self.start_button = ttk.Button(
            control_frame,
            text="BẮT ĐẦU",
            command=self.start_farming
        )
        self.start_button.pack(side="left", padx=10)

        self.stop_button = ttk.Button(
            control_frame,
            text="DỪNG",
            command=self.stop_farming,
            state="disabled"
        )
        self.stop_button.pack(side="left", padx=10)

        # Thống kê
        stats_frame = ttk.LabelFrame(main, text="Thống kê", padding=10)
        stats_frame.pack(fill="x", pady=8)

        self.stats_label = ttk.Label(
            stats_frame,
            text="Tổng: 0 | Thành công: 0 | Thất bại: 0 | Chuyển làng: 0"
        )
        self.stats_label.pack()

        # Trạng thái
        status_frame = ttk.Frame(main)
        status_frame.pack(pady=4)

        self.status_label = ttk.Label(
            status_frame,
            text="Trạng thái: Sẵn sàng"
        )
        self.status_label.pack()

        # Log
        log_frame = ttk.LabelFrame(main, text="Log", padding=8)
        log_frame.pack(fill="both", expand=True, pady=8)

        self.farm_log_text = scrolledtext.ScrolledText(
            log_frame,
            height=12,
            font=("Consolas", 10)
        )
        self.farm_log_text.pack(fill="both", expand=True)

    # ============================================================
    # TAB SCAN ADB
    # ============================================================

    def setup_scan_tab(self, parent):
        main = ttk.Frame(parent, padding=15)
        main.pack(fill="both", expand=True)

        title = ttk.Label(
            main,
            text="QUÉT THIẾT BỊ ADB",
            font=("Arial", 16, "bold")
        )
        title.pack(pady=8)

        button_frame = ttk.Frame(main)
        button_frame.pack(pady=8)

        ttk.Button(
            button_frame,
            text="Kiểm tra vị trí",
            command=self.check_current_location
        ).pack(side="left", padx=8)

        ttk.Button(
            button_frame,
            text="Quét thiết bị",
            command=self.refresh_devices
        ).pack(side="left", padx=8)

        ttk.Button(
            button_frame,
            text="Restart ADB",
            command=self.restart_adb
        ).pack(side="left", padx=8)

        # Danh sách thiết bị
        tree_frame = ttk.LabelFrame(main, text="Danh sách thiết bị", padding=8)
        tree_frame.pack(fill="both", expand=True, pady=8)

        columns = ("ID", "Status", "Model", "Android", "Type")

        self.device_tree = ttk.Treeview(
            tree_frame,
            columns=columns,
            show="headings",
            height=8
        )

        for col in columns:
            self.device_tree.heading(col, text=col)
            self.device_tree.column(col, width=140, anchor="center")

        scrollbar = ttk.Scrollbar(
            tree_frame,
            orient="vertical",
            command=self.device_tree.yview
        )

        self.device_tree.configure(yscrollcommand=scrollbar.set)
        self.device_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Log ADB
        log_frame = ttk.LabelFrame(main, text="Log ADB", padding=8)
        log_frame.pack(fill="x", pady=8)

        self.adb_log_text = scrolledtext.ScrolledText(
            log_frame,
            height=6,
            font=("Consolas", 9)
        )
        self.adb_log_text.pack(fill="both", expand=True)

    # ============================================================
    # ADB / DEVICE ACTIONS
    # ============================================================

    def check_adb_status(self):
        """
        Kiểm tra trạng thái ADB.
        """

        def worker():
            try:
                result = subprocess.run(
                    [self.detector.adb_path, "version"],
                    capture_output=True,
                    text=True,
                    timeout=5
                )

                if result.returncode == 0:
                    self.log_message(f"[OK] ADB sẵn sàng: {self.detector.adb_path}")
                else:
                    self.log_message("[ERROR] ADB không phản hồi")

                cfg = self.detector.get_config()

                self.log_message(f"[INFO] Template main: {cfg.get('template_main')}")
                self.log_message(f"[INFO] Template night: {cfg.get('template_night')}")
                self.log_message(f"[INFO] Template main_to_night: {cfg.get('template_main_to_night')}")
                self.log_message(f"[INFO] Template night_to_main: {cfg.get('template_night_to_main')}")
                self.log_message(f"[INFO] Ngưỡng: {cfg.get('threshold')}")

            except Exception as e:
                self.log_message(f"[ERROR] Lỗi kiểm tra ADB: {e}")

        self.run_in_thread(worker)

    def refresh_devices(self):
        """
        Quét thiết bị.
        """
        if self._task_running:
            self.adb_log("Đang có tác vụ ADB chạy, chờ chút...")
            return

        if ADBScanner is None:
            self.adb_log("[ERROR] Không tìm thấy scan.py hoặc class ADBScanner.")
            self.adb_log("[INFO] GUI vẫn chạy được, nhưng chức năng quét thiết bị bị tắt.")
            return

        self._task_running = True
        self.adb_log("Đang quét thiết bị...")

        def worker():
            try:
                scanner = ADBScanner(self.detector.adb_path)
                devices = scanner.scan_devices()
                self.ui(self._refresh_devices_done, devices)

            except Exception as e:
                self.adb_log(f"[ERROR] Lỗi quét thiết bị: {e}")
                self.ui(self._set_task_done)

        self.run_in_thread(worker)

    def _refresh_devices_done(self, devices):
        """
        Callback sau khi quét thiết bị xong.
        """
        self._task_running = False
        self.devices = devices or []

        online_ids = [
            d["id"]
            for d in self.devices
            if d.get("status") == "device"
        ]

        self.device_combo["values"] = online_ids

        current = self.device_var.get().strip()

        if online_ids and (not current or current not in online_ids):
            self.device_var.set(online_ids[0])
        elif not online_ids:
            self.device_var.set("")

        self._populate_device_tree(self.devices)

        self.adb_log(
            f"Đã tìm thấy {len(self.devices)} thiết bị, "
            f"{len(online_ids)} thiết bị online"
        )

    def _populate_device_tree(self, devices):
        """
        Đổ dữ liệu thiết bị vào bảng.
        """
        if not hasattr(self, "device_tree"):
            return

        for item in self.device_tree.get_children():
            self.device_tree.delete(item)

        for device in devices:
            status = device.get("status", "unknown")

            if status == "device":
                status_text = "Online"
            elif status == "offline":
                status_text = "Offline"
            elif status == "unauthorized":
                status_text = "Unauthorized"
            else:
                status_text = status

            type_text = "Emulator" if device.get("is_emulator") else "Physical"

            self.device_tree.insert(
                "",
                "end",
                values=(
                    device.get("id", ""),
                    status_text,
                    device.get("model", "Unknown"),
                    device.get("android_version", "Unknown"),
                    type_text,
                )
            )

    def check_current_location(self):
        """
        Kiểm tra vị trí hiện tại.
        """
        device_id = self.get_selected_device()

        if not device_id:
            messagebox.showwarning(
                "Thiếu thiết bị",
                "Chưa có thiết bị online.\nHãy quét thiết bị trước."
            )
            return

        if self._task_running:
            self.adb_log("Đang có tác vụ ADB chạy, chờ chút...")
            return

        self._task_running = True
        self.adb_log(f"Đang kiểm tra vị trí trên {device_id}...")

        def worker():
            try:
                location, confidence, _ = self.detector.detect_location(
                    device_id=device_id
                )

                cfg = self.detector.get_config()

                msg = (
                    f"Vị trí: {location} | "
                    f"confidence={confidence:.4f} | "
                    f"main={cfg.get('last_main_score', 0):.4f} | "
                    f"night={cfg.get('last_night_score', 0):.4f}"
                )

                self.adb_log(msg)

            except Exception as e:
                self.adb_log(f"[ERROR] Lỗi kiểm tra vị trí: {e}")

            finally:
                self.ui(self._set_task_done)

        self.run_in_thread(worker)

    def restart_adb(self):
        """
        Khởi động lại ADB server.
        """
        if self._task_running:
            self.adb_log("Đang có tác vụ ADB chạy, chờ chút...")
            return

        if ADBScanner is None:
            self.adb_log("[ERROR] Không tìm thấy scan.py hoặc class ADBScanner.")
            return

        self._task_running = True
        self.adb_log("Đang khởi động lại ADB server...")

        def worker():
            try:
                scanner = ADBScanner(self.detector.adb_path)
                ok = scanner.restart_adb_server()

                if ok:
                    self.adb_log("[OK] ADB server đã restart")
                else:
                    self.adb_log("[ERROR] Restart ADB thất bại")

            except Exception as e:
                self.adb_log(f"[ERROR] Lỗi restart ADB: {e}")

            finally:
                self.ui(self._after_restart_adb)

        self.run_in_thread(worker)

    def _after_restart_adb(self):
        """
        Sau khi restart ADB thì quét lại thiết bị.
        """
        self._task_running = False
        self.refresh_devices()

    # ============================================================
    # FARM CONTROL
    # ============================================================

    def start_farming(self):
        """
        Bắt đầu farm.
        """
        if self.is_farming or self.farm_manager.is_running:
            messagebox.showinfo("Thông báo", "Đang farm rồi.")
            return

        device_id = self.get_selected_device()

        if not device_id:
            messagebox.showerror(
                "Lỗi",
                "Không tìm thấy thiết bị online.\nVui lòng kiểm tra kết nối ADB."
            )
            return

        target = self.target_var.get()
        target_name = "LÀNG CHÍNH" if target == "main" else "LÀNG ĐÊM"

        self.is_farming = True
        self.start_button.config(state="disabled")
        self.stop_button.config(state="normal")
        self.status_label.config(text="Trạng thái: Đang farm...")

        self.log_message("=" * 50)
        self.log_message(f"BẮT ĐẦU FARM {target_name}")
        self.log_message(f"Device: {device_id}")
        self.log_message("=" * 50)

        try:
            self.farm_manager.start_farming(
                target_location=target,
                device_id=device_id,
                switch_x=SWITCH_X,
                switch_y=SWITCH_Y,
                wait_time=WAIT_AFTER_SWITCH,
            )

        except Exception as e:
            messagebox.showerror("Lỗi", f"Không thể bắt đầu farm:\n{e}")
            self.is_farming = False
            self.start_button.config(state="normal")
            self.stop_button.config(state="disabled")
            self.status_label.config(text="Trạng thái: Sẵn sàng")

    def stop_farming(self):
        """
        Dừng farm.
        """
        if not self.is_farming:
            return

        self.farm_manager.stop_farming()

        self.is_farming = False
        self.start_button.config(state="normal")
        self.stop_button.config(state="disabled")
        self.status_label.config(text="Trạng thái: Đã dừng")

        self.log_message("ĐÃ DỪNG FARM")


# ================================================================
# MAIN
# ================================================================

if __name__ == "__main__":
    app = TabbedApp()
    app.mainloop()