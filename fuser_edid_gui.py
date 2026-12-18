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


class App(ttk.Frame):
    def __init__(self, root):
        super().__init__(root, padding=12)
        self.grid()
        root.title(f"fuser-edid {fe.__version__} (experimental)")
        root.resizable(False, False)

        self.slot = tk.StringVar(value="2: 2560x1440")
        self.port = tk.StringVar()
        self.mode = tk.StringVar(value="params")
        self.path = tk.StringVar()
        self.fields = {key: tk.StringVar(value=default) for key, _, default in PARAMS}
        self.status = tk.StringVar(value="Not confirmed on any hardware. Writing overwrites the slot.")

        ttk.Label(self, text="Preset slot").grid(row=0, column=0, sticky="w")
        ttk.Combobox(self, textvariable=self.slot, state="readonly", width=26,
                     values=[f"{n}: {r}" for n, r in fe.SLOTS.items()]).grid(row=0, column=1, sticky="we", pady=2)
        ttk.Label(self, text="Serial port").grid(row=1, column=0, sticky="w")
        self.ports = ttk.Combobox(self, textvariable=self.port, width=26)
        self.ports.grid(row=1, column=1, sticky="we", pady=2)
        ttk.Button(self, text="Refresh", command=self.refresh_ports).grid(row=1, column=2, padx=(6, 0))

        box = ttk.LabelFrame(self, text="EDID source", padding=8)
        box.grid(row=2, column=0, columnspan=3, sticky="we", pady=8)
        ttk.Radiobutton(box, text="From parameters", value="params", variable=self.mode).grid(
            row=0, column=0, columnspan=2, sticky="w")
        for row, (key, label, _) in enumerate(PARAMS, 1):
            ttk.Label(box, text=label).grid(row=row, column=0, sticky="w", padx=(20, 8))
            ttk.Entry(box, textvariable=self.fields[key], width=24).grid(row=row, column=1, sticky="we", pady=1)
        ttk.Radiobutton(box, text="From file", value="file", variable=self.mode).grid(
            row=8, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(box, textvariable=self.path, width=24).grid(row=9, column=0, columnspan=2, sticky="we", padx=(20, 0))
        ttk.Button(box, text="Browse", command=self.browse).grid(row=9, column=2, padx=(6, 0))

        ttk.Button(self, text="Save EDID.bin", command=self.save).grid(row=3, column=0, sticky="w")
        ttk.Button(self, text="Write to fuser", command=self.write).grid(row=3, column=1, sticky="e")
        ttk.Label(self, textvariable=self.status, wraplength=380).grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(10, 0))
        self.refresh_ports()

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
