# Upscalers and frame generation

## Use the shared libraries

To let Wineland use newer upscaler libraries, add this Steam launch option or
save the setting in your [Proton configuration](../README.md#how-do-i-set-an-option).

```sh
PROTON_UPSCALER_UPGRADE=1 %command%
```

Upgrades are off by default. Each Wineland build specifies the versions it
uses. On an eligible x86_64 launch, Proton checks which components it can use.

| Component | When Proton prepares it |
| --- | --- |
| AMD FSR 4 driver provider and FidelityFX SDK | On compatible AMD GPUs. The SDK supplies game libraries. The driver package supplies the FSR 4 implementation. |
| NVIDIA DLSS | On NVIDIA GPUs with the required cooperative matrix support. The installed NVIDIA NGX runtime stays in use. |
| Intel XeSS | On Intel, AMD and NVIDIA GPUs with the required integer dot product support. |

Wine checks the game's library and its available replacement before choosing
which to load. Newer game libraries and unrecognised DLLs are left alone.
For games using these shared upgrades, nothing is copied or linked into the
game directory. Select upscaling and frame generation in the game's own settings.
A game needs to implement a feature before a library upgrade can use it.

### Downloads, offline use and disk space

A progress window appears during download and extraction. **Skip updates**
continues the launch without further downloads. Proton stores the files under
`~/.local/share/proton/components/` or `$XDG_DATA_HOME/proton/components/`.
All games use the same cache. Downloads are staged on disk beside it.

On an enabled launch, Proton verifies the installed release against its
checksums. A complete copy works offline. If an update fails, Proton tries a
previous verified release with the required files. If none is usable, the game
keeps its own libraries.

The AMD driver provider lives under `fsr/<driver-version>/`. For the driver in
this build, a partial download transfers about 470 MB. If the server requires
the entire archive, that download is about 1 GB. Proton extracts the required
DLL and removes the archive. It obtains 7-Zip if the system lacks a suitable
copy. Existing caches from the older `fsr/driver/` layout are migrated when safe.

Proton keeps the three most recently selected releases of each component.
It also protects the current release, the last good release and any release
used during the current boot. Extra copies can be removed on a later launch
after a reboot.

### FSR Lite and machine learning frame generation

On supported RDNA 2, 3 and 3.5 systems with only integrated graphics, Proton
selects the Lite model by default. Set `WINE_FSR4_LITE=0` to disable that
choice. On a compatible discrete GPU, use `WINE_FSR4_LITE=1` to request Lite.
A system with both integrated and discrete graphics gets no automatic Lite
override. When you supply `WINE_FSR4_PROVIDER` yourself, you also choose
whether to set Lite.

With a compatible provider, AMD's machine learning frame generation is
requested automatically on hardware with native FP8 support. Set
`PROTON_MLFG_UPGRADE=0` to disable that request or `1` to request it explicitly.
Upscaling and frame generation have separate versions and a game can use either
feature on its own.

On RDNA 3, MLFG 4.0.2 requires `DXIL_SPIRV_CONFIG=wmma_rdna3_workaround`
for FP8 emulation. Setting `PROTON_MLFG_UPGRADE=1` alone does not enable
emulation. FSR 4 INT8 upscaling works without the workaround.

### Show the version in the game

`PROTON_UPSCALER_INFO=1` requests the vendor's FSR and DLSS indicators.
It works even if component upgrades are off. The indicator can show the
implementation actually running while the game's menu still says FSR 3.
Which details appear depends on the library. Wineland currently has no XeSS
version indicator. For FPS or frame timing, use the [performance HUD](HUD.md).

### Supply your own files

Explicit provider paths take precedence over automatic selection. For AMD's
driver provider, `WINE_FSR4_PROVIDER` takes the absolute Linux path to the
`amdxcffx64.dll` **file**. `WINE_FFX_PROVIDER`, `WINE_DLSS_PROVIDER` and
`WINE_XESS_PROVIDER` each take an absolute Linux **directory** containing that
component's libraries.

## Wine fullscreen upscaling

Wine can also upscale the entire game image when its fullscreen scaling path is
active. This older spatial scaler uses `WINE_FULLSCREEN_FSR`. It has its own
quality and sharpening settings and works independently of the FSR library that
a game loads. Wineland disables the fullscreen scaling hack on native Wayland.

## OptiScaler

`PROTON_USE_OPTISCALER=1` selects the default stable release. To try the latest
official nightly or a particular nightly, use one of these launch options.

```sh
PROTON_USE_OPTISCALER=nightly %command%
```

```sh
PROTON_USE_OPTISCALER=nightly-20260906 %command%
```

Proton checks for nightlies at launch and verifies the download before
installation. Previous INI files are saved as `.ini.old` and
`PROTON_OPTISCALER_CONFIG` is reapplied. You can override an existing INI
entry with a value such as `Upscalers.Dx12Upscaler=fsr31`. Separate multiple
entries with a semicolon. Switch back to `1` to use stable releases.
[Official OptiScaler nightlies](https://github.com/optiscaler/OptiScaler-nightly/releases).

When OptiScaler is active, it manages its output libraries. Its dependencies
are prepared even if `PROTON_UPSCALER_UPGRADE` is off. Stable releases use
shared DLSS, FidelityFX and XeSS libraries. Nightlies use shared DLSS and their
bundled FidelityFX and XeSS versions. Both can use the AMD driver provider on
compatible hardware. Custom library paths take precedence.

The proxy and its INI live in `drive_c/windows/system32/umu` inside the prefix.
Private nightly libraries live under `umu/OptiScaler`. Nightlies also fetch
NVIDIA Streamline for combinations that require it. Its runtime DLLs and licence
notices are installed under `umu/OptiScaler/streamline`. Stable releases use
their ordinary setup.

| First download with an empty cache | Approximate size |
| --- | --- |
| Shared libraries for stable OptiScaler | 400 MB |
| Shared DLSS libraries for a nightly | 115 MB, plus OptiScaler and Streamline |
| AMD FSR 4 provider on compatible AMD hardware | 470 MB with a partial download, or 1 GB for the full archive |
| Streamline SDK for a nightly | 276 MB to download, about 10 MB installed |

Each OptiScaler prefix also uses about 59 MB for its DLSS discovery file.
Downloads are cached and a failed Streamline update keeps a working installation.

### Custom OptiScaler providers

Use an OptiScaler build that supports custom providers, such as a recent nightly.
Set `PROTON_OPTISCALER_PROVIDER` to the directory containing your provider folders.

```sh
PROTON_USE_OPTISCALER=nightly PROTON_OPTISCALER_PROVIDER="$HOME/Games/OptiScalerProviders" %command%
```

For example, place a DLL at `OptiScalerProviders/MyUpscaler/ffx/engine.dll`.
Keep any accompanying files beside it. Use regular files and directories.
Proton copies this layout into `umu/OptiScaler/custom/` in the prefix.
Unset the variable and launch with OptiScaler enabled to remove Proton's copies.
Files you added or edited in the prefix are preserved.
