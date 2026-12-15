#include <stdio.h>
#include <jpeglib.h>

static size_t fixture_jpeg(void) {
    struct jpeg_compress_struct c;
    struct jpeg_error_mgr error;
    unsigned char *data = NULL;
    unsigned long bytes = 0;
    c.err = jpeg_std_error(&error);
    jpeg_create_compress(&c);
    jpeg_mem_dest(&c, &data, &bytes);
    c.image_width = scenario("wrong_shape") ? 320 : 640;
    c.image_height = 480;
    c.input_components = 3;
    c.in_color_space = JCS_RGB;
    jpeg_set_defaults(&c);
    jpeg_start_compress(&c, TRUE);
    unsigned char black[640 * 3] = {0};
    JSAMPROW row = black;
    while (c.next_scanline < c.image_height) jpeg_write_scanlines(&c, &row, 1);
    jpeg_finish_compress(&c);
    assert(bytes < sizeof(pixels));
    memcpy(pixels, data, bytes);
    free(data);
    jpeg_destroy_compress(&c);
    if (scenario("bad_magic")) pixels[0] = 0;
    if (scenario("missing_eoi")) bytes -= 2;
    if (scenario("truncated")) bytes /= 2;
    if (scenario("foreign_tail")) pixels[bytes++] = 1;
    return bytes;
}
