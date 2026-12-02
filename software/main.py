import csv
import math
import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
from collections import deque

from comunicacion import ComunicacionSerial


# ============================================================
# PALETA Y CONFIGURACIÓN
# ============================================================

BG = "#06111d"
PANEL = "#0b1a2a"
PANEL_2 = "#0e2236"
PANEL_3 = "#102a42"
BORDER = "#183b55"
TEXT = "#e8f2ff"
MUTED = "#8aa4be"
BLUE = "#13b9ff"
CYAN = "#16d9e8"
GREEN = "#19e58b"
ORANGE = "#ff8c38"
RED = "#ff4568"
YELLOW = "#ffbd35"
PURPLE = "#b86bff"
FONT = "Helvetica Neue" if sys.platform == "darwin" else "Segoe UI"

GAS_PROFILES = {
    "General": 1600,
    "Alcohol": 1400,
    "Acetona": 1350,
    "Gas": 1200,
    "Cigarro": 1500
}


class AirMonitorApp:

    def __init__(self, root):
        self.root = root
        self.root.title("Monitor Didáctico de Calidad del Aire | ESP32 · MQ-2")
        self.root.geometry("1160x640")
        self.root.minsize(960, 540)
        self.root.configure(bg=BG)

        self.serial = ComunicacionSerial()
        self.connected = False
        self.running = True
        self.serial_buffer = ""
        self._poll_job = None

        # Escala directa: 0 = aire limpio (BUENA), 4095 = gas máximo (MALA)
        self.mode = "AUTO"
        self.threshold = 1600
        self.target_gas = "General"

        self.gases = 0
        self.temperature = 0.0
        self.humidity = 0.0

        self.buzzer = 0
        self.led_green = 0
        self.led_red = 0
        self.fan = 0

        self.general_state = "ESPERANDO"
        self.last_update = "--:--:--"

        self.port = tk.StringVar()
        self.threshold_var = tk.IntVar(value=self.threshold)

        self.history = deque(maxlen=240)
        self.active_section = "Panel"

        # Estado de animaciones didácticas
        self.anim_tick = 0
        self.fan_angle = 0.0
        self._last_actuator_snapshot = None

        self.chart_canvases = {}
        self.chart_hover_x = {}
        self.profile_canvases = {}
        self.actuator_canvases = {}
        self.sensor_cards = {}
        self._gauge_geom = None

        self._configure_style()
        self._build_shell()
        self._show_section("Panel")

        self._poll_serial()
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    # ========================================================
    # UTILIDADES
    # ========================================================

    @staticmethod
    def _alive(widget):
        return widget is not None and widget.winfo_exists()

    @staticmethod
    def _adc_to_voltage(adc_val):
        return (max(0, min(4095, adc_val)) / 4095.0) * 3.3

    def _make_btn(self, parent, text, command, bg, fg=TEXT, hover_bg=None, font=(FONT, 9, "bold"),
                  padx=8, pady=4, anchor="center", border=BORDER):
        btn = tk.Label(
            parent,
            text=text,
            bg=bg,
            fg=fg,
            font=font,
            padx=padx,
            pady=pady,
            anchor=anchor,
            cursor="hand2",
            highlightbackground=border,
            highlightthickness=1,
            bd=0
        )
        btn._base_bg = bg
        btn._hover_bg = hover_bg or bg
        btn.bind("<Button-1>", lambda e: command())
        btn.bind("<Enter>", lambda e, w=btn: w.configure(bg=w._hover_bg))
        btn.bind("<Leave>", lambda e, w=btn: w.configure(bg=w._base_bg))
        return btn

    @staticmethod
    def _style_btn(btn, bg, fg, hover_bg=None, border=None):
        btn._base_bg = bg
        btn._hover_bg = hover_bg or bg
        cfg = {"bg": bg, "fg": fg}
        if border is not None:
            cfg["highlightbackground"] = border
        btn.configure(**cfg)

    def _configure_style(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure(
            "Dark.TCombobox",
            fieldbackground=PANEL_2,
            background=PANEL_2,
            foreground=TEXT,
            arrowcolor=CYAN,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER
        )
        style.map(
            "Dark.TCombobox",
            fieldbackground=[("readonly", PANEL_2)],
            foreground=[("readonly", TEXT)]
        )

        style.configure(
            "Treeview",
            background=PANEL,
            foreground=TEXT,
            fieldbackground=PANEL,
            rowheight=22,
            borderwidth=0,
            font=(FONT, 9)
        )
        style.configure(
            "Treeview.Heading",
            background=PANEL_3,
            foreground=CYAN,
            font=(FONT, 9, "bold"),
            relief="flat"
        )
        style.map(
            "Treeview",
            background=[("selected", "#12517a")],
            foreground=[("selected", "white")]
        )

    def _panel(self, parent, bg=PANEL, border=BORDER):
        return tk.Frame(parent, bg=bg, highlightbackground=border, highlightthickness=1, bd=0)

    def _label(self, parent, text, size=10, color=TEXT, weight="normal", **kwargs):
        return tk.Label(
            parent,
            text=text,
            bg=kwargs.pop("bg", parent.cget("bg")),
            fg=color,
            font=(FONT, size, weight),
            **kwargs
        )

    # ========================================================
    # ESTRUCTURA BASE CON CABECERA AMPLIADA
    # ========================================================

    def _build_shell(self):
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)

        topbar = tk.Frame(self.root, bg="#081725", height=58, highlightbackground=BORDER, highlightthickness=1)
        topbar.grid(row=0, column=0, sticky="ew")
        topbar.grid_propagate(False)
        topbar.grid_columnconfigure(2, weight=1)

        logo = tk.Canvas(topbar, width=38, height=38, bg="#081725", highlightthickness=0)
        logo.grid(row=0, column=0, padx=(10, 8), pady=10)
        logo.create_oval(2, 2, 36, 36, fill="#063c39", outline=GREEN, width=2.2)
        logo.create_oval(11, 10, 27, 28, fill=GREEN, outline="")

        self._label(topbar, "AIR MONITOR · ESP32", 14, TEXT, "bold").grid(row=0, column=1, sticky="w", padx=(0, 16))

        nav_bar = tk.Frame(topbar, bg="#081725")
        nav_bar.grid(row=0, column=2, sticky="w")

        self.nav_buttons = {}
        for name, symbol in [
            ("Panel", "◈"),
            ("Gráficas", "⌁"),
            ("Datos", "▤")
        ]:
            btn = self._make_btn(
                nav_bar,
                text=f"{symbol} {name}",
                command=lambda n=name: self._show_section(n),
                bg="#0a1f32",
                fg="#b7c9dc",
                hover_bg="#103453",
                font=(FONT, 11, "bold"),
                padx=18,
                pady=7,
                border="#153550"
            )
            btn.pack(side="left", padx=(0, 6))
            self.nav_buttons[name] = btn

        self.connection_badge = tk.Label(
            topbar, text="● OFF", bg="#102b35", fg=YELLOW, font=(FONT, 10, "bold"), padx=11, pady=5
        )
        self.connection_badge.grid(row=0, column=3, padx=6, pady=10)

        self.port_combo = ttk.Combobox(
            topbar,
            textvariable=self.port,
            values=self._available_ports(),
            width=22,
            state="normal",
            style="Dark.TCombobox",
            font=(FONT, 10)
        )
        self.port_combo.grid(row=0, column=4, padx=4, pady=10, ipady=3)
        if self.port_combo["values"]:
            self.port.set(self.port_combo["values"][0])

        self._make_btn(
            topbar, "↻", self._refresh_ports, "#102b35", CYAN, "#173d4b", (FONT, 11, "bold"), padx=11, pady=4
        ).grid(row=0, column=5, padx=(0, 6), pady=10)

        self.connect_button = self._make_btn(
            topbar, "Conectar", self._toggle_connection, "#075d91", "white", "#087dbb",
            (FONT, 10, "bold"), padx=16, pady=6, border=CYAN
        )
        self.connect_button.grid(row=0, column=6, padx=(0, 10), pady=10)

        self.content = tk.Frame(self.root, bg=BG)
        self.content.grid(row=1, column=0, sticky="nsew")
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

    def _available_ports(self):
        try:
            from serial.tools import list_ports
            return [p.device for p in list_ports.comports()]
        except Exception:
            return []

    def _refresh_ports(self):
        ports = self._available_ports()
        self.port_combo["values"] = ports
        if ports:
            self.port.set(ports[0])

    def _show_section(self, section):
        self.active_section = section

        for name, button in self.nav_buttons.items():
            if name == section:
                self._style_btn(button, bg="#0b4770", fg="#ffffff", hover_bg="#0d5788", border=CYAN)
            else:
                self._style_btn(button, bg="#0a1f32", fg="#b7c9dc", hover_bg="#103453", border="#153550")

        for child in self.content.winfo_children():
            child.destroy()

        self.chart_canvases.clear()
        self.chart_hover_x.clear()
        self.profile_canvases.clear()
        self.actuator_canvases.clear()
        self.sensor_cards.clear()
        self._gauge_geom = None
        self._last_actuator_snapshot = None

        if section == "Panel":
            self._build_home()
        elif section == "Gráficas":
            self._build_graphs_page()
        else:
            self._build_history_page()

    # ========================================================
    # DIBUJOS DIDÁCTICOS DE SUSTANCIAS (ESCALABLES Y GRANDES)
    # ========================================================

    def _draw_substance_icon(self, canvas, name, active):
        if not self._alive(canvas):
            return
        canvas.delete("all")
        w = max(canvas.winfo_width(), 90)
        h = max(canvas.winfo_height(), 90)
        cx = w / 2
        cy = h * 0.42
        s = min(w, h) / 62.0

        bg_col = "#0d3b5c" if active else "#0b1c2d"
        border_col = CYAN if active else BORDER
        canvas.configure(bg=bg_col, highlightbackground=border_col)

        if name == "General":
            canvas.create_oval(cx - 18 * s, cy - 7 * s, cx - 2 * s, cy + 9 * s, fill=CYAN, outline="")
            canvas.create_oval(cx - 9 * s, cy - 14 * s, cx + 11 * s, cy + 6 * s, fill="#7ceeff", outline="")
            canvas.create_oval(cx + 2 * s, cy - 7 * s, cx + 18 * s, cy + 9 * s, fill=CYAN, outline="")
            canvas.create_rectangle(cx - 11 * s, cy + 1 * s, cx + 11 * s, cy + 9 * s, fill=CYAN, outline="")

        elif name == "Alcohol":
            canvas.create_rectangle(cx - 5 * s, cy - 17 * s, cx + 5 * s, cy - 9 * s, fill="#9cc3e0", outline="")
            canvas.create_polygon(
                cx - 5 * s, cy - 9 * s, cx + 5 * s, cy - 9 * s,
                cx + 14 * s, cy + 12 * s, cx - 14 * s, cy + 12 * s,
                fill="#143a56", outline=BLUE, width=max(2, int(1.6 * s))
            )
            canvas.create_polygon(
                cx - 9 * s, cy + 1 * s, cx + 9 * s, cy + 1 * s,
                cx + 13 * s, cy + 11 * s, cx - 13 * s, cy + 11 * s,
                fill=BLUE, outline=""
            )
            canvas.create_oval(cx + 13 * s, cy - 12 * s, cx + 18 * s, cy - 6 * s, fill=CYAN, outline="")

        elif name == "Acetona":
            canvas.create_rectangle(
                cx - 10 * s, cy - 8 * s, cx + 10 * s, cy + 12 * s,
                fill="#2e1d47", outline=PURPLE, width=max(2, int(1.6 * s))
            )
            canvas.create_rectangle(cx - 5 * s, cy - 15 * s, cx + 5 * s, cy - 8 * s, fill=PURPLE, outline="")
            canvas.create_arc(
                cx - 9 * s, cy - 22 * s, cx - 2 * s, cy - 13 * s,
                start=0, extent=180, style="arc", outline="#d8a8ff", width=max(2, int(1.6 * s))
            )
            canvas.create_arc(
                cx + 2 * s, cy - 24 * s, cx + 9 * s, cy - 15 * s,
                start=0, extent=180, style="arc", outline="#d8a8ff", width=max(2, int(1.6 * s))
            )

        elif name == "Gas":
            canvas.create_rectangle(
                cx - 8 * s, cy - 2 * s, cx + 8 * s, cy + 14 * s,
                fill="#1f4968", outline=CYAN, width=max(2, int(1.6 * s))
            )
            canvas.create_rectangle(cx - 5 * s, cy - 6 * s, cx + 4 * s, cy - 2 * s, fill="#b0c7dc", outline="")
            canvas.create_polygon(
                cx, cy - 21 * s, cx + 7 * s, cy - 11 * s, cx, cy - 6 * s, cx - 7 * s, cy - 11 * s,
                fill=ORANGE, outline=""
            )
            canvas.create_oval(cx - 3 * s, cy - 15 * s, cx + 3 * s, cy - 7 * s, fill=CYAN, outline="")

        elif name == "Cigarro":
            canvas.create_rectangle(cx - 18 * s, cy + 2 * s, cx - 6 * s, cy + 8 * s, fill="#d99b52", outline="")
            canvas.create_rectangle(cx - 6 * s, cy + 2 * s, cx + 12 * s, cy + 8 * s, fill="#e8f2ff", outline="")
            canvas.create_rectangle(cx + 12 * s, cy + 2 * s, cx + 17 * s, cy + 8 * s, fill=RED, outline="")
            canvas.create_arc(
                cx + 10 * s, cy - 14 * s, cx + 19 * s, cy + 1 * s,
                start=270, extent=180, style="arc", outline=MUTED, width=max(2, int(1.6 * s))
            )
            canvas.create_arc(
                cx + 12 * s, cy - 22 * s, cx + 21 * s, cy - 10 * s,
                start=90, extent=180, style="arc", outline=MUTED, width=max(2, int(1.6 * s))
            )

        font_sz = max(9, min(13, int(9 * s)))
        canvas.create_text(
            cx, h - max(14, int(12 * s)),
            text=name.upper(),
            fill="#ffffff" if active else TEXT,
            font=(FONT, font_sz, "bold")
        )

    def _select_gas_profile(self, profile_name):
        if profile_name not in GAS_PROFILES:
            return

        self.target_gas = profile_name
        new_thresh = GAS_PROFILES[profile_name]
        self.threshold = new_thresh
        self.threshold_var.set(new_thresh)

        thresh_lbl = getattr(self, "threshold_value", None)
        if self._alive(thresh_lbl):
            thresh_lbl.configure(text=f"{self.threshold}")

        if "gases" in self.sensor_cards and self._alive(self.sensor_cards["gases"]["unit"]):
            volt = self._adc_to_voltage(self.gases)
            self.sensor_cards["gases"]["unit"].configure(text=f"{volt:.2f}V · {self.target_gas}")

        for name, c in self.profile_canvases.items():
            self._draw_substance_icon(c, name, name == self.target_gas)

        self._update_gauge_needle()

        if self.connected:
            self._send(f"THRESHOLD,{4095 - self.threshold}")

    # ========================================================
    # DIBUJOS DE ACTUADORES (BOCINA/EXTRACTOR ANIMADOS, LEDS FIJOS ENCENDIDOS)
    # ========================================================

    def _draw_actuator_icon(self, canvas, key, active):
        if not self._alive(canvas):
            return
        canvas.delete("all")
        w = max(canvas.winfo_width(), 100)
        h = max(canvas.winfo_height(), 120)
        cx = w / 2
        cy = h * 0.42
        s = min(w, h) / 68.0

        colors = {"buzzer": BLUE, "fan": CYAN, "green": GREEN, "red": RED}
        glow_colors = {"buzzer": "#0d3554", "fan": "#0b3d4a", "green": "#093e2c", "red": "#471425"}
        labels = {"buzzer": "BOCINA", "fan": "EXTRACTOR", "green": "LED VERDE", "red": "LED ROJO"}
        accent = colors[key]

        canvas.configure(
            bg=glow_colors[key] if active else "#0b1c2d",
            highlightbackground=accent if active else BORDER
        )

        phase = (self.anim_tick % 20) / 20.0

        if key == "buzzer":
            bx = cx - 4 * s if active else cx
            if active:
                for wave_i in range(3):
                    prog = (phase + wave_i / 3.0) % 1.0
                    rad = (6 + prog * 18) * s
                    w_col = CYAN if prog < 0.65 else BLUE
                    canvas.create_arc(
                        bx - 1 * s, cy - rad, bx + 6 * s + rad, cy + rad,
                        start=-50, extent=100, style="arc",
                        outline=w_col, width=max(2, int((2.8 - prog * 1.4) * s))
                    )
            canvas.create_rectangle(
                bx - 16 * s, cy - 7 * s, bx - 8 * s, cy + 7 * s,
                fill=accent if active else MUTED, outline=""
            )
            canvas.create_polygon(
                bx - 8 * s, cy - 7 * s, bx + 4 * s, cy - 16 * s, bx + 4 * s, cy + 16 * s, bx - 8 * s, cy + 7 * s,
                fill=accent if active else MUTED, outline=""
            )

        elif key == "fan":
            if active:
                ring_r = (21 + 2.5 * math.sin(phase * 2 * math.pi)) * s
                canvas.create_oval(
                    cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r,
                    outline=BLUE, width=max(1, int(1.5 * s)), dash=(4, 3)
                )
            canvas.create_oval(
                cx - 20 * s, cy - 20 * s, cx + 20 * s, cy + 20 * s,
                outline=accent if active else MUTED, width=max(2, int(2.2 * s))
            )
            for b in range(4):
                ang = math.radians(self.fan_angle + b * 90)
                ang_l = ang - 0.28
                ang_r = ang + 0.28
                tip_r = 16 * s
                mid_r = 10 * s
                canvas.create_polygon(
                    cx, cy,
                    cx + mid_r * math.cos(ang_l), cy + mid_r * math.sin(ang_l),
                    cx + tip_r * math.cos(ang), cy + tip_r * math.sin(ang),
                    cx + mid_r * math.cos(ang_r), cy + mid_r * math.sin(ang_r),
                    fill=accent if active else MUTED, outline=""
                )
            canvas.create_oval(
                cx - 5 * s, cy - 5 * s, cx + 5 * s, cy + 5 * s,
                fill=TEXT if active else MUTED, outline=""
            )

        elif key in ("green", "red"):
            if active:
                outer_glow = 23 * s
                inner_glow = 17.5 * s
                canvas.create_oval(
                    cx - outer_glow, cy - outer_glow, cx + outer_glow, cy + outer_glow,
                    outline=accent, width=max(1, int(1.5 * s))
                )
                canvas.create_oval(
                    cx - inner_glow, cy - inner_glow, cx + inner_glow, cy + inner_glow,
                    outline=TEXT, width=max(1, int(1.5 * s))
                )
            canvas.create_line(
                cx - 5 * s, cy + 10 * s, cx - 5 * s, cy + 20 * s,
                fill=MUTED, width=max(2, int(2.2 * s))
            )
            canvas.create_line(
                cx + 5 * s, cy + 10 * s, cx + 5 * s, cy + 20 * s,
                fill=MUTED, width=max(2, int(2.2 * s))
            )
            canvas.create_arc(
                cx - 12 * s, cy - 16 * s, cx + 12 * s, cy + 10 * s,
                start=0, extent=180, fill=accent if active else "#173147",
                outline=TEXT if active else accent, width=max(2, int(1.8 * s))
            )
            canvas.create_rectangle(
                cx - 13 * s, cy - 3 * s, cx + 13 * s, cy + 10 * s,
                fill=accent if active else "#173147",
                outline=TEXT if active else accent, width=max(2, int(1.8 * s))
            )
            if active:
                canvas.create_oval(
                    cx - 5 * s, cy - 9 * s, cx + 2 * s, cy - 2 * s,
                    fill=TEXT, outline=""
                )

        lbl_sz = max(9, min(13, int(9 * s)))
        st_sz = max(8, min(11, int(7.5 * s)))
        canvas.create_text(cx, h - max(24, int(20 * s)), text=labels[key], fill=TEXT, font=(FONT, lbl_sz, "bold"))
        canvas.create_text(
            cx, h - max(10, int(8 * s)),
            text="ENCENDIDO" if active else "APAGADO",
            fill=accent if active else MUTED,
            font=(FONT, st_sz, "bold")
        )

    # ========================================================
    # PANEL PRINCIPAL (CERO ESPACIOS VACÍOS)
    # ========================================================

    def _build_home(self):
        page = tk.Frame(self.content, bg=BG)
        page.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(1, weight=1)

        cards = tk.Frame(page, bg=BG)
        cards.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        for i in range(4):
            cards.grid_columnconfigure(i, weight=1, uniform="sensor")

        self.sensor_cards = {
            "gases": self._sensor_card(cards, 0, "MQ-2", "0", f"0.00V · {self.target_gas}", CYAN, "gases", 4095),
            "temp": self._sensor_card(cards, 1, "TEMP", "0.0", "°C", BLUE, "temp", 50),
            "hum": self._sensor_card(cards, 2, "HUM", "0.0", "%", PURPLE, "hum", 100),
            "state": self._sensor_card(cards, 3, "ESTADO", "ESPERANDO", "AUTO", GREEN, None, 1)
        }

        main_row = tk.Frame(page, bg=BG)
        main_row.grid(row=1, column=0, sticky="nsew")
        main_row.grid_columnconfigure(0, weight=5, uniform="col_split")
        main_row.grid_columnconfigure(1, weight=6, uniform="col_split")
        main_row.grid_rowconfigure(0, weight=1)

        # Columna Izquierda: Tacómetro centrado en medio
        gauge_panel = self._panel(main_row, "#081827")
        gauge_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 2))
        gauge_panel.grid_rowconfigure(1, weight=1)
        gauge_panel.grid_columnconfigure(0, weight=1)

        g_head = tk.Frame(gauge_panel, bg="#081827")
        g_head.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 0))
        self._label(g_head, "CALIDAD DEL AIRE", 10, MUTED, "bold").pack(side="left")
        self.gauge_badge_lbl = self._label(g_head, "SIN DATOS", 10, MUTED, "bold")
        self.gauge_badge_lbl.pack(side="right")

        self.gauge = tk.Canvas(gauge_panel, bg="#081827", highlightthickness=0)
        self.gauge.grid(row=1, column=0, sticky="nsew", padx=2, pady=2)
        self.gauge.bind("<Configure>", lambda e: self._draw_gauge())

        # Columna Derecha: Sustancias y Actuadores ocupando toda la altura
        control_panel = self._panel(main_row, "#081827")
        control_panel.grid(row=0, column=1, sticky="nsew", padx=(2, 0))
        self._build_controls(control_panel)

        self._update_dashboard()
        self._update_mode_buttons()

    def _sensor_card(self, parent, column, title, value, unit, accent, spark_key, max_val):
        card = self._panel(parent, "#0b1b2b")
        pad_l = 0 if column == 0 else 2
        pad_r = 0 if column == 3 else 2
        card.grid(row=0, column=column, sticky="nsew", padx=(pad_l, pad_r))
        card.configure(height=70)
        card.grid_propagate(False)

        top = tk.Frame(card, bg="#0b1b2b")
        top.pack(fill="x", padx=9, pady=(4, 0))
        self._label(top, title, 9, MUTED, "bold").pack(side="left")
        unit_label = self._label(top, unit, 9, accent, "bold")
        unit_label.pack(side="right")

        mid = tk.Frame(card, bg="#0b1b2b")
        mid.pack(fill="both", expand=True, padx=9, pady=(0, 1))
        value_label = self._label(mid, value, 17, TEXT, "bold")
        value_label.pack(side="left")

        spark = tk.Canvas(mid, height=22, bg="#0b1b2b", highlightthickness=0)
        spark.pack(side="right", fill="x", expand=True, padx=(8, 0))

        bar = tk.Canvas(card, height=4, bg="#172b3e", highlightthickness=0)
        bar.pack(fill="x", padx=9, pady=(0, 4))

        return {
            "value": value_label,
            "unit": unit_label,
            "spark": spark,
            "bar": bar,
            "accent": accent,
            "spark_key": spark_key,
            "max_val": max_val
        }

    def _update_sensor_card_visuals(self):
        if not self.sensor_cards:
            return

        vals = {"gases": self.gases, "temp": self.temperature, "hum": self.humidity}

        for key, card in self.sensor_cards.items():
            bar = card.get("bar")
            spark = card.get("spark")
            accent = card["accent"]
            s_key = card["spark_key"]
            max_v = card["max_val"]

            if self._alive(bar):
                bar.delete("all")
                bw = max(bar.winfo_width(), 140)
                if s_key in vals:
                    pct = min(max(vals[s_key] / max_v, 0.0), 1.0)
                    bar_color = RED if (s_key == "gases" and self.gases >= self.threshold) else accent
                    bar.create_rectangle(0, 0, bw * pct, 4, fill=bar_color, outline="")
                else:
                    st_col = GREEN if self.general_state == "NORMAL" else RED if self.general_state == "ALERTA" else YELLOW
                    bar.create_rectangle(0, 0, bw, 4, fill=st_col, outline="")

            if self._alive(spark) and s_key in vals and len(self.history) >= 2:
                spark.delete("all")
                sw = max(spark.winfo_width(), 80)
                sh = max(spark.winfo_height(), 20)
                recent = [float(r[s_key]) for r in list(self.history)[-35:]]
                pts = []
                n1 = len(recent) - 1
                for i, v in enumerate(recent):
                    x = (i / n1) * (sw - 4) + 2
                    norm = min(max(v / max_v, 0.0), 1.0)
                    y = sh - 2 - norm * (sh - 4)
                    pts.extend((x, y))
                spark.create_line(*pts, fill=accent, width=1.6)
                spark.create_oval(pts[-2] - 2.5, pts[-1] - 2.5, pts[-2] + 2.5, pts[-1] + 2.5, fill=TEXT, outline="")

    # ========================================================
    # TACÓMETRO CENTRADO EN MEDIO Y SIN ESPACIOS VACÍOS
    # ========================================================

    def _evaluate_air_quality(self):
        safe_thresh = max(self.threshold, 1)
        ratio = min(max(self.gases / safe_thresh, 0.0), 1.0)

        if not self.history:
            return ratio, "ESPERANDO", MUTED
        if ratio < 0.50:
            return ratio, "BUENA", GREEN
        if ratio < 0.80:
            return ratio, "MODERADA", YELLOW
        return ratio, "MALA", RED

    def _draw_gauge(self):
        gauge = getattr(self, "gauge", None)
        if not self._alive(gauge):
            return

        gauge.delete("all")

        w = max(gauge.winfo_width(), 280)
        h = max(gauge.winfo_height(), 200)

        cx = w / 2.0
        r = min(w * 0.42, h * 0.58)
        arc_width = max(18, int(r * 0.17))
        cy = (h / 2.0) + (r * 0.42)

        gauge.create_arc(
            cx - r, cy - r, cx + r, cy + r,
            start=0, extent=180, style="arc", outline="#13293d", width=arc_width
        )
        gauge.create_arc(
            cx - r, cy - r, cx + r, cy + r,
            start=90, extent=90, style="arc", outline=GREEN, width=arc_width
        )
        gauge.create_arc(
            cx - r, cy - r, cx + r, cy + r,
            start=36, extent=54, style="arc", outline=YELLOW, width=arc_width
        )
        gauge.create_arc(
            cx - r, cy - r, cx + r, cy + r,
            start=0, extent=36, style="arc", outline=RED, width=arc_width
        )

        for step in range(11):
            frac = step / 10.0
            ang = math.radians(180.0 - frac * 180.0)
            r_in = r - arc_width * 0.65
            r_out = r + arc_width * 0.65 if step in (0, 5, 8, 10) else r + arc_width * 0.35
            gauge.create_line(
                cx + r_in * math.cos(ang), cy - r_in * math.sin(ang),
                cx + r_out * math.cos(ang), cy - r_out * math.sin(ang),
                fill=BG, width=2
            )

        lbl_font = max(10, int(r * 0.065))
        gauge.create_text(cx - r, cy + 18, text="BUENA", fill=GREEN, font=(FONT, lbl_font, "bold"))
        gauge.create_text(cx, cy - r - arc_width * 1.15, text="MODERADA", fill=YELLOW, font=(FONT, lbl_font, "bold"))
        gauge.create_text(cx + r, cy + 18, text="MALA", fill=RED, font=(FONT, lbl_font, "bold"))

        needle_id = gauge.create_polygon(0, 0, 0, 0, 0, 0, 0, 0, fill=TEXT, outline="")
        pivot_outer = gauge.create_oval(cx - 12, cy - 12, cx + 12, cy + 12, fill="#102d45", outline=MUTED, width=2.5)
        pivot_inner = gauge.create_oval(cx - 5, cy - 5, cx + 5, cy + 5, fill=MUTED, outline="")
        status_id = gauge.create_text(
            cx, cy - r * 0.36, text="ESPERANDO", fill=MUTED,
            font=(FONT, max(18, int(r * 0.12)), "bold")
        )
        sub_id = gauge.create_text(
            cx, cy + 28, text="0%", fill=MUTED,
            font=(FONT, max(11, int(r * 0.075)), "bold")
        )

        self._gauge_geom = {
            "cx": cx,
            "cy": cy,
            "tip_len": r - arc_width * 0.30,
            "needle_id": needle_id,
            "pivot_outer": pivot_outer,
            "pivot_inner": pivot_inner,
            "status_id": status_id,
            "sub_id": sub_id
        }
        self._update_gauge_needle()

    def _update_gauge_needle(self):
        gauge = getattr(self, "gauge", None)
        if not self._alive(gauge):
            return
        if not self._gauge_geom:
            self._draw_gauge()
            return

        g = self._gauge_geom
        cx, cy, tip_len = g["cx"], g["cy"], g["tip_len"]
        ratio, quality_text, quality_color = self._evaluate_air_quality()

        needle_ang = math.radians(180.0 - ratio * 180.0)
        cos_a, sin_a = math.cos(needle_ang), math.sin(needle_ang)
        perp = needle_ang + math.pi / 2.0
        cos_p, sin_p = math.cos(perp), math.sin(perp)

        gauge.coords(
            g["needle_id"],
            cx + tip_len * cos_a, cy - tip_len * sin_a,
            cx + 6 * cos_p, cy - 6 * sin_p,
            cx - 12 * cos_a, cy + 12 * sin_a,
            cx - 6 * cos_p, cy + 6 * sin_p
        )
        gauge.itemconfig(g["pivot_outer"], outline=quality_color)
        gauge.itemconfig(g["pivot_inner"], fill=quality_color)
        gauge.itemconfig(g["status_id"], text=quality_text, fill=quality_color)
        gauge.itemconfig(g["sub_id"], text=f"{int(ratio * 100)}%")

        badge = getattr(self, "gauge_badge_lbl", None)
        if self._alive(badge):
            badge.configure(text=quality_text, fg=quality_color)

    # ========================================================
    # CONTROLES ILUSTRADOS (GRID EXPANDIBLE SIN ESPACIOS VACÍOS)
    # ========================================================

    def _build_controls(self, parent):
        self.profile_canvases.clear()
        self.actuator_canvases.clear()

        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(0, weight=0)
        parent.grid_rowconfigure(1, weight=3)
        parent.grid_rowconfigure(2, weight=0)
        parent.grid_rowconfigure(3, weight=4)

        modes = tk.Frame(parent, bg="#081827")
        modes.grid(row=0, column=0, sticky="ew", padx=5, pady=(5, 3))

        self.auto_btn = self._make_btn(
            modes, "▶ AUTO", lambda: self._set_mode("AUTO"),
            "#087c62", "white", "#0a9b75", (FONT, 10, "bold"), pady=6, border=GREEN
        )
        self.auto_btn.pack(side="left", expand=True, fill="x", padx=(0, 3))

        self.manual_btn = self._make_btn(
            modes, "✋ MANUAL", lambda: self._set_mode("MANUAL"),
            "#10273e", TEXT, "#183b5c", (FONT, 10, "bold"), pady=6, border=BORDER
        )
        self.manual_btn.pack(side="left", expand=True, fill="x", padx=(3, 0))

        prof_row = tk.Frame(parent, bg="#081827")
        prof_row.grid(row=1, column=0, sticky="nsew", padx=3, pady=2)
        prof_row.grid_rowconfigure(0, weight=1)

        for idx, name in enumerate(GAS_PROFILES.keys()):
            prof_row.grid_columnconfigure(idx, weight=1, uniform="sub_icon")
            c = tk.Canvas(
                prof_row, bg="#0b1c2d",
                highlightbackground=CYAN if name == self.target_gas else BORDER,
                highlightthickness=1, cursor="hand2"
            )
            c.grid(row=0, column=idx, sticky="nsew", padx=2)
            c.bind("<Configure>", lambda _e, cv=c, n=name: self._draw_substance_icon(cv, n, n == self.target_gas))
            c.bind("<Button-1>", lambda _e, n=name: self._select_gas_profile(n))
            self.profile_canvases[name] = c

        thresh_row = tk.Frame(parent, bg="#081827")
        thresh_row.grid(row=2, column=0, sticky="ew", padx=7, pady=3)
        self._label(thresh_row, "UMBRAL", 9, MUTED, "bold").pack(side="left")
        self.threshold_value = self._label(thresh_row, f"{self.threshold}", 10, CYAN, "bold")
        self.threshold_value.pack(side="right")

        self.threshold_scale = tk.Scale(
            thresh_row,
            from_=100,
            to=3500,
            orient="horizontal",
            variable=self.threshold_var,
            command=self._threshold_changed,
            bg="#081827",
            fg=CYAN,
            troughcolor="#1b344a",
            activebackground=GREEN,
            highlightthickness=0,
            bd=0,
            showvalue=False
        )
        self.threshold_scale.pack(side="left", fill="x", expand=True, padx=8)

        actuators = tk.Frame(parent, bg="#081827")
        actuators.grid(row=3, column=0, sticky="nsew", padx=3, pady=(2, 5))
        actuators.grid_rowconfigure(0, weight=1)

        for i, key in enumerate(["buzzer", "fan", "green", "red"]):
            actuators.grid_columnconfigure(i, weight=1, uniform="act_icon")

            c = tk.Canvas(
                actuators, bg="#0b1c2d",
                highlightbackground=BORDER, highlightthickness=1, cursor="hand2"
            )
            c.grid(row=0, column=i, sticky="nsew", padx=2)
            c.bind("<Configure>", lambda _e, cv=c, k=key: self._draw_actuator_icon(cv, k, self._get_actuator_state(k)))
            c.bind("<Button-1>", lambda _e, k=key: self._toggle_actuator(k))
            self.actuator_canvases[key] = c

    def _get_actuator_state(self, key):
        return {
            "buzzer": self.buzzer,
            "fan": self.fan,
            "green": self.led_green,
            "red": self.led_red
        }.get(key, 0)

    # ========================================================
    # PÁGINA DE GRÁFICAS COMPLETAS
    # ========================================================

    def _build_graphs_page(self):
        page = tk.Frame(self.content, bg=BG)
        page.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(1, weight=1)
        page.grid_rowconfigure(2, weight=1)

        header = tk.Frame(page, bg=BG)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        self._label(header, "GRÁFICAS EN VIVO", 11, TEXT, "bold").pack(side="left")

        self._make_btn(
            header, "Limpiar", self._clear_history, "#10273e", CYAN, "#173857",
            (FONT, 8, "bold"), padx=9, pady=2, border=BORDER
        ).pack(side="right")

        self.chart_canvases.clear()
        self.chart_hover_x.clear()

        p_gas = self._panel(page, "#0a1928")
        p_gas.grid(row=1, column=0, sticky="nsew", pady=(0, 5))
        self._label(p_gas, "● MQ-2 (ADC)", 8, YELLOW, "bold").pack(anchor="w", padx=8, pady=(3, 0))
        c_gas = tk.Canvas(p_gas, bg="#0a1928", highlightthickness=0, cursor="crosshair")
        c_gas.pack(fill="both", expand=True, padx=4, pady=3)
        self.chart_canvases["gases"] = c_gas
        c_gas.bind("<Configure>", lambda e: self._draw_chart(e.widget, "gases", YELLOW, "ADC"))
        c_gas.bind("<Motion>", lambda e: self._on_chart_hover("gases", e.x, YELLOW, "ADC"))
        c_gas.bind("<Leave>", lambda e: self._on_chart_leave("gases", YELLOW, "ADC"))

        bottom = tk.Frame(page, bg=BG)
        bottom.grid(row=2, column=0, sticky="nsew")
        bottom.grid_columnconfigure(0, weight=1, uniform="g2")
        bottom.grid_columnconfigure(1, weight=1, uniform="g2")
        bottom.grid_rowconfigure(0, weight=1)

        for idx, (key, title, color, unit) in enumerate([
            ("temp", "● TEMPERATURA (°C)", BLUE, "°C"),
            ("hum", "● HUMEDAD (%)", PURPLE, "%")
        ]):
            panel = self._panel(bottom, "#0a1928")
            panel.grid(row=0, column=idx, sticky="nsew", padx=(0 if idx == 0 else 3, 3 if idx == 0 else 0))
            self._label(panel, title, 8, color, "bold").pack(anchor="w", padx=8, pady=(3, 0))
            canvas = tk.Canvas(panel, bg="#0a1928", highlightthickness=0, cursor="crosshair")
            canvas.pack(fill="both", expand=True, padx=4, pady=3)
            self.chart_canvases[key] = canvas
            canvas.bind("<Configure>", lambda event, k=key, col=color, u=unit: self._draw_chart(event.widget, k, col, u))
            canvas.bind("<Motion>", lambda event, k=key, col=color, u=unit: self._on_chart_hover(k, event.x, col, u))
            canvas.bind("<Leave>", lambda event, k=key, col=color, u=unit: self._on_chart_leave(k, col, u))

    def _on_chart_hover(self, key, x, color, unit):
        self.chart_hover_x[key] = x
        canvas = self.chart_canvases.get(key)
        if self._alive(canvas):
            self._draw_chart(canvas, key, color, unit)

    def _on_chart_leave(self, key, color, unit):
        self.chart_hover_x.pop(key, None)
        canvas = self.chart_canvases.get(key)
        if self._alive(canvas):
            self._draw_chart(canvas, key, color, unit)

    def _clear_history(self):
        self.history.clear()
        self._refresh_visible_data()
        self._update_dashboard()

    def _draw_chart(self, canvas, key, color, unit):
        if not self._alive(canvas):
            return

        canvas.delete("all")
        w = max(canvas.winfo_width(), 220)
        h = max(canvas.winfo_height(), 120)

        left, right, top, bottom = 42, w - 12, 18, h - 20
        ranges = {"gases": (0, 4095), "temp": (0, 50), "hum": (0, 100)}
        minimum, maximum = ranges[key]

        for i in range(5):
            val = maximum - ((maximum - minimum) * i / 4)
            y = top + ((bottom - top) * i / 4)
            canvas.create_line(left, y, right, y, fill="#1b344a", width=1)
            canvas.create_text(left - 5, y, text=f"{val:.0f}", anchor="e", fill=MUTED, font=(FONT, 7))

        if key == "gases" and minimum <= self.threshold <= maximum:
            ty = bottom - ((self.threshold - minimum) / (maximum - minimum)) * (bottom - top)
            canvas.create_line(left, ty, right, ty, fill=RED, width=1, dash=(4, 3))

        canvas.create_line(left, top, left, bottom, fill=BORDER)
        canvas.create_line(left, bottom, right, bottom, fill=BORDER)

        rows = list(self.history)
        values = [float(row[key]) for row in rows]
        if len(values) < 2:
            return

        values = [min(max(v, minimum), maximum) for v in values]
        v_min, v_max = min(values), max(values)
        v_avg = sum(values) / len(values)

        points = []
        coords_list = []
        n_minus_1 = len(values) - 1
        span_x = right - left
        span_y = bottom - top
        span_val = maximum - minimum

        for i, val in enumerate(values):
            x = left + (i * span_x / n_minus_1)
            y = bottom - ((val - minimum) / span_val) * span_y
            points.extend((x, y))
            coords_list.append((x, y, val, rows[i]["time"]))

        fill_tint = "#1b2836" if key == "gases" else "#0f2940"
        canvas.create_polygon(*([left, bottom] + points + [right, bottom]), fill=fill_tint, outline="")
        canvas.create_line(*points, fill=color, width=2)

        lx, ly = points[-2], points[-1]
        canvas.create_oval(lx - 3.5, ly - 3.5, lx + 3.5, ly + 3.5, fill=color, outline=TEXT)

        stats_txt = f"Mín {v_min:.1f}  ·  Prom {v_avg:.1f}  ·  Máx {v_max:.1f}  ·  {values[-1]:.1f} {unit}"
        canvas.create_text(right, top - 9, text=stats_txt, anchor="e", fill=color, font=(FONT, 8, "bold"))

        hx = self.chart_hover_x.get(key)
        if hx is not None and left <= hx <= right:
            idx = max(0, min(n_minus_1, int(round(((hx - left) / span_x) * n_minus_1))))
            sx, sy, sval, stime = coords_list[idx]

            canvas.create_line(sx, top, sx, bottom, fill=CYAN, width=1, dash=(2, 2))
            canvas.create_oval(sx - 4.5, sy - 4.5, sx + 4.5, sy + 4.5, fill=CYAN, outline=TEXT, width=1.5)

            tx = min(max(sx, left + 52), right - 52)
            ty = max(sy - 14, top + 9)
            canvas.create_rectangle(tx - 50, ty - 8, tx + 50, ty + 8, fill="#081725", outline=CYAN)
            canvas.create_text(tx, ty, text=f"{stime} · {sval:.1f} {unit}", fill=TEXT, font=(FONT, 8, "bold"))

        canvas.create_text(left, bottom + 10, text=rows[0]["time"], anchor="w", fill=MUTED, font=(FONT, 7))
        canvas.create_text(right, bottom + 10, text=rows[-1]["time"], anchor="e", fill=MUTED, font=(FONT, 7))

    # ========================================================
    # TABLA DE DATOS Y EXPORTACIÓN CSV
    # ========================================================

    def _build_history_page(self):
        page = tk.Frame(self.content, bg=BG)
        page.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(1, weight=1)

        top = tk.Frame(page, bg=BG)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        self._label(top, "REGISTRO DE MUESTRAS", 11, TEXT, "bold").pack(side="left")

        self._make_btn(
            top, "Exportar CSV", self._export_csv, "#075d91", "white", "#087dbb",
            (FONT, 8, "bold"), padx=10, pady=3, border=CYAN
        ).pack(side="right")

        table_panel = self._panel(page, PANEL)
        table_panel.grid(row=1, column=0, sticky="nsew")
        table_panel.grid_rowconfigure(0, weight=1)
        table_panel.grid_columnconfigure(0, weight=1)

        self.history_tree = ttk.Treeview(
            table_panel,
            columns=("hora", "gases", "temp", "hum", "mode", "state"),
            show="headings"
        )
        for col, title, width in [
            ("hora", "Hora", 110),
            ("gases", "MQ-2", 110),
            ("temp", "Temp °C", 110),
            ("hum", "Hum %", 110),
            ("mode", "Modo", 100),
            ("state", "Estado", 110)
        ]:
            self.history_tree.heading(col, text=title)
            self.history_tree.column(col, width=width, anchor="center")

        self.history_tree.grid(row=0, column=0, sticky="nsew")
        self._refresh_history_tree()

    def _refresh_history_tree(self):
        history_tree = getattr(self, "history_tree", None)
        if not self._alive(history_tree):
            return
        history_tree.delete(*history_tree.get_children())
        for row in list(self.history)[::-1]:
            history_tree.insert("", "end", values=(
                row["time"], row["gases"], f'{row["temp"]:.1f}',
                f'{row["hum"]:.1f}', row.get("mode", self.mode), row["state"]
            ))

    def _export_csv(self):
        if not self.history:
            return
        os.makedirs("registros", exist_ok=True)
        path = os.path.join("registros", "mediciones.csv")
        with open(path, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["hora", "gases_mq2_adc", "temperatura_c", "humedad_pct", "modo", "sustancia", "estado"])
            for row in self.history:
                writer.writerow([
                    row["time"], row["gases"], row["temp"],
                    row["hum"], row.get("mode", self.mode), row.get("target", self.target_gas), row["state"]
                ])
        messagebox.showinfo("CSV", os.path.abspath(path))

    # ========================================================
    # COMUNICACIÓN SERIAL Y BUCLE DE ANIMACIÓN RÁPIDA
    # ========================================================

    def _toggle_connection(self):
        if not self.connected:
            port = self.port.get().strip()
            if not port:
                ports = self._available_ports()
                if not ports:
                    return
                port = ports[0]
                self.port.set(port)

            try:
                if not self.serial.conectar(port):
                    return

                self.connected = True
                self.serial_buffer = ""
                self.connection_badge.configure(text="● ON", fg=GREEN)
                self._style_btn(self.connect_button, "#7b2940", "white", "#96334f", RED)
                self.connect_button.configure(text="Desconectar")
                self._send(f"THRESHOLD,{4095 - self.threshold}")
            except Exception as exc:
                self.connected = False
                messagebox.showerror("Serial", str(exc))
        else:
            try:
                self.serial.desconectar()
            except Exception:
                pass
            self.connected = False
            self.connection_badge.configure(text="● OFF", fg=YELLOW)
            self._style_btn(self.connect_button, "#075d91", "white", "#087dbb", CYAN)
            self.connect_button.configure(text="Conectar")

    def _send(self, command):
        if not self.connected:
            return False
        try:
            return self.serial.enviar(command) is not False
        except Exception:
            return False

    def _set_mode(self, mode):
        if mode in ("AUTO", "MANUAL") and self._send(f"MODE,{mode}"):
            self.mode = mode
            self._update_mode_buttons()

    def _update_mode_buttons(self):
        auto_btn = getattr(self, "auto_btn", None)
        manual_btn = getattr(self, "manual_btn", None)
        if not (self._alive(auto_btn) and self._alive(manual_btn)):
            return

        if self.mode == "AUTO":
            self._style_btn(auto_btn, "#087c62", "white", "#0a9b75", GREEN)
            self._style_btn(manual_btn, "#10273e", TEXT, "#183b5c", BORDER)
        else:
            self._style_btn(auto_btn, "#10273e", TEXT, "#183b5c", BORDER)
            self._style_btn(manual_btn, "#087c62", "white", "#0a9b75", GREEN)

    def _threshold_changed(self, value):
        self.threshold = int(float(value))
        matched = next((k for k, v in GAS_PROFILES.items() if v == self.threshold), "Manual")
        self.target_gas = matched
        for name, c in self.profile_canvases.items():
            self._draw_substance_icon(c, name, name == self.target_gas)

        if "gases" in self.sensor_cards and self._alive(self.sensor_cards["gases"]["unit"]):
            volt = self._adc_to_voltage(self.gases)
            self.sensor_cards["gases"]["unit"].configure(text=f"{volt:.2f}V · {self.target_gas}")

        thresh_lbl = getattr(self, "threshold_value", None)
        if self._alive(thresh_lbl):
            thresh_lbl.configure(text=f"{self.threshold}")

        self._update_gauge_needle()
        if self.connected:
            self._send(f"THRESHOLD,{4095 - self.threshold}")

    def _toggle_actuator(self, key):
        if self.mode != "MANUAL":
            self._set_mode("MANUAL")

        actuators = {
            "buzzer": ("BUZZER", self.buzzer),
            "fan": ("FAN", self.fan),
            "green": ("LED_GREEN", self.led_green),
            "red": ("LED_RED", self.led_red)
        }
        if key in actuators:
            cmd, current = actuators[key]
            self._send(f"{cmd},{0 if current else 1}")

    def _poll_serial(self):
        if not self.running:
            return

        self.anim_tick += 1
        if self.fan:
            self.fan_angle = (self.fan_angle + 18.0) % 360.0

        data_updated = False
        if self.connected:
            try:
                received = self.serial.recibir()
                if received:
                    if isinstance(received, bytes):
                        received = received.decode("utf-8", errors="ignore")
                    if isinstance(received, str) and "\n" in (self.serial_buffer + received):
                        self.serial_buffer += received
                        lines = self.serial_buffer.split("\n")
                        self.serial_buffer = lines.pop()
                        for line in lines:
                            if self._parse_line(line.strip()):
                                data_updated = True
                    elif isinstance(received, str):
                        self.serial_buffer += received
            except Exception:
                pass

        if data_updated:
            self._update_dashboard()
            self._refresh_visible_data()
        elif self.active_section == "Panel":
            snapshot = (self.buzzer, self.fan, self.led_green, self.led_red)
            if self.buzzer or self.fan or snapshot != self._last_actuator_snapshot:
                self._last_actuator_snapshot = snapshot
                for k, c in self.actuator_canvases.items():
                    self._draw_actuator_icon(c, k, self._get_actuator_state(k))

        self._poll_job = self.root.after(20, self._poll_serial)

    def _parse_line(self, line):
        if not line.startswith("DATA,"):
            return False

        parts = line.split(",")
        if len(parts) != 11:
            return False

        try:
            raw_gases = int(float(parts[1]))
            temperature = float(parts[2])
            humidity = float(parts[3])
            mode = parts[4].strip().upper()
            raw_threshold = int(float(parts[5]))
            buzzer = 1 if int(float(parts[6])) else 0
            led_green = 1 if int(float(parts[7])) else 0
            led_red = 1 if int(float(parts[8])) else 0
            fan = 1 if int(float(parts[9])) else 0
            general_state = parts[10].strip().upper()

            if not (0 <= raw_gases <= 4095):
                return False
            if not (-40.0 <= temperature <= 85.0):
                return False
            if not (0.0 <= humidity <= 100.0):
                return False
            if mode not in ("AUTO", "MANUAL"):
                return False

            self.gases = 4095 - raw_gases
            self.temperature = temperature
            self.humidity = humidity
            self.mode = mode
            if 0 <= raw_threshold <= 4095:
                self.threshold = 4095 - raw_threshold
            self.buzzer = buzzer
            self.led_green = led_green
            self.led_red = led_red
            self.fan = fan
            self.general_state = general_state
            self.last_update = datetime.now().strftime("%H:%M:%S")

            self.history.append({
                "time": self.last_update,
                "gases": self.gases,
                "temp": self.temperature,
                "hum": self.humidity,
                "mode": self.mode,
                "target": self.target_gas,
                "state": self.general_state
            })
            return True

        except (ValueError, IndexError):
            return False

    # ========================================================
    # ACTUALIZACIÓN DE VISTAS
    # ========================================================

    def _update_dashboard(self):
        if self.sensor_cards and self._alive(self.sensor_cards["gases"]["value"]):
            volt = self._adc_to_voltage(self.gases)
            self.sensor_cards["gases"]["value"].configure(text=str(self.gases))
            self.sensor_cards["gases"]["unit"].configure(text=f"{volt:.2f}V · {self.target_gas}")
            self.sensor_cards["temp"]["value"].configure(text=f"{self.temperature:.1f}")
            self.sensor_cards["hum"]["value"].configure(text=f"{self.humidity:.1f}")

            state_color = GREEN if self.general_state == "NORMAL" else RED if self.general_state == "ALERTA" else YELLOW
            self.sensor_cards["state"]["value"].configure(text=self.general_state, fg=state_color, font=(FONT, 15, "bold"))
            self.sensor_cards["state"]["unit"].configure(text=self.mode)
            self._update_sensor_card_visuals()

        for name, c in self.profile_canvases.items():
            self._draw_substance_icon(c, name, name == self.target_gas)

        self._update_gauge_needle()

        self._last_actuator_snapshot = (self.buzzer, self.fan, self.led_green, self.led_red)
        for k, c in self.actuator_canvases.items():
            self._draw_actuator_icon(c, k, self._get_actuator_state(k))

        self._update_mode_buttons()

        thresh_lbl = getattr(self, "threshold_value", None)
        if self._alive(thresh_lbl):
            thresh_lbl.configure(text=f"{self.threshold}")
        if self.threshold_var.get() != self.threshold:
            self.threshold_var.set(self.threshold)

    def _refresh_visible_data(self):
        if self.active_section == "Gráficas":
            for key, color, unit in [("gases", YELLOW, "ADC"), ("temp", BLUE, "°C"), ("hum", PURPLE, "%")]:
                canvas = self.chart_canvases.get(key)
                if self._alive(canvas):
                    self._draw_chart(canvas, key, color, unit)
        elif self.active_section == "Datos":
            self._refresh_history_tree()

    def _close(self):
        self.running = False
        if self._poll_job is not None:
            try:
                self.root.after_cancel(self._poll_job)
            except Exception:
                pass
        if self.connected:
            try:
                self.serial.desconectar()
            except Exception:
                pass
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = AirMonitorApp(root)
    root.mainloop()
