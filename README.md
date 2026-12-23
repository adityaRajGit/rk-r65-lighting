# RK R65 per-key lighting

Set the colour of each key on a **Royal Kludge R65 wired** keyboard (USB ID `342D:E508`) on its stock firmware. No flashing needed.

The stock firmware can store per-key colours, but VIA doesn't show the feature. This editor uses the undocumented VIA channel behind it.

## Setup (Windows)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python r65_rgb.py
```

## Use

1. Close VIA, including its browser tab.
2. Choose **Slot 1**, pick a colour, then click or drag across keys. Right-click turns a key off.
3. Click **Save to keyboard**.
4. **Unplug the keyboard and plug it back in** to see the new colours.

To return to a normal effect, choose one in VIA.

## Limits

- Saved colours appear only after a replug. A live refresh command hasn't been found.
- Only slot 1 has been seen to load at power-up.
- Brightness applies to the whole keyboard; each key stores hue and saturation only.
- If Right Alt and Fn show each other's colours, tick **Right Alt / Fn colours are shifted**.
- Tested on one keyboard: `Hangsheng RK-R65`, release `0x000E`. Other R65 versions may differ.

**Restore originals** writes `factory_backup.json`, taken from that keyboard, to all four slots.

The protocol is described at the top of `r65_rgb.py`. This project is not affiliated with Royal Kludge.
