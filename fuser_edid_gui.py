"""Tkinter front end for fuser_edid."""
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import serial
import serial.tools.list_ports

import edid_build
import fuser_edid as fe

PARAMS = [("manufacturer", "Manufacturer (3 letters)", "GEN"), ("product", "Product code (hex)", "0001"),
          ("week", "Week", "1"), ("year", "Year", "2026"), ("name", "Monitor name", "FUSER"),
          ("refresh", "Refresh rate (Hz)", "60")]


BG, CARD, FIELD, LINE = "#14161a", "#1d2026", "#272b33", "#353a45"
FG, MUTED, ACCENT, ACCENT_HOVER = "#e8eaed", "#9aa0aa", "#4f8cff", "#6ea1ff"


def apply_theme(root):
    """Dark, flat ttk theme built on 'clam', which is restylable on all three systems."""
    family = {"win32": "Segoe UI", "darwin": "Helvetica Neue"}.get(sys.platform, "DejaVu Sans")
    font = (family, 10)
    root.configure(bg=BG)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BG, foreground=FG, font=font, bordercolor=LINE,
                    lightcolor=LINE, darkcolor=LINE, troughcolor=BG, focuscolor=ACCENT)
    style.configure("Card.TFrame", background=CARD)
    style.configure("Card.TLabel", background=CARD)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Title.TLabel", font=(family, 16, "bold"))
    style.configure("Section.TLabel", background=CARD, foreground=MUTED, font=(family, 9, "bold"))
    for name in ("TEntry", "TCombobox"):
        style.configure(name, fieldbackground=FIELD, foreground=FG, insertcolor=FG,
                        arrowcolor=FG, background=FIELD, padding=6)
        style.map(name, fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG)],
                  bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)],
                  selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", FG)])
    style.configure("TButton", background=FIELD, padding=(14, 7), relief="flat")
    style.map("TButton", background=[("active", LINE)])
    style.configure("Accent.TButton", background=ACCENT, foreground="#ffffff",
                    bordercolor=ACCENT, lightcolor=ACCENT, darkcolor=ACCENT)
    style.map("Accent.TButton", background=[("active", ACCENT_HOVER)])
    style.configure("TRadiobutton", background=CARD, indicatorbackground=FIELD,
                    indicatorforeground=ACCENT, padding=2)
    style.map("TRadiobutton", background=[("active", CARD)], indicatorbackground=[("selected", FIELD)])
    for option, value in (("background", FIELD), ("foreground", FG), ("selectBackground", ACCENT),
                          ("selectForeground", "#ffffff"), ("font", font)):
        root.option_add(f"*TCombobox*Listbox.{option}", value)


def dark_title_bar(root):
    if sys.platform != "win32":
        return
    import ctypes
    root.update_idletasks()
    hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
    on = ctypes.c_int(1)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), ctypes.sizeof(on))


class App(ttk.Frame):
    def __init__(self, root):
        apply_theme(root)
        super().__init__(root, padding=20)
        self.grid()
        root.title(f"fuser-edid {fe.__version__} (experimental)")
        root.resizable(False, False)

        self.slot = tk.StringVar(value="2: 2560x1440")
        self.port = tk.StringVar()
        self.mode = tk.StringVar(value="params")
        self.path = tk.StringVar()
        self.fields = {key: tk.StringVar(value=default) for key, _, default in PARAMS}
        self.status = tk.StringVar(value="Not confirmed on any hardware. Writing overwrites the slot.")

        ttk.Label(self, text="fuser-edid", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(self, text="EDID writer for serial-configured video fusers",
                  style="Muted.TLabel").grid(row=1, column=0, sticky="w", pady=(0, 14))

        device = self.card(2, "DEVICE")
        ttk.Label(device, text="Preset slot", style="Card.TLabel").grid(row=1, column=0, sticky="w")
        ttk.Combobox(device, textvariable=self.slot, state="readonly",
                     values=[f"{n}: {r}" for n, r in fe.SLOTS.items()]).grid(row=1, column=1, sticky="we", pady=3)
        ttk.Label(device, text="Serial port", style="Card.TLabel").grid(row=2, column=0, sticky="w")
        self.ports = ttk.Combobox(device, textvariable=self.port)
        self.ports.grid(row=2, column=1, sticky="we", pady=3)
        ttk.Button(device, text="Refresh", command=self.refresh_ports).grid(row=2, column=2, padx=(8, 0))

        source = self.card(3, "EDID SOURCE")
        ttk.Radiobutton(source, text="From parameters", value="params", variable=self.mode).grid(
            row=1, column=0, columnspan=3, sticky="w")
        for row, (key, label, _) in enumerate(PARAMS, 2):
            ttk.Label(source, text=label, style="Card.TLabel").grid(row=row, column=0, sticky="w")
            entry = ttk.Entry(source, textvariable=self.fields[key])
            entry.grid(row=row, column=1, columnspan=2, sticky="we", pady=2)
            entry.bind("<FocusIn>", lambda _: self.mode.set("params"))
        ttk.Radiobutton(source, text="From file", value="file", variable=self.mode).grid(
            row=8, column=0, columnspan=3, sticky="w", pady=(10, 2))
        ttk.Entry(source, textvariable=self.path).grid(row=9, column=0, columnspan=2, sticky="we")
        ttk.Button(source, text="Browse", command=self.browse).grid(row=9, column=2, padx=(8, 0))

        actions = ttk.Frame(self)
        actions.grid(row=4, column=0, sticky="we", pady=(4, 0))
        actions.columnconfigure(0, weight=1)
        ttk.Button(actions, text="Save EDID.bin", command=self.save).grid(row=0, column=0, sticky="w")
        ttk.Button(actions, text="Write to fuser", style="Accent.TButton", command=self.write).grid(
            row=0, column=1, sticky="e")
        ttk.Label(self, textvariable=self.status, style="Muted.TLabel", wraplength=420).grid(
            row=5, column=0, sticky="w", pady=(14, 0))
        self.refresh_ports()
        dark_title_bar(root)

    def card(self, row, title):
        frame = ttk.Frame(self, style="Card.TFrame", padding=14)
        frame.grid(row=row, column=0, sticky="we", pady=(0, 12))
        frame.columnconfigure(0, minsize=180)
        frame.columnconfigure(1, minsize=170, weight=1)
        frame.columnconfigure(2, minsize=90)
        ttk.Label(frame, text=title, style="Section.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 8))
        return frame

    def refresh_ports(self):
        names = [p.device for p in serial.tools.list_ports.comports()]
        self.ports["values"] = names
        if self.port.get() not in names:
            self.port.set("")  # never guess which device to write to

    def browse(self):
        path = filedialog.askopenfilename(filetypes=[("EDID", "*.bin"), ("All files", "*")])
        if path:
            self.path.set(path)
            self.mode.set("file")

    def slot_number(self):
        return int(self.slot.get().split(":")[0])

    def edid(self):
        if self.mode.get() == "file":
            with open(self.path.get(), "rb") as f:
                data = f.read()
        else:
            values = {k: v.get().strip() for k, v in self.fields.items()}
            width, height = map(int, fe.SLOTS[self.slot_number()].split("x"))
            data = edid_build.build(width, height, float(values["refresh"]), values["manufacturer"],
                                    int(values["product"], 16), int(values["week"]),
                                    int(values["year"]), values["name"])
        fe.validate(data)
        return data

    def save(self):
        try:
            data = self.edid()
            path = filedialog.asksaveasfilename(initialfile="EDID.bin", defaultextension=".bin")
            if path:
                with open(path, "wb") as f:
                    f.write(data)
                self.status.set(f"Saved {path}")
        except (fe.FuserError, ValueError, OSError) as error:
            messagebox.showerror("Cannot save", str(error))

    def write(self):
        try:
            packet = fe.build_packet(self.edid(), self.slot_number())
            port_name = self.port.get().strip()
            if not port_name:
                raise fe.FuserError("choose a serial port first")
            if not messagebox.askokcancel(
                    "Overwrite slot?", f"Overwrite slot {self.slot.get()} through {port_name}?\n\n"
                    "The old contents cannot be read back."):
                return
            self.status.set("Writing...")
            self.update_idletasks()
            with serial.Serial(port_name, fe.BAUD, timeout=3, write_timeout=3) as port:
                fe.send(port, packet)
            self.status.set("Acknowledged. Power-cycle the fuser.")
        except (fe.FuserError, ValueError, OSError, serial.SerialException) as error:
            self.status.set("Failed.")
            messagebox.showerror("Write failed", str(error))


def main():
    root = tk.Tk()
    App(root)
    if "--smoke-test" in sys.argv:  # used by CI: build the window, then exit
        root.update()
        root.destroy()
        return
    root.mainloop()


if __name__ == "__main__":
    main()
