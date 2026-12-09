"""Check format translation and creation of app-consumed OpenXR swapchains."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class OpenXRSwapchainTests(unittest.TestCase):
    def test_app_consumed_swapchains(self):
        source = (ROOT / "wineopenxr/openxr_loader.c").read_text()
        formats = source[source.index("static XrResult map_vulkan_formats_to_dxgi("):
                         source.index("XrResult WINAPI xrCreateSwapchain(")]
        # The regular format function shares the same helper.
        create = source[source.index("XrResult WINAPI xrCreateAppConsumedSwapchainEXT("):
                        source.index("static void release_d3d12_resources(")]
        with tempfile.TemporaryDirectory(prefix="openxr-swapchains-") as directory:
            path = Path(directory) / "test.c"
            binary = path.with_suffix("")
            path.write_text(HARNESS.replace("ACTUAL_FUNCTIONS", formats + create))
            command = shlex.split(os.environ.get("CC", "cc"))
            subprocess.run(command + ["-std=c11", str(path), "-o", str(binary)], check=True, timeout=30)
            subprocess.run([str(binary)], check=True, timeout=30)


HARNESS = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef uint64_t XrSession, XrSwapchain, XrAppConsumedSwapchainEXT;
typedef int32_t XrResult, BOOL;
typedef uintptr_t ULONG_PTR;
#define WINAPI
#define TRUE 1
#define TRACE(...) ((void)0)
#define WARN(...) ((void)0)
#define ERR(...) ((void)0)
#define XR_FAILED(r) ((r) < 0)
#define XR_SUCCEEDED(r) ((r) >= 0)
enum {
    XR_SUCCESS, XR_SESSION_LOSS_PENDING = 3, XR_ERROR_OUT_OF_MEMORY = -1,
    XR_ERROR_SIZE_INSUFFICIENT = -2, XR_ERROR_RUNTIME_FAILURE = -3,
    XR_ERROR_SWAPCHAIN_FORMAT_UNSUPPORTED = -4, XR_ERROR_HANDLE_INVALID = -5
};
enum { SESSION_TYPE_VULKAN, SESSION_TYPE_D3D11, SESSION_TYPE_D3D12 };
enum {
    VK_FORMAT_UNDEFINED = 0, DXGI_FORMAT_UNKNOWN = 0, DXGI_COLOR = 28, VK_COLOR = 37,
    XR_TYPE_APP_CONSUMED_SWAPCHAIN_PROPERTIES_EXT = 1000877004,
    XR_SWAPCHAIN_USAGE_MUTABLE_FORMAT_BIT = 1, XR_SWAPCHAIN_USAGE_COLOR_ATTACHMENT_BIT = 2,
    XR_SWAPCHAIN_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT = 4
};
typedef struct { int session_type; } wine_XrSession;
typedef struct { int marker; } XrSwapchainFormatsEnumerateInfoEXT;
typedef struct {
    uint64_t usageFlags;
    int64_t format;
} XrAppConsumedSwapchainCreateInfoEXT;
typedef struct {
    int type;
    void *next;
    uint64_t usageFlags;
    int64_t format;
    uint32_t width, height, arraySize, mipCount, sampleCount;
} XrAppConsumedSwapchainPropertiesEXT;
typedef struct {
    XrSwapchain host_swapchain;
    wine_XrSession *session;
    BOOL app_consumed;
    uint64_t usage_flags;
    int64_t format;
    uint32_t width, height, array_size, mip_count, sample_count;
} wine_XrSwapchain;
struct xrCreateAppConsumedSwapchainEXT_params {
    XrSession session;
    const XrAppConsumedSwapchainCreateInfoEXT *createInfo;
    XrAppConsumedSwapchainEXT *appConsumedSwapchain;
    XrResult result;
};
struct xrGetAppConsumedSwapchainPropertiesEXT_params {
    XrAppConsumedSwapchainEXT appConsumedSwapchain;
    XrAppConsumedSwapchainPropertiesEXT *properties;
    XrResult result;
};
struct xrDestroyAppConsumedSwapchainEXT_params {
    XrAppConsumedSwapchainEXT appConsumedSwapchain;
    XrResult result;
};
struct xrEnumerateSwapchainFormats_params {
    XrSession session;
    uint32_t formatCapacityInput, *formatCountOutput;
    int64_t *formats;
    XrResult result;
};
struct xrEnumerateSwapchainFormats2EXT_params {
    XrSession session;
    XrSwapchainFormatsEnumerateInfoEXT *enumerateInfo;
    uint32_t formatCapacityInput, *formatCountOutput;
    int64_t *formats;
    XrResult result;
};

static wine_XrSession current_session;
static wine_XrSession *wine_session_from_handle(XrSession handle)
{
    assert(handle == 42);
    return &current_session;
}
static wine_XrSwapchain *wine_swapchain_from_app_consumed_swapchain_handle(XrAppConsumedSwapchainEXT handle)
{
    return (wine_XrSwapchain *)(uintptr_t)handle;
}
static int64_t map_format_vulkan_to_dxgi(int64_t format)
{
    return format == VK_COLOR ? DXGI_COLOR : DXGI_FORMAT_UNKNOWN;
}
static int64_t map_format_dxgi_to_vulkan(int64_t format)
{
    return format == DXGI_COLOR ? VK_COLOR : VK_FORMAT_UNDEFINED;
}
static BOOL is_vulkan_format_depth(int64_t format) { return 0; }

static unsigned int allocations, destroys, active_swapchains;
static bool fail_properties, unsupported_properties;
static XrResult creation_result;
static void *checked_calloc(size_t count, size_t size)
{
    void *ret = calloc(count, size);
    if (ret) ++allocations;
    return ret;
}
static void *checked_malloc(size_t size)
{
    void *ret = malloc(size);
    if (ret) ++allocations;
    return ret;
}
static void checked_free(void *data)
{
    if (data) { assert(allocations); --allocations; }
    free(data);
}

static void create_host(struct xrCreateAppConsumedSwapchainEXT_params *params)
{
    assert(params->session == 42);
    assert(params->createInfo->format == VK_COLOR);
    *params->appConsumedSwapchain = 70;
    ++active_swapchains;
    params->result = creation_result;
}
static void properties_host(struct xrGetAppConsumedSwapchainPropertiesEXT_params *params)
{
    wine_XrSwapchain *swapchain = wine_swapchain_from_app_consumed_swapchain_handle(params->appConsumedSwapchain);
    assert(swapchain->host_swapchain == 70);
    assert(params->properties->type == XR_TYPE_APP_CONSUMED_SWAPCHAIN_PROPERTIES_EXT);
    if (fail_properties) { params->result = XR_ERROR_RUNTIME_FAILURE; return; }
    params->properties->format = unsupported_properties ? 123 : VK_COLOR;
    params->properties->width = 128;
    params->properties->height = 64;
    params->properties->arraySize = params->properties->mipCount = params->properties->sampleCount = 1;
    params->result = XR_SUCCESS;
}
static void destroy_host(struct xrDestroyAppConsumedSwapchainEXT_params *params)
{
    assert(wine_swapchain_from_app_consumed_swapchain_handle(params->appConsumedSwapchain)->host_swapchain == 70);
    assert(active_swapchains);
    --active_swapchains;
    ++destroys;
    params->result = XR_SUCCESS;
}
static XrResult enumerate_host(uint32_t capacity, uint32_t *count, int64_t *formats)
{
    *count = 2;
    if (!capacity) return XR_SUCCESS;
    if (capacity < *count) return XR_ERROR_SIZE_INSUFFICIENT;
    formats[0] = VK_COLOR;
    formats[1] = 123;
    return XR_SUCCESS;
}
static void enumerate1(struct xrEnumerateSwapchainFormats_params *params)
{
    params->result = enumerate_host(params->formatCapacityInput, params->formatCountOutput, params->formats);
}
static void enumerate2(struct xrEnumerateSwapchainFormats2EXT_params *params)
{
    assert(params->enumerateInfo->marker == 1);
    params->result = enumerate_host(params->formatCapacityInput, params->formatCountOutput, params->formats);
}
#define call_xrCreateAppConsumedSwapchainEXT create_host
#define call_xrGetAppConsumedSwapchainPropertiesEXT properties_host
#define call_xrDestroyAppConsumedSwapchainEXT destroy_host
#define call_xrEnumerateSwapchainFormats enumerate1
#define call_xrEnumerateSwapchainFormats2EXT enumerate2
#define UNIX_CALL_CHECKED(name, params) call_##name(params)
#define calloc checked_calloc
#define malloc checked_malloc
#define free checked_free
ACTUAL_FUNCTIONS
#undef calloc
#undef malloc
#undef free

int main(void)
{
    XrSwapchainFormatsEnumerateInfoEXT info = {1};
    XrAppConsumedSwapchainPropertiesEXT props = {.type = XR_TYPE_APP_CONSUMED_SWAPCHAIN_PROPERTIES_EXT};
    XrAppConsumedSwapchainEXT handle;
    uint32_t count;
    int64_t formats[2] = {-1, -1};
    for (int session_type = SESSION_TYPE_VULKAN; session_type <= SESSION_TYPE_D3D12; ++session_type)
    {
        current_session.session_type = session_type;
        bool d3d = session_type != SESSION_TYPE_VULKAN;
        XrAppConsumedSwapchainCreateInfoEXT create = {
            .usageFlags = XR_SWAPCHAIN_USAGE_COLOR_ATTACHMENT_BIT,
            .format = d3d ? DXGI_COLOR : VK_COLOR
        };
        assert(xrEnumerateSwapchainFormats2EXT(42, &info, 0, &count, NULL) == XR_SUCCESS);
        assert(count == (d3d ? 1 : 2));
        assert(xrEnumerateSwapchainFormats2EXT(42, &info, 2, &count, formats) == XR_SUCCESS);
        assert(formats[0] == (d3d ? DXGI_COLOR : VK_COLOR));
        assert(!allocations);

        creation_result = XR_SUCCESS;
        assert(xrCreateAppConsumedSwapchainEXT(42, &create, &handle) == XR_SUCCESS);
        wine_XrSwapchain *swapchain = wine_swapchain_from_app_consumed_swapchain_handle(handle);
        assert(swapchain->app_consumed && swapchain->width == 128 && swapchain->height == 64);
        assert(xrGetAppConsumedSwapchainPropertiesEXT(handle, &props) == XR_SUCCESS);
        assert(props.format == (d3d ? DXGI_COLOR : VK_COLOR));
        struct xrDestroyAppConsumedSwapchainEXT_params destroy = {.appConsumedSwapchain = handle};
        destroy_host(&destroy);
        checked_free(swapchain);
        assert(!allocations && !active_swapchains);

        fail_properties = true;
        handle = 999;
        assert(xrCreateAppConsumedSwapchainEXT(42, &create, &handle) == XR_ERROR_RUNTIME_FAILURE);
        assert(handle == 999 && !allocations && !active_swapchains);
        fail_properties = false;
        if (d3d)
        {
            unsupported_properties = true;
            assert(xrCreateAppConsumedSwapchainEXT(42, &create, &handle) == XR_ERROR_SWAPCHAIN_FORMAT_UNSUPPORTED);
            assert(handle == 999 && !allocations && !active_swapchains);
            unsupported_properties = false;
        }
    }
    assert(destroys == 8);
}
"""
