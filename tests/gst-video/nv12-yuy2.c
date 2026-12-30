/* Build with cc nv12-yuy2.c $(pkg-config --cflags --libs gstreamer-video-1.0)
 * Run with Wineland's libgstvideo-1.0 on LD_LIBRARY_PATH. */
#include <gst/video/video.h>
#include <string.h>

static void
convert (GstVideoFrame *src, GstVideoFrame *dst, guint threads, gboolean async)
{
  GstStructure *options = gst_structure_new ("GstVideoConverter",
      GST_VIDEO_CONVERTER_OPT_THREADS, G_TYPE_UINT, threads,
      GST_VIDEO_CONVERTER_OPT_ASYNC_TASKS, G_TYPE_BOOLEAN, async,
      GST_VIDEO_CONVERTER_OPT_SRC_WIDTH, G_TYPE_INT, dst->info.width, NULL);
  GstVideoConverter *converter =
      gst_video_converter_new (&src->info, &dst->info, options);

  g_assert_nonnull (converter);
  gst_video_converter_frame (converter, src, dst);
  if (async)
    gst_video_converter_frame_finish (converter);
  gst_video_converter_free (converter);
}

static void
check_frame (gint width, gint height)
{
  static const guint threads[] = { 1, 2, 3, 0 };
  GstVideoInfo in, out;
  GstVideoFrame src, dst;
  GstBuffer *input, *output;
  guint8 *reference;
  guint32 seed = 13;
  gsize i;

  /* Keep padding on every plane and check it along with the active pixels. */
  gst_video_info_set_format (&in, GST_VIDEO_FORMAT_NV12, width + 16, height);
  gst_video_info_set_format (&out, GST_VIDEO_FORMAT_YUY2, width + 8, height);
  in.chroma_site = out.chroma_site = GST_VIDEO_CHROMA_SITE_MPEG2;
  out.width = width;
  input = gst_buffer_new_allocate (NULL, in.size, NULL);
  output = gst_buffer_new_allocate (NULL, out.size, NULL);
  g_assert_true (gst_video_frame_map (&src, &in, input, GST_MAP_READWRITE));
  g_assert_true (gst_video_frame_map (&dst, &out, output, GST_MAP_WRITE));
  for (i = 0; i < in.size; i++) {
    seed = 1664525 * seed + 1013904223;
    ((guint8 *) src.data[0])[i] = seed >> 24;
  }

  /* Cropping the right padding forces the single-threaded generic filters. */
  memset (dst.data[0], 0xa5, out.size);
  convert (&src, &dst, 1, FALSE);
  reference = g_memdup2 (dst.data[0], out.size);

  /* Same data and strides, this time with no crop. */
  src.info.width = width;
  for (i = 0; i < G_N_ELEMENTS (threads); i++) {
    memset (dst.data[0], 0xa5, out.size);
    convert (&src, &dst, threads[i], i == 2);
    if (memcmp (dst.data[0], reference, out.size))
      g_error ("%dx%d with threads=%u differs from the generic converter",
          width, height, threads[i]);
  }

  g_free (reference);
  gst_video_frame_unmap (&src);
  gst_video_frame_unmap (&dst);
  gst_buffer_unref (input);
  gst_buffer_unref (output);
}

int
main (int argc, char **argv)
{
  gst_init (&argc, &argv);
  check_frame (2, 2);
  check_frame (4, 6);
  check_frame (18, 800);
  check_frame (66, 802);
  check_frame (1920, 1080);
  check_frame (3840, 2160);
  gst_deinit ();
  return 0;
}
