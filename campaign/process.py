"""Benchmark helper. Read the current Python process peak resident set after writing reports."""
import sys


def peak_bytes():
    if sys.platform=="win32":
        from ctypes import Structure, byref, c_size_t, sizeof, WinDLL
        from ctypes.wintypes import BOOL, DWORD, HANDLE
        class Counters(Structure):
            _fields_=[("size",DWORD),("faults",DWORD),("peak",c_size_t),("working_set",c_size_t),
                      ("peak_paged",c_size_t),("paged",c_size_t),("peak_nonpaged",c_size_t),
                      ("nonpaged",c_size_t),("pagefile",c_size_t),("peak_pagefile",c_size_t)]
        current=WinDLL("kernel32").GetCurrentProcess
        current.restype=HANDLE
        query=WinDLL("psapi").GetProcessMemoryInfo
        from ctypes import POINTER
        query.argtypes=(HANDLE,POINTER(Counters),DWORD)
        query.restype=BOOL
        counters=Counters()
        counters.size=sizeof(counters)
        if not query(current(),byref(counters),counters.size):
            raise OSError("Cannot read peak process working set")
        return counters.peak
    if sys.platform in ("linux","darwin"):
        from resource import getrusage,RUSAGE_SELF
        return getrusage(RUSAGE_SELF).ru_maxrss*(1 if sys.platform=="darwin" else 1024)
    return None


if __name__=="__main__":
    from .__main__ import main
    import json
    main()
    print(json.dumps(peak_bytes()))
