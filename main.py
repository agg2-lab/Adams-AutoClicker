import json
import random
import threading
import time
from pathlib import Path
import tkinter as tk
from tkinter import ttk

from pynput import keyboard
from pynput.mouse import Button, Controller


APP_NAME = "Adam's AutoClicker"
SETTINGS_PATH = Path(__file__).with_name("settings.json")
HOTKEY_OPTIONS = [f"F{i}" for i in range(1, 13)]
CLICK_TYPES = ["left", "right", "middle"]


def clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def weighted_delta() -> int:
    # Slight bias toward zero while still allowing +/- 1-2 variability.
    return random.choice([-2, -1, 0, 0, 0, 1, 2])


class AutoClickerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_NAME)
        self.root.resizable(False, False)
        self.set_window_icon()

        self.mouse = Controller()
        self.app_stop_event = threading.Event()
        self.running_event = threading.Event()
        self.last_hotkey_toggle = 0.0
        self.hotkey_debounce_seconds = 0.25
        self.status_text_var = tk.StringVar(value="STOPPED")
        self.info_text_var = tk.StringVar(value="Ready")
        self.jitter_ceiling_var = tk.StringVar(value="max 30")

        settings = self.load_settings()
        self.cps_var = tk.IntVar(value=settings["cps"])
        self.click_type_var = tk.StringVar(value=settings["click_type"])
        self.hotkey_var = tk.StringVar(value=settings["hotkey"])
        self.jitter_enabled_var = tk.BooleanVar(value=settings["jitter_enabled"])
        self.jitter_percent_var = tk.IntVar(value=settings["jitter_percent"])

        self.hotkey_key = self.parse_hotkey(self.hotkey_var.get())

        self.build_ui()
        self.bind_ui_events()
        self.update_status(False)

        self.click_thread = threading.Thread(target=self.click_loop, daemon=True)
        self.click_thread.start()

        self.key_listener = keyboard.Listener(on_press=self.on_key_press)
        self.key_listener.start()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def build_ui(self) -> None:
        frame = ttk.Frame(self.root, padding=12)
        frame.grid(row=0, column=0, sticky="nsew")

        ttk.Label(frame, text="Clicks per second (1-30):").grid(row=0, column=0, sticky="w")
        cps_spin = ttk.Spinbox(
            frame,
            from_=1,
            to=30,
            increment=1,
            textvariable=self.cps_var,
            width=8,
        )
        cps_spin.grid(row=0, column=1, sticky="w", padx=(8, 0))

        ttk.Label(frame, text="Click type:").grid(row=1, column=0, sticky="w", pady=(8, 0))
        click_type_combo = ttk.Combobox(
            frame,
            textvariable=self.click_type_var,
            values=CLICK_TYPES,
            state="readonly",
            width=10,
        )
        click_type_combo.grid(row=1, column=1, sticky="w", padx=(8, 0), pady=(8, 0))

        ttk.Label(frame, text="Toggle hotkey:").grid(row=2, column=0, sticky="w", pady=(8, 0))
        hotkey_combo = ttk.Combobox(
            frame,
            textvariable=self.hotkey_var,
            values=HOTKEY_OPTIONS,
            state="readonly",
            width=10,
        )
        hotkey_combo.grid(row=2, column=1, sticky="w", padx=(8, 0), pady=(8, 0))

        jitter_check = ttk.Checkbutton(
            frame,
            text="Enable Interval Jitter",
            variable=self.jitter_enabled_var,
        )
        jitter_check.grid(row=3, column=0, sticky="w", pady=(8, 0))

        jitter_value_row = ttk.Frame(frame)
        jitter_value_row.grid(row=3, column=1, sticky="e", pady=(8, 0))
        jitter_spin = ttk.Spinbox(
            jitter_value_row,
            from_=0,
            to=30,
            increment=1,
            textvariable=self.jitter_percent_var,
            width=6,
        )
        jitter_spin.grid(row=0, column=0, sticky="e")
        ttk.Label(jitter_value_row, text="%").grid(row=0, column=1, sticky="w", padx=(4, 0))
        ttk.Label(frame, textvariable=self.jitter_ceiling_var, foreground="#666666").grid(
            row=4, column=1, sticky="e", pady=(2, 0)
        )

        status_row = ttk.Frame(frame)
        status_row.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(12, 0))

        ttk.Label(status_row, text="Status:").grid(row=0, column=0, sticky="w")
        self.status_label = ttk.Label(status_row, textvariable=self.status_text_var)
        self.status_label.grid(row=0, column=1, sticky="w", padx=(6, 0))

        info_label = ttk.Label(frame, textvariable=self.info_text_var, foreground="#666666")
        info_label.grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))

        self.toggle_button = ttk.Button(frame, text="Start", command=self.toggle_running)
        self.toggle_button.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(12, 0))

    def set_window_icon(self) -> None:
        icon_candidates = [
            Path(__file__).with_name("app_icon.ico"),
            Path(__file__).with_name("app_icon.png"),
        ]
        for icon_path in icon_candidates:
            if not icon_path.exists():
                continue
            try:
                self.root.iconbitmap(default=str(icon_path))
                return
            except Exception:
                continue

    def bind_ui_events(self) -> None:
        self.cps_var.trace_add("write", lambda *_: self.on_settings_changed())
        self.click_type_var.trace_add("write", lambda *_: self.on_settings_changed())
        self.hotkey_var.trace_add("write", lambda *_: self.on_hotkey_changed())
        self.jitter_enabled_var.trace_add("write", lambda *_: self.on_settings_changed())
        self.jitter_percent_var.trace_add("write", lambda *_: self.on_settings_changed())

    def on_settings_changed(self) -> None:
        self.sanitize_ui_values()
        self.save_settings()

    def on_hotkey_changed(self) -> None:
        selected = self.hotkey_var.get().strip().upper()
        parsed = self.parse_hotkey(selected)
        if parsed is None:
            self.info_text_var.set("Invalid hotkey selection.")
            return
        self.hotkey_key = parsed
        self.info_text_var.set(f"Hotkey set to {selected}")
        self.save_settings()

    def sanitize_ui_values(self) -> None:
        self.cps_var.set(clamp(self.cps_var.get(), 1, 30))
        jitter_ceiling = self.get_jitter_ceiling(self.cps_var.get())
        if self.jitter_enabled_var.get():
            self.jitter_percent_var.set(clamp(self.jitter_percent_var.get(), 0, jitter_ceiling))
        else:
            self.jitter_percent_var.set(clamp(self.jitter_percent_var.get(), 0, 30))
        self.jitter_ceiling_var.set(f"max {jitter_ceiling}%")
        click_type = self.click_type_var.get().strip().lower()
        if click_type not in CLICK_TYPES:
            self.click_type_var.set("left")

    def get_jitter_ceiling(self, cps: int) -> int:
        # Higher CPS gets a tighter jitter cap to avoid extreme interval swings.
        return clamp(35 - cps, 5, 30)

    def parse_hotkey(self, hotkey_value: str):
        value = hotkey_value.strip().lower()
        if value.startswith("f") and value[1:].isdigit():
            num = int(value[1:])
            if 1 <= num <= 12:
                return getattr(keyboard.Key, f"f{num}")
        return None

    def on_key_press(self, key) -> None:
        if self.hotkey_key is None or key != self.hotkey_key:
            return

        now = time.monotonic()
        if now - self.last_hotkey_toggle < self.hotkey_debounce_seconds:
            return
        self.last_hotkey_toggle = now
        self.root.after(0, self.toggle_running)

    def get_button(self) -> Button:
        click_type = self.click_type_var.get().strip().lower()
        if click_type == "right":
            return Button.right
        if click_type == "middle":
            return Button.middle
        return Button.left

    def toggle_running(self) -> None:
        is_running = self.running_event.is_set()
        if is_running:
            self.running_event.clear()
            self.update_status(False)
            self.info_text_var.set("Stopped")
        else:
            self.running_event.set()
            self.update_status(True)
            self.info_text_var.set(f"Running (toggle with {self.hotkey_var.get().upper()})")

    def update_status(self, running: bool) -> None:
        self.status_text_var.set("RUNNING" if running else "STOPPED")
        self.toggle_button.configure(text="Stop" if running else "Start")

    def click_loop(self) -> None:
        while not self.app_stop_event.is_set():
            if not self.running_event.wait(timeout=0.1):
                continue

            second_start = time.monotonic()
            base_cps = clamp(self.cps_var.get(), 1, 30)
            effective_cps = clamp(base_cps + weighted_delta(), 1, 30)

            jitter_enabled = self.jitter_enabled_var.get()
            jitter_ceiling = self.get_jitter_ceiling(base_cps)
            jitter_limit = jitter_ceiling if jitter_enabled else 30
            jitter_ratio = clamp(self.jitter_percent_var.get(), 0, jitter_limit) / 100.0
            button = self.get_button()
            base_interval = 1.0 / effective_cps

            for _ in range(effective_cps):
                if self.app_stop_event.is_set() or not self.running_event.is_set():
                    break

                self.mouse.click(button, 1)

                interval = base_interval
                if jitter_enabled and jitter_ratio > 0:
                    interval *= 1.0 + random.uniform(-jitter_ratio, jitter_ratio)
                    interval = max(0.001, interval)

                second_deadline = second_start + 1.0
                remaining_this_second = second_deadline - time.monotonic()
                if remaining_this_second <= 0:
                    break
                time.sleep(min(interval, remaining_this_second))

            remaining = (second_start + 1.0) - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)

    def on_close(self) -> None:
        # Explicitly stop clicking before exiting.
        self.running_event.clear()
        self.app_stop_event.set()
        try:
            self.key_listener.stop()
        except Exception:
            pass
        self.save_settings()
        self.root.destroy()

    def load_settings(self) -> dict:
        defaults = {
            "cps": 10,
            "click_type": "left",
            "hotkey": "F6",
            "jitter_enabled": True,
            "jitter_percent": 12,
        }
        if not SETTINGS_PATH.exists():
            return defaults

        try:
            raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        except Exception:
            return defaults

        data = {
            "cps": clamp(int(raw.get("cps", defaults["cps"])), 1, 30),
            "click_type": str(raw.get("click_type", defaults["click_type"])).lower(),
            "hotkey": str(raw.get("hotkey", defaults["hotkey"])).upper(),
            "jitter_enabled": bool(raw.get("jitter_enabled", defaults["jitter_enabled"])),
            "jitter_percent": clamp(int(raw.get("jitter_percent", defaults["jitter_percent"])), 0, 30),
        }

        if data["click_type"] not in CLICK_TYPES:
            data["click_type"] = defaults["click_type"]
        if data["hotkey"] not in HOTKEY_OPTIONS:
            data["hotkey"] = defaults["hotkey"]

        return data

    def save_settings(self) -> None:
        data = {
            "cps": clamp(self.cps_var.get(), 1, 30),
            "click_type": self.click_type_var.get().strip().lower(),
            "hotkey": self.hotkey_var.get().strip().upper(),
            "jitter_enabled": bool(self.jitter_enabled_var.get()),
            "jitter_percent": clamp(self.jitter_percent_var.get(), 0, 30),
        }
        try:
            SETTINGS_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception:
            # Keep app usable even if config write fails.
            pass


def main() -> None:
    root = tk.Tk()
    app = AutoClickerApp(root)
    app.info_text_var.set(f"Press {app.hotkey_var.get().upper()} to Start/Stop")
    root.mainloop()


if __name__ == "__main__":
    main()
