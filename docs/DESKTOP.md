# Desktop, audio and controllers

## Native Wayland

Wineland selects Wine's Wayland driver when you launch a game in a Wayland
session. This also applies to launchers such as Battle.net, Ubisoft Connect and
Rockstar Games Launcher. Wine can share a frame drawn by one process with a
window owned by another. This is how browser content, login dialogs and menus
can appear together in the same launcher window.

Wine also handles tray icons and application menus. Games can switch between
fullscreen and borderless windows or move between monitors with different
display scales. Alt+Tab returns control to the desktop.

To use Xwayland for a particular game, enter this in Steam's launch options.

```sh
PROTON_ENABLE_WAYLAND=0 %command%
```

### The initial monitor

On KDE Plasma and GNOME, Proton reads the configured primary monitor. On niri
it reads the focused monitor. On COSMIC it uses the display you selected for
X11 games, even when the game itself runs on native Wayland. Proton checks
once at launch. Wine uses its usual choice if Proton cannot identify a single
output. Your desktop settings stay in place.

To choose a monitor yourself, use the connector name from your desktop's display
settings. This example starts a game on `DP-2` when it follows the primary monitor.

```sh
WAYLANDDRV_PRIMARY_MONITOR=DP-2 %command%
```

### Cursor size, fullscreen and HDR

`PROTON_WAYLAND_CURSOR_SCALE=2` doubles the size of Wine bitmap cursors. It
also accepts fractions. Mouse sensitivity, cursors drawn by the game and
cursor shapes supplied by the desktop each follow their own settings.

Wine reports the desktop's HDR state to games when the display and compositor
provide it. For eligible fullscreen Vulkan games, `WAYLANDDRV_DIRECT_TOPLEVEL=1`
tries a simpler surface layout. The compositor still decides whether the game
can use direct scanout. Overlays, recording and colour conversion can affect
that decision.

## Steam overlays and the Windows Steam client

For Steam games on native Wayland, Wineland enables the Vulkan overlay bridge
when the Linux Steam overlay is available. To disable the Steam overlay for a
single launch, use the following option.

```sh
PROTON_WAYLAND_STEAM_OVERLAY=0 %command%
```

For an OpenGL game, `PROTON_WAYLAND_OPENGL_OVERLAY=1` enables an experimental
bridge. It needs the main overlay switch and Steam's overlay renderer. See the
[OpenGL overlay guide](../vklayers/README.opengl-overlay.md).

Use `PROTON_NATIVE_STEAM=1` when launching the **Windows Steam client inside
Wine**. It lets the real `steam.exe` run and disables the Linux Steam overlay
bridge for that launch. A game launched from the usual Linux Steam client can
use the normal defaults.

## PipeWire and controllers

Native PipeWire audio is enabled by default. Wine tracks playback and recording
devices and follows changes to the desktop's default device while an application
is running. It sends Windows audio device notifications and can rediscover
devices after a PipeWire restart.

USB DualSense and DualSense Edge controllers have an audio interface as well as
an input interface. Wine connects the two so games with audio haptics can find
the right device. This feature requires USB and support from the game.

To try PulseAudio with ALSA as a fallback, use this launch option.

```sh
PROTON_USE_PIPEWIRE=0 %command%
```

Remove it to return to the default. An explicit `WINE_AUDIO_DRIVER` setting
takes precedence. See the [Proton controller guide](CONTROLLERS.md) for how
games access controllers and how to select an input device.
