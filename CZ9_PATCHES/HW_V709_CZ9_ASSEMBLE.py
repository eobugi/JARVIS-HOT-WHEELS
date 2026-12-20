#!/usr/bin/env python3
"""Assemble an isolated CZ9 V709 pilot from cryptographically anchored inputs.
No production changes, package installation, network requests or deletions.
"""
import argparse
import base64
import hashlib
import io
import os
import shutil
import stat
import subprocess
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

BASE = 'HW_V705_ROBOCZA.zip'
OVERLAY = 'HW_V705_V709_ROBOCZY_PATCH.zip'
V304 = 'JARVIS_V304_TEST_KOLEKCJI_51.zip'
PROTOCOL = 'prospective_protocol.json'
APP = 'HOT_WHEELS_V104_PREVIEW'
HASH = {
    BASE: '5103036b4d8ac0fd6c5064c186684a0ba85f36335c0d349bba441d4991a211de',
    OVERLAY: '75b469fad218a660c7dd533f19324face68702af14af0d223939b59ffa2cd11a',
    V304: '8f5ecf2b13ac50363fd8b54f0dd7ecc25c3e5fb389f36cb93fe23713d65bbce7',
    PROTOCOL: 'f4c018ed8128b060bd4e32efae10d850b371713348c9c363d323927a5acb732b',
    'HW_V709_CZ9_RETRY_RECON_R1.patch': 'f9d2f1782a4846e56949bfdce6dd4ddbd246784af5b8696641a1e4342d6c5ecb',
    'HW_V709_CZ9_VISUAL_RECON_R2.patch': 'd1f5c3fb0aac3d0f9648c523bc21ebd05d40475ab6bc189a3427d5ce9b4f3de1',
    'HW_V709_CZ9_BODY_RECON_R3.patch': 'eb50e876c6df0a832fb8f0d9e6618625a6caeb857f7a5c1441570174ba3efdff',
    'HW_V709_CZ9_REFERENCE_CURATION_R4.patch': '32ab7dff4caee785c32ca80e0e44cb52b8e2cf3042aca990309a4e53a4c7725e',
    'catalog_index.json': '70654062cc30e4301a0fdcc54a6707daaa1bc5157b8b253f9efd0e86f23cfe1e',
    'fandom_acquire_v709.py': '943c3cb2b1a30b6f8fbb4689eb44833410eecfb6e6b52c4f3d88be862aa506b4',
    'fandom_bank_v709.py': 'ebf2cd63cbcf539624c95a210faffb1fabafb2bf54a6e7416b1f9442dcd8c2b0',
    'fandom_batch_v709.py': 'b4d9feb7cc6ae510881593ad2525ffa40a69d968842b2b3b158812c6901bcefe',
    'test_fandom_batch_v709.py': '6305fcd9bb02f313b4cd12b625ae6834635606bff7924c4d6f7b80301eb04fbf',
    'test_fandom_overload_v709.py': 'd74057c0024fcf6f62a0c669cd5051f9ad6a76674aba9d99f4970023e553775c',
    'photo_retry_v709.py': '1beb2ace8642833a74d094eeb0b8701846b64a9a87ca7f31d6b0adc96618cdfe',
    'photo_visual_v709.py': 'bfb3abce72f42b58f58ae3cd495a7281615774bbab4e4d2c192fe1854dd33ce7',
    'photo_body_v709.py': '3b512040357d0776aa3b279b3f9f27360119829637d9a6c8699640210ecdd470',
    'reference_curation_v709.py': '42f3ba41936e1f9ee3af70353aeaee8bd5f415820db86cfccc998d9e8858ccff',
}
PATCHES = [n for n in HASH if n.endswith('.patch')]
COMMONS = [n for n in HASH if n.startswith('fandom_') or n.startswith('test_fandom_')]
# Exact 1720-byte verified original, embedded to avoid a second tiny transfer.
PROTOCOL_B64 = 'ewogICJzY2hlbWEiOiAiamFydmlzLXYzNzQtcHJvc3BlY3RpdmUtcHJvdG9jb2wiLAogICJkZXZlbG9wbWVudF9waG90b3MiOiBbCiAgICAiOTJiOGZhZjA0MzkyYzYzYWE2NGQ2Mjc1MTgxYTA1ZDNhYmRhYzZlOTA0OThiNzJhZGE4ZDAyMzgwMDI1Y2M2OCIsCiAgICAiY2M4MDk3NjZjMzhhOTRhZmNiNjM3NWRhZjdhNmVmZjY1MTk2ZjZkMTIxNzVlMGY1OGI3NDllMDA5YzIyZmI0ZiIsCiAgICAiOWU5YThiNjU5OWZiYjg1MTc5MjhkYzk0ZjgyYWRiOTg5OTY2YzExOTA0NmVkMDUxYmFhMzhjZGFhMjA2MTI3ZSIsCiAgICAiMGE5YzhjOTFmMjM3NTYwYzNlZWQzNmZiODdlZjU2MjQ0NTU2ZjA4NTZmZDYzNTU0Y2VjYjc4NDJkYTJhNDhkMSIsCiAgICAiMGIxMzkzY2UxMjMyNWUwZjA4NDZhYWJjNDkyMGFjZWFhMjEyODU5ZmQwNDMwNGI3ZDk2MzYxZTBjZWZmYjIzZiIsCiAgICAiYjE0YmJlNzNjMmYwMzZjY2JhMTM4MDgyY2U5MjAyNjY3MGE1YTM3YTBiMTBhNjk5YWQ2ZTA2NzIxY2QwMDIxMCIsCiAgICAiZGUwZGQ3ODc5OWJmNDJjMmMwMWUwOWZiZDhiNDMwYzBiZWU2M2FkNjRmNDk4MWY0ODVhMzVlZDdkNGM0ZTAzNCIsCiAgICAiMjQyYTU1MmZmZDFjM2ZmN2YzNDg1ZTQwNTBhNTUzNTExNGQ3ZTQ3MTAzNWM2ZWEzNGQ1Nzk0MWExN2IzMWVjZSIsCiAgICAiNjI1ODdkMzY4NThkMDBjZmRhNzkwYzdhNTMzNmNkZWEzNWRiMTZkZmYwMmJlZWY1ZTc1YmExNjdiODk0MmUyNyIsCiAgICAiYjEzMjc4NzQ4YjMzMjFkZTY4MjBlYTEwMTdkMTdkZDNjYTc5Mjk1YzEzNTUzNTczYTBjZGM5OTgxNDkxNzM4NSIKICBdLAogICJmaWxlcyI6IHsKICAgICJIT1RfV0hFRUxTX1YxMDRfUFJFVklFVy9qYXJ2aXNfaHcvcmVjb2duaXRpb25fdjM3NC5weSI6ICIxMjIyMTIwNmM5MjY0NDFkZjExZjUzOTcxZTg4MGRhMGI3MDM1ODExYzAzN2NkMWQ3ZDA1Y2FjNTVkNGIzZDFjIiwKICAgICJLQVRBTE9HSS9KQVJWSVNfSE9UX1dIRUVMU19LQVRBTE9HXzFfNjRfVjI2LnppcCI6ICJhODg4YzU1MDAwYjc2OGFjNzYyNTQ2ZGQ1ZjY1YjI5NTEzMTg1MTBiYmZhZTMyODc5NzkwMjNmMGExNDYzOGIwIiwKICAgICJKQVJWSVNfSE9UX1dIRUVMU19SRVNFQVJDSF9WMjRfUFJFVklFVy9leGFtcGxlcy9yZWFsX3Bob3Rvcy92YXJpYW50X3JlZmVyZW5jZXMuanNvbiI6ICJmNGI2YTI4ODU2ZWNjZTFlODZhZGEyMjNiMWEwNTEzZjJlMWQ2YjJmMGZmZGMxMmE0YjhlNWI3ODU1ZDA5YWY5IgogIH0sCiAgInJ1bGVzIjogWwogICAgIk5ldyBjb2xsZWN0aW9uLCBub3QgYW4gYWx0ZXJuYXRlIHZpZXcgb2YgZGV2ZWxvcG1lbnQgY29sbGVjdGlvbiIsCiAgICAiRnJlZXplIGNvZGUgYW5kIGNhdGFsb2cgYmVmb3JlIGxhYmVsaW5nOyB1c2UgVjExMCBleGFjdC9uZWFyIGltYWdlIGNoZWNrcyBhcyBhbiBhZGRpdGlvbmFsIGdhdGUiLAogICAgIkZyZWV6ZSBodW1hbiByZWZlcmVuY2VzIHNlcGFyYXRlbHkgZnJvbSBjYW5kaWRhdGUgc2VsZWN0aW9uIiwKICAgICJSZXBvcnQgY29ycmVjdCBmaXJzdCBzdWdnZXN0aW9ucywgaW5jb3JyZWN0IGZpcnN0IHN1Z2dlc3Rpb25zLCBhYnN0ZW50aW9ucywgc2NvcGUgYW5kIHBoeXNpY2FsIHZhcmlhbnQgcmV2aWV3IHNlcGFyYXRlbHkiLAogICAgIkRvIG5vdCBjb3VudCBtYW51YWwgY3JvcHMgYXMgYXV0b21hdGljYWxseSBkZXRlY3RlZCBjYXJzIgogIF0sCiAgImluZGVwZW5kZW50X2hvbGRvdXRfZXhlY3V0ZWQiOiBmYWxzZQp9Cg=='

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def anchor(raw, name):
    if sha(raw) != HASH[name]:
        raise ValueError(f'SHA256 FAIL: {name}')
    return raw

def load(p, name=None):
    raw = anchor(p.read_bytes(), name or p.name)
    print(f'SHA256 PASS: {p}', flush=True)
    return raw

def valid_zip(raw, label, expected):
    z = zipfile.ZipFile(io.BytesIO(raw))
    names = z.namelist()
    if len(set(n.casefold() for n in names)) != len(names):
        raise ValueError(f'Duplicate ZIP paths: {label}')
    for i in z.infolist():
        p = PurePosixPath(i.filename)
        if p.is_absolute() or '..' in p.parts or '\\' in i.filename or stat.S_ISLNK(i.external_attr >> 16):
            raise ValueError(f'Unsafe ZIP member: {i.filename}')
    if z.testzip() is not None:
        raise ValueError(f'CRC FAIL: {label}')
    contents = {}
    for ln in z.read('MANIFEST.sha256').decode('utf-8').splitlines():
        h, name = ln.split('  ', 1)
        if name in contents or sha(z.read(name)) != h:
            raise ValueError(f'Manifest FAIL: {name}')
        contents[name] = h
    if len(contents) != expected or set(contents) != {i.filename for i in z.infolist() if not i.is_dir()} - {'MANIFEST.sha256'}:
        raise ValueError(f'Manifest coverage FAIL: {label}')
    print(f'CRC i manifest {expected}/{expected} PASS: {label}', flush=True)
    return z

def targeted_archive(name):
    n = name.casefold()
    return n.endswith('.zip') and ((n.startswith('hw4_') and ('surowe_ocr' in n or 'historia_chatzippy' in n)) or n.startswith('jarvis_hot_wheels_v304_preview_partial'))

def candidate_paths(downloads, project, ssd):
    # Only named dependencies/known recent parent archives, not an unrestricted nested audit.
    checked = set()
    for root in (downloads, project, ssd):
        if not root.is_dir(): continue
        for folder, dirs, files in os.walk(root):
            dirs[:] = [] if root == downloads else [d for d in dirs if not d.startswith('.') and not d.endswith('.git') and d != '__pycache__']
            for n in files:
                if n != V304 and not targeted_archive(n): continue
                p = Path(folder) / n
                real = p.resolve()
                if real not in checked:
                    checked.add(real); yield p

def try_parent(z, depth, label):
    for info in z.infolist():
        name = PurePosixPath(info.filename).name
        if name == V304 and info.file_size == 17235545:
            raw = z.read(info)
            if sha(raw) == HASH[V304]:
                return (raw, f'{label}::{info.filename}')
    if depth:
        for info in z.infolist():
            if targeted_archive(PurePosixPath(info.filename).name) and info.file_size <= 100_000_000:
                try:
                    with zipfile.ZipFile(io.BytesIO(z.read(info))) as inner:
                        result = try_parent(inner, depth-1, f'{label}::{info.filename}')
                        if result: return result
                except (OSError, ValueError, zipfile.BadZipFile, RuntimeError) as e:
                    print(f'Pominieto {label}::{info.filename}: {e}', flush=True)
    return None

def recover_v304(downloads, project, ssd):
    candidates = list(candidate_paths(downloads, project, ssd))
    for p in candidates:
        if p.name == V304 and p.stat().st_size == 17235545:
            raw = p.read_bytes()
            if sha(raw) == HASH[V304]: return raw, str(p)
    for p in candidates:
        if p.name == V304: continue
        print(f'Szukam TYLKO V304: {p}', flush=True)
        try:
            with zipfile.ZipFile(p) as z:
                result = try_parent(z, 2, str(p))
                if result: return result
        except (OSError, ValueError, zipfile.BadZipFile, RuntimeError) as e:
            print(f'Pominieto {p}: {e}', flush=True)
    raise FileNotFoundError(f'BRAK DOSTEPU: {V304}; pobierz tylko oryginalny plik z Biblioteki i uruchom ponownie. Nie utworzono pilota.')

def put(p, raw):
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        if p.read_bytes() != raw: raise ValueError(f'Unexpected overlay collision: {p}')
    else:
        with p.open('xb') as f: f.write(raw)

def extract_prefix(z, prefix, dest):
    for i in z.infolist():
        if i.is_dir() or not i.filename.startswith(prefix): continue
        relative = i.filename[len(prefix):]
        if relative: put(dest / relative, z.read(i))

def assemble(downloads, project, ssd):
    if not ssd.is_dir(): raise FileNotFoundError(f'Podlacz Extreme SSD: {ssd}')
    if not project.is_dir(): raise FileNotFoundError(project)
    base = valid_zip(load(project/BASE), BASE, 813)
    overlay = valid_zip(load(project/OVERLAY), OVERLAY, 12)
    repo = project/'REPO_HOT_WHEELS_PARTIAL'/'CZ9_PATCHES'
    patches = {n: load(repo/n) for n in PATCHES}
    common = project/'PILOT_V709_FIX.pf89hl'
    cfiles = {n: load(common/'NAKLADKA'/APP/('tests' if n.startswith('test_') else 'jarvis_hw')/n) for n in COMMONS}
    index = load(common/'catalog_index.json')
    v304, origin = recover_v304(downloads, project, ssd)
    print(f'V304 SHA256 PASS: {origin}', flush=True)
    valid_zip(v304, V304, 65).close()
    protocol = anchor(base64.b64decode(PROTOCOL_B64, validate=True), PROTOCOL)
    print('SHA256 PASS: zachowany oryginal prospective_protocol.json', flush=True)
    pilot = Path(tempfile.mkdtemp(prefix='PILOT_CZ9_V709_', dir=ssd))
    print(f'PILOT: {pilot}', flush=True)
    try:
        # Same partial layout as the verified development tree. Not a full V704 restoration.
        extract_prefix(base, 'BAZA_V654/', pilot)
        for prefix in ['DOWODY_M1_V424/', 'ZDJECIE_TESTOWE/']:
            extract_prefix(base, prefix, pilot/prefix.rstrip('/'))
        extract_prefix(overlay, 'NAKLADKA/', pilot)
        app = pilot/APP
        put(pilot/'PRZEKAZANIE_HW4_R3'/'TEST_KOLEKCJI'/V304, v304)
        put(app/'checkpoints'/'v370_374'/PROTOCOL, protocol)
        for name, raw in cfiles.items():
            put(app/('tests' if name.startswith('test_') else 'jarvis_hw')/name, raw)
        put(pilot/'catalog_index.json', index)
        for n, raw in patches.items():
            subprocess.run(['git','apply','--check','-'],input=raw,cwd=app,check=True)
            subprocess.run(['git','apply','-'],input=raw,cwd=app,check=True)
            print('NAKLADKA PASS:', n, flush=True)
        for n in ('photo_retry_v709.py','photo_visual_v709.py','photo_body_v709.py','reference_curation_v709.py'):
            load(app/'jarvis_hw'/n)
        receipt = ('CZ9 V709 - PARTIAL, pilot izolowany\n'
                   'Nie uruchomiono testow produkcyjnych ani natywnego Apple Vision.\n'
                   f'V304: {origin}\n')
        put(pilot/'ASSEMBLY_PASS.txt', receipt.encode())
    except Exception:
        print(f'PILOT NIEGOTOWY: {pilot}; oryginaly zachowane', flush=True)
        raise
    finally:
        base.close(); overlay.close()
    print(f'ZLOZENIE PILOTA PASS: {pilot}', flush=True)
    print('Nastepnie izolowane zaleznosci i testy. Nie uruchomiono produkcji.', flush=True)
    return pilot

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--downloads',type=Path,default=Path.home()/'Downloads')
    p.add_argument('--project',type=Path,default=Path.home()/'Downloads/JARVIS HOT WHEELS')
    p.add_argument('--ssd',type=Path,default=Path('/Volumes/Extreme SSD/JOANNA/JARVIS HOT WHEELS'))
    a=p.parse_args()
    assemble(a.downloads,a.project,a.ssd)

if __name__=='__main__':
    main()
