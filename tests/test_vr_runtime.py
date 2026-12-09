"""Exercise the OpenVR runtime extension queries without a headset."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class VrRuntimeTests(unittest.TestCase):
    def test_extension_queries(self):
        source = (ROOT / "vrclient_x64/unixlib.cpp").read_text()
        helpers = source[source.index("template<typename Query>\nstatic bool query_runtime_extensions"):
                         source.index("static int vk_device_rank")]
        with tempfile.TemporaryDirectory(prefix="vr-runtime-") as directory:
            path = Path(directory) / "test.cpp"
            binary = path.with_suffix("")
            path.write_text(HARNESS.replace("ACTUAL_HELPERS", helpers))
            command = shlex.split(os.environ.get("CXX", "c++"))
            subprocess.run(command + ["-std=c++17", str(path), "-o", str(binary)], check=True, timeout=30)
            subprocess.run([str(binary)], check=True, timeout=30)


HARNESS = r"""
#include <cassert>
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <sstream>
#include <string>
#include <vector>
struct VkExtensionProperties { char extensionName[256]; uint32_t specVersion; };
enum VkResult { VK_SUCCESS, VK_INCOMPLETE, VK_ERROR };
#define WARN(...) ((void)0)
ACTUAL_HELPERS

int main()
{
    std::string required = "VK_KHR_external_memory_fd";
    for (unsigned int i = 0; i < 300; ++i) required += " VK_KHR_external_memory_fd";
    const std::string optional = "VK_KHR_external_semaphore_fd VK_NOT_SUPPORTED";
    std::string extensions;
    unsigned int calls = 0;
    assert(query_runtime_extensions([&](uint32_t type, uint32_t capacity, char *buffer, uint32_t *needed)
    {
        const auto &value = type ? optional : required;
        ++calls;
        *needed = value.size() + 1;
        if (capacity < *needed) return false;
        memcpy(buffer, value.c_str(), *needed);
        return true;
    }, extensions));
    assert(calls == 3 && extensions == required + " " + optional);

    std::vector<VkExtensionProperties> supported = {
        {"VK_KHR_external_memory_fd", 1}, {"VK_KHR_external_semaphore_fd", 1}
    };
    auto names = filter_extensions(extensions, supported);
    assert(names.size() == 2);
    assert(map_extensions(names, false) == "VK_KHR_external_memory_fd VK_KHR_external_semaphore_fd");
    assert(map_extensions(names) == "VK_KHR_external_memory_win32 VK_KHR_external_semaphore_win32");
    assert(filter_extensions("   ", supported).empty());
    assert(map_extensions({}).empty());

    assert(query_runtime_extensions([](uint32_t type, uint32_t capacity, char *buffer, uint32_t *needed)
    {
        if (type) return false;
        *needed = 1;
        buffer[0] = 0;
        return true;
    }, extensions) && extensions.empty());

    unsigned int compositor_calls = 0;
    assert(query_compositor_extensions([&](char *buffer, uint32_t capacity)
    {
        ++compositor_calls;
        if (!capacity) return uint32_t(4);
        if (capacity < optional.size() + 1) return uint32_t(optional.size() + 1);
        memcpy(buffer, optional.c_str(), optional.size() + 1);
        return uint32_t(optional.size() + 1);
    }, extensions));
    assert(compositor_calls == 3 && extensions == optional);

    unsigned int enum_calls = 0;
    std::vector<VkExtensionProperties> enumerated;
    assert(query_supported_extensions([&](uint32_t *count, VkExtensionProperties *props)
    {
        ++enum_calls;
        if (!props) { *count = supported.size(); return VK_SUCCESS; }
        if (enum_calls == 2) return VK_INCOMPLETE;
        memcpy(props, supported.data(), supported.size() * sizeof(*props));
        *count = supported.size();
        return VK_SUCCESS;
    }, enumerated));
    assert(enum_calls == 4 && enumerated.size() == 2);
}
"""
