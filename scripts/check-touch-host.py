#!/usr/bin/env python3
"""Host tests for the touch stack: GENI SPI register model, NVT protocol/chip model, touch core, board helpers.

Run without the cross-compiler on PATH. These are model tests; none touches hardware.
"""
import subprocess
import tempfile
from pathlib import Path

from sheng_touch_protocol import stage_stock_touch_protocol

ROOT = Path(__file__).resolve().parents[1]
FW = ROOT / '.cache/firmware/novatek/novatek_nt36532_n81a_fw_csot.bin'
CASES = [
    ('geni-spi', ['drivers/QcomGeniSpi/Test/geni-spi.c', 'drivers/QcomGeniSpi/GeniSpi.c'], []),
    ('touch-core', ['drivers/ShengNovatekTouch/Test/touch-core.c', 'drivers/ShengNovatekTouch/NvtTouchCore.c'], []),
    ('touch-board', ['kits/sheng/TouchBoardTests.c'], []),
]

with tempfile.TemporaryDirectory() as tmp:
    protocol = stage_stock_touch_protocol(ROOT, Path(tmp) / 'stock-touch')
    cases = CASES + [
        ('nvt-protocol', [protocol.parent / 'Test/nvt-protocol.c', protocol],
         [str(FW)] if FW.is_file() else []),
    ]
    for name, sources, args in cases:
        exe = Path(tmp) / name
        subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O1', '-fsanitize=address,undefined',
                        *[str(ROOT / s) for s in sources], '-o', str(exe)], check=True)
        out = subprocess.run([str(exe), *args], check=True, capture_output=True, text=True).stdout.strip().splitlines()
        print(f'{name}: {out[-1]}')
print('PASS: touch host tests (register/chip models only)')
