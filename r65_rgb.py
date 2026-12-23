"""Per-key RGB editor for the Royal Kludge R65 wired (342D:E508) on stock firmware.

  python r65_rgb.py                  open the editor
  python r65_rgb.py show 1           turn on per-key lighting
  python r65_rgb.py restore          put the original colours back in all slots
  python r65_rgb.py effect 2         switch to a normal effect (numbers as in VIA)

Protocol, worked out from the keyboard's replies (VIA custom channel 0):
  08 00 03 slot row col            -> sat, hue at bytes 6-7
  07 00 03 slot row col sat hue    write one key
  07 00 05 slot                    turn on per-key lighting (effect 45)
  08/07 00 04 offhi offlo size ..  bulk read/write of the same storage
Slots count from 0 here. The keyboard loads saved colours only at power-up, and only
slot 1 has been seen to load, so save there and replug. A live refresh is not known yet. Brightness is global; only hue and saturation are stored per key.
"""
import colorsys
import json
import sys
from pathlib import Path

import hid

VID, PID, ROWS, COLS, SLOTS = 0x342D, 0xE508, 5, 16, 4
PER_KEY_EFFECT = 45
BACKUP = Path(__file__).with_name("factory_backup.json")
OFF, WHITE = (0, 0), (1, 1)  # firmware's special (sat, hue) values

# (label, row, col, width); None is a gap
LAYOUT = [
    [("Esc", 0, 0, 1)] + [(c, 0, i + 1, 1) for i, c in enumerate("1234567890-=")] + [("Bksp", 0, 13, 2)],
    [("Tab", 1, 0, 1.5)] + [(c, 1, i + 1, 1) for i, c in enumerate("QWERTYUIOP[]")]
    + [("\\", 1, 13, 1.5), ("Del", 1, 14, 1)],
    [("Caps", 2, 0, 1.75)] + [(c, 2, i + 1, 1) for i, c in enumerate("ASDFGHJKL;'")]
    + [("Enter", 2, 12, 2.25), ("PgUp", 2, 14, 1)],
    [("Shift", 3, 0, 2.25)] + [(c, 3, i + 1, 1) for i, c in enumerate("ZXCVBNM,./")]
    + [("RShift", 3, 11, 1.75), ("Up", 3, 13, 1), ("PgDn", 3, 14, 1)],
    [("Ctrl", 4, 0, 1.25), ("Win", 4, 1, 1.25), ("Alt", 4, 2, 1.25), ("Space", 4, 5, 6.25),
     ("RAlt", 4, 9, 1.25), ("Fn", 4, 10, 1.25), None, ("Left", 4, 11, 1), ("Down", 4, 13, 1), ("Right", 4, 14, 1)],
]
KEYS = [(k[1], k[2]) for row in LAYOUT for k in row if k]


def cells(key, shifted):
    """Storage cells for a key. RK's source lists some LEDs one column off their key."""
    if key == (2, 12):
        return [(2, 12), (2, 13)]
    if shifted and key in ((4, 9), (4, 10)):
        return [(4, key[1] - 1)]
    return [key]


class Keyboard:
    def __init__(self):
        found = [d for d in hid.enumerate(VID, PID) if d["usage_page"] == 0xFF60]
        if not found:
            raise RuntimeError("R65 (342D:E508) not found. Is it plugged in?")
        self.dev = hid.device()
        self.dev.open_path(found[0]["path"])

    def cmd(self, *data):
        self.dev.write([0, *data] + [0] * (32 - len(data)))
        for _ in range(5):
            r = self.dev.read(32, 500)
            if not r:
                break
            if r[0] == 0xFF:
                raise RuntimeError(f"Keyboard rejected command {data}")
            if r[: min(3, len(data))] == list(data[:3]):
                return r
        raise RuntimeError("No reply. Close VIA (and its browser tab), then try again.")

    def get(self, slot, row, col):
        return tuple(self.cmd(8, 0, 3, slot, row, col)[6:8])

    def set(self, slot, row, col, value):
        self.cmd(7, 0, 3, slot, row, col, *value)

    def write(self, slot, colours):
        """Write only changed cells, then verify them."""
        changed = {k: tuple(v) for k, v in colours.items() if self.get(slot, *k) != tuple(v)}
        for k, v in changed.items():
            self.set(slot, *k, v)
        bad = [k for k, v in changed.items() if self.get(slot, *k) != v]
        if bad:
            raise RuntimeError(f"These cells did not save: {bad}")
        return len(changed)

    def effect(self, number):
        self.cmd(7, 3, 2, number)
        self.cmd(9, 3)

    def show(self, slot):
        self.cmd(7, 0, 5, slot)
        self.cmd(9, 3)
        if self.cmd(8, 3, 2)[3] != PER_KEY_EFFECT:
            raise RuntimeError("The keyboard did not switch to per-key lighting.")


def restore(kb):
    for slot, rows in enumerate(json.loads(BACKUP.read_text())["slots"]):
        kb.write(slot, {(r, c): v for r, row in enumerate(rows) for c, v in enumerate(row)})


def from_hex(colour):
    r, g, b = (int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5))
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if v == 0:
        return OFF
    sat = round(s * 255)
    return WHITE if sat == 0 else (sat, round(h * 255))


def to_hex(value):
    if value == OFF:
        return "#202020"
    if value == WHITE:
        return "#ffffff"
    rgb = colorsys.hsv_to_rgb(value[1] / 255, value[0] / 255, 1)
    return "#" + "".join(f"{round(x * 255):02x}" for x in rgb)


def build_gui(kb):
    import tkinter as tk
    from tkinter import colorchooser, messagebox

    root = tk.Tk()
    root.title("R65 per-key lighting")
    root.resizable(False, False)
    slot, shifted = tk.IntVar(value=0), tk.BooleanVar(value=False)
    status = tk.StringVar()
    state = {"brush": "#ff0000"}
    colours, shapes = {}, {}
    U = 54

    def guarded(fn):
        def run(*_):
            try:
                fn()
            except (RuntimeError, OSError, ValueError) as e:
                messagebox.showerror("R65", str(e))
        return run

    def paint(key, value):
        colours[key] = value
        fill = to_hex(value)
        light = sum(int(fill[i : i + 2], 16) * w for i, w in ((1, 0.3), (3, 0.59), (5, 0.11))) > 130
        canvas.itemconfig(shapes[key][0], fill=fill)
        canvas.itemconfig(shapes[key][1], fill="black" if light else "white")

    def load():
        for k in KEYS:
            paint(k, kb.get(slot.get(), *cells(k, shifted.get())[-1]))
        status.set(f"Loaded slot {slot.get() + 1}. Click or drag to paint, right-click to turn a key off.")

    def apply():
        n = kb.write(slot.get(), {c: colours[k] for k in KEYS for c in cells(k, shifted.get())})
        kb.show(slot.get())
        status.set(f"Saved to slot {slot.get() + 1} ({n} cells changed). Unplug and replug the keyboard to see it.")

    def set_brush(c):
        state["brush"] = c
        swatch.config(bg=c)

    def pick():
        c = colorchooser.askcolor(state["brush"])[1]
        if c:
            set_brush(c)

    def fill_all():
        for k in KEYS:
            paint(k, from_hex(state["brush"]))

    def do_restore():
        if messagebox.askyesno("R65", "Replace all 4 slots with the original colours?"):
            restore(kb)
            load()

    def hit(e, value):
        for item in canvas.find_overlapping(e.x, e.y, e.x, e.y):
            for k, ids in shapes.items():
                if item in ids:
                    paint(k, value)
                    return

    bar = tk.Frame(root, padx=8, pady=8)
    bar.pack(fill="x")
    for i in range(SLOTS):
        tk.Radiobutton(bar, text=f"Slot {i + 1}", variable=slot, value=i, command=guarded(load)).pack(side="left")
    swatch = tk.Button(bar, text="Colour...", width=9, bg=state["brush"], command=pick)
    swatch.pack(side="left", padx=(12, 4))
    for c in ("#ff0000", "#ff8000", "#ffff00", "#00ff00", "#00ffff", "#0000ff", "#8000ff", "#ff00ff", "#ffffff", "#000000"):
        tk.Button(bar, bg=c, width=2, command=lambda c=c: set_brush(c)).pack(side="left")
    tk.Button(bar, text="Fill all", command=fill_all).pack(side="left", padx=8)
    tk.Button(bar, text="Save to keyboard", command=guarded(apply)).pack(side="right")

    canvas = tk.Canvas(root, width=16 * U + 12, height=5 * U + 12, bg="#101010", highlightthickness=0)
    canvas.pack()
    for y, row in enumerate(LAYOUT):
        x = 0.0
        for k in row:
            if k is None:
                x += 0.5
                continue
            label, r, c, w = k
            x0, y0 = 6 + x * U, 6 + y * U
            shapes[(r, c)] = (
                canvas.create_rectangle(x0 + 2, y0 + 2, x0 + w * U - 2, y0 + U - 2, outline="#555555"),
                canvas.create_text(x0 + w * U / 2, y0 + U / 2, text=label),
            )
            x += w
    for ev in ("<Button-1>", "<B1-Motion>"):
        canvas.bind(ev, lambda e: hit(e, from_hex(state["brush"])))
    for ev in ("<Button-3>", "<B3-Motion>"):
        canvas.bind(ev, lambda e: hit(e, OFF))

    foot = tk.Frame(root, padx=8, pady=6)
    foot.pack(fill="x")
    tk.Label(foot, textvariable=status).pack(side="left")
    tk.Button(foot, text="Restore originals", command=guarded(do_restore)).pack(side="right")
    tk.Checkbutton(foot, text="Right Alt / Fn colours are shifted", variable=shifted).pack(side="right")
    load()
    root.controls = {"paint": paint, "apply": apply, "slot": slot, "colours": colours}
    return root


def main(args):
    kb = Keyboard()
    if not args:
        build_gui(kb).mainloop()
    elif args[0] == "show" and len(args) == 2 and args[1] in "1234":
        kb.show(int(args[1]) - 1)
    elif args[0] == "effect" and len(args) == 2 and args[1].isdigit() and int(args[1]) <= PER_KEY_EFFECT:
        kb.effect(int(args[1]))
    elif args == ["restore"]:
        restore(kb)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (RuntimeError, OSError) as e:
        sys.exit(str(e))
