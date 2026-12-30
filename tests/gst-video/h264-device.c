/* Build with cc -Wl,--export-dynamic h264-device.c $(pkg-config --cflags --libs gstreamer-check-1.0 libavutil libavcodec)
 * Run with Wineland's gst-libav plugin. The two FFmpeg stubs avoid GPU access. */
#include <gst/check/gstharness.h>
#include <libavcodec/avcodec.h>
#include <libavutil/hwcontext.h>

static int attempts, destroyed, packet_error;

static void
destroy_device (void *opaque, uint8_t *data)
{
  destroyed++;
  g_free (data);
}

int
av_hwdevice_ctx_create (AVBufferRef **out, enum AVHWDeviceType type,
    const char *name, AVDictionary *options, int flags)
{
  g_assert_cmpint (type, ==, AV_HWDEVICE_TYPE_VULKAN);
  if (++attempts == 1) {
    *out = NULL;
    return AVERROR_EXTERNAL;
  }

  *out = av_buffer_create (g_malloc0 (sizeof (AVHWDeviceContext)),
      sizeof (AVHWDeviceContext), destroy_device, NULL, AV_BUFFER_FLAG_READONLY);
  g_assert_nonnull (*out);
  return 0;
}

int
avcodec_send_packet (AVCodecContext *context, const AVPacket *packet)
{
  int ret = packet_error;

  if (!packet)
    return 0;
  g_assert_nonnull (context->hw_device_ctx);
  packet_error = 0;
  return ret;
}

static GstHarness *
open_decoder (void)
{
  GstHarness *h = gst_harness_new ("avdec_h264");

  gst_harness_set_src_caps_str (h, "video/x-h264,stream-format=byte-stream,"
      "alignment=au,width=320,height=240,framerate=30/1");
  return h;
}

static void
fail_packet (GstHarness *h, int err)
{
  GstBuffer *buf = gst_buffer_new_allocate (NULL, 16, NULL);

  GST_BUFFER_PTS (buf) = 0;
  packet_error = err;
  gst_harness_push (h, buf);
  g_assert_cmpint (packet_error, ==, 0);
}

int
main (int argc, char **argv)
{
  GstHarness *first, *second;

  gst_init (&argc, &argv);

  /* Retry after a failed device creation. */
  gst_harness_teardown (open_decoder ());
  first = open_decoder ();
  g_assert_cmpint (attempts, ==, 2);

  /* Overlapping decoders need separate devices. */
  second = open_decoder ();
  g_assert_cmpint (attempts, ==, 3);
  fail_packet (second, AVERROR (EIO));
  gst_harness_teardown (second);
  g_assert_cmpint (destroyed, ==, 1);

  /* A bad packet still leaves a usable device for the next movie. */
  fail_packet (first, AVERROR_INVALIDDATA);
  gst_harness_teardown (first);
  first = open_decoder ();
  g_assert_cmpint (attempts, ==, 3);

  fail_packet (first, AVERROR_EXTERNAL);
  gst_harness_teardown (first);
  g_assert_cmpint (destroyed, ==, 2);
  gst_harness_teardown (open_decoder ());
  g_assert_cmpint (attempts, ==, 4);
  g_assert_cmpint (destroyed, ==, 2);
  gst_deinit ();
  g_assert_cmpint (destroyed, ==, 3);
  return 0;
}
