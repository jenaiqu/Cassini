"""Read-only Windows ACL diagnostics for the workstation privacy drill."""
import ctypes
import re
import stat
from ctypes import wintypes
from pathlib import Path

OWNER_AND_DACL = 5
FILE_OBJECT = 1
TRUSTED_SYSTEM = {"SY", "BA", "S-1-5-18", "S-1-5-32-544"}


def private_descriptor(descriptor: str, owner_sid: str, *, directory: bool) -> bool:
    """Accept an owner DACL with only ordinary owner and trusted system allow entries."""
    parsed = re.fullmatch(r"O:([^:]+?)D:([A-Z]*)(\(.*\))", descriptor)
    if parsed is None or parsed[1] != owner_sid:
        return False
    if directory and "P" not in parsed[2]:
        return False
    aces = re.findall(r"\(([^()]*)\)", parsed[3])
    if "".join(f"({ace})" for ace in aces) != parsed[3]:
        return False
    for ace in aces:
        parts = ace.split(";")
        if len(parts) != 6 or parts[0] != "A" or parts[5] not in TRUSTED_SYSTEM | {owner_sid}:
            return False
    return True


def _descriptor(path: Path) -> str:
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    free = ctypes.WinDLL("kernel32").LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    get = advapi.GetNamedSecurityInfoW
    get.argtypes = [wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD, *([ctypes.c_void_p] * 5)]
    get.restype = wintypes.DWORD
    convert = advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW
    convert.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                        ctypes.POINTER(wintypes.LPWSTR), ctypes.c_void_p]
    convert.restype = wintypes.BOOL
    security = ctypes.c_void_p()
    code = get(str(path), FILE_OBJECT, OWNER_AND_DACL, None, None, None, None, ctypes.byref(security))
    if code:
        raise ctypes.WinError(code)
    result = wintypes.LPWSTR()
    try:
        if not convert(security, 1, OWNER_AND_DACL, ctypes.byref(result), None):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return result.value
        finally:
            free(ctypes.cast(result, ctypes.c_void_p))
    finally:
        free(security)


def private_path(path: Path, owner_sid: str, *, directory: bool = False) -> bool:
    """Check an explicit workstation path without changing permissions."""
    try:
        info = path.lstat()
        if directory:
            if not stat.S_ISDIR(info.st_mode):
                return False
        elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            return False
        for candidate in (path, *path.absolute().parents):
            if candidate.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                return False
        return private_descriptor(_descriptor(path.absolute()), owner_sid, directory=directory)
    except (AttributeError, OSError):
        return False


def effective_open(path: Path, rights: int) -> bool:
    """Probe access under the calling Windows identity without modifying the object."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    open_file = kernel.CreateFileW
    open_file.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    open_file.restype = wintypes.HANDLE
    close = kernel.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL
    # OPEN_EXISTING, open the final reparse point itself, allow directory handles.
    handle = open_file(str(path.absolute()), rights, 7, None, 3, 0x02200000, None)
    if handle == ctypes.c_void_p(-1).value:
        error = ctypes.get_last_error()
        if error == 5:  # ERROR_ACCESS_DENIED
            return False
        raise ctypes.WinError(error)
    if not close(handle):
        raise ctypes.WinError(ctypes.get_last_error())
    return True
