#!/usr/bin/env python3
import os
import sys
import re
import json
import subprocess
import argparse
import time

# Check if tkinter is available
try:
    import tkinter as tk
    from tkinter import ttk
    from tkinter import messagebox
    TK_AVAILABLE = True
except ImportError:
    TK_AVAILABLE = False

# Configuration paths
CONFIG_DIR = os.path.expanduser("~/.config/screen-rotator")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

# Check for Wayland session
IS_WAYLAND = (os.environ.get("XDG_SESSION_TYPE") == "wayland" or "WAYLAND_DISPLAY" in os.environ)
HAS_KSCREEN_DOCTOR = False
if IS_WAYLAND:
    try:
        subprocess.run(["which", "kscreen-doctor"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        HAS_KSCREEN_DOCTOR = True
    except Exception:
        pass

# Rotation matrices for xinput Coordinate Transformation Matrix
MATRICES = {
    "normal": "1 0 0 0 1 0 0 0 1",
    "right": "0 1 0 -1 0 1 0 0 1",
    "inverted": "-1 0 1 0 -1 1 0 0 1",
    "left": "0 -1 1 1 0 0 0 0 1"
}

# Keywords to auto-detect touchscreen pointer devices (case-insensitive)
TOUCHSCREEN_KEYWORDS = [
    "touch", "wacom", "stylus", "pen", "elants", "elan", "goodix", "sis",
    "tablet", "maxtouch", "n-trig", "eeti", "atmel", "silead", "mssl",
    "focaltech", "ili210x", "chipone", "04f3", "ftsc", "fts", "eraser"
]

# Color palette for GUI (modern dark theme)
BG_COLOR = "#1e1e24"
FG_COLOR = "#ffffff"
BTN_COLOR = "#2d2d37"
BTN_ACTIVE_COLOR = "#3d3d4d"
ACCENT_COLOR = "#4a76a8"

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                config = json.load(f)
                # Normalize touchscreen names by stripping tree layout symbols
                if "touchscreens" in config and isinstance(config["touchscreens"], list):
                    config["touchscreens"] = [name.strip().lstrip(" ⎡|⎜⎣↳\t") for name in config["touchscreens"]]
                return config
        except Exception as e:
            print(f"Error loading config: {e}", file=sys.stderr)
    return {}

def save_config(config_data):
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(CONFIG_FILE, "w") as f:
            json.dump(config_data, f, indent=2)
    except Exception as e:
        print(f"Error saving config: {e}", file=sys.stderr)

def get_displays():
    """Extract active connected display names from xrandr or kscreen-doctor."""
    if IS_WAYLAND and HAS_KSCREEN_DOCTOR:
        try:
            output = subprocess.check_output(["kscreen-doctor", "-o"], text=True)
            output = re.sub(r'\x1b\[[0-9;]*[a-zA-Z]', '', output)
            displays = []
            for line in output.splitlines():
                if "Output:" in line:
                    parts = line.split()
                    if len(parts) >= 3:
                        displays.append(parts[2])
            if displays:
                return displays
        except Exception:
            pass

    # Fallback to xrandr
    try:
        output = subprocess.check_output(["xrandr"], text=True)
        displays = []
        for line in output.splitlines():
            if " connected" in line:
                words = line.split()
                if words:
                    displays.append(words[0])
        return displays
    except Exception as e:
        print(f"Error reading xrandr: {e}", file=sys.stderr)
        return []

def get_pointers():
    """Extract slave pointer devices from xinput list."""
    try:
        output = subprocess.check_output(["xinput", "list"], text=True)
        devices = []
        for line in output.splitlines():
            if "slave" in line and "pointer" in line:
                # Matches: Device Name (indent) id=XX [slave pointer (2)]
                match = re.search(r"id=(\d+)\s+\[slave\s+pointer", line)
                if match:
                    dev_id = match.group(1).strip()
                    # Extract everything to the left of "id=" and strip tree layout / whitespace
                    name_part = line.split("id=")[0]
                    name = name_part.strip().lstrip(" ⎡|⎜⎣↳\t")
                    devices.append({"name": name, "id": dev_id})
        return devices
    except Exception as e:
        print(f"Error reading xinput: {e}", file=sys.stderr)
        return []

def get_ids_by_names(names):
    """Dynamically resolve device IDs from names to handle IDs shifting across boots."""
    pointers = get_pointers()
    ids = []
    for name in names:
        for p in pointers:
            if p["name"] == name:
                ids.append(p["id"])
    return ids

def get_current_rotation_wayland(display):
    """Find the current rotation state from kscreen-doctor."""
    try:
        output = subprocess.check_output(["kscreen-doctor", "-o"], text=True)
        output = re.sub(r'\x1b\[[0-9;]*[a-zA-Z]', '', output)
        sections = output.split("Output: ")
        for sec in sections:
            lines = sec.splitlines()
            if not lines:
                continue
            first_line = lines[0]
            if display in first_line:
                for line in lines:
                    if "Rotation:" in line:
                        rot_val = line.split("Rotation:")[1].strip()
                        if rot_val == "1" or rot_val.lower() == "none" or rot_val.lower() == "normal":
                            return "normal"
                        elif rot_val == "2" or rot_val.lower() == "left":
                            return "left"
                        elif rot_val == "4" or rot_val.lower() == "inverted":
                            return "inverted"
                        elif rot_val == "8" or rot_val.lower() == "right":
                            return "right"
    except Exception:
        pass
    return "normal"

def get_current_rotation(display):
    """Find the current rotation state of the active display."""
    if IS_WAYLAND and HAS_KSCREEN_DOCTOR:
        return get_current_rotation_wayland(display)

    # Fallback to xrandr
    try:
        output = subprocess.check_output(["xrandr", "--query"], text=True)
        for line in output.splitlines():
            if line.startswith(display) and "connected" in line:
                # Strip out possible (normal left inverted right ...) list
                clean_line = re.sub(r"\(.*?\)", "", line)
                words = clean_line.split()
                for rot in ["right", "left", "inverted"]:
                    if rot in words:
                        return rot
                return "normal"
    except Exception:
        pass
    return "normal"

def get_current_scale(display):
    """Extract scale factor from xrandr --verbose for the active display."""
    try:
        output = subprocess.check_output(["xrandr", "--verbose"], text=True)
        lines = output.splitlines()
        in_display = False
        for i, line in enumerate(lines):
            if line.startswith(display) and "connected" in line:
                in_display = True
                continue
            if in_display:
                if "connected" in line and not line.startswith("   "):
                    break
                if "Transform:" in line:
                    parts = line.split("Transform:")
                    if len(parts) > 1 and parts[1].strip():
                        transform_line = parts[1].strip()
                    else:
                        transform_line = lines[i+1].strip()
                    scale_val = float(transform_line.split()[0])
                    if scale_val > 0.01:
                        return scale_val
    except Exception as e:
        print(f"Error getting scale: {e}", file=sys.stderr)
    return 1.0

def apply_rotation_wayland(display, rotation):
    """Rotate display via kscreen-doctor (Wayland/KDE). Touch orientation is handled by KWin."""
    rot_map = {
        "normal": "none",
        "right": "right",
        "inverted": "inverted",
        "left": "left"
    }
    rot_str = rot_map.get(rotation, "none")
    try:
        subprocess.run([
            "kscreen-doctor", f"output.{display}.rotation.{rot_str}"
        ], check=True)
        return True, f"Rotated display '{display}' to {rotation} via kscreen-doctor (Wayland)."
    except subprocess.CalledProcessError as e:
        return False, f"kscreen-doctor failed: {e}"

def apply_rotation(display, touchscreen_ids, rotation):
    """Apply display rotation and input coordinate transformations."""
    if rotation not in MATRICES:
        return False, f"Invalid rotation state: {rotation}"

    if IS_WAYLAND and HAS_KSCREEN_DOCTOR:
        return apply_rotation_wayland(display, rotation)

    # Get current scaling factor dynamically to prevent aspect ratio distortion
    scale_val = get_current_scale(display)
    scale_str = f"{scale_val}x{scale_val}"

    # 1. Rotate the display
    try:
        subprocess.run([
            "xrandr", "--output", display,
            "--rotate", rotation,
            "--scale", scale_str
        ], check=True)
    except subprocess.CalledProcessError as e:
        return False, f"xrandr display rotation failed: {e}"

    # 2. Rotate the touchscreen devices
    errors = []
    matrix = MATRICES[rotation]
    for ts_id in touchscreen_ids:
        try:
            # Set the coordinate transformation matrix property on the device
            subprocess.run([
                "xinput", "set-prop", str(ts_id),
                "Coordinate Transformation Matrix"
            ] + matrix.split(), check=True)
        except subprocess.CalledProcessError as e:
            errors.append(f"xinput failed for ID {ts_id}: {e}")

    if errors:
        return False, "; ".join(errors)
    return True, f"Rotated display '{display}' to {rotation}."

def rotate_next(display, touchscreen_ids):
    """Rotate to the next orientation clockwise."""
    current = get_current_rotation(display)
    rotations = ["normal", "right", "inverted", "left"]
    try:
        idx = rotations.index(current)
        next_rot = rotations[(idx + 1) % 4]
    except ValueError:
        next_rot = "normal"
    return apply_rotation(display, touchscreen_ids, next_rot)

def find_accelerometer():
    """Dynamically locate the accelerometer IIO device."""
    base_path = "/sys/bus/iio/devices"
    if not os.path.exists(base_path):
        return None
    for item in os.listdir(base_path):
        if not item.startswith("iio:device"):
            continue
        device_path = os.path.join(base_path, item)
        name_file = os.path.join(device_path, "name")
        if os.path.exists(name_file):
            try:
                with open(name_file, "r") as f:
                    name = f.read().strip()
                if "accel" in name:
                    return device_path
            except Exception:
                pass
    return None

def get_sensor_orientation(dev_path):
    """Read raw values, apply scale, and determine screen orientation based on gravity (m/s^2)."""
    try:
        with open(os.path.join(dev_path, "in_accel_x_raw"), "r") as fx:
            x_raw = int(fx.read().strip())
        with open(os.path.join(dev_path, "in_accel_y_raw"), "r") as fy:
            y_raw = int(fy.read().strip())
        
        # Read scale if available to convert raw to m/s^2 (typically 1G ≈ 9.8)
        scale = 1.0
        scale_file = os.path.join(dev_path, "in_accel_scale")
        if os.path.exists(scale_file):
            try:
                with open(scale_file, "r") as fs:
                    scale = float(fs.read().strip())
            except Exception:
                pass

        # Apply scaling
        x_val = x_raw * scale
        y_val = y_raw * scale

        # Threshold: if lying too flat, ignore readings to prevent noise-induced rotation loops.
        # A physical threshold of 2.5 m/s^2 (approx 0.25G) is equivalent to the 250000 threshold on VK164T (scale ~0.0000098).
        # We also check if we need to fallback to raw-like threshold if scale is 1.0 but values are huge (to preserve compatibility).
        threshold = 2.5
        if scale == 1.0 and (abs(x_val) > 10000 or abs(y_val) > 10000):
            # Scale is 1.0 but raw values are extremely large (legacy sensors without scale file or scale=1.0 with raw values)
            threshold = 250000.0

        if abs(x_val) < threshold and abs(y_val) < threshold:
            return None

        # VK164T Gravity Mapping (and most standard accelerators):
        # abs(y) > abs(x) => normal (if y < 0) or inverted (if y > 0)
        # abs(x) >= abs(y) => left (if x > 0) or right (if x < 0)
        if abs(y_val) > abs(x_val):
            return "normal" if y_val < 0 else "inverted"
        else:
            return "left" if x_val > 0 else "right"
    except Exception:
        return None


if TK_AVAILABLE:
    class ScreenRotatorApp:
        def __init__(self, root):
            self.root = root
            self.root.title("Screen Rotator")
            self.root.configure(bg=BG_COLOR)
            self.root.resizable(False, False)
            
            # Setup simple dark theme options
            self.root.option_add("*Font", "Helvetica 11")
            
            # Load configuration
            self.config = load_config()
            
            # Header
            header = tk.Label(root, text="Screen Rotator", font=("Helvetica", 16, "bold"), bg=BG_COLOR, fg=FG_COLOR)
            header.pack(pady=10)
            
            # Compass Grid Frame
            compass_frame = tk.Frame(root, bg=BG_COLOR)
            compass_frame.pack(pady=10, padx=20)
            
            btn_font = ("Helvetica", 11, "bold")
            
            # Up (Normal / 0°)
            self.btn_up = tk.Button(compass_frame, text="Normal\n(0°)", font=btn_font, width=10, height=2,
                                    bg=BTN_COLOR, fg=FG_COLOR, activebackground=BTN_ACTIVE_COLOR, activeforeground=FG_COLOR,
                                    command=lambda: self.rotate("normal"))
            self.btn_up.grid(row=0, column=1, padx=5, pady=5)
            
            # Left (Left / 270°)
            self.btn_left = tk.Button(compass_frame, text="Left\n(270°)", font=btn_font, width=10, height=2,
                                      bg=BTN_COLOR, fg=FG_COLOR, activebackground=BTN_ACTIVE_COLOR, activeforeground=FG_COLOR,
                                      command=lambda: self.rotate("left"))
            self.btn_left.grid(row=1, column=0, padx=5, pady=5)
            
            # Indicator in the center
            self.status_icon = tk.Label(compass_frame, text="▲", font=("Helvetica", 24), bg=BG_COLOR, fg=ACCENT_COLOR)
            self.status_icon.grid(row=1, column=1)
            
            # Right (Right / 90°)
            self.btn_right = tk.Button(compass_frame, text="Right\n(90°)", font=btn_font, width=10, height=2,
                                       bg=BTN_COLOR, fg=FG_COLOR, activebackground=BTN_ACTIVE_COLOR, activeforeground=FG_COLOR,
                                       command=lambda: self.rotate("right"))
            self.btn_right.grid(row=1, column=2, padx=5, pady=5)
            
            # Down (Inverted / 180°)
            self.btn_down = tk.Button(compass_frame, text="Inverted\n(180°)", font=btn_font, width=10, height=2,
                                      bg=BTN_COLOR, fg=FG_COLOR, activebackground=BTN_ACTIVE_COLOR, activeforeground=FG_COLOR,
                                      command=lambda: self.rotate("inverted"))
            self.btn_down.grid(row=2, column=1, padx=5, pady=5)
            
            # Auto Rotate Checkbutton
            self.auto_rotate_var = tk.BooleanVar(value=self.config.get("auto_rotate", False))
            self.auto_rotate_cb = tk.Checkbutton(
                root, text="Auto Rotate (自動回転)", variable=self.auto_rotate_var, font=("Helvetica", 10),
                bg=BG_COLOR, fg=FG_COLOR, selectcolor=BG_COLOR,
                activebackground=BG_COLOR, activeforeground=FG_COLOR,
                command=self.toggle_auto_rotate
            )
            self.auto_rotate_cb.pack(pady=5)

            # Settings Toggle Button
            self.settings_visible = False
            self.settings_btn = tk.Button(root, text="⚙ Settings", font=("Helvetica", 10), bg=BG_COLOR, fg=ACCENT_COLOR,
                                          bd=0, activebackground=BG_COLOR, activeforeground=FG_COLOR, cursor="hand2",
                                          command=self.toggle_settings)
            self.settings_btn.pack(pady=5)
            
            # Settings frame (hidden by default)
            self.settings_frame = tk.Frame(root, bg=BG_COLOR)
            
            # Display configuration
            tk.Label(self.settings_frame, text="Display Output:", bg=BG_COLOR, fg=FG_COLOR).grid(row=0, column=0, sticky="w", padx=10, pady=5)
            self.display_var = tk.StringVar()
            self.display_combo = ttk.Combobox(self.settings_frame, textvariable=self.display_var, state="readonly", width=22)
            self.display_combo.grid(row=0, column=1, padx=10, pady=5)
            
            # Touchscreen configuration
            tk.Label(self.settings_frame, text="Touchscreens:", bg=BG_COLOR, fg=FG_COLOR).grid(row=1, column=0, sticky="nw", padx=10, pady=5)
            self.ts_container = tk.Frame(self.settings_frame, bg=BG_COLOR)
            self.ts_container.grid(row=1, column=1, padx=10, pady=5, sticky="w")
            self.ts_checkbuttons = []
            
            # Refresh button inside settings
            refresh_btn = tk.Button(self.settings_frame, text="Refresh Devices", bg=BTN_COLOR, fg=FG_COLOR,
                                    activebackground=BTN_ACTIVE_COLOR, activeforeground=FG_COLOR, command=self.refresh_devices)
            refresh_btn.grid(row=2, column=0, columnspan=2, pady=10)
            
            # Status Bar
            self.status_var = tk.StringVar(value="Ready")
            self.status_bar = tk.Label(root, textvariable=self.status_var, font=("Helvetica", 9), bg="#141417", fg="#888888", anchor="w", padx=10)
            self.status_bar.pack(fill="x", side="bottom", ipady=3)
            
            # Initialize sensor tracking
            self.accel_dev_path = find_accelerometer()
            self.last_sensor_orientation = None
            self.sensor_stable_count = 0
            
            # Initialize lists and check current state
            self.refresh_devices()
            self.apply_config_selections()
            self.update_current_rotation_indicator()
            
            # Start auto rotate loop if enabled
            if self.auto_rotate_var.get() and self.accel_dev_path:
                self.btn_up.configure(state="disabled")
                self.btn_right.configure(state="disabled")
                self.btn_down.configure(state="disabled")
                self.btn_left.configure(state="disabled")
                self.root.after(1000, self.check_auto_rotate_loop)

        def toggle_settings(self):
            if self.settings_visible:
                self.settings_frame.pack_forget()
                self.settings_btn.configure(text="⚙ Settings")
            else:
                self.settings_frame.pack(fill="x", padx=10, pady=10)
                self.settings_btn.configure(text="▲ Hide Settings")
            self.settings_visible = not self.settings_visible

        def refresh_devices(self):
            # 1. Fetch displays
            displays = get_displays()
            self.display_combo['values'] = displays
            if displays:
                saved_display = self.config.get("display")
                if saved_display in displays:
                    self.display_var.set(saved_display)
                else:
                    self.display_var.set(displays[0])
            
            # 2. Fetch and build checkbuttons for pointer devices
            for item in self.ts_checkbuttons:
                item["cb"].destroy()
            self.ts_checkbuttons.clear()
            
            pointers = get_pointers()
            saved_ts = self.config.get("touchscreens", [])
            
            for dev in pointers:
                var = tk.BooleanVar()
                
                # Check if this pointer is in our config, or use heuristics on first run
                if dev["name"] in saved_ts:
                    var.set(True)
                elif not saved_ts:
                    name_lower = dev["name"].lower()
                    is_candidate = any(kw in name_lower for kw in TOUCHSCREEN_KEYWORDS) and "mouse" not in name_lower and "touchpad" not in name_lower
                    var.set(is_candidate)
                else:
                    var.set(False)
                
                cb = tk.Checkbutton(
                    self.ts_container,
                    text=dev["name"],
                    variable=var,
                    bg=BG_COLOR,
                    fg=FG_COLOR,
                    selectcolor=BG_COLOR,
                    activebackground=BTN_ACTIVE_COLOR,
                    activeforeground=FG_COLOR,
                    anchor="w"
                )
                cb.pack(fill="x", anchor="w")
                self.ts_checkbuttons.append({"device": dev, "var": var, "cb": cb})

        def apply_config_selections(self):
            # Select display output from config
            displays = get_displays()
            saved_display = self.config.get("display")
            if saved_display in displays:
                self.display_var.set(saved_display)
                
            # Select touchscreens from config
            saved_ts = self.config.get("touchscreens", [])
            if saved_ts:
                for item in self.ts_checkbuttons:
                    name = item["device"]["name"]
                    item["var"].set(name in saved_ts)

        def get_selected_touchscreens(self):
            return [item["device"]["name"] for item in self.ts_checkbuttons if item["var"].get()]

        def save_current_settings(self):
            self.config["display"] = self.display_var.get()
            self.config["touchscreens"] = self.get_selected_touchscreens()
            self.config["auto_rotate"] = self.auto_rotate_var.get()
            save_config(self.config)

        def toggle_auto_rotate(self):
            self.save_current_settings()
            if self.auto_rotate_var.get():
                if not self.accel_dev_path:
                    self.accel_dev_path = find_accelerometer()
                if not self.accel_dev_path:
                    self.status_var.set("Error: Accelerometer not found.")
                    self.auto_rotate_var.set(False)
                    self.save_current_settings()
                    messagebox.showerror("Error", "No accelerometer detected on this system.")
                    return
                
                # Disable manual buttons to prevent conflicts
                self.btn_up.configure(state="disabled")
                self.btn_right.configure(state="disabled")
                self.btn_down.configure(state="disabled")
                self.btn_left.configure(state="disabled")
                
                self.last_sensor_orientation = None
                self.sensor_stable_count = 0
                self.status_var.set("Auto Rotate: Enabled")
                self.check_auto_rotate_loop()
            else:
                # Enable manual buttons
                self.btn_up.configure(state="normal")
                self.btn_right.configure(state="normal")
                self.btn_down.configure(state="normal")
                self.btn_left.configure(state="normal")
                # Restore button highlighting
                self.update_current_rotation_indicator()
                self.status_var.set("Auto Rotate: Disabled")

        def check_auto_rotate_loop(self):
            if not self.auto_rotate_var.get() or not self.accel_dev_path:
                return
            orient = get_sensor_orientation(self.accel_dev_path)
            if orient:
                if orient != getattr(self, "last_sensor_orientation", None):
                    self.last_sensor_orientation = orient
                    self.sensor_stable_count = 0
                else:
                    self.sensor_stable_count = getattr(self, "sensor_stable_count", 0) + 1
                    if self.sensor_stable_count >= 2:
                        display = self.display_var.get()
                        if display:
                            current_rot = get_current_rotation(display)
                            if current_rot != orient:
                                ts_names = self.get_selected_touchscreens()
                                ts_ids = get_ids_by_names(ts_names)
                                success, msg = apply_rotation(display, ts_ids, orient)
                                self.status_var.set(msg)
                                if success:
                                    self.update_current_rotation_indicator(orient)
                                # Reset stability counter after rotation to prevent rapid re-triggering
                                self.sensor_stable_count = 0
            self.root.after(1000, self.check_auto_rotate_loop)

        def rotate(self, rotation):
            display = self.display_var.get()
            if not display:
                self.status_var.set("Error: No display selected.")
                return
                
            ts_names = self.get_selected_touchscreens()
            ts_ids = get_ids_by_names(ts_names)
            
            # Save settings automatically on rotation
            self.save_current_settings()
            
            success, msg = apply_rotation(display, ts_ids, rotation)
            self.status_var.set(msg)
            
            if success:
                self.update_current_rotation_indicator(rotation)
            else:
                messagebox.showerror("Error", f"Failed to rotate: {msg}")

        def update_current_rotation_indicator(self, rot=None):
            display = self.display_var.get()
            if not display:
                return
            if not rot:
                rot = get_current_rotation(display)
                
            symbols = {
                "normal": "▲",
                "right": "▶",
                "inverted": "▼",
                "left": "◀"
            }
            self.status_icon.configure(text=symbols.get(rot, "▲"))
            
            # Highlight active buttons
            self.btn_up.configure(bg=ACCENT_COLOR if rot == "normal" else BTN_COLOR)
            self.btn_right.configure(bg=ACCENT_COLOR if rot == "right" else BTN_COLOR)
            self.btn_down.configure(bg=ACCENT_COLOR if rot == "inverted" else BTN_COLOR)
            self.btn_left.configure(bg=ACCENT_COLOR if rot == "left" else BTN_COLOR)


def main():
    parser = argparse.ArgumentParser(description="X11 Display and Touchscreen Rotation Utility")
    parser.add_argument("--rotate", choices=["normal", "right", "inverted", "left", "next"], help="Rotate display and touch input")
    parser.add_argument("--list", action="store_true", help="List detected display outputs and pointer devices")
    parser.add_argument("--auto", action="store_true", help="Start background automatic screen rotation")
    parser.add_argument("--gui", action="store_true", help="Launch the graphical interface (default)")
    parser.add_argument("--test-sensor", action="store_true", help="Continuously output raw sensor values and estimated orientation for testing")
    args = parser.parse_args()

    # 1. Test Sensor Mode (does not require X11 DISPLAY)
    if args.test_sensor:
        accel_path = find_accelerometer()
        if not accel_path:
            print("Error: No accelerometer sensor detected.", file=sys.stderr)
            sys.exit(1)
        print(f"Detected accelerometer path: {accel_path}")
        try:
            with open(os.path.join(accel_path, "name"), "r") as f:
                print(f"Sensor Name: {f.read().strip()}")
        except Exception:
            pass
        
        # Read scale
        scale = 1.0
        scale_file = os.path.join(accel_path, "in_accel_scale")
        if os.path.exists(scale_file):
            try:
                with open(scale_file, "r") as f:
                    scale = float(f.read().strip())
            except Exception:
                pass
        print(f"Sensor Scale: {scale}")
        print("Starting real-time sensor monitor. Press Ctrl+C to stop.\n")
        print(f"{'Time':<19} | {'Raw (X, Y, Z)':<20} | {'Physical (X, Y, Z) m/s²':<28} | Estimated Orientation")
        print("-" * 80)
        try:
            while True:
                try:
                    with open(os.path.join(accel_path, "in_accel_x_raw"), "r") as fx:
                        x_raw = int(fx.read().strip())
                    with open(os.path.join(accel_path, "in_accel_y_raw"), "r") as fy:
                        y_raw = int(fy.read().strip())
                    with open(os.path.join(accel_path, "in_accel_z_raw"), "r") as fz:
                        z_raw = int(fz.read().strip())
                except Exception as e:
                    print(f"Error reading sensor: {e}", file=sys.stderr)
                    time.sleep(1)
                    continue
                
                x_phys = x_raw * scale
                y_phys = y_raw * scale
                z_phys = z_raw * scale
                
                orient = get_sensor_orientation(accel_path)
                orient_str = orient if orient else "None (too flat)"
                
                raw_str = f"{x_raw}, {y_raw}, {z_raw}"
                phys_str = f"{x_phys:+.3f}, {y_phys:+.3f}, {z_phys:+.3f}"
                t_str = time.strftime('%Y-%m-%d %H:%M:%S')
                print(f"{t_str} | {raw_str:<20} | {phys_str:<28} | {orient_str}")
                time.sleep(1)
        except KeyboardInterrupt:
            print("\nSensor monitoring stopped.")
            sys.exit(0)

    # 2. Ensure DISPLAY or WAYLAND_DISPLAY environment variable is present (for CLI and GUI)
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        print("Error: Neither X11 DISPLAY nor WAYLAND_DISPLAY is set. This utility must run inside a desktop session.", file=sys.stderr)
        sys.exit(1)

    # 2. List mode
    if args.list:
        print("=== Connected Displays ===")
        displays = get_displays()
        for d in displays:
            print(f"- {d}")
        print("\n=== Pointer Devices ===")
        pointers = get_pointers()
        for p in pointers:
            name_lower = p["name"].lower()
            is_ts = any(kw in name_lower for kw in TOUCHSCREEN_KEYWORDS) and "mouse" not in name_lower and "touchpad" not in name_lower
            ts_str = "[Touchscreen Candidate]" if is_ts else ""
            print(f"- {p['name']} (ID: {p['id']}) {ts_str}")
        sys.exit(0)

    # 3. CLI Auto mode
    if args.auto:
        accel_path = find_accelerometer()
        if not accel_path:
            print("Error: No accelerometer sensor detected.", file=sys.stderr)
            sys.exit(1)
            
        config = load_config()
        display = config.get("display")
        ts_names = config.get("touchscreens", [])

        # Auto-detect if config is empty
        if not display:
            displays = get_displays()
            if displays:
                display = displays[0]
                config["display"] = display
            else:
                print("Error: No displays detected via xrandr.", file=sys.stderr)
                sys.exit(1)

        if not ts_names:
            pointers = get_pointers()
            for p in pointers:
                name_lower = p["name"].lower()
                if any(kw in name_lower for kw in TOUCHSCREEN_KEYWORDS) and "mouse" not in name_lower and "touchpad" not in name_lower:
                    ts_names.append(p["name"])
            config["touchscreens"] = ts_names

        save_config(config)
        
        print(f"Starting automatic screen rotation for display '{display}'...")
        print("Sensor: accel_3d. Press Ctrl+C to exit.")
        
        last_orientation = None
        stable_count = 0
        try:
            while True:
                ts_ids = get_ids_by_names(ts_names)
                orient = get_sensor_orientation(accel_path)
                if orient:
                    if orient != last_orientation:
                        last_orientation = orient
                        stable_count = 0
                    else:
                        stable_count += 1
                        if stable_count >= 2:
                            current_rot = get_current_rotation(display)
                            if current_rot != orient:
                                success, msg = apply_rotation(display, ts_ids, orient)
                                print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}")
                                # Reset stability to prevent rapid repeated triggers
                                stable_count = 0
                time.sleep(1)
        except KeyboardInterrupt:
            print("\nAutomatic screen rotation stopped.")
            sys.exit(0)

    # 4. CLI Rotation mode
    if args.rotate:
        config = load_config()
        display = config.get("display")
        ts_names = config.get("touchscreens", [])

        # Auto-detect if config is empty
        if not display:
            displays = get_displays()
            if displays:
                display = displays[0]
                config["display"] = display
            else:
                print("Error: No displays detected via xrandr.", file=sys.stderr)
                sys.exit(1)

        if not ts_names:
            pointers = get_pointers()
            for p in pointers:
                name_lower = p["name"].lower()
                if any(kw in name_lower for kw in TOUCHSCREEN_KEYWORDS) and "mouse" not in name_lower and "touchpad" not in name_lower:
                    ts_names.append(p["name"])
            config["touchscreens"] = ts_names

        save_config(config)
        ts_ids = get_ids_by_names(ts_names)
        if args.rotate == "next":
            success, msg = rotate_next(display, ts_ids)
        else:
            success, msg = apply_rotation(display, ts_ids, args.rotate)

        if success:
            print(msg)
            sys.exit(0)
        else:
            print(f"Error: {msg}", file=sys.stderr)
            sys.exit(1)

    # 5. GUI mode
    if not TK_AVAILABLE:
        print("Error: The 'tkinter' python module is not installed.", file=sys.stderr)
        print("Please install python3-tk (e.g., 'sudo apt install python3-tk') to run the GUI.", file=sys.stderr)
        print("Alternatively, you can run in CLI mode. E.g.:", file=sys.stderr)
        print("  python3 screen_rotator.py --rotate next", file=sys.stderr)
        sys.exit(1)

    root = tk.Tk()
    app = ScreenRotatorApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
