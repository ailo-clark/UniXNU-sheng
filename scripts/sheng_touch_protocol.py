"""Stage the pinned ShengNovatekTouch sources with the sheng stock protocol fix."""

from pathlib import Path
import shutil
import subprocess


PATCH_NAME = 'sheng-stock-touch-protocol.patch'


def stage_stock_touch_protocol(device, output):
    driver = device / 'drivers/ShengNovatekTouch'
    for source in ('NvtProtocol.c', 'NvtProtocol.h', 'Test/nvt-protocol.c'):
        target = output / source
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(driver / source, target)

    patch = (device / 'scripts' / PATCH_NAME).resolve()
    subprocess.run(['patch', '-f', '-F', '0', '-p1', '-i', str(patch)], cwd=output, check=True)
    return output / 'NvtProtocol.c'
