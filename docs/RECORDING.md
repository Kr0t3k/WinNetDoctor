# Recording a Custom Demo GIF

`docs/demo.gif` is generated deterministically and headlessly via `scripts/record_demo.py` using synthetic RFC 5737 data (`198.51.100.x`, `DEV-WORKSTATION`) so no personal machine details ever enter the repository:

```powershell
.\.venv\Scripts\python.exe scripts\record_demo.py
```

If you prefer capturing a live manual recording of the real Windows desktop app instead, use **ScreenToGif** or **ShareX** with these recommended settings:

## Recommended Recording Settings (ScreenToGif / ShareX)

1. **Privacy first**: Enable **Privacy Mode (`Ctrl+P`)** before recording if you scan a real machine, or record against a clean test profile so your hostname, Wi-Fi SSID, ISP IP, and Windows username are masked.
2. **Window size**: Resize WinNet Doctor to `1200×760` (fits comfortably under 1280 px wide without text scaling artifacts).
3. **Frame rate**: `12–15 FPS` (smooth enough for gauge animations while keeping GIF size under 6–8 MB).
4. **Suggested 20–25s flow**:
   - Click **Run Scan** (`0–4s`)
   - Pause briefly on **Overview** as the Health Ring finishes animating (`4–8s`)
   - Click **Fix now** on a finding -> show **Fixes** running **Clear User Temp Files** and console output (`8–15s`)
   - Toggle **Privacy (`Ctrl+P`)** to show instant masking with zero rescan (`15–22s`)
5. **Export optimization**:
   - In **ScreenToGif**: Encoder `ScreenToGif` / `Octree` quantizer, max 256 colors, enable *Detect unchanged pixels* and *Remove duplicates*.
   - In **ShareX**: Task Settings -> Screen Recorder -> FFmpeg GIF palettegen (`fps=12,scale=1200:-1:flags=lanczos`).
   - Save output to `docs/demo.gif` and confirm the file is under `8 MB`.
