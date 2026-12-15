/* Software-only linkage fixture for the installed camera backend. */
#include <dlfcn.h>
#include <libusb-1.0/libusb.h>
#include <libuvc/libuvc.h>
#include <stdio.h>
#include <unistd.h>

int main(void) {
    if (!geteuid() || !access("/dev/bus/usb", F_OK) || !access("/dev/video0", F_OK)
        || !access("/dev/dabai-rgb", F_OK)) return 1;
    if (!dlsym(RTLD_DEFAULT, "uvc_wrap") || !dlsym(RTLD_DEFAULT, "libusb_attach_kernel_driver")) return 1;
    if (libusb_set_option(NULL, LIBUSB_OPTION_NO_DEVICE_DISCOVERY)) return 1;
    uvc_context_t *ctx = NULL;
    if (uvc_init(&ctx, NULL) != UVC_SUCCESS) return 1;
    uvc_exit(ctx);
    printf("{\"libuvc_header_version\":\"%s\",\"uvc_context_initialized\":true,"
           "\"uvc_wrap_available\":true,\"usb_discovery_enabled\":false,"
           "\"sensor_opens\":0,\"frames\":0}\n", LIBUVC_VERSION_STR);
    return 0;
}
