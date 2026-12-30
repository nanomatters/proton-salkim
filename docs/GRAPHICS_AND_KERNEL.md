# Graphics and the optional Salkim kernel

## Bundled Mesa Vulkan drivers

Wineland uses your system's Vulkan drivers by default. To use the bundled
Mesa drivers for AMD (RADV) and Intel (ANV and HasVK), add this Steam launch
option.

```sh
PROTON_MESA=1 %command%
```

The standard x86_64 packages include 32-bit and 64-bit drivers. ARM64 packages
use system drivers. Wineland leaves OpenGL and other vendors' Vulkan drivers
alone and respects explicit Vulkan driver selections.

`PROTON_RADV` is a legacy alias for `PROTON_MESA`. Both enable the same
AMD and Intel drivers. If both are set, `PROTON_MESA` takes priority.
Set `PROTON_MESA=0` to use system drivers for a game.

The bundled drivers follow Mesa development and work with supported
distribution kernels. The AMD optimisations below depend on the interfaces
your kernel advertises.

### Sparse texture streaming

A game can keep parts of a large texture in memory and change which tiles are
backed as you move around. Control Resonant makes many of these changes while
you turn the camera. RADV combines adjacent compatible bindings so there are
fewer mappings to update. This also helps on a distribution kernel.

With the matching AMDGPU interface, RADV can send several updates in one
kernel call. This covers tile bindings as well as clearing or setting up
sparse resource mappings. Separate synchronization support lets the driver
avoid waiting for unrelated rendering work. Without the matching capabilities,
RADV uses the ordinary mapping and synchronization paths.

### AMD user queues

A user queue lets RADV write jobs into a GPU queue directly. On supported
hardware, separate graphics queues can give frame generation's presentation
work a turn while a longer rendering job is queued. The game and its frame
generation implementation determine how much that helps.

Bundled RADV checks graphics and compute separately. It considers GFX11 and
GFX12 devices, the kernel's advertised queue support, the required firmware
data and the availability of a kernel queue for fallback. An engine that fails
those checks uses kernel submission. This check is independent of sparse
mapping support.

To compare with kernel submission while keeping the same RADV build, use this launch option.

```sh
PROTON_MESA=1 AMD_USERQ=0 %command%
```

Remove `AMD_USERQ=0` to restore automatic selection. Setting `AMD_USERQ=1`
still requires the hardware and kernel checks to pass.

## NTSync and I/O completion ports

NTSync lets Wine use the Linux kernel for Windows synchronization. Wine tries
it when `/dev/ntsync` is available. An I/O completion port is a queue where a
Windows application can collect completed work, for example reads from disk.
A separate Salkim kernel extension lets Wine post and collect those completions
without a round trip through wineserver for each one.

Wine checks for this extension independently of ordinary NTSync. With ordinary
NTSync alone, wineserver continues to manage completion ports. If the device
itself is unavailable, Wine uses its other synchronization paths.
`PROTON_NO_NTSYNC=1` disables NTSync for comparison. These features also work
on systems with Intel or NVIDIA graphics. [Salkim kernel](https://github.com/nanomatters/kernel-salkim).

## NVIDIA descriptor heaps

On the proprietary NVIDIA driver, VKD3D-Proton keeps descriptor heaps off by
default on versions older than `620.70.06`. `VKD3D_CONFIG=descriptor_heap`
opts in on an older driver that supports the feature. `VKD3D_CONFIG=no_descriptor_heap`
selects the other path for comparison.

With descriptor heaps active on `620.70.06` or newer, Wineland uses device
addresses for certain Direct3D 12 compute shader constants. This works around
stale data reads. `VKD3D_CONFIG=no_nv_heap_cbv_bda` disables just that workaround.

DXVK has a separate, experimental option for Direct3D 11 compute shaders when
descriptor heaps are available. It is off by default. To try it for one game,
use this launch option.

```sh
DXVK_CONFIG="d3d11.computeCbvAsSsbo = True" %command%
```
