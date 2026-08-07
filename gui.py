# gui.py
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import threading
import time
import subprocess
from logic import LocationDetector, FarmManager
from scan import ADBScanner

class TabbedApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Auto Farm Tool")
        self.geometry("900x700")

        # Thêm Grip
        self.sizegrip = ttk.Sizegrip(self)
        self.sizegrip.pack(side="bottom", anchor="se")

        # Khởi tạo detector và farm manager
        self.detector = LocationDetector()
        self.farm_manager = FarmManager(self.detector)
        
        # Set callbacks
        self.farm_manager.set_callbacks(
            log_callback=self.log_message,
            stats_callback=self.update_stats
        )
        
        # Biến trạng thái
        self.is_farming = False
        self.target_location = "main"

        # Container tab
        self.tab_bar = tk.Frame(self)
        self.tab_bar.pack(side="top", fill="x")

        self.content_area = tk.Frame(self)
        self.content_area.pack(side="top", fill="both", expand=True)

        self.tabs = []
        self.buttons = []

        # Tên các tab
        tab_names = ["Farm", "Tab 2", "Tab 3", "Tab 4", "Tab 5", 
                    "Tab 6", "Tab 7", "Tab 8", "Scan ADB"]
        
        # Tạo 9 tab
        for i, name in enumerate(tab_names, 1):
            btn = tk.Button(self.tab_bar, text=name, 
                            command=lambda idx=i: self.show_tab(idx),
                            relief="raised", bg="lightgray", font=("Arial", 10, "bold"), pady=8)
            btn.pack(side="left", fill="x", expand=True)
            self.buttons.append(btn)

            frame = tk.Frame(self.content_area)
            
            if i == 1:
                self.setup_tab1(frame)
            elif i == 9:
                self.setup_tab9(frame)
            else:
                label = tk.Label(frame, text=f"Đây là nội dung của {name}", font=("Arial", 14))
                label.pack(expand=True)
            
            self.tabs.append(frame)

        self.show_tab(1)
        self.check_adb_status()

    def show_tab(self, index):
        for i, frame in enumerate(self.tabs):
            frame.pack_forget()
            self.buttons[i].config(relief="raised", bg="lightgray")
            
        self.tabs[index-1].pack(fill="both", expand=True)
        self.buttons[index-1].config(relief="sunken", bg="white")
    
    def check_adb_status(self):
        """Kiểm tra trạng thái ADB"""
        try:
            result = subprocess.run([self.detector.adb_path, 'version'], 
                                   capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                self.log_message(f"✅ ADB sẵn sàng tại: {self.detector.adb_path}")
                config = self.detector.get_config()
                self.log_message(f"📁 Template: {config['template_path']}")
                self.log_message(f"🎯 Ngưỡng: {config['threshold']:.2f}")
            else:
                self.log_message(f"❌ ADB không phản hồi")
        except Exception as e:
            self.log_message(f"❌ Lỗi ADB: {e}")
    
    def setup_tab1(self, frame):
        """Tab Farm"""
        main_frame = tk.Frame(frame, padx=20, pady=20)
        main_frame.pack(fill="both", expand=True)
        
        # Tiêu đề
        title = tk.Label(main_frame, text="AUTO FARM", 
                        font=("Arial", 18, "bold"), fg="blue")
        title.pack(pady=10)
        
        # Frame chọn mục tiêu
        target_frame = tk.LabelFrame(main_frame, text="Mục tiêu", padx=10, pady=10)
        target_frame.pack(fill="x", pady=10)
        
        self.target_var = tk.StringVar(value="main")
        
        tk.Radiobutton(target_frame, text="🏠 Làng Chính", 
                      variable=self.target_var, value="main",
                      font=("Arial", 12)).pack(side="left", padx=20)
        
        tk.Radiobutton(target_frame, text="🌙 Làng Đêm", 
                      variable=self.target_var, value="night",
                      font=("Arial", 12)).pack(side="left", padx=20)
        
        # Frame điều khiển
        control_frame = tk.Frame(main_frame)
        control_frame.pack(pady=20)
        
        self.start_button = tk.Button(control_frame, text="▶ BẮT ĐẦU", 
                                     command=self.start_farming,
                                     bg="green", fg="white", font=("Arial", 14, "bold"),
                                     padx=30, pady=15, width=12)
        self.start_button.pack(side="left", padx=10)
        
        self.stop_button = tk.Button(control_frame, text="⏹ DỪNG", 
                                    command=self.stop_farming,
                                    bg="red", fg="white", font=("Arial", 14, "bold"),
                                    padx=30, pady=15, width=12, state="disabled")
        self.stop_button.pack(side="left", padx=10)
        
        # Frame thống kê
        stats_frame = tk.LabelFrame(main_frame, text="Thống kê", padx=10, pady=10)
        stats_frame.pack(fill="x", pady=10)
        
        self.stats_label = tk.Label(stats_frame, 
                                   text="Tổng: 0 | ✅ Thành công: 0 | ❌ Thất bại: 0 | 🔄 Chuyển làng: 0", 
                                   font=("Arial", 12))
        self.stats_label.pack()
        
        # Frame log
        log_frame = tk.LabelFrame(main_frame, text="Log", padx=10, pady=10)
        log_frame.pack(fill="both", expand=True, pady=10)
        
        self.log_text = scrolledtext.ScrolledText(log_frame, height=12, font=("Consolas", 10))
        self.log_text.pack(fill="both", expand=True)
        
        # Trạng thái
        self.status_label = tk.Label(main_frame, text="🟢 Trạng thái: Sẵn sàng", 
                                    font=("Arial", 11), fg="blue")
        self.status_label.pack(pady=5)
    
    def setup_tab9(self, frame):
        """Tab Scan ADB"""
        main_frame = tk.Frame(frame, padx=20, pady=20)
        main_frame.pack(fill="both", expand=True)
        
        title = tk.Label(main_frame, text="QUÉT THIẾT BỊ ADB", 
                        font=("Arial", 16, "bold"), fg="purple")
        title.pack(pady=10)
        
        scan_frame = tk.Frame(main_frame)
        scan_frame.pack(pady=10)
        
        # Thêm nút kiểm tra vị trí
        tk.Button(scan_frame, text="📍 Kiểm tra vị trí", 
                 command=self.check_current_location,
                 bg="green", fg="white", font=("Arial", 11, "bold"),
                 padx=20, pady=10).pack(side="left", padx=10)
        
        tk.Button(scan_frame, text="🔍 Quét thiết bị", 
                 command=self.scan_devices_display,
                 bg="blue", fg="white", font=("Arial", 11, "bold"),
                 padx=20, pady=10).pack(side="left", padx=10)
        
        tk.Button(scan_frame, text="🔄 Khởi động lại ADB", 
                 command=self.restart_adb,
                 bg="orange", fg="white", font=("Arial", 11, "bold"),
                 padx=20, pady=10).pack(side="left", padx=10)
        
        # Treeview
        result_frame = tk.LabelFrame(main_frame, text="Danh sách thiết bị", padx=10, pady=10)
        result_frame.pack(fill="both", expand=True, pady=10)
        
        columns = ("ID", "Status", "Model", "Android", "Type")
        self.device_tree = ttk.Treeview(result_frame, columns=columns, show="headings", height=10)
        
        for col in columns:
            self.device_tree.heading(col, text=col)
            self.device_tree.column(col, width=100)
        
        scrollbar = ttk.Scrollbar(result_frame, orient="vertical", command=self.device_tree.yview)
        self.device_tree.configure(yscrollcommand=scrollbar.set)
        
        self.device_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Log
        log_frame = tk.LabelFrame(main_frame, text="Log", padx=10, pady=10)
        log_frame.pack(fill="x", pady=10)
        
        self.adb_log_text = scrolledtext.ScrolledText(log_frame, height=5, font=("Consolas", 9))
        self.adb_log_text.pack(fill="both", expand=True)
    
    def check_current_location(self):
        """Kiểm tra vị trí hiện tại"""
        try:
            self.adb_log("📍 Đang kiểm tra vị trí...")
            
            # Tìm thiết bị
            scanner = ADBScanner()
            online = scanner.get_online_devices()
            if not online:
                self.adb_log("❌ Không tìm thấy thiết bị!")
                return
            device_id = online[0]['id']
            
            # Detect location
            location, confidence, _ = self.detector.detect_location(device_id=device_id)
            
            if location == "main":
                self.adb_log(f"📍 Vị trí hiện tại: 🏠 LÀNG CHÍNH (độ tin cậy: {confidence:.4f})")
            elif location == "night":
                self.adb_log(f"📍 Vị trí hiện tại: 🌙 LÀNG ĐÊM (độ tin cậy: {confidence:.4f})")
            else:
                self.adb_log(f"📍 Vị trí hiện tại: ❓ KHÔNG XÁC ĐỊNH (độ tin cậy: {confidence:.4f})")
                
        except Exception as e:
            self.adb_log(f"❌ Lỗi: {e}")
    
    def scan_devices_display(self):
        """Quét thiết bị"""
        try:
            for item in self.device_tree.get_children():
                self.device_tree.delete(item)
            
            scanner = ADBScanner()
            devices = scanner.scan_devices()
            
            if not devices:
                self.adb_log("Không tìm thấy thiết bị nào!")
                return
            
            for device in devices:
                status_text = device['status']
                if status_text == 'device':
                    status_text = '🟢 Online'
                elif status_text == 'offline':
                    status_text = '🔴 Offline'
                elif status_text == 'unauthorized':
                    status_text = '⚠️ Unauthorized'
                
                type_text = "📱 Emulator" if device.get('is_emulator') else "📲 Physical"
                
                self.device_tree.insert("", "end", values=(
                    device['id'],
                    status_text,
                    device.get('model', 'Unknown'),
                    device.get('android_version', 'Unknown'),
                    type_text
                ))
            
            self.adb_log(f"Đã tìm thấy {len(devices)} thiết bị")
            
        except Exception as e:
            self.adb_log(f"Lỗi: {e}")
    
    def restart_adb(self):
        """Khởi động lại ADB"""
        try:
            self.adb_log("Đang khởi động lại ADB server...")
            scanner = ADBScanner()
            scanner.restart_adb_server()
            self.adb_log("✅ ADB server đã khởi động lại!")
            self.scan_devices_display()
        except Exception as e:
            self.adb_log(f"❌ Lỗi: {e}")
    
    def adb_log(self, message):
        self.adb_log_text.insert("end", f"{message}\n")
        self.adb_log_text.see("end")
    
    def log_message(self, message):
        self.log_text.insert("end", f"{message}\n")
        self.log_text.see("end")
    
    def update_stats(self, stats):
        """Cập nhật thống kê từ FarmManager"""
        if isinstance(stats, dict):
            self.stats_label.config(
                text=f"Tổng: {stats['total']} | ✅ Thành công: {stats['success']} | ❌ Thất bại: {stats['fail']} | 🔄 Chuyển làng: {stats['switches']}"
            )
    
    def start_farming(self):
        """Bắt đầu farm"""
        # Tìm thiết bị
        scanner = ADBScanner()
        devices = scanner.get_online_devices()
        
        if not devices:
            messagebox.showerror("Lỗi", "Không tìm thấy thiết bị Android nào!\nVui lòng kiểm tra kết nối ADB.")
            return
        
        device_id = devices[0]['id']
        target = self.target_var.get()
        
        target_name = "LÀNG CHÍNH" if target == "main" else "LÀNG ĐÊM"
        
        self.log_message("=" * 50)
        self.log_message(f"🚀 BẮT ĐẦU FARM {target_name}")
        self.log_message(f"📱 Device: {device_id}")
        
        config = self.detector.get_config()
        self.log_message(f"📁 Template: {config['template_path']}")
        self.log_message(f"🎯 Ngưỡng: {config['threshold']:.2f}")
        self.log_message("=" * 50)
        
        # Cập nhật UI
        self.is_farming = True
        self.start_button.config(state="disabled")
        self.stop_button.config(state="normal")
        self.status_label.config(text="🟡 Trạng thái: Đang farm...", fg="orange")
        
        # Bắt đầu farm bằng FarmManager
        self.farm_manager.start_farming(
            target_location=target,
            device_id=device_id,
            switch_x=500,
            switch_y=500,
            wait_time=3
        )
    
    def stop_farming(self):
        """Dừng farm"""
        self.is_farming = False
        self.farm_manager.stop_farming()
        
        self.start_button.config(state="normal")
        self.stop_button.config(state="disabled")
        self.status_label.config(text="🔴 Trạng thái: Đã dừng", fg="red")
        self.log_message("\n⏹ ĐÃ DỪNG FARM")
        self.log_message("=" * 50)


if __name__ == "__main__":
    app = TabbedApp()
    app.mainloop()