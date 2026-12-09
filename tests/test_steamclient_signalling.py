"""Exercise the callback queue with ordinary and result-bearing callbacks."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SignallingTests(unittest.TestCase):
    def test_callback_order_and_sizing(self):
        source = (ROOT / "lsteamclient/unixlib.cpp").read_text()
        entries = source[source.index("struct callback_entry\n"):source.index("static const struct callback_def *find_first_callback_def_by_id")]
        funcs = source[source.index("template< typename Params >\nstatic NTSTATUS steamclient_next_callback("):
                       source.index("static void *(*p_CreateInterface)")]
        with tempfile.TemporaryDirectory(prefix="steamclient-signalling-") as directory:
            path = Path(directory) / "test.cpp"
            binary = path.with_suffix("")
            path.write_text(HARNESS.replace("ACTUAL_ENTRIES", entries).replace("ACTUAL_FUNCTIONS", funcs))
            command = shlex.split(os.environ.get("CXX", "c++"))
            subprocess.run(command + ["-std=c++17", "-pthread", "-I" + str(ROOT / "wine/include"),
                                      str(path), "-o", str(binary)], check=True, timeout=30)
            subprocess.run([str(binary)], check=True, timeout=30)


HARNESS = r"""
#include <cassert>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <pthread.h>
#include "wine/list.h"

using NTSTATUS = uint32_t;
using ULONG_PTR = uintptr_t;
enum { ORDINARY = 1, CALL_CREATE_CONNECTION_SIGNALING = 16, SEND_SIGNAL, RELEASE };
struct callback { uint32_t type, size, value; };
using callback_before_delivery_func_t = bool (*)(struct callback *, uint64_t);
using callback_set_result_func_t = void (*)(uint64_t, uint64_t);
struct next_params {
    uint32_t size;
    struct callback *callback;
    uint64_t set_result_context, set_result_function;
    bool _ret;
};
struct result_params { uint64_t function, result, context; };

ACTUAL_ENTRIES
ACTUAL_FUNCTIONS

static unsigned int prepare_count;
static uint64_t result_value;
static bool prepare_callback(struct callback *cb, uint64_t context)
{
    ++prepare_count;
    cb->value = result_value + context;
    return true;
}

static void set_result(uint64_t value, uint64_t context)
{
    result_value = value + context;
}

static void enqueue(uint32_t type, callback_before_delivery_func_t before,
                    callback_set_result_func_t result, uint64_t context)
{
    auto *entry = (callback_entry *)calloc(1, sizeof(callback_entry));
    assert(entry);
    entry->callback.type = type;
    entry->callback.size = sizeof(callback);
    entry->before_delivery = before;
    entry->set_result = result;
    entry->context = context;
    list_add_tail(&callbacks, &entry->entry);
}

static void deliver_result(next_params &params, uint64_t value)
{
    result_params result = {params.set_result_function, value, params.set_result_context};
    assert(!steamclient_set_callback_result(&result, false));
}

int main()
{
    struct callback cb = {};
    next_params params = {};
    enqueue(CALL_CREATE_CONNECTION_SIGNALING, prepare_callback, set_result, 2);
    enqueue(SEND_SIGNAL, prepare_callback, set_result, 3);
    enqueue(ORDINARY, nullptr, nullptr, 0);
    enqueue(RELEASE, prepare_callback, set_result, 4);

    /* A size query must not deliver or prepare the callback. */
    assert(!steamclient_next_callback(&params, false));
    assert(params._ret && params.size == sizeof(cb) && !prepare_count);
    params.callback = &cb;
    assert(!steamclient_next_callback(&params, false));
    assert(params._ret && cb.type == CALL_CREATE_CONNECTION_SIGNALING && prepare_count == 1);
    auto create = params;

    /* Nested calls can still process unrelated callbacks.  The signalling
       callbacks remain in order while the create result is outstanding. */
    assert(!steamclient_next_callback(&params, false));
    assert(params._ret && cb.type == ORDINARY && prepare_count == 1);
    assert(!steamclient_next_callback(&params, false) && !params._ret);
    deliver_result(create, 10);
    assert(result_value == 12);

    params.size = sizeof(cb);
    assert(!steamclient_next_callback(&params, false));
    assert(params._ret && cb.type == SEND_SIGNAL && cb.value == 15 && prepare_count == 2);
    deliver_result(params, 20);
    params.size = sizeof(cb);
    assert(!steamclient_next_callback(&params, false));
    assert(params._ret && cb.type == RELEASE && cb.value == 27 && prepare_count == 3);
    deliver_result(params, 0);
    assert(!steamclient_next_callback(&params, false) && !params._ret);
    assert(list_empty(&callbacks));
}
"""
