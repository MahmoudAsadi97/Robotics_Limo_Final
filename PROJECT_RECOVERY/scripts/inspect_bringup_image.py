#!/usr/bin/env python3
"""Find ROS launch definitions in an inactive local Docker image streamed as an archive."""
import argparse
import hashlib
import json
from pathlib import PurePosixPath
import re
import subprocess
import tarfile


def sensor_evidence(path):
    name = str(path)
    if name in {"usr/local/bin/limo-entrypoint", "ros_entrypoint.sh"}:
        return True
    if name.endswith(("/ros2bag/verb/record.py", "/share/rosbag2_storage_mcap/package.xml",
                      "/share/rosbag2_storage_mcap/plugin_description.xml",
                      "/ament_index/resource_index/rosbag2_storage__pluginlib__plugin/rosbag2_storage_mcap")):
        return True
    if "/share/" in name:
        if path.name == "package.xml" and path.parent.name in {
            "limo_jazzy_bringup", "limo_bringup", "limo_base", "ydlidar_ros2_driver",
            "orbbec_camera", "limo_lab", "usb_cam", "tf2_ros"
        }:
            return True
        if name.endswith(("/orbbec_camera/launch/dabai.launch.py", "/limo_bringup/param/ydlidar.yaml",
                          "/limo_lab/config/ydlidar.yaml")):
            return True
    return (path.suffix in {".cpp", ".hpp"} and
            ("/limo_base/" in name or "ydlidar_ros2_driver_node" in path.name or
             path.name in {"ob_camera_node_driver.cpp", "ob_camera_node.cpp"}))


def scan_image(image, sensor_details=False):
    layers = {}
    manifest = None
    with subprocess.Popen(["docker", "image", "save", image], stdout=subprocess.PIPE) as docker:
        try:
            with tarfile.open(fileobj=docker.stdout, mode="r|*") as archive:
                for member in archive:
                    if not member.isfile():
                        continue
                    if member.name == "manifest.json":
                        manifest = json.load(archive.extractfile(member))
                        continue
                    if not (member.name.endswith("/layer.tar") or member.name.startswith("blobs/")):
                        continue
                    changes = []
                    try:
                        layer = tarfile.open(fileobj=archive.extractfile(member), mode="r|*")
                    except tarfile.ReadError:
                        continue  # OCI JSON blobs also live next to layers
                    with layer:
                        for item in layer:
                            path = PurePosixPath(item.name)
                            if path.name.startswith(".wh."):
                                changes.append(("remove", str(path)))
                            elif (item.isfile() and item.size < 1024*1024 and
                                  (str(path).endswith("/share/limo_jazzy_bringup/launch/" + path.name)
                                   or "/share/limo_base/launch/" in str(path)
                                   or "/share/limo_lab/launch/" in str(path)
                                   or ("guard" in path.name and path.suffix in {".py", ".yaml", ".cpp"}
                                       and "limo" in str(path).lower())
                                   or str(path) == "usr/lib/os-release"
                                   or (sensor_details and sensor_evidence(path)))):
                                raw = layer.extractfile(item).read()
                                lines = raw.decode("utf8", errors="replace").splitlines()
                                selected = ("PRETTY_NAME=" if path.name == "os-release" else
                                            r"package\s*=|executable\s*=|get_package_share_directory|"
                                            r"launch\.py|cmd_vel|watchdog|guard|timeout|stale|max_linear|max_angular|"
                                            r"create_timer|publish\(|remap|create_subscription")
                                if sensor_details and path.name != "os-release":
                                    selected += (r"|IncludeLaunch|PushRosNamespace|OpaqueFunction|"
                                                 r"\b(port|baudrate|topic|camera_name|frame_id|component|plugin|"
                                                 r"source|exec|depth|enable_color|enable_depth|publish_tf|"
                                                 r"serial_port|auto_reconnect|param_file|namespace)\b|"
                                                 r"openPort|turnOn|turnOff|startScan|stopScan|startStream|"
                                                 r"SetMotionCommand|sendFrame|writeData|on_cmd|cmdCall|"
                                                 r"get_package_share|ComposableNode|DeclareLaunchArgument|"
                                                 r"SetControlMode|EnableCommand|motion_mode|cmd_mode|"
                                                 r"use_hardware_time|create_service|"
                                                 r"ComponentContainer|color_fps|depth_fps|point_cloud|"
                                                 r"(--topics|storage-id|['\"]topics['\"]|rosbag2_storage_mcap|mcap_plugin|"
                                                 r"get_default_storage_id|storage_preset_profile|record_options\.topics)|"
                                                 r"<(name|version|exec_depend|depend)>")
                                changes.append(("put", str(path), {
                                    "sha256": hashlib.sha256(raw).hexdigest(),
                                    "relevant_lines": [{"line": n, "text": line.strip()[:260]}
                                                       for n,line in enumerate(lines, 1)
                                                       if re.search(selected, line, re.I)]}))
                    layers[member.name] = changes
        finally:
            docker.stdout.close()
        if docker.wait() != 0:
            raise RuntimeError("docker image save failed")
    if manifest is None or len(manifest) != 1:
        raise ValueError("a single-image Docker manifest is required")
    files = {}
    for layer_name in manifest[0]["Layers"]:
        changes = layers[layer_name]
        for op, key, *_ in changes:
            if op == "remove":
                path = PurePosixPath(key)
                target = path.parent if path.name == ".wh..wh..opq" else path.with_name(path.name[4:])
                files = {f:v for f,v in files.items() if f != str(target) and target not in PurePosixPath(f).parents}
        files.update({c[1]:c[2] for c in changes if c[0] == "put"})
    return {"config": manifest[0]["Config"], "tags": manifest[0]["RepoTags"], "files": files}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", help="locally installed image tag or ID")
    parser.add_argument("--sensor-details", action="store_true",
                        help="also review sensor dependencies, entry points and driver source when shipped")
    args = parser.parse_args()
    print(json.dumps(scan_image(args.image, args.sensor_details), indent=2))
