# EXP_UVC_018 · Alternative color transport, software preflight only

The existing kernel transport delivered 148 buffers on the four-buffer 640×480 MJPEG profile at 29.90 Hz. Of these, 147 were below the 250 ms reported source-age limit and 15 passed the run's JPEG boundary-marker check. That result closed the need for a physical libuvc comparison. EXP_UVC_018 opened zero camera devices and retained zero frames. [Kernel profile result](../EXP_RGB_STREAM_016/live-20261211T121827Z-vga30-v8g_y8oz/summary.json)

Cached USB descriptors and `stat` identified `2bc5:0557` at port `1-3.2`, USB node `/dev/bus/usb/001/005`. Its mode was 0666, and the nonroot operator had read/write permission. Both control and streaming interfaces were bound to `uvcvideo`. The pinned `/usr/local` build of libuvc provides `uvc_wrap` to open an already specified file descriptor. Inspection of its `uvc_release_if` implementation showed a call to `libusb_release_interface` followed by `libusb_attach_kernel_driver` on successful release. Runtime claims, stream behavior, actual rebinding and timestamp provenance through libuvc remain untested. [Metadata and hashes](preflight.json)

The software fixture compiled and linked the installed headers and library inside the pinned, nonroot classroom container, with no USB bus or video device mounted. It disabled USB discovery, resolved the exact-FD and kernel-reattachment symbols, initialized a library context and closed it. Run the following in the private checkout to reproduce it. [Preflight runner](preflight.py) · [Native fixture](probe.c)

```bash
python3 -B PROJECT_RECOVERY/experiments/EXP_UVC_018/preflight.py
```

Orbbec's DC1 profile selects the color function at `2bc5:0557` with MJPEG and 640×480 at 30 Hz. Its ROS libuvc driver's image header uses a host timestamp sampled during publishing. Cadence from callbacks or receipt time alone cannot establish exposure-to-decision age. [Device profile](https://github.com/orbbec/ros_astra_camera/blob/210f530144314da7c70072215bacba12130d9b20/launch/dabai_dc1.launch#L12-L48) · [Driver timestamp assignment](https://github.com/orbbec/ros_astra_camera/blob/210f530144314da7c70072215bacba12130d9b20/src/uvc_camera_driver.cpp#L700-L712)
