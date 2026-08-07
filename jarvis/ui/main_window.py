import asyncio
import math
import random
import tkinter as tk
from collections import deque
from datetime import datetime

import customtkinter as ctk
import psutil

ctk.set_appearance_mode("dark")

BG       = "#000c1a"   # noir bleuté profond
CYAN     = "#00eeff"   # cyan éclatant JARVIS
BLUE     = "#0099ff"   # bleu vif secondaire
DIM      = "#004477"   # bleu sombre mais visible
TEXT     = "#e0f8ff"   # blanc très lumineux
TEXT_DIM = "#3388bb"   # bleu gris lisible

# alias pour éviter de tout renommer dans le code
ORANGE   = CYAN
GOLD     = "#66eeff"
DIM_OLD  = DIM

_STATE_COLORS = {
    "idle":      "#3388bb",
    "listening": "#00ffaa",
    "thinking":  "#00eeff",
    "speaking":  "#66eeff",
    "error":     "#ff3344",
}
_STATE_LABELS = {
    "idle":      "STANDBY",
    "listening": "AUDIO INPUT",
    "thinking":  "PROCESSING",
    "speaking":  "OUTPUT",
    "error":     "SYSTEM ERROR",
}


def _blend(color: str, alpha: float) -> str:
    r = int(color[1:3], 16)
    g = int(color[3:5], 16)
    b = int(color[5:7], 16)
    a = max(0.0, min(1.0, alpha))
    return f"#{int(r*a):02x}{int(g*a):02x}{int(b*a):02x}"


class JarvisCanvas(tk.Canvas):

    # ── mini-circle descriptor ─────────────────────────────────────────────
    class _MiniItems:
        __slots__ = ("outer", "ticks", "inner", "core")
        def __init__(self):
            self.outer = self.inner = self.core = None
            self.ticks: list = []

    def __init__(self, parent, **kw):
        super().__init__(parent, bg=BG, highlightthickness=0, **kw)
        self._angle       = 0.0
        self._scan_y      = 0.0
        self._pulses: list = []
        self._sc          = "#443322"       # current state colour
        self._sl          = "STANDBY"       # current state label
        self._waveform    = [0.0] * 50
        self._wave_active = False
        self._messages: deque = deque(maxlen=5)
        self._messages_dirty = False
        self._p: dict   = {}                # pre-created items
        self._ready     = False
        self._boot_done = False
        self._boot_step = 0
        self._boot_lines = [
            "INITIALIZING  J.A.R.V.I.S.  v4.1",
            "NEURAL INFERENCE ENGINE ......... OK",
            "VOICE SYNTHESIS ................. OK",
            "MEMORY CORE ..................... OK",
            "GROQ API ........................ CONNECTED",
            "ALL SYSTEMS NOMINAL.",
        ]
        self.bind("<Configure>", self._on_resize)

    # ── public ────────────────────────────────────────────────────────────
    def set_state(self, state: str) -> None:
        new = _STATE_COLORS.get(state, "#443322")
        if new != self._sc:
            self._pulses.append([50.0, 1.0])
        self._sc = new
        self._sl = _STATE_LABELS.get(state, state.upper())
        self._wave_active = state in ("listening", "speaking")

    def add_message(self, role: str, text: str) -> None:
        self._messages.append((role, text, datetime.now().strftime("%H:%M:%S")))
        self._messages_dirty = True

    # ── setup ─────────────────────────────────────────────────────────────
    def _on_resize(self, event) -> None:
        w, h = event.width, event.height
        if w < 10 or h < 10:
            return
        # Rebuild hex grid (rarely triggered)
        self.delete("hex")
        self._hex_grid(w, h)
        # Rebuild pre-created items (cheap on resize)
        self.delete("pre")
        self._setup_items(w, h)
        if not getattr(self, "_running", False):
            self._running = True
            self.after(80, self._boot_tick)

    def _setup_items(self, w: int, h: int) -> None:
        p  = self._p
        cx = w // 2
        cy = h // 2
        R  = int(min(w, h) * 0.17)

        # ── scan line ──
        p["scan"] = self.create_line(0, 0, w, 0, fill=BG, tags="pre")

        # ── reactor static rings ──
        p["rings"] = [self.create_oval(0,0,1,1, outline=BG, tags="pre") for _ in range(3)]

        # ── reactor ticks ──
        p["ticks"] = [self.create_line(0,0,1,1, fill=BG, width=1, tags="pre")
                      for _ in range(16)]

        # ── mid ring ──
        p["mid"] = self.create_oval(0,0,1,1, outline=BG, tags="pre")

        # ── counter dashes ──
        p["dashes"] = [self.create_line(0,0,1,1, fill=BG, tags="pre") for _ in range(10)]

        # ── inner dots ──
        p["dots"] = [self.create_oval(0,0,1,1, fill=BG, outline="", tags="pre")
                     for _ in range(24)]

        # ── inner circle ──
        p["inner"] = self.create_oval(0,0,1,1, fill=BG, outline=BG, width=2, tags="pre")

        # ── core glow ──
        p["core"] = [self.create_oval(0,0,1,1, fill=BG, outline="", tags="pre")
                     for _ in range(4)]

        # ── state label ──
        p["lbl"] = self.create_text(cx, cy + R + 24, text="◈  STANDBY",
                                    fill=BG, font=("Courier New", 11, "bold"), tags="pre")

        # ── mini-circles ──
        mc_configs = [
            (int(w*.12), int(h*.32), int(h*.06)),
            (int(w*.12), int(h*.55), int(h*.04)),
            (int(w*.12), int(h*.72), int(h*.035)),
            (int(w*.88), int(h*.32), int(h*.06)),
            (int(w*.88), int(h*.68), int(h*.04)),
        ]
        p["mc"] = []
        for _ in mc_configs:
            mc = self._MiniItems()
            mc.outer = self.create_oval(0,0,1,1, outline=BG, tags="pre")
            mc.ticks = [self.create_line(0,0,1,1, fill=BG, tags="pre") for _ in range(8)]
            mc.inner = self.create_oval(0,0,1,1, fill=BG, outline=BG, tags="pre")
            mc.core  = self.create_oval(0,0,1,1, fill=BG, outline="", tags="pre")
            p["mc"].append(mc)
        p["mc_cfg"] = mc_configs

        # ── connectors ──
        p["conn"] = [self.create_line(0,0,1,1, fill=BG, dash=(4,7), tags="pre")
                     for _ in range(4)]

        # ── waveform ──
        wx = int(w * 0.65)
        wy = int(h * 0.50)
        ww = int(w * 0.22)
        wh = int(h * 0.12)
        p["wave_rect"]  = self.create_rectangle(wx, wy, wx+ww, wy+wh,
                                                 outline=BG, fill="", tags="pre")
        p["wave_lbl"]   = self.create_text(wx+6, wy+5, text="AUDIO",
                                            fill=BG, font=("Courier New", 7),
                                            anchor="nw", tags="pre")
        p["wave_mid"]   = self.create_line(wx+4, wy+wh//2, wx+ww-4, wy+wh//2,
                                            fill=BG, dash=(2,5), tags="pre")
        dummy = [wx+4, wy+wh//2] * 50
        p["wave_line"]  = self.create_line(*dummy, fill=BG, width=1,
                                            smooth=True, tags="pre")
        p["wave_cfg"]   = (wx, wy, ww, wh)

        # ── top bar ──
        p["top_title"] = self.create_text(w//2, 14,
                                           text="J.A.R.V.I.S.  ──  JUST A RATHER VERY INTELLIGENT SYSTEM",
                                           fill=_blend(ORANGE, .65),
                                           font=("Courier New", 9), tags="pre")
        p["top_time"]  = self.create_text(w-14, 14, text="",
                                           fill=_blend(TEXT_DIM, .9),
                                           font=("Courier New", 8), anchor="e", tags="pre")
        p["top_line"]  = self.create_line(0, 26, w, 26,
                                           fill=_blend(ORANGE, .16), tags="pre")

        # ── bottom bar ──
        p["bot_line"]  = self.create_line(0, h-28, w, h-28,
                                           fill=_blend(ORANGE, .16), tags="pre")
        p["bot_left"]  = self.create_text(14, h-14, text="◈  F1 POUR PARLER",
                                           fill=_blend(TEXT_DIM, .75),
                                           font=("Courier New", 8), anchor="w", tags="pre")
        p["bot_right"] = self.create_text(w-14, h-14,
                                           text="POWER 100%  |  GROQ CONNECTED  |  WHISPER READY",
                                           fill=_blend(TEXT_DIM, .55),
                                           font=("Courier New", 8), anchor="e", tags="pre")

        # ── data panels ──
        lx, rx = int(w*.12), int(w*.88)
        for i, txt in enumerate(["SYS  OK", "NET  UP", "CPU  --", "RAM  --"]):
            p.setdefault("dl", []).append(
                self.create_text(lx, int(h*.78)+i*14, text=txt,
                                 fill=_blend(TEXT_DIM, .65),
                                 font=("Courier New", 7), tags="pre"))
        for i, txt in enumerate(["VOICE  ON", "MODEL  GROQ", "LANG   FR", "MEM    OK"]):
            p.setdefault("dr", []).append(
                self.create_text(rx, int(h*.44)+i*14, text=txt,
                                 fill=_blend(TEXT_DIM, .65),
                                 font=("Courier New", 7), tags="pre"))

        # ── corner brackets ──
        p["corners"] = [self.create_line(0,0,1,1, fill=ORANGE, width=2, tags="pre")
                        for _ in range(8)]
        pad, sz = 8, 30
        corner_defs = [
            (pad, pad, pad+sz, pad), (pad, pad, pad, pad+sz),
            (w-pad, pad, w-pad-sz, pad), (w-pad, pad, w-pad, pad+sz),
            (pad, h-pad, pad+sz, h-pad), (pad, h-pad, pad, h-pad-sz),
            (w-pad, h-pad, w-pad-sz, h-pad), (w-pad, h-pad, w-pad, h-pad-sz),
        ]
        for item, (x1,y1,x2,y2) in zip(p["corners"], corner_defs):
            self.coords(item, x1, y1, x2, y2)

        # ── dynamic items pool: pulses + messages ──
        p["dyn_pulses"]   = []
        p["dyn_messages"] = []

        self._ready = True

    # ── animation ─────────────────────────────────────────────────────────
    def _boot_tick(self) -> None:
        if self._boot_done:
            self._tick()
            return
        w, h = self.winfo_width(), self.winfo_height()
        self.delete("boot")
        self.create_rectangle(0, 0, w, h, fill=BG, outline="", tags="boot")
        sy = h // 2 - len(self._boot_lines) * 11
        for i, line in enumerate(self._boot_lines[: self._boot_step + 1]):
            c = ORANGE if i == self._boot_step else TEXT_DIM
            self.create_text(w//2, sy + i*22, text=line,
                             fill=_blend(c, 1.0 if i == self._boot_step else .45),
                             font=("Courier New", 10), tags="boot")
        self._boot_step += 1
        if self._boot_step < len(self._boot_lines):
            self.after(290, self._boot_tick)
        else:
            self.after(650, self._end_boot)

    def _end_boot(self) -> None:
        self._boot_done = True
        self.delete("boot")
        self._tick()

    def _tick(self) -> None:
        self._angle  = (self._angle + 1.6) % 360
        self._scan_y = (self._scan_y + 0.55) % max(1, self.winfo_height())
        self._pulses = [[r + 2.4, a - 0.045] for r, a in self._pulses if a > 0.045]
        if self._wave_active:
            self._waveform = [min(1., max(-1., v*.84 + random.gauss(0, .30)))
                              for v in self._waveform]
        else:
            self._waveform = [v*.92 + random.gauss(0, .015) for v in self._waveform]
        # Update system stats every 25 frames (~1 s)
        self._stat_frame = getattr(self, "_stat_frame", 0) + 1
        if self._stat_frame >= 25:
            self._stat_frame = 0
            self._refresh_sys_stats()
        if self._ready:
            self._update()
        self.after(40, self._tick)   # 25 fps — smooth without overload

    def _refresh_sys_stats(self) -> None:
        try:
            cpu  = psutil.cpu_percent(interval=None)
            ram  = psutil.virtual_memory().percent
            self._sys_stats = (cpu, ram)
        except Exception:
            pass

    # ── update (no create/delete, only coords+itemconfig) ─────────────────
    def _update(self) -> None:
        p  = self._p
        w  = self.winfo_width()
        h  = self.winfo_height()
        cx = w // 2
        cy = h // 2
        R  = int(min(w, h) * 0.17)
        sc = self._sc

        # scan line
        self.coords(p["scan"], 0, int(self._scan_y), w, int(self._scan_y))
        self.itemconfig(p["scan"], fill=_blend(ORANGE, .045))

        # reactor static rings
        for item, (r, op) in zip(p["rings"], [(R+20,.06),(R+10,.11),(R,.20)]):
            self.coords(item, cx-r, cy-r, cx+r, cy+r)
            self.itemconfig(item, outline=_blend(sc, op))

        # ticks
        for i, item in enumerate(p["ticks"]):
            a     = math.radians(self._angle + i * 22.5)
            major = i % 4 == 0
            r1, r2 = (R+1, R+16) if major else (R+2, R+9)
            ca, sa = math.cos(a), math.sin(a)
            self.coords(item, cx+r1*ca, cy+r1*sa, cx+r2*ca, cy+r2*sa)
            self.itemconfig(item, fill=_blend(sc, .9 if major else .28),
                            width=2 if major else 1)

        # mid ring
        rm = int(R*.70)
        self.coords(p["mid"], cx-rm, cy-rm, cx+rm, cy+rm)
        self.itemconfig(p["mid"], outline=_blend(sc, .30))

        # counter dashes
        for i, item in enumerate(p["dashes"]):
            a  = math.radians(-self._angle*.65 + i*36)
            r1, r2 = int(R*.56), int(R*.67)
            ca, sa = math.cos(a), math.sin(a)
            self.coords(item, cx+r1*ca, cy+r1*sa, cx+r2*ca, cy+r2*sa)
            self.itemconfig(item, fill=_blend(GOLD, .55))

        # inner dots
        idx = 0
        for i in range(6):
            a    = math.radians(self._angle*2.2 + i*60)
            rdot = int(R*.40)
            ca, sa = math.cos(a), math.sin(a)
            for dr in range(0, 14, 4):
                x = cx + (rdot+dr)*ca
                y = cy + (rdot+dr)*sa
                item = p["dots"][idx]; idx += 1
                self.coords(item, x-1.5, y-1.5, x+1.5, y+1.5)
                self.itemconfig(item, fill=_blend(sc, .38+dr/24))

        # inner circle
        ri = int(R*.28)
        self.coords(p["inner"], cx-ri, cy-ri, cx+ri, cy+ri)
        self.itemconfig(p["inner"], outline=_blend(sc, .90))

        # core glow
        for item, (r, a) in zip(p["core"], [(int(R*.18),.32),(int(R*.12),.58),
                                             (int(R*.07),.85),(int(R*.03),1.0)]):
            self.coords(item, cx-r, cy-r, cx+r, cy+r)
            self.itemconfig(item, fill=_blend(sc, a))

        # state label
        self.coords(p["lbl"], cx, cy+R+24)
        self.itemconfig(p["lbl"], text=f"◈  {self._sl}", fill=sc)

        # mini-circles
        for mc, (mcx, mcy, mcr) in zip(p["mc"], p["mc_cfg"]):
            angle = self._angle * (1.3 if p["mc"].index(mc) % 2 == 0 else -0.9)
            self.coords(mc.outer, mcx-mcr, mcy-mcr, mcx+mcr, mcy+mcr)
            self.itemconfig(mc.outer, outline=_blend(sc, .22))
            for j, tick in enumerate(mc.ticks):
                a  = math.radians(angle + j*45)
                r1, r2 = mcr-3, mcr+4
                ca, sa = math.cos(a), math.sin(a)
                self.coords(tick, mcx+r1*ca, mcy+r1*sa, mcx+r2*ca, mcy+r2*sa)
                self.itemconfig(tick, fill=_blend(sc, .45))
            ri = int(mcr*.45)
            self.coords(mc.inner, mcx-ri, mcy-ri, mcx+ri, mcy+ri)
            self.itemconfig(mc.inner, outline=_blend(sc, .55))
            rc = int(mcr*.18)
            self.coords(mc.core, mcx-rc, mcy-rc, mcx+rc, mcy+rc)
            self.itemconfig(mc.core, fill=_blend(sc, .8))

        # connectors
        conn_targets = [
            (int(w*.12), int(h*.32)), (int(w*.12), int(h*.55)),
            (int(w*.88), int(h*.32)), (int(w*.88), int(h*.68)),
        ]
        R_skip = int(min(w, h)*0.19)
        for item, (ex, ey) in zip(p["conn"], conn_targets):
            dx, dy = ex-cx, ey-cy
            dist   = math.hypot(dx, dy) or 1
            sx  = cx + dx/dist*R_skip
            sy  = cy + dy/dist*R_skip
            ex2 = ex - dx/dist*int(min(w,h)*0.075)
            ey2 = ey - dy/dist*int(min(w,h)*0.075)
            self.coords(item, sx, sy, ex2, ey2)
            self.itemconfig(item, fill=_blend(sc, .11))

        # waveform
        wx, wy, ww, wh = p["wave_cfg"]
        self.itemconfig(p["wave_rect"], outline=_blend(sc, .28))
        self.itemconfig(p["wave_lbl"],  fill=_blend(TEXT_DIM, .8))
        self.itemconfig(p["wave_mid"],  fill=_blend(sc, .12))
        mid_y = wy + wh//2
        n     = len(self._waveform)
        step  = (ww-8) / max(1, n-1)
        pts   = []
        for i, v in enumerate(self._waveform):
            pts += [wx+4+i*step, mid_y + v*(wh//2-5)]
        self.coords(p["wave_line"], *pts)
        self.itemconfig(p["wave_line"], fill=_blend(sc, .85))

        # time
        self.itemconfig(p["top_time"], text=datetime.now().strftime("SYS TIME  %H:%M:%S"))

        # live system stats
        cpu, ram = getattr(self, "_sys_stats", (0.0, 0.0))
        left_texts = [
            "SYS   OK",
            "NET   UP",
            f"CPU  {cpu:4.0f}%",
            f"RAM  {ram:4.0f}%",
        ]
        for item, txt in zip(p.get("dl", []), left_texts):
            self.itemconfig(item, text=txt)

        # pulses (dynamic — few items, ok to delete+create)
        for item in p["dyn_pulses"]:
            self.delete(item)
        p["dyn_pulses"].clear()
        for radius, alpha in self._pulses:
            item = self.create_oval(cx-radius, cy-radius, cx+radius, cy+radius,
                                    outline=_blend(sc, alpha*.6), width=1)
            p["dyn_pulses"].append(item)

        # messages (only rebuild when dirty)
        if self._messages_dirty:
            self._messages_dirty = False
            self._update_messages(w, h)

    def _update_messages(self, w: int, h: int) -> None:
        p = self._p
        for item in p.get("dyn_messages", []):
            self.delete(item)
        p["dyn_messages"] = []

        if not self._messages:
            return

        panel_w = int(w * .50)
        panel_h = 46
        px      = (w - panel_w) // 2
        total   = len(self._messages)
        base_y  = h - 40 - total*(panel_h+6)

        for i, (role, text, ts) in enumerate(self._messages):
            is_user  = role == "user"
            py       = base_y + i*(panel_h+6)
            border_c = ORANGE if is_user else DIM
            fill_c   = "#0a0400" if is_user else "#060200"
            new = []

            new.append(self.create_rectangle(px, py, px+panel_w, py+panel_h,
                                             fill=fill_c, outline=_blend(border_c,.75),
                                             width=1))
            for bx, by, ddx, ddy in [
                (px, py, 1, 1), (px+panel_w, py, -1, 1),
                (px, py+panel_h, 1, -1), (px+panel_w, py+panel_h, -1, -1),
            ]:
                new.append(self.create_line(bx, by, bx+ddx*7, by,
                                            fill=border_c, width=2))
                new.append(self.create_line(bx, by, bx, by+ddy*7,
                                            fill=border_c, width=2))

            sender = ">> USER" if is_user else "JARVIS >"
            new.append(self.create_text(px+8, py+6,
                                        text=f"{sender}  {ts}",
                                        fill=_blend(ORANGE if is_user else GOLD, .8),
                                        font=("Courier New", 7), anchor="nw"))
            display = text if len(text) <= 90 else text[:87]+"…"
            new.append(self.create_text(px+8, py+18, text=display,
                                        fill=_blend(TEXT, .92),
                                        font=("Courier New", 10), anchor="nw",
                                        width=panel_w-16))
            p["dyn_messages"].extend(new)

    # ── hex grid (once) ───────────────────────────────────────────────────
    def _hex_grid(self, w: int, h: int) -> None:
        size = 42          # larger = fewer hexagons = faster
        dx   = size * math.sqrt(3)
        dy   = size * 1.5
        for row in range(-1, int(h/dy)+2):
            for col in range(-1, int(w/dx)+2):
                x   = col*dx + (dx/2 if row%2 else 0)
                y   = row*dy
                pts = []
                for i in range(6):
                    a   = math.radians(60*i-30)
                    pts += [x+size*.88*math.cos(a), y+size*.88*math.sin(a)]
                self.create_polygon(pts, outline=_blend(ORANGE, .028),
                                    fill="", tags="hex")


# ── main window ───────────────────────────────────────────────────────────────
class MainWindow:
    def __init__(self, bus, loop: asyncio.AbstractEventLoop):
        self.bus    = bus
        self.loop   = loop
        self.root   = ctk.CTk()
        self.root.title("J.A.R.V.I.S.")
        self.root.geometry("1100x720")
        self.root.minsize(700, 500)
        self.root.configure(fg_color=BG)
        self.root.protocol("WM_DELETE_WINDOW", self._hide)
        self._canvas = JarvisCanvas(self.root)
        self._canvas.pack(fill="both", expand=True)
        bus.subscribe("state_change",    self._on_state_change)
        bus.subscribe("jarvis_response", self._on_response)
        bus.subscribe("user_input",      self._on_user_input)

    def _on_user_input(self, text: str) -> None:
        # thread-safe: only updates Python data, animation loop picks it up
        self._canvas.add_message("user", text)

    def _on_response(self, text: str) -> None:
        self._canvas.add_message("assistant", text)

    def _on_state_change(self, state: str) -> None:
        self._canvas.set_state(state)

    def show(self) -> None:
        self.root.after(0, lambda: (self.root.deiconify(), self.root.lift()))

    def _hide(self) -> None:
        self.root.withdraw()

    def run(self) -> None:
        self.root.mainloop()
