# Eyes — Crimson Hunter

GPU-accelerated (**OpenGL 3.3 / ModernGL**) interactive 3D spherical gothic ASCII eyes for Windows — works both as a standalone window and as a **live interactive desktop wallpaper** embedded behind desktop icons.

![Crimson Hunter Eyes Preview](assets/preview_idle.png)

## Features

- **Real-time 3-pass GPU pipeline (60 FPS):**
  1. **Scene pass** — ray-traced twin 3D eyeballs with cornea refraction, procedural crimson radial irises, scleral veins, steep V-tilted hooded hunter eyelids, subtle gothic ink face sketch, and dynamic shadows.
  2. **Shape-aware ASCII pass** — samples 2×3 sub-cell luminance and matches real monospace font glyph coverage, mapped onto a 3-tone Gothic Xerox ramp (black / crimson / white).
  3. **Post-FX pass** — crimson bloom glow, chromatic split, row-tear glitches, and cyan/green glitch sparks in `OVERDRIVE`.
- **Interactive Desktop Live Wallpaper (`--wallpaper`)**:
  - Embeds directly behind Windows desktop icons (supports both **Windows 10 / Win11 ≤23H2** `WorkerW` and **Windows 11 24H2/25H2** raised `Progman` architecture).
  - Tracks your mouse cursor anywhere across the desktop (`GetCursorPos`), reacts with saccades, blinks, pupil breathing, and enters `OVERDRIVE` when the cursor approaches either pupil.
  - System tray icon + global hotkeys (`RegisterHotKey`), single-instance lock, and clean restoration of your original wallpaper on exit.
- **3-Second Hunt Animation (`H` / RMB / `Ctrl+Alt+H`)**:
  - Sweeps deliberately **Left → Right → Lock** straight onto the viewer with narrowed glare, vertical predatory pupils, crimson glow, and glitch burst.
- Also includes the classic single-eye version (`crimson_eye.py`).

![Hunt Lock Mode](assets/preview_lock.png)

## Requirements

- **Windows 10 / Windows 11** (uses Win32 APIs via `ctypes`)
- **Python 3.10+** with OpenGL 3.3 capable GPU

```bash
pip install -r requirements.txt
```

## Usage

### Live Desktop Wallpaper Mode (Recommended)
Double-click **`run_wallpaper.bat`** (runs silently without a console window) or run:
```bash
python crimson_eyes_hunter.py --wallpaper
```

To stop cleanly and restore your static wallpaper, double-click **`stop_wallpaper.bat`**, use the system tray icon, press **`Ctrl+Alt+Q`**, or run:
```bash
python crimson_eyes_hunter.py --stop
```

**Wallpaper Global Hotkeys:**
| Hotkey | Action |
|---|---|
| `Ctrl + Alt + H` | 3-second Hunt animation (Left → Right → Lock) |
| `Ctrl + Alt + B` | Blink |
| `Ctrl + Alt + O` | Toggle subtle face sketch outline |
| `Ctrl + Alt + G` | Glitch burst |
| `Ctrl + Alt + P` | Pause / Resume rendering |
| `Ctrl + Alt + Q` | Exit live wallpaper cleanly |

### Standalone Window Mode
Double-click **`run_crimson_eyes_hunter.bat`** or run:
```bash
python crimson_eyes_hunter.py
```

**Window Controls:**
| Input | Action |
|---|---|
| `H` / `RMB` | 3-second Hunt animation |
| `Space` / `LMB` | Blink |
| `O` | Toggle subtle face sketch outline |
| `G` | Glitch burst |
| `F11` / `F` | Borderless fullscreen |
| `[` / `]` | Smaller / larger ASCII glyphs |
| `Q` | Scene supersampling quality (`0.75x / 1x / 1.5x / 2x`) |
| `Esc` | Exit fullscreen / Quit |

**CLI Options:**
- `--wallpaper` — attach behind desktop icons
- `--all-monitors` — span across the full virtual desktop
- `--stop` — cleanly stop a running live wallpaper
- `--fullscreen` — start in borderless fullscreen
- `--no-outline` — disable the subtle face sketch outline
- `--fps 60` — target frame rate cap
- `--quality 1.0` — scene supersampling (`0.75`, `1.0`, `1.5`, `2.0`)

## License

MIT License — see [LICENSE](LICENSE).
