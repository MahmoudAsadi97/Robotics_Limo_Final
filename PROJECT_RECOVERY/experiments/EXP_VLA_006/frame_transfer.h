/* One process handles one frame. Only this owned, packed RGB array leaves the decoder. */
static unsigned char rgb_frame[WIDTH * HEIGHT * 3];

static int send_frame(const char *mode, size_t jpeg_size, long long receipt,
                      const char *jpeg_sha, const char *rgb_sha) {
    size_t sent = 0;
    while (sent < sizeof(rgb_frame)) {
        ssize_t part = write(STDOUT_FILENO, rgb_frame + sent, sizeof(rgb_frame) - sent);
        if (part < 0 && errno == EINTR) continue;
        if (part <= 0) { perror("RGB pipe write"); return 1; }
        sent += (size_t)part;
    }
    fprintf(stderr,
        "{\"experiment\":\"EXP_VLA_006\",\"mode\":\"%s\",\"width\":%d,\"height\":%d,"
        "\"fourcc\":\"MJPG\",\"rgb_encoding\":\"RGB8\",\"rgb_bytes\":%zu,\"jpeg_bytes\":%zu,"
        "\"receipt_unix_ns\":%lld,\"jpeg_sha256\":\"%s\",\"rgb8_sha256\":\"%s\"}\n",
        mode, WIDTH, HEIGHT, sent, jpeg_size, receipt, jpeg_sha, rgb_sha);
    return 0;
}

/* Generate one deterministic, nonuniform color JPEG entirely in RAM. */
static int fixture_frame(void) {
    struct jpeg_compress_struct c;
    struct jpeg_error_mgr errors;
    unsigned char *encoded = NULL;
    unsigned long bytes = 0;
    c.err = jpeg_std_error(&errors);
    jpeg_create_compress(&c);
    jpeg_mem_dest(&c, &encoded, &bytes);
    c.image_width = WIDTH;
    c.image_height = HEIGHT;
    c.input_components = 3;
    c.in_color_space = JCS_RGB;
    jpeg_set_defaults(&c);
    jpeg_set_quality(&c, 85, TRUE);
    jpeg_start_compress(&c, TRUE);
    unsigned char row[WIDTH * 3];
    while (c.next_scanline < c.image_height) {
        for (size_t x = 0; x < WIDTH; ++x) {
            row[3*x] = (unsigned char)(x * 255 / (WIDTH - 1));
            row[3*x + 1] = (unsigned char)(c.next_scanline * 255 / (HEIGHT - 1));
            row[3*x + 2] = ((x / 32 + c.next_scanline / 32) % 2) ? 224 : 32;
        }
        JSAMPROW line = row;
        jpeg_write_scanlines(&c, &line, 1);
    }
    jpeg_finish_compress(&c);
    jpeg_destroy_compress(&c);
    char jpeg_sha[65], rgb_sha[65];
    int ok = !digest(encoded, bytes, jpeg_sha) && !rgb_digest(encoded, bytes, rgb_sha, rgb_frame);
    free(encoded);
    if (!ok) return 1;
    return send_frame("fixture", bytes, ns(CLOCK_REALTIME), jpeg_sha, rgb_sha);
}
