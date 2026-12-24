#!/usr/bin/env python3
"""Recover the exact Data seed from the authenticated AB boot artifact."""

import argparse
import hashlib
import io
import struct
import zipfile
import zlib
from pathlib import Path

from asn1crypto import cms, pem, x509
from pyfatfs.PyFatFS import PyFatBytesIOFS
from uefi_firmware import efi_compressor


BOOT_SHA256 = 'a0ca223a9dff8c379e830142f2f2cd3665d09da038c08ee89fde2c0e47d0e8db'
SEED_SHA256 = '066f33622541e81b44351659a91ae5f91527ff91d5cddb4e2a257f70ef9a2374'
HEADER = struct.Struct('<8sQII')
ENTRY = struct.Struct('<II')


def rewrap(directory):
    with zipfile.ZipFile(directory / 'prior.zip') as archive:
        if archive.namelist() != ['boot-12gb.img.cms']:
            raise ValueError('Unexpected entries in the original Actions artifact')
        envelope = cms.ContentInfo.load(archive.read('boot-12gb.img.cms'))

    recipients = envelope['content']['recipient_infos']
    if len(recipients) != 1 or recipients[0].name != 'ktri':
        raise ValueError('Expected a single RSA key-transport recipient')
    recipient = recipients[0].chosen
    if recipient['key_encryption_algorithm']['algorithm'].dotted != '1.2.840.113549.1.1.1':
        raise ValueError('Unexpected original key-transport algorithm')

    _, _, der = pem.unarmor((directory / 'runner-recipient.pem').read_bytes())
    certificate = x509.Certificate.load(der)
    key = bytes.fromhex((directory / 'wrapped-message-key.hex').read_text())
    if len(key) != 384:
        raise ValueError('The runner RSA key wrap has the wrong length')
    new_recipient = cms.KeyTransRecipientInfo({
        'version': recipient['version'],
        'rid': cms.RecipientIdentifier(name='issuer_and_serial_number', value={
            'issuer': certificate.issuer,
            'serial_number': certificate.serial_number,
        }),
        'key_encryption_algorithm': recipient['key_encryption_algorithm'],
        'encrypted_key': key,
    })
    content = envelope['content']
    content['recipient_infos'] = cms.RecipientInfos([
        cms.RecipientInfo(name='ktri', value=new_recipient),
    ])
    envelope['content'] = content
    (directory / 'boot-for-runner.cms').write_bytes(envelope.dump())


def fat_image(boot):
    if boot[:8] != b'ANDROID!' or struct.unpack_from('<I', boot, 40)[0] != 4:
        raise ValueError('Expected an Android v4 boot image')
    size, ramdisk_size = struct.unpack_from('<II', boot, 8)
    if ramdisk_size or size > len(boot) - 4096:
        raise ValueError('Expected the embedded ramdisk transport')

    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    combined = decoder.decompress(boot[4096:4096 + size])
    if not decoder.eof:
        raise ValueError('The original boot kernel stream is incomplete')

    marker = b'UNXNFAT1'
    offset = combined.find(marker)
    while 0 <= offset <= len(combined) - HEADER.size:
        _, decoded, chunk, count = HEADER.unpack_from(combined, offset)
        if (chunk == 1024**2 and 0 < decoded <= 1024**3 and not decoded % 512
                and count == (decoded + chunk - 1) // chunk):
            break
        offset = combined.find(marker, offset + 1)
    else:
        raise ValueError('The boot image has no valid embedded FAT payload')

    filesystem = io.BytesIO()
    end = HEADER.size + count * ENTRY.size
    for index in range(count):
        start, length = ENTRY.unpack_from(combined, offset + HEADER.size + index * ENTRY.size)
        if start < end or length < 8 or offset + start + length > len(combined):
            raise ValueError('Invalid compressed FAT chunk')
        end = start + length
        data = combined[offset + start:offset + end]
        plain = efi_compressor.EfiDecompress(data, len(data))
        if len(plain) != min(chunk, decoded - index * chunk):
            raise ValueError('Unexpected decompressed chunk length')
        filesystem.write(plain)
    filesystem.seek(0)
    return filesystem


def recover(directory):
    boot = (directory / 'prior-boot.img').read_bytes()
    if hashlib.sha256(boot).hexdigest() != BOOT_SHA256:
        raise ValueError('The source boot image differs from the tested boot')
    with PyFatBytesIOFS(fat_image(boot)) as filesystem:
        path = '/'
        for expected in ('efi', 'unixnu', 'payloads', 'scratch-data.img'):
            matches = [name for name in filesystem.listdir(path) if name.casefold() == expected]
            if len(matches) != 1:
                raise ValueError(f'Missing expected boot payload entry: {expected}')
            path = path.rstrip('/') + '/' + matches[0]
        with filesystem.openbin(path, 'r') as stream:
            seed = stream.read()
    if seed[:8] != b'DBRDISK1' or hashlib.sha256(seed).hexdigest() != SEED_SHA256:
        raise ValueError('The original Data seed does not match the installed boot')
    (directory / 'data.dbr').write_bytes(seed)
    print('Exact preserved Data seed SHA-256:', SEED_SHA256)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('rewrap', 'recover'))
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    (rewrap if args.action == 'rewrap' else recover)(args.directory)


if __name__ == '__main__':
    main()
