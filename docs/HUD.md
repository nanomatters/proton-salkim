# Performance HUD

The Wineland HUD works with DXVK and VKD3D-Proton in Direct3D games. To show
FPS, hardware readings and the presentation mode, use this Steam launch option.

```sh
PROTON_HUD=3 %command%
```

| Preset | What you see |
| --- | --- |
| `1` | FPS, 1% and 0.1% lows, and the window system. |
| `2` | Adds GPU and CPU load, power and temperature, the Proton and GPU driver versions, and the graphics API. |
| `3` | Adds GPU and CPU clocks, VRAM usage, the renderer version and the presentation mode. |
| `4` | Adds presentation latency timings to level 3. |
| `5` | Shows all HUD elements except `systeminfo`, arranged on the left. |

Levels 1 to 4 use centred rows with the window system at the bottom. HDR,
direct scanout and variable refresh rate appear when that information is
available. Wine samples CPU and GPU readings once per second when requested.
The available readings depend on the hardware, driver and permissions.

The HUD skips executables on MangoHud's default process list and the Windows
Steam overlay helpers. It matches the executable name regardless of case.
Games started from a launcher inherit your HUD settings.

Press **Ctrl+Shift+O** to hide or show the HUD. Visibility updates once per
second, including while hidden. To start hidden, use `PROTON_HUD=3,hide`.
An explicitly set `DXVK_HUD` takes precedence over the Proton preset.
An empty value or `0` disables the shortcut. With neither variable set,
the HUD is off and Wine does no visibility polling.

The same HUD is available with `PROTON_DXVK_LOWLATENCY=1`. Its
`renderlatency`, `jitter` and `latencydetails` items are also available.

## Choose readings and graphs

Append DXVK HUD items to a preset. This example increases the scale and
removes the GPU temperature.

```sh
PROTON_HUD=3,scale=1.25,-gpu.temp %command%
```

Levels 3 and 4 display the renderer's Vulkan presentation mode, such as `FIFO`,
`MAILBOX` or `IMMEDIATE`. This works in Direct3D 8 through 12 without latency
telemetry. The compositor can still control when frames reach the display. To
add the mode to preset 1, use this option.

```sh
PROTON_HUD=1,present.mode %command%
```

For frame pacing, plot FPS together with the time spent waiting in the
presentation queue and the downstream display path.

```sh
PROTON_HUD=4,fps.graph,latency.queue.graph,latency.display.graph %command%
```

For a graph of the spacing between successive output frames, add
`latency.interval.graph`. See the [full DXVK HUD options](https://github.com/nanomatters/dxvk-salkim/blob/salkim/README.md#hud).

## What the presentation latency readings measure

Preset 4 uses `VK_EXT_present_timing` when the driver and presentation stack
support it. The readings are in milliseconds. There are three timestamps.

| Timestamp | When it is recorded |
| --- | --- |
| `T0` | Shortly before the renderer calls `vkQueuePresentKHR`. In VKD3D-Proton this happens on the command queue's submission thread. Time between the game's DXGI `Present()` call and this point is excluded. |
| `T1` | The driver's `QUEUE_OPERATIONS_END` event for this presentation. |
| `T2` | The driver's `FIRST_PIXEL_OUT` event when available. It marks data leaving the presentation engine towards the display. |

| HUD label | Calculation | Meaning |
| --- | --- | --- |
| Queue latency | `T1 - T0` | Submission work, dependency waits and queued presentation work. |
| Output latency | `T2 - T1` | Presentation processing and waiting after that point. This can include compositor work. |
| Present latency | `T2 - T0` | Time across both stages for the same frame. |
| Output interval | `T2(current frame) - T2(previous frame)` | Time between consecutive frames reaching output. |

For example, frames can each take 20 ms to reach output and still arrive
every 8 ms. Several frames can be in flight. To investigate uneven frame
delivery, look at **Output interval**. These measurements start at presentation.
Input handling and earlier work on the frame fall outside them.

The driver returns the original timestamps. Receiving a report several frames
later adds no time to the measurement. On Mesa Wayland, first pixel out comes
from the compositor's presentation feedback. On KWin's DRM backend it normally
reflects the kernel page flip for the frame containing the game image. The
panel's own response time is outside this measurement.

If first pixel out is unavailable, the endpoint for latency falls back first
to `FIRST_PIXEL_VISIBLE` and then to `REQUEST_DEQUEUED`. The latter only tells
us when the presentation request left the queue. Output interval requires
consecutive valid first pixel out timestamps. The text refreshes every 500 ms
using each field's latest valid sample. The fields can refer to different frames.

Wine disables presentation timing on surfaces eligible for its managed dma-buf
path, including surfaces shared between processes. These can show `--` even if
the driver supports the extension. The individual items are `latency.queue`,
`latency.display`, `latency.present` and `latency.interval`.
[DXVK measurement details and timeline](https://github.com/nanomatters/dxvk-salkim/blob/salkim/README.md#presentation-latency-measurements).
