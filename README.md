![Proton Wineland](wineland-banner.png)

# What is Proton Wineland?

Proton Wineland (also called Salkim) is a Proton distribution for running Windows games and applications on Linux.
The project started with native Wayland support. When a problem crosses component
boundaries, the work follows it into Wine, DXVK, VKD3D-Proton, Mesa or the Linux
kernel. Improvements are tested in the games and applications that exposed them.

For a build and its changes, see the [Wineland releases](https://github.com/nanomatters/proton-salkim/releases).
For launch options, jump to the [environment variable reference](#environment-variables).

## What does Proton Wineland offer?

| Guide | What you will find |
| --- | --- |
| <a name="how-do-i-activate-the-wayland-features"></a><a name="how-is-the-initial-monitor-selected"></a><a name="how-does-audio-hotplug-work"></a>[Desktop, audio and controllers](docs/DESKTOP.md) | Native Wayland, game launchers, fullscreen, HDR, Steam overlays and monitor selection. PipeWire follows audio device changes and supports USB DualSense haptics in compatible games. |
| <a name="how-do-i-use-the-bundled-radv-driver"></a><a name="do-i-need-the-salkim-kernel"></a>[Graphics and the optional kernel](docs/GRAPHICS_AND_KERNEL.md) | Bundled AMD and Intel Vulkan drivers, texture streaming in games such as Control Resonant, AMD user queues and Windows I/O completion ports. |
| <a name="how-are-upscaler-upgrades-managed"></a><a name="how-do-i-use-optiscaler-nightlies"></a>[Upscalers and frame generation](docs/UPSCALERS.md) | How to share newer FSR, DLSS and XeSS libraries between games, see which version is running, or use OptiScaler. |
| <a name="how-do-i-enable-the-hud-with-proton_hud"></a><a name="what-do-the-presentation-latency-readings-measure"></a>[Performance HUD](docs/HUD.md) | FPS, frame pacing, hardware readings and presentation latency in Direct3D games. |
| <a name="which-one-is-the-correct-name-wineland-or-salkim"></a><a name="is-it-experimental"></a><a name="how-is-artificial-intelligence-used"></a><a name="what-is-the-relationship-to-cachyos-proton"></a>[About the project](docs/PROJECT.md) | Where Wineland came from, why I also call it Salkim and how I use AI in development. |

Wineland also includes work on controller discovery, Steam API overhead and
video playback. Games using Wine's media stack can use Vulkan to decode H.264
video on supported hardware.

<a name="original-proton-documentation"></a>
For building Proton or using standard Valve options, see the [original Proton documentation](README_PROTON.md).

<a name="how-do-i-save-global-and-per-game-settings"></a>

## How do I set an option?

For one game, open **Properties** in Steam and enter the setting in **Launch Options**.
For example, this enables automatic upscaler upgrades for that game.

```sh
PROTON_UPSCALER_UPGRADE=1 %command%
```

To save settings, create `~/.config/proton/config.ini`. If you set an absolute
`XDG_CONFIG_HOME`, Proton reads `$XDG_CONFIG_HOME/proton/config.ini` instead.
This example shows the HUD in all games and enables upgrades only in The Witcher 3.

```ini
[global]
PROTON_HUD = 3

[steam:292030]
PROTON_UPSCALER_UPGRADE = 1
```

An explicit launch variable wins over the game's section. The game's section
wins over `[global]`. For a launcher that supplies a specific `UMU_ID`, use
`[umu:<UMU_ID>]`. Proton selects that section before trying a Steam App ID.
See the [sample configuration](config.sample.ini).

## Environment variables

These tables cover Wineland settings and the options for the components it bundles.
The default column describes a launch without a personal override. Some games have
their own compatibility settings. Valve's standard switches, including `PROTON_LOG`
and `PROTON_USE_WINED3D`, are in the [Proton runtime reference](README_PROTON.md#runtime-config-options).

For settings with the `WINE_` prefix, see [Wine environment variables](#wine-environment-variables).

### Upscalers and indicators

| Variable | Values | Default | What it does |
| --- | --- | --- | --- |
| `PROTON_UPSCALER_UPGRADE` | `0` or `1` | Off | Downloads and shares the selected FSR, FidelityFX, DLSS and XeSS components on compatible hardware. |
| `PROTON_UPSCALER_INFO` | `0` or `1` | Off | Shows the vendor indicators for FSR and DLSS when available. Works independently of upgrades. |
| `PROTON_MLFG_UPGRADE` | `0` or `1` | Automatic on hardware with native FP8 | Requests or disables AMD's machine learning frame generation upgrade when a provider is active. The game must support frame generation. |
| `DXIL_SPIRV_CONFIG` | `wmma_rdna3_workaround` | Off | Enables FP8 emulation on RDNA 3. Machine learning frame generation (MLFG 4.0.2) requires it. FSR 4 INT8 upscaling works without it. |
| `PROTON_USE_OPTISCALER` | `0`, `1`, stable version, `nightly` or `nightly-YYYYMMDD` | Off | Enables OptiScaler and prepares its dependencies. Use `1` for the default stable release. |
| `PROTON_OPTISCALER_PROVIDER` | Absolute Linux directory | Unset | Supplies [custom providers](docs/UPSCALERS.md#custom-optiscaler-providers) to OptiScaler. |
| `PROTON_OPTISCALER_CONFIG` | `Section.Key=Value` | No overrides | Sets existing options in `OptiScaler.ini`. |
| `PROTON_OPTISCALER_NAME` | DLL filename | `dxgi.dll` | Chooses the proxy DLL name Wine uses to load OptiScaler. |

### Desktop and overlays

| Variable | Values | Default | What it does |
| --- | --- | --- | --- |
| `PROTON_ENABLE_WAYLAND` | `0` or `1` | On in a Wayland session | Selects Wine's native Wayland driver. Use `0` to run through X11 or Xwayland. |
| `WAYLANDDRV_PRIMARY_MONITOR` | Output name such as `DP-2` | Desktop preference when available | Sets the initial primary output for Wine on Wayland. |
| `PROTON_WAYLAND_CURSOR_SCALE` | `0.25` to `8.0` | `1.0` | Scales Wine bitmap cursors. A game that draws its own cursor controls its size. |
| `PROTON_WAYLAND_HIRES_SCROLL` | `0` or `1` | Off | Sends partial mouse wheel steps to the game. By default, Wineland combines them into whole steps for games that scroll too fast or ignore small movements. |
| `PROTON_WAYLAND_STEAM_OVERLAY` | `0` or `1` | On for eligible Steam games on Wayland | Enables the Linux Steam overlay bridge. Use `0` to disable the Steam overlay for that launch. |
| `PROTON_WAYLAND_OPENGL_OVERLAY` | `0` or `1` | Off | Adds the experimental OpenGL bridge when the Steam overlay is enabled. |
| `PROTON_NATIVE_STEAM` | `0` or `1` | Off | Runs the Windows Steam client under Wine. Also disables the Linux Steam overlay bridge. |
| `WINELAND_VK_TRANSLATE_DEBUG` | `0` or `1` | Off | Logs activity from the Wayland overlay bridge. Use with `PROTON_LOG=1`. |
| `WAYLANDDRV_DIRECT_TOPLEVEL` | `0` or `1` | Off | Tries a simpler presentation path for eligible fullscreen Vulkan games. The compositor decides whether to use direct scanout. |
| `PROTON_WAYLAND_SLICING` | `0` or `1` | On | Lets Wine show separate visible regions of a shared window buffer. Use `0` to test the single surface path. |
| `PROTON_NO_WM_DECORATION` | `0` or `1` | Off | Suppresses window manager decorations. |
| `WAYLANDDRV_SSD` | `0` or `1` | Allowed | Use `0` to disable compositor decorations for Wine windows on Wayland. |
| `WAYLANDDRV_SHORTCUT_INHIBIT` | `0` or `1` | Off | Allows Wine to ask the compositor to inhibit desktop shortcuts while the game grabs input. |
| `WAYLANDDRV_FOCUS_LOSS` | `0` or `1` | On | Use `0` to suppress the normal window focus loss handling when the keyboard leaves a Wine surface. |
| `DXVK_HDR` | `0`, `1` or unset | Desktop detection | Requests HDR with `1` or disables it in DXVK with `0`. A working HDR display path is still required. |
| `DXVK_NO_HDR` | `1` or unset | Desktop detection | Disables HDR reporting on Wayland. `DXVK_HDR=1` takes precedence. |

### Graphics, HUD and frame pacing

| Variable | Values | Default | What it does |
| --- | --- | --- | --- |
| `PROTON_MESA` | `0` or `1` | System Vulkan drivers | Use bundled RADV (AMD), ANV and HasVK (Intel) on x86_64. Takes priority over `PROTON_RADV`. |
| `PROTON_RADV` | `0` or `1` | System Vulkan drivers | Legacy alias for `PROTON_MESA`. |
| `AMD_USERQ` | `0` or `1` | Automatic in bundled RADV | Use `0` to select kernel queues. With `1` RADV still checks support for each engine. |
| `PROTON_HUD` | `0` or `1` to `5`, optionally followed by HUD items | Off | Shows a performance preset. Append `,hide` to start hidden. |
| `DXVK_HUD` | Comma separated HUD items, `0`, `1` or `full` | Generated from the Proton preset if set | Selects HUD items directly and takes precedence over `PROTON_HUD`. |
| `PROTON_FRAME_RATE` | FPS, `0` for the default or `-1` to disable | Unset | Sets a frame limit for DXVK and VKD3D-Proton. |
| `DXVK_FRAME_RATE` | FPS | Unset | Takes first priority for the shared frame limit. |
| `VKD3D_FRAME_RATE` | FPS | Unset | Takes priority over `PROTON_FRAME_RATE` when `DXVK_FRAME_RATE` is unset. |
| `PROTON_DXVK_LOWLATENCY` | `0` or `1` | Off | Selects the bundled DXVK Low Latency build when available. |
| `PROTON_DXVK_SAREK` | `0` or `1` | Automatic on older Vulkan hardware | Selects the bundled DXVK Sarek build when available. |
| `DXVK_SAREK_BACKEND` | `auto`, `vulkan` or `opengl` | `auto` | Selects Sarek's rendering backend. To force OpenGL, use `PROTON_DXVK_SAREK=1 DXVK_SAREK_BACKEND=opengl %command%`. |
| `PROTON_D7VK_DDRAW` | `0` or `1` | Off | Uses D7VK for 32 bit DirectDraw when included in the build. |
| `PROTON_LOCAL_SHADER_CACHE` | `0` or `1` | Off | Places shader caches in the game's Steam shader cache directory when the launcher supplies one. |
| `DXVK_CONFIG` | DXVK option string | Renderer defaults | Wineland supports `d3d11.computeCbvAsSsbo = True` for testing Direct3D 11 compute issues with descriptor heaps. |
| `VKD3D_CONFIG` | Comma separated flags | Renderer and driver defaults | Wineland supports `no_nv_heap_cbv_bda` to disable its NVIDIA compute workaround. See the [graphics guide](docs/GRAPHICS_AND_KERNEL.md#nvidia-descriptor-heaps). |
| `DXVK_NVAPI_VKREFLEX` | `0` or `1` | Off | Loads the bundled Vulkan Reflex layer on NVIDIA when NVAPI is enabled. |
| `ENABLE_VKBASALT` | `0` or `1` | Off | Enables the bundled vkBasalt Vulkan effects layer. |
| `PYROVEIL` | `0` or `1` | Off | Enables the bundled PyroVeil Vulkan layer. |
| `PYROVEIL_CONFIG` | Filename or absolute path | Layer default | Selects a PyroVeil configuration. Relative names refer to the bundled hacks directory. |

### Audio, input and media

| Variable | Values | Default | What it does |
| --- | --- | --- | --- |
| `PROTON_USE_PIPEWIRE` | `0` or `1` | On | Selects native PipeWire. Use `0` to try PulseAudio followed by ALSA. |
| `WINEALSA_CHANNELS` | Positive channel count or `0` | Device default | Sets a channel limit for Wine's ALSA driver. |
| `WINEALSA_SPATIAL` | `0` or `1` | Off | Allows a wider input layout with an ALSA channel limit so Wine can downmix it. |
| `PROTON_MMDEV_FAKE_EXCLUSIVE` | `0` or `1` | Off | Lets a game open a shared audio stream when it requests exclusive access. |
| `PROTON_PREFER_SDL` | `0` or `1` | Off | Uses SDL for controller input and disables Steam Input and hidraw for that launch. |
| `PROTON_USE_SDL` | `0` or `1` | Unset | Alias for `PROTON_PREFER_SDL`. If both are set, this one wins. |
| `PROTON_NO_STEAMINPUT` | `0` or `1` | Off unless SDL input is forced | Disables Wine's Steam Input path. |
| `PROTON_EMULATE_STEAMINPUT` | `0` or `1` | Off | Presents SDL controllers with a Steam Input virtual controller identity. |
| `PROTON_SPOOF_STEAMINPUT_VIDPID` | `0` or `1` | Game dependent | Reports an Xbox 360 USB identity for Steam Input virtual controllers. |
| `PROTON_USE_TABTIP` | `0` or `1` | Off | Starts Wine's touch keyboard helper with the desktop. |
| `PROTON_USE_XALIA` | `0` or `1` | Automatic for supported windows on X11. Off on native Wayland. | Enables the Xalia controller interface for keyboard and mouse applications. |
| `PROTON_ENABLE_HIDRAW` | `1` or a list of `0xVID/0xPID` pairs | Device detection | Requests direct hidraw access for the listed controllers or for all eligible controllers. |
| `PROTON_DISABLE_HIDRAW` | `1` or a list of `0xVID/0xPID` pairs | Device and game dependent | Disables hidraw for the listed controllers or for all controllers. |
| `PROTON_ENABLE_MEDIACONV` | `0` or `1` | Off unless requested | Enables Proton's media converter for games that need it. |
| `PROTON_MEDIA_FORCE_GST` | `0` or `1` | Game dependent | Requests GStreamer for Media Foundation byte streams handled by Wine. |
| `PROTON_GST_VIDEO_ORIENTATION` | GStreamer orientation such as `vertical-flip` | Video format | Overrides video orientation in Wine's GStreamer playback path. |

### Runtime and compatibility

| Variable | Values | Default | What it does |
| --- | --- | --- | --- |
| `PROTON_NO_NTSYNC` | `0` or `1` | Off | Use `1` to disable NTSync even when the kernel supports it. |
| `PROTON_USE_WOW64` | `0` or `1` | Package and game dependent | Requests Wine's WoW64 mode for 32 bit applications on x86_64. |
| `PROTON_USE_ARM64` | `0` or `1` | On when available on ARM64 | Selects the native ARM64 Wine binaries included in the package. |
| `PROTON_NATIVE_AGS` | `0` or `1` | Off | Loads the game's native AMD GPU Services DLL with Wine's AMD driver interfaces. |
| `PROTON_FORCE_NVAPI` | `0` or `1` | Game dependent | Forces NVAPI support, including on other vendors' drivers, for compatibility testing. |
| `PROTON_NVIDIA_LIBS` | `0` or `1` | Off | Selects the bundled NVIDIA CUDA, NVENC, NVML and OptiX libraries together when available. |
| `PROTON_NVIDIA_NVCUDA` | `0` or `1` | Off unless needed by NVENC or OptiX | Selects the bundled CUDA library. |
| `PROTON_NVIDIA_NVENC` | `0` or `1` | Off | Selects the bundled NVIDIA video encoding library. |
| `PROTON_NVIDIA_NVML` | `0` or `1` | On with the NVIDIA driver | Selects NVIDIA management library support. OptiX also requests it. |
| `PROTON_NVIDIA_NVOPTIX` | `0` or `1` | Off | Selects the bundled NVIDIA OptiX library. |
| `PROTON_NVIDIA_LIBS_NO_32BIT` | `0` or `1` | Off outside WoW64 mode | Skips the optional 32 bit NVIDIA libraries. WoW64 mode always skips them. |
| `PROTON_HIDE_APU` | `0` or `1` | Game dependent | Makes AMD GPU Services report an integrated GPU without the APU flag. |
| `PROTON_HIDE_INTEL_GPU` | `0` or `1` | Game dependent | Makes Wine report an AMD GPU identity in place of Intel's. |
| `PROTON_HIDE_VANGOGH_GPU` | `0` or `1` | Game dependent | Makes Wine report a Radeon Vega identity for the Steam Deck GPU. |
| `PROTON_CPU_TOPOLOGY` | CPU topology such as `8` | Host or game default | Overrides how many processors Wine reports to the game. |
| `PROTON_HEAP_ZERO_MEMORY` | `0` or `1` | Off unless requested | Clears newly allocated Wine heap memory for applications that expect it. |
| `PROTON_SET_STEAM_DRIVE` | `0` or `1` | Off | Maps the Steam installation to drive `T:`. |
| `PROTON_DISCORD_BRIDGE` | `0` or `1` | Off | Starts the Discord bridge so a Windows game can publish activity to the Linux client. |
| `PROTONFIXES_DISABLE` | Set or unset | Unset | Skips the Protonfixes game scripts. Remove the variable to restore them. |
| `PROTON_ADD_CONFIG` | Comma separated compatibility flags | Unset | Adds launcher options such as `wow64` or `optiscaler`. |

### Wine environment variables

| Variable | Values | Default | What it does |
| --- | --- | --- | --- |
| `WINE_AUDIO_DRIVER` | Ordered driver names such as `pulse,alsa` | Wine's driver selection | Overrides the order in which Wine tries audio drivers. |
| `WINE_DLSS_PROVIDER` | Absolute Linux directory | Automatic when requested | Supplies NVIDIA DLSS libraries. |
| `WINE_FFX_PROVIDER` | Absolute Linux directory | Automatic when requested | Supplies compatible FidelityFX SDK libraries. |
| `WINE_FSR4_LITE` | `0` or `1` | Automatic on eligible AMD systems with only integrated graphics | Selects the Lite model with a compatible FSR 4 provider. An explicit provider leaves this choice to you. |
| `WINE_FSR4_PROVIDER` | Absolute Linux file path | Automatic when requested | Supplies your own `amdxcffx64.dll`. |
| `WINE_FULLSCREEN_FSR` | `0`, `1` or `lite` | Off | Enables spatial upscaling through Wine's fullscreen path. |
| `WINE_FULLSCREEN_FSR_CUSTOM_MODE` | `WIDTHxHEIGHT` | Unset | Offers a custom render resolution for fullscreen scaling. |
| `WINE_FULLSCREEN_FSR_MODE` | `ultra`, `quality`, `balanced` or `performance` | No single preset | Offers a resolution for the selected scaling ratio. |
| `WINE_FULLSCREEN_FSR_STRENGTH` | Integer | `2` | Adjusts sharpening in Wine's fullscreen scaler. |
| `WINE_HIDE_AMD_CPU` | `0` or `1` | On for selected games | Changes the CPU vendor reported to Windows applications on supported AMD systems. |
| `WINE_HIDE_AMD_GPU` | `0` or `1` | Game dependent | Reports an NVIDIA GPU identity for compatibility with games that choose a different path on AMD. |
| `WINE_WAYLAND_EDID` | `output:/path/to/edid` | Automatic | Supplies a monitor's binary EDID file. Separate multiple output and path pairs with commas. |
| `WINE_WAYLAND_NO_SYNCOBJ` | Set or unset | Unset | Disables explicit synchronization for Wine's shared Wayland buffers. Remove the variable to restore automatic detection. |
| `WINE_WMCLASS` | App identifier | Steam App ID when available | Supplies the fallback identifier Wine uses for its desktop window class or Wayland app ID. |
| `WINE_XESS_PROVIDER` | Absolute Linux directory | Automatic when requested | Supplies Intel XeSS libraries. |

<a name="wine-fullscreen-upscaling"></a>
The `WINE_FULLSCREEN_FSR*` settings control Wine's older fullscreen scaler.
Wineland disables that path on native Wayland. See the [upscaling guide](docs/UPSCALERS.md#wine-fullscreen-upscaling).
