"""Local directory publication that never replaces an existing destination.

macOS: renamex_np(RENAME_EXCL), documented by the system rename(2) manual
and SDK sys/stdio.h. Linux: renameat2(RENAME_NOREPLACE), Linux UAPI fs.h.
Missing primitives and unsupported filesystems fail closed; plain rename is
never a fallback. Staging and destination must share a trusted local parent.
This provides atomic visibility, not a power-loss-durable filesystem backup.
"""
from contextlib import contextmanager
import ctypes
import errno
import os
from pathlib import Path
import shutil
import sys
import tempfile


def publish_noreplace(staging: Path, destination: Path):
    library = ctypes.CDLL(None, use_errno=True)
    source, target = os.fsencode(staging), os.fsencode(destination)
    if sys.platform == 'darwin':
        function = getattr(library, 'renamex_np', None)
        arguments = (source, target, 0x00000004)  # RENAME_EXCL, SDK sys/stdio.h
        signature = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
    elif sys.platform.startswith('linux'):
        function = getattr(library, 'renameat2', None)
        arguments = (-100, source, -100, target, 1)  # AT_FDCWD, RENAME_NOREPLACE
        signature = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    else:
        raise OSError(errno.ENOTSUP, 'Atomic no-replace publication is unsupported on this platform')
    if function is None:
        raise OSError(errno.ENOTSUP, 'Atomic no-replace publication primitive is unavailable')
    function.argtypes, function.restype = signature, ctypes.c_int
    if function(*arguments) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(destination))


@contextmanager
def owned_staging(destination: Path, prefix: str):
    """Clean only this invocation's randomly named staging directory.

Never remove destination, including after publication failure. The parent
must not be writable by an untrusted concurrent process. If staging identity
changes, preserve it rather than recursively deleting somebody else's path.
"""
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(errno.EEXIST, 'Destination exists; refusing overwrite', str(destination))
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=prefix, dir=destination.parent))
    identity = (staging.stat().st_dev, staging.stat().st_ino)
    try:
        yield staging
    finally:
        if staging.exists() or staging.is_symlink():
            current = staging.lstat()
            if staging.is_symlink() or (current.st_dev, current.st_ino) != identity:
                raise RuntimeError('Staging ownership changed; refusing recursive cleanup')
            shutil.rmtree(staging)
