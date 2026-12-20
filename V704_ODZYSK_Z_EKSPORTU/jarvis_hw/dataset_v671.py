"""Bounded local reads under a trusted dataset root; reject symlinks and special files."""
import os,stat
from hashlib import sha256
from io import BytesIO
from PIL import Image


def read_local(root, name, limit):
    if not isinstance(name,str) or not name or '\\' in name or '\x00' in name or any(x in ('','.','..') for x in name.split('/')): raise ValueError('unsafe relative path')
    # POSIX descriptor-relative traversal. Fail closed on unsupported platforms.
    if not hasattr(os,'O_NOFOLLOW') or os.open not in os.supports_dir_fd: raise ValueError('safe local reads unsupported')
    flags=os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY
    fd=os.open(root,flags)
    try:
        parts=name.split('/')
        for part in parts[:-1]:
            child=os.open(part,flags,dir_fd=fd); os.close(fd); fd=child
        filefd=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        with os.fdopen(filefd,'rb') as f:
            info=os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=limit: raise ValueError('file type or size limit')
            raw=f.read(limit+1)
            if len(raw)!=info.st_size or len(raw)>limit: raise ValueError('file changed or size limit')
            return raw
    finally: os.close(fd)


def image(root,name,digest):
    raw=read_local(root,name,20_000_000)
    if sha256(raw).hexdigest()!=digest: raise ValueError('image hash mismatch')
    try:
        with Image.open(BytesIO(raw)) as im:
            pixels=im.width*im.height
            if not 0<pixels<=24_000_000 or getattr(im,'n_frames',1)!=1: raise ValueError('image dimensions or frames')
            im.verify()
    except Image.DecompressionBombError as e: raise ValueError('image decompression limit') from e
    return raw,pixels
