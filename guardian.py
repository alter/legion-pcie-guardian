"""Legion PCIe Guardian. No driver or system setting changes. Python 3.10+, Windows x64."""

import argparse
import collections
import csv
import ctypes as c
import datetime
import os
import pathlib
import subprocess
import sys
import time

U, P, ref = c.c_uint, c.c_void_p, c.byref
root = pathlib.Path(os.environ["LOCALAPPDATA"]) / "LegionPcieGuardian"


def check(status):
    if status:
        raise RuntimeError("GPU API status %d" % status)


def dll(name):
    return c.WinDLL(str(pathlib.Path(os.environ["SystemRoot"]) / "System32" / name))


def probe():
    # Own CUDA primary context in this short-lived process. No reset or clock changes.
    cu = dll("nvcuda.dll")
    check(cu.cuInit(0))
    dev, ctx, buf = c.c_int(), P(), c.c_uint64()
    check(cu.cuDeviceGetByPCIBusId(ref(dev), bus_id))
    check(cu.cuDevicePrimaryCtxRetain(ref(ctx), dev))
    check(cu.cuCtxSetCurrent(ctx))
    size = c.c_size_t(8 * 1024**2)
    host = c.create_string_buffer(size.value)
    check(cu.cuMemAlloc_v2(ref(buf), size))
    try:
        start = time.perf_counter()
        for i in range(8):
            check(cu.cuMemcpyHtoD_v2(buf, host, size))
        check(cu.cuCtxSynchronize())
        print("64MiB_%.1fms" % ((time.perf_counter() - start) * 1000))
    finally:
        cu.cuMemFree_v2(buf)
        cu.cuCtxSetCurrent(None)
        cu.cuDevicePrimaryCtxRelease_v2(dev)


def get(name, *args):
    v = U()
    rc = getattr(nv, "nvmlDeviceGet" + name)(gpu, *args, ref(v))
    return None if rc else v.value


def sample():
    util = (U * 2)()
    check(nv.nvmlDeviceGetUtilizationRates(gpu, ref(util)))
    mem = (c.c_uint64 * 3)()
    check(nv.nvmlDeviceGetMemoryInfo(gpu, ref(mem)))
    return dict(
        gen=get("CurrPcieLinkGeneration"),
        width=get("CurrPcieLinkWidth"),
        state=get("PerformanceState"),
        load=util[0],
        mw=get("PowerUsage"),
        limit_mw=get("EnforcedPowerLimit"),
        temp=get("Temperature", 0),
        clock=get("ClockInfo", 0),
        tx_kbs=get("PcieThroughput", 0),
        rx_kbs=get("PcieThroughput", 1),
        replay=get("PcieReplayCounter"),
        free_mb=mem[1] // 1048576,
    )


def loaded(s):
    return s["state"] in (0, 1, 2) and s["load"] >= 50 and (s["mw"] or 0) >= 60000


def bad(s):
    return loaded(s) and s["gen"] == 1 and s["width"] == 16


def hunt_focus():
    user = c.windll.user32
    user.GetForegroundWindow.restype = P
    pid = U()
    user.GetWindowThreadProcessId(P(user.GetForegroundWindow()), ref(pid))
    return int(pid.value in hunt_pids)


hunt_pids = set()


def processes():
    # Only record relevant process names, never titles or command lines.
    class Entry(c.Structure):
        _fields_ = [
            ("size", U),
            ("usage", U),
            ("pid", U),
            ("heap", P),
            ("module", U),
            ("threads", U),
            ("parent", U),
            ("priority", c.c_long),
            ("flags", U),
            ("exe", c.c_wchar * 260),
        ]

    k = c.windll.kernel32
    k.CreateToolhelp32Snapshot.restype = P
    snap = P(k.CreateToolhelp32Snapshot(2, 0))
    e = Entry()
    e.size = c.sizeof(e)
    names = set()
    hunt_pids.clear()
    try:
        ok = k.Process32FirstW(snap, ref(e))
        while ok:
            name = e.exe.lower()
            if name == "huntgame.exe":
                hunt_pids.add(e.pid)
            if name.startswith(("huntgame.", "ldeapi.")):
                names.add(name)
            ok = k.Process32NextW(snap, ref(e))
    finally:
        k.CloseHandle(snap)
    return "|".join(sorted(names))


def diagnostics():
    # A separate local client requests VIDEO_CARD metadata from Lenovo's own server.
    exe = pathlib.Path(__file__).resolve().with_name("Inventory.exe")
    return subprocess.Popen(
        [str(exe)],
        cwd=exe.parent,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def report(label):
    status = {
        "GEN4_LOAD": "Gen4 x16 observed under load after the Lenovo inventory request.",
        "STILL_GEN1": "PCIe is still at Gen1 under GPU load.",
        "BUSY": "Lenovo diagnostics is busy.",
        "ERROR": "Inventory request failed. Check the Guardian event log.",
        "UNCLEAR": "Recovery under sustained load could not be confirmed.",
    }

    with (root / "results.txt").open("a", encoding="utf-8") as out:
        print(datetime.datetime.now().isoformat(timespec="seconds"), label, status[label], file=out)
    import base64

    script = r"""
    [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] | Out-Null
    [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime] | Out-Null
    $xml=New-Object Windows.Data.Xml.Dom.XmlDocument
    $xml.LoadXml('<toast><visual><binding template="ToastGeneric"><text>PCIe Guardian</text><text>MESSAGE</text></binding></visual><audio silent="true"/></toast>')
    $app='{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
    [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($xml))
    """.replace("MESSAGE", status[label])
    try:
        subprocess.Popen(
            [
                str(
                    pathlib.Path(os.environ["SystemRoot"])
                    / "System32"
                    / "WindowsPowerShell"
                    / "v1.0"
                    / "powershell.exe"
                ),
                "-NoProfile",
                "-NonInteractive",
                "-EncodedCommand",
                base64.b64encode(script.encode("utf-16le")).decode(),
            ],
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except OSError:
        pass


def monitor(args):
    root.mkdir(exist_ok=True)
    stop = root / "STOP"
    if stop.exists():
        stop.unlink()
    start = time.monotonic()
    until = start + args.hours * 3600 if args.hours > 0 else float("inf")
    last = start
    since = trial = child = None
    attempts = 0
    retry = idle = tail = nextcheck = next_status = 0
    good = 0
    active = False
    history = collections.deque(maxlen=60)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    with (root / (stamp + ".csv")).open("x", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["time", *sample(), "processes", "hunt_focus", "event"])
        while time.monotonic() < until and not stop.exists():
            t = time.monotonic()
            s = sample()
            events = []
            if t >= nextcheck:
                names = processes()
                nextcheck = t + 1
            focus = hunt_focus()
            eligible = args.any_load or focus
            gap = t - last > 2
            last = t
            if gap:
                since = None
                good = 0
            if eligible and bad(s):
                if since is None:
                    since = t
            else:
                since = None
            confirmed = since is not None and t - since >= 1.0
            if confirmed and not active:
                active = True
                events.append("GEN1_LOAD" if args.any_load else "GEN1_HUNT")
                writer.writerows(history)
                history.clear()
            idle = 0 if eligible and loaded(s) else idle + 1
            good = good + 1 if eligible and loaded(s) and s["gen"] == 4 and s["width"] == 16 else 0
            if (
                args.trial
                and active
                and trial is None
                and attempts < 2
                and t >= retry
                and confirmed
                and "ldeapi.server.exe" not in names
            ):
                trial = t
                attempts += 1
                retry = t + 90
                interrupted = False
                rc = None
                events.append("INVENTORY_START_" + str(attempts))
                try:
                    child = diagnostics()
                except OSError:
                    rc = -1
            if trial is not None:
                if not eligible or gap or not loaded(s):
                    interrupted = True
                if child is not None and (child.poll() is not None or t - trial >= 20):
                    if child.poll() is None:
                        child.kill()
                    rc = child.wait()
                    child = None
                    events.append("INVENTORY_EXIT_" + str(rc))
                if rc is not None and (rc != 0 or good >= 6 or t - trial >= 25):
                    label = (
                        "BUSY"
                        if rc == 4
                        else "ERROR"
                        if rc != 0
                        else "UNCLEAR"
                        if interrupted
                        else "GEN4_LOAD"
                        if good >= 6
                        else "STILL_GEN1"
                        if bad(s)
                        else "UNCLEAR"
                    )
                    report(label)
                    events.append(label)
                    trial = None
            if active and trial is None and (good >= 6 or idle >= 60):
                events.append("RECOVERED" if good >= 6 else "LOAD_ENDED")
                active = False
                attempts = 0
                tail = t + 15
            row = [
                datetime.datetime.now().isoformat(timespec="milliseconds"),
                *s.values(),
                names,
                focus,
                " ".join(events),
            ]
            if t >= next_status:
                msg = f"{row[0]} mode={'trial' if args.trial else 'monitor'} scope={'any' if args.any_load else 'hunt'} gen={s['gen']} load={s['load']} hunt_focus={focus} attempts={attempts}"
                (root / "status.txt").write_text(msg, encoding="utf-8")
                next_status = t + 10
            if active or t < tail or events or t - start < 3:
                writer.writerow(row)
                f.flush()
            else:
                history.append(row)
            time.sleep(max(0, 0.5 - (time.monotonic() - t)))
        writer.writerow([datetime.datetime.now().isoformat(), *([""] * (len(s) + 2)), "END"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Detect PCIe Gen1 x16 under sustained NVIDIA GPU load on Windows."
    )
    parser.add_argument(
        "--trial",
        action="store_true",
        help="Enable the experimental Lenovo video inventory request",
    )
    parser.add_argument(
        "--any-load",
        action="store_true",
        help="Monitor the selected GPU regardless of foreground app (default: Hunt only)",
    )
    parser.add_argument("--probe", action="store_true", help="Time a 64 MiB CUDA upload and exit")
    parser.add_argument("--check", action="store_true", help="Print one GPU sample and exit")
    parser.add_argument("--hours", type=float, default=0, help="0 runs until stopped")
    args = parser.parse_args()
    if sys.platform != "win32" or c.sizeof(P) != 8 or sys.version_info < (3, 10):
        parser.error("Use 64-bit CPython 3.10 or newer on Windows.")
    import json
    import re

    config_path = pathlib.Path(__file__).resolve().with_name("local.json")
    settings = (
        json.loads(config_path.read_text(encoding="utf-8-sig")) if config_path.is_file() else {}
    )
    address = settings.get("bus", "0000:01:00.0")
    if not isinstance(address, str) or not re.fullmatch(
        r"[0-9A-Fa-f]{4}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}\.[0-7]", address
    ):
        parser.error("Expected a PCI address like 0000:01:00.0 in local.json.")
    bus_id = address.encode("ascii")
    if args.probe:
        probe()
        sys.exit()
    if args.trial and not all(
        pathlib.Path(__file__).with_name(n).is_file()
        for n in ("Inventory.exe", "Inventory.exe.config")
    ):
        parser.error("Run Build.ps1 before using --trial.")
    nv = dll("nvml.dll")
    gpu = P()
    for attempt in range(31):
        rc = nv.nvmlInit_v2()
        if not rc:
            break
        if args.check or attempt == 30:
            check(rc)
        time.sleep(2)
    try:
        check(nv.nvmlDeviceGetHandleByPciBusId_v2(bus_id, ref(gpu)))
        if args.check:
            print(address, sample(), processes(), hunt_focus())
        else:
            k = c.windll.kernel32
            k.CreateMutexW.restype = P
            mutex = k.CreateMutexW(None, False, "Local\\LegionPcieGuardian01")
            if not mutex or k.GetLastError() == 183:
                sys.exit("Already running or mutex unavailable")
            monitor(args)
    finally:
        nv.nvmlShutdown()
