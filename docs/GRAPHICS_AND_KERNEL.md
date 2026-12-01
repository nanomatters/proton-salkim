# Graphics and the optional Salkim kernel

## The bundled RADV driver

Wineland normally uses your distribution's Vulkan drivers. To select the
bundled Mesa RADV driver for an AMD GPU, add this Steam launch option.

```sh
PROTON_RADV=1 %command%
```

This selects the private `radv-salkim` build for that launch. Your system's
OpenGL libraries and Vulkan drivers for other vendors stay in use. The standard
x86_64 packages include 32 bit and 64 bit RADV libraries. ARM64 packages use
the system driver. Remove the option to return to your distribution's RADV.

The bundled driver follows Mesa development and carries additional Wineland
changes. It works with supported distribution kernels. The available
optimisations depend on the interfaces your kernel advertises.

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
PROTON_RADV=1 AMD_USERQ=0 %command%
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
