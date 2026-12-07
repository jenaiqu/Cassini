"""Windows system-wide CPU and memory measurements from Kernel32."""
import ctypes
from ctypes import wintypes


class MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", ctypes.c_uint32),
        ("load", ctypes.c_uint32),
        ("total_physical", ctypes.c_ulonglong),
        ("available_physical", ctypes.c_ulonglong),
        ("total_pagefile", ctypes.c_ulonglong),
        ("available_pagefile", ctypes.c_ulonglong),
        ("total_virtual", ctypes.c_ulonglong),
        ("available_virtual", ctypes.c_ulonglong),
        ("available_extended_virtual", ctypes.c_ulonglong),
    ]


def cpu_counters() -> tuple[int, int] | None:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    groups = getattr(kernel, "GetActiveProcessorGroupCount", None)
    if groups is not None:
        groups.argtypes = []
        groups.restype = wintypes.WORD
        if groups() != 1:
            return None
    read = kernel.GetSystemTimes
    read.argtypes = [ctypes.POINTER(wintypes.FILETIME)] * 3
    read.restype = wintypes.BOOL
    idle, system, user = (wintypes.FILETIME() for _ in range(3))
    if not read(ctypes.byref(idle), ctypes.byref(system), ctypes.byref(user)):
        return None
    idle_ticks, system_ticks, user_ticks = [
        (value.dwHighDateTime << 32) | value.dwLowDateTime for value in (idle, system, user)
    ]
    # Kernel time already includes idle time.
    return system_ticks + user_ticks, idle_ticks


def available_memory() -> int | None:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    read = kernel.GlobalMemoryStatusEx
    read.argtypes = [ctypes.POINTER(MemoryStatus)]
    read.restype = wintypes.BOOL
    status = MemoryStatus(length=ctypes.sizeof(MemoryStatus))
    return status.available_physical if read(ctypes.byref(status)) else None
