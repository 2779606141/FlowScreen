# Extending FlowScreen

The pipeline is **sources → sampler → theme → mask → rotation → output**. The [countdown example](../examples/custom.py) replaces the data source, drawing function and output without editing the application. Run it with `python examples/custom.py` after installation.

## 1. Start with a panel profile

Copy a [profile](../flowscreen/profiles/) to `local/panel.json` and pass it to `--profile local/panel.json`.

```json
{
  "width": 800,
  "height": 480,
  "shape": "rect",
  "inset": 4,
  "rotation": 90,
  "fps": 2,
  "driver": "png"
}
```

Width and height are measured in the viewer's orientation. Each side must be 160–2048 pixels, with aspect ratio up to 3:1. Round panels require equal dimensions. Inset is 0–15 percent of the drawable area on each side. Output rotates clockwise by 0, 90, 180 or 270 degrees. The example above produces a 480 × 800 output frame. Browser previews stay upright. The output loop uses a 1–15 FPS ceiling. The browser refreshes charts about once a second and waves about six times a second.

`preview`, `png` and `tx480` are recognized profile driver names. The CLI command explicitly selects the destination. Any profile can be previewed or exported. Loading a file cannot trigger USB access or import executable code.

## 2. Add data

An external tool can atomically replace a small JSON object. Supply `cpu`, `gpu` and `weekly` in percent, `cpu_temp` and `gpu_temp` in Celsius, `watts` in W, `ram` and `vram` in GiB, and counts `active` and `waiting`. Optional `expires` is a Unix timestamp in seconds. Unknown fields and invalid numbers are dropped. Keep the file below 16 KiB. [Example feed](../examples/metrics.json).

For new Python sources implement `sample() -> dict` and `close()`. Provide them to `Sampler` in order. Later values take priority. Missing data stays missing and a failed source is retried on the next sample. Close sources in a finally block.

## 3. Add a theme or destination

A theme accepts a profile, snapshot, accent hex color and gauge style. Return a Pillow RGB image matching the profile exactly. Register trusted functions in `THEMES` to expose them in the CLI and studio. The snapshot has metric values, timestamp, monotonic seconds and up to 61 pairs of CPU/GPU utilization values. Missing samples are gaps.

An output implements `send(frame)` and `close()`. The frame is already rotated. Use `stream` for scheduling and cleanup. For a new USB protocol, start with its documented SDK and an offline fake. Check byte order, alignment, orientation, shutdown, disconnects and simultaneous vendor software. Provide a CLI opt-in and tests before adding the new name to the profile validator. Never blindly reuse a timing table across devices.

## Experimental TX-360 output

Only for a matching 480 × 480 MSDisplay variant, 64-bit Windows and a trusted local copy of the exact SDK version named in [tx480.py](../flowscreen/tx480.py). The DLL and its dependencies remain with the user's original installation. No third-party software is distributed here.

1. Use `python -m flowscreen --profile tx480` to preview. Check your model and mounting direction.
2. Close the preview and any other screen controller. Keep only one compatible display connected. Do not run this alongside software controlling the same display.
3. If you have the matching hardware and software, substitute your own absolute path below for a short trial.

```powershell
python -m flowscreen usb --profile tx480 --source windows --frames 5 --sdk "C:\path\to\MSDISPLAYSDKWRRAPER.dll"
```

The adapter checks the SDK fingerprint, selects 480 × 480 at 60 Hz and sends BGRA frames with opaque alpha. Panel timing and application FPS are independent. Stop with Ctrl+C and reopen your usual controller to restore it. This adapter targets display output only. It does not manage pumps, fan speeds, firmware or startup tasks.

Offline tests cover the timing block, oriented pixels, simulated callbacks and disconnects. Live transfer in this port still needs hardware validation. Report a tested model and revision before expanding the compatibility list.
