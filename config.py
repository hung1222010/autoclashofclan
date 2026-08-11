from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent

ADB_PATH = os.environ.get("PYRAC_ADB_PATH", str(BASE_DIR / "adb" / "adb.exe"))
TEMPLATE_MAIN = os.environ.get("PYRAC_TEMPLATE_MAIN", str(BASE_DIR / "templates" / "elixir_icon.png"))
TEMPLATE_NIGHT = os.environ.get("PYRAC_TEMPLATE_NIGHT", str(BASE_DIR / "templates" / "elixir_icon_n.png"))
THRESHOLD = float(os.environ.get("PYRAC_THRESHOLD", "0.89"))
SWITCH_X = int(os.environ.get("PYRAC_SWITCH_X", "500"))
SWITCH_Y = int(os.environ.get("PYRAC_SWITCH_Y", "500"))
WAIT_AFTER_SWITCH = int(os.environ.get("PYRAC_WAIT_AFTER_SWITCH", "3"))
FARM_INTERVAL = int(os.environ.get("PYRAC_FARM_INTERVAL", "5"))
