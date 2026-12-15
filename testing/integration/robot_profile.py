"""Read-only lab inventory and launch compatibility. Never opens serial devices."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

IMAGES = {
    'first': 'sha256:ba683c62c16e853ba6bd3fce0d8a1d0bbda43ef8a0ee53dab5e98bc6bef1a4fa',
    'second': 'sha256:02e330184201eb334bfb20b6838e957ff10736dbf30a24d4d21c9b5dc4e19ceb',
}
# Existing launcher compatibility only. No profile certifies readiness or permits motion.
PROFILES = {
    'limo003367': ('16', 'first', {'course'}),
    'limo003520': ('14', 'second', {'hallway'}),
}

# Separate from image compatibility. Each entry refers to actual lab evidence
# for the matching unit. Neither a dashboard action nor a CLI flag can supply it.
COMMISSIONING = {}

# Only the attended supervisor uses this integration. The legacy course
# scripts keep their independent launcher allowlist.
LIVE_PROFILES = {
    'LM-003520': dict(host='limo003520',image=IMAGES['second'],base='/dev/ttyTHS0',
                      local_stop_node='limo_touch_stop',domain=93),
}


def physical_config(unit):
    profile=LIVE_PROFILES.get(unit['label'])
    if not profile or any(unit[k]!=profile[k] for k in ('host','image','base')):
        raise ValueError('Missing or mismatched supervised hardware profile')
    return profile


def touch_env(unit):
    """Resolve the panel by USB identity even if Linux renumbers input devices."""
    physical_config(unit)
    panel=Path('/dev/input/by-id/usb-QDtech_MPI7003-event-if00').resolve(strict=True)
    if (not panel.is_char_device() or panel.parent!=Path('/dev/input')
            or not re.fullmatch('event[0-9]+',panel.name)):
        raise ValueError('Unexpected touch panel device')
    sysfs=Path('/sys/class/input')/panel.name/'device'
    if [(sysfs/p).read_text().strip() for p in ('name','id/vendor','id/product')]!=[
            'QDtech MPI7003','0484','5750']:
        raise ValueError('Touchscreen identity mismatch')
    return dict(LIMO_TOUCH=str(panel),LIMO_TOUCH_GID=str(panel.stat().st_gid))


def commissioning(unit):
    item = COMMISSIONING.get(unit['label'])
    if item is None:
        return None
    import math
    if (item['image']!=unit['image'] or item['local_stop_node']!=physical_config(unit)['local_stop_node']
            or not math.isfinite(item['loss_stop_s']) or item['loss_stop_s']<=0
            or not math.isfinite(item['loss_stop_m']) or item['loss_stop_m']<0
            or not all(Path(item[k]).is_file() for k in ('stopping_record','calibration_record'))):
        raise ValueError('Incomplete physical commissioning evidence for '+unit['label'])
    # Bind the reviewed calibration to the exact camera, LiDAR and fixed
    # transforms on disk. A successful stationary TF check is insufficient.
    from sensor_tf import mount_digest, profile
    calibration=json.loads(Path(item['calibration_record']).read_text())
    digest=mount_digest(profile(unit['label']))
    if (calibration.get('unit')!=unit['label'] or calibration.get('absolute_mount_verified') is not True
            or calibration.get('mount_sha256')!=digest):
        raise ValueError('Measured calibration does not match the deployed sensor mounts')
    return dict(item,mount_sha256=digest)


def read_fields(path, names):
    fields = {}
    for line in path.read_text().splitlines():
        key, sep, value = line.partition('=')
        if sep and key in names:
            if key in fields:
                raise ValueError('Duplicate '+key)
            fields[key] = value.strip().strip('"').strip("'")
    return fields


def identify(host, lab, jazzy):
    if not re.fullmatch(r'limo[0-9]{6}',host):
        raise ValueError('Unrecognized LIMO hostname')
    digits = host[4:]
    domain = lab.get('ROS_DOMAIN_ID','')
    port = jazzy.get('LIMO_BASE_PORT','')
    if (lab.get('ROBOT_NAME') != 'LM-'+digits or
            jazzy.get('LIMO_NAMESPACE') != 'limo_pro_'+str(int(digits))):
        raise ValueError('Robot label, hostname and namespace disagree')
    if (not re.fullmatch('[0-9]{1,3}',domain) or int(domain)>232 or
            jazzy.get('ROS_DOMAIN_ID') != '42' or port != 'ttyTHS0'):
        raise ValueError('Unexpected domain or chassis port. Review lab configuration.')
    expected, image, modes = PROFILES.get(host,(None,None,set()))
    if expected and domain != expected:
        raise ValueError('Lab domain differs from reviewed profile')
    return dict(host=host, label=lab['ROBOT_NAME'], namespace=jazzy['LIMO_NAMESPACE'],
                lab_domain=int(domain), jazzy_domain=42, base='/dev/'+port,
                image=IMAGES.get(image), launcher_modes=sorted(modes))


def local():
    return identify(os.uname().nodename,
                    read_fields(Path('/etc/limo/robot.env'), {'ROBOT_NAME','ROS_DOMAIN_ID'}),
                    read_fields(Path('/etc/limo-jazzy/limo-jazzy.env'),
                                {'LIMO_NAMESPACE','ROS_DOMAIN_ID','LIMO_BASE_PORT'}))


def require(mode):
    profile = local()
    if mode=='live':
        physical_config(profile)
        if not commissioning(profile) or not Path(profile['base']).is_char_device():
            raise ValueError('Live drive requires unit-specific commissioning and the reviewed controller')
        return profile
    if mode not in profile['launcher_modes'] or not Path(profile['base']).is_char_device():
        raise ValueError(f"{mode} launch unavailable for {profile['host']}. Review unit commissioning.")
    return profile


def offline_image():
    installed = subprocess.check_output(['docker','image','ls','--no-trunc','-q'],
                                        text=True, timeout=10).splitlines()
    preferred = PROFILES.get(os.uname().nodename,(None,'second'))[1]
    for image in [IMAGES[preferred], *IMAGES.values()]:
        if image in installed:
            return image
    raise ValueError('No reviewed offline image installed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', nargs='?', default='inventory',
                        choices=('inventory','offline-image','course','hallway'))
    action = parser.parse_args().action
    if action == 'offline-image':
        print(offline_image())
    elif action != 'inventory':
        print(require(action)['image'])
    else:
        profile = local()
        profile.update(base_present=Path(profile['base']).is_char_device(),
                       lidar=str(Path('/dev/ydlidar').resolve()),
                       camera_present=Path('/dev/video0').is_char_device(),
                       motion_verified=False)
        print(json.dumps(profile,indent=2))


if __name__ == '__main__':
    try:
        main()
    except (OSError,ValueError,subprocess.SubprocessError) as error:
        sys.exit(str(error))
