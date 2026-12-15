/* Included after the one-buffer probe's digest() function. */
#include <jpeglib.h>
#include <setjmp.h>
#include <stdlib.h>

struct decoder {
    struct jpeg_decompress_struct jpeg;
    struct jpeg_error_mgr error;
    jmp_buf failed;
};

static void jpeg_failure(j_common_ptr jpeg) {
    struct decoder *d = jpeg->client_data;
    (*jpeg->err->output_message)(jpeg);
    longjmp(d->failed, 1);
}

/* Check physical EOI consumption, clean entropy decoding and full RGB output. */
static int rgb_digest(const unsigned char *buf, size_t len, char hex[65]) {
    if (len < 4 || buf[0] != 0xff || buf[1] != 0xd8) return -1;
    struct decoder *d = calloc(1, sizeof(*d));
    if (d == NULL) return -1;
    d->jpeg.err = jpeg_std_error(&d->error);
    d->jpeg.client_data = d;
    d->error.error_exit = jpeg_failure;
    if (setjmp(d->failed)) {
        jpeg_destroy_decompress(&d->jpeg);
        free(d);
        return -1;
    }
    int result = -1;
    jpeg_create_decompress(&d->jpeg);
    jpeg_mem_src(&d->jpeg, buf, len);
    if (jpeg_read_header(&d->jpeg, TRUE) != JPEG_HEADER_OK ||
        d->jpeg.image_width != WIDTH || d->jpeg.image_height != HEIGHT) goto done;
    d->jpeg.out_color_space = JCS_RGB;
    if (!jpeg_start_decompress(&d->jpeg) || d->jpeg.output_components != 3 ||
        d->jpeg.output_width != WIDTH || d->jpeg.output_height != HEIGHT) goto done;
    unsigned char *rgb = (*d->jpeg.mem->alloc_large)((j_common_ptr)&d->jpeg, JPOOL_PERMANENT,
                                                     WIDTH * HEIGHT * 3);
    while (d->jpeg.output_scanline < HEIGHT) {
        JSAMPROW row = rgb + d->jpeg.output_scanline * WIDTH * 3;
        if (jpeg_read_scanlines(&d->jpeg, &row, 1) != 1) goto done;
    }
    if (!jpeg_finish_decompress(&d->jpeg) || d->error.num_warnings) goto done;
    if (d->jpeg.src->bytes_in_buffer > len) goto done;
    size_t end = len - d->jpeg.src->bytes_in_buffer;
    if (end < 2 || buf[end - 2] != 0xff || buf[end - 1] != 0xd9) goto done;
    for (size_t i = end; i < len; ++i)
        if (buf[i] != 0 && buf[i] != 0xff) goto done;
    result = digest(rgb, WIDTH * HEIGHT * 3, hex);
done:
    jpeg_destroy_decompress(&d->jpeg);
    free(d);
    return result;
}
