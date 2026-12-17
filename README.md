# Legion PCIe Guardian

**Detect when an NVIDIA GPU on a Lenovo Legion laptop stays at PCIe Gen1 ×16 under load.** Guardian logs link speed during games, AI image generation with ComfyUI, rendering and other GPU workloads. An optional recovery attempt asks Lenovo's diagnostics engine to enumerate video hardware in the background without opening Vantage or running audio tests.

Use `--any-load` to monitor the selected GPU regardless of the active window. The default scope is Hunt: Showdown 1896 only. The original machine showed sustained Gen1 during Hunt matches and while ComfyUI was generating images. Other workloads can be monitored using the same thresholds. Guardian cannot determine which application caused a drop.

**Experimental.** Start in monitor mode. The inventory request is optional. It does not set the PCIe generation, change power plans, modify the game, install a driver, or run audio tests.

[Requirements](#requirements) · [Quick start](#quick-start) · [Background request](#enable-the-experimental-inventory-request) · [Startup](#start-at-windows-sign-in) · [Logs](#read-the-results) · [Uninstall](#stop-and-uninstall)

## What has been verified

On one affected laptop, opening **Device diagnostics** in Lenovo Vantage coincided with a return to Gen4 before anyone pressed Scan. A 2 GiB host-to-GPU transfer took 672 ms before that transition and 139 ms afterwards. That measurement describes one machine and one incident.

The standalone helper successfully identified the GPU without opening Vantage or switching the foreground window during a desktop test. **Whether the background request reliably restores Gen4 under sustained GPU load remains unverified.** A successful request means Lenovo returned inventory data. Only subsequent NVIDIA measurements establish the observed link speed.

## Requirements

| Component | Monitor mode | Experimental mode |
| --- | --- | --- |
| OS | 64-bit Windows, tested on Windows 11 Home | Same |
| Python | 64-bit CPython 3.10 or newer, tested locally with 3.14.10 | Same |
| Python packages | Standard library only | Same |
| GPU | NVIDIA GPU with a Gen4 ×16 link and NVML telemetry | Same |
| NVIDIA driver | Must expose `nvml.dll` in Windows System32 | Same |
| Lenovo Vantage | Optional | Hardware Scan add-in **4.12.26080.15** with the installed LDE client and server |
| Build tools | None | .NET Framework 4.8 x64, including `Framework64\v4.0.30319\csc.exe` |
| PowerShell | Windows PowerShell 5.1 for the startup script | Also used for the build and silent result notifications |

The reference system was a Lenovo Legion Pro 7 16IRX8H with an RTX 4080 Laptop GPU and NVIDIA driver 621.24. Other machines, drivers and add-in versions have not been validated. The detector assumes ×16 at both generations. It will miss ×8 links. In the default scope, the foreground executable must be `HuntGame.exe`.

Use a normal user account. Install [Python for Windows](https://www.python.org/downloads/windows/) with `python.exe` on PATH and `pythonw.exe` alongside it. Use the NVIDIA driver and Lenovo software supplied for your system. The optional `--probe` uses the driver's `nvcuda.dll`. No CUDA Toolkit, pip NVML wrapper, separate PowerShell alert script or HWiNFO installation is required.

## Quick start

Extract the source into a permanent user-owned folder. Open PowerShell in the folder containing `guardian.py`. Keep the files together.

```powershell
python --version
python -c "import struct; print(struct.calcsize('P') * 8)"
nvidia-smi --query-gpu=name,pci.bus_id,pcie.link.gen.max,pcie.link.width.max --format=csv
python -I -B .\guardian.py --check
```

The second command should print `64`. The default PCI address is `0000:01:00.0`. If your card is at another address, create `local.json` beside `guardian.py` before running the check. For example, use this for `00000000:03:00.0` in NVIDIA's output.

```json
{"bus": "0000:03:00.0"}
```

Use the four-digit PCI domain form. The setting selects the device for NVML and the manual CUDA probe. Lenovo enumerates video devices separately. On multi-GPU systems, verify the selected card yourself.

`--check` prints a single sample and exits. Check `gen`, `width`, `load` (percent), `state` (0 means P0), and `mw` (milliwatts). Lower link speeds at idle are expected. If power or utilization is unavailable, the load detector cannot reliably run.

Start a one-hour observation session or omit `--hours 1` to keep monitoring until stopped.

```powershell
python -I -B .\guardian.py --any-load --hours 1
```

No pip install is necessary. [requirements.txt](requirements.txt) contains comments only. Standard library modules include `argparse`, `base64`, `collections`, `csv`, `ctypes`, `datetime`, `json`, `os`, `pathlib`, `re`, `subprocess`, `sys` and `time`.

## Enable the experimental inventory request

1. Close Vantage's diagnostics page and finish any active Lenovo tests. Stop the monitor with `.\Stop.cmd` and wait for it to exit.
2. Review [Build.ps1](Build.ps1) and [Inventory.cs](Inventory.cs). Build the helper locally and check that it lists your GPU.
3. Start Guardian in trial mode.

```powershell
.\Build.ps1
.\Inventory.exe
$LASTEXITCODE
python -I -B .\guardian.py --any-load --trial
```

Continue only if the GPU is listed and the exit code is zero. For Hunt only, omit `--any-load` or use `Start.cmd` after building. In all-workload mode, even an unrelated background workload can trigger an inventory request. No binaries from Lenovo are included. The build checks signatures on the main Lenovo components and references assemblies in the installed add-in folder.

```text
%ProgramData%\Lenovo\Vantage\Addins\LenovoHardwareScanAddin\4.12.26080.15\
```

`Inventory.exe.config` is a source-controlled .NET configuration file. Keep it beside the compiled `Inventory.exe`. It selects the RPC assembly version used by this add-in. The client uses an internal Lenovo interface that may change with an update. If the directory, dependencies or signatures differ, use monitor mode until compatibility is verified. Do not download individual DLLs from third parties.

### How a trial works

- Guardian samples NVML about twice per second. Only the default scope requires a foreground match. Guardian checks the foreground process against `HuntGame.exe` and refreshes the relevant process list about once per second.
- A candidate requires **Gen1 ×16**, P0, P1 or P2, GPU utilization **at least 50%**, and GPU power **at least 60 W**. The first request becomes eligible after **one continuous second** of qualifying samples. Sampling, scheduling and server startup add latency.
- A separate hidden process uses `LdeApiClient` to request `lde_module_video_card` through `LoadModules`. Lenovo can initialize other inventory components internally. Guardian never calls `StartExecution`, presses Scan, tests audio, or sends input to the game.
- Guardian waits if `LdeApi.Server.exe` is already running. It limits requests to two per incident, at least 90 seconds apart. The cooldown also applies between incidents. The helper timeout is 20 seconds. The result window is 25 seconds from launch.
- Six consecutive Gen4 ×16 samples under load within the selected scope qualify as recovery. A load interruption or a loss of focus in Hunt-only mode makes the result uncertain. About 30 seconds outside the selected scope or below the load threshold ends an incident once any pending request finishes.

## Start at Windows sign-in

Choose **one** command after verifying manual operation. Run it in Windows PowerShell as the user who will play the game.

```powershell
.\Startup.ps1 -Mode Monitor -AnyLoad
```

For the experimental version, build the helper first and use this instead.

```powershell
.\Startup.ps1 -Mode Trial -AnyLoad
```

Omit `-AnyLoad` for Hunt only. The script creates `PCIe Guardian.lnk` in the current user's Startup folder. It uses `pythonw.exe` and the absolute path to this copy of Guardian. It takes effect at the next sign-in. Changing the shortcut does not restart a running process. Run `.\Stop.cmd` before switching modes. Only one monitor runs per Windows session.

To start immediately, press **Win+R**, enter `shell:startup` and open the shortcut. Check that the following timestamp advances about every ten seconds.

```powershell
Get-Content "$env:LOCALAPPDATA\LegionPcieGuardian\status.txt"
```

Expect `mode=monitor` or `mode=trial` and `scope=any` or `scope=hunt`. If Windows blocks a PowerShell script, review its contents and follow your organization's execution policy. Alternatively, build with the compiler shown in `Build.ps1` and create a shortcut manually. In `shell:startup`, set the target to the full path of `pythonw.exe` followed by `-I -B "C:\path to project\guardian.py"`. Append `--any-load` for all workloads. Append `--trial` only if you built the helper. Remove the old shortcut before moving the project.

## Read the results

Files are local to `%LOCALAPPDATA%\LegionPcieGuardian\`. Guardian makes no network requests of its own. Lenovo's components run under their own terms.

| File | Contents |
| --- | --- |
| `status.txt` | Most recent heartbeat, mode, link generation, utilization, focus and attempt count |
| `YYYYMMDD-HHMMSS-ffffff.csv` | Session start, up to 30 seconds before detection, the incident and about 15 seconds afterwards |
| `results.txt` | Trial outcomes with local timestamps. Created after the first result |
| `Inventory\` | Directory supplied to the Lenovo client for its own logs |

```powershell
$dir = "$env:LOCALAPPDATA\LegionPcieGuardian"
$latest = Get-ChildItem $dir -Filter *.csv | Sort-Object Name -Descending | Select-Object -First 1
Import-Csv $latest.FullName | Where-Object event | Format-Table time,gen,width,load,hunt_focus,event
```

`GEN1_LOAD` marks detection in all-workload mode and `GEN1_HUNT` in Hunt-only mode. `INVENTORY_START_1` and `INVENTORY_EXIT_0` indicate a request and a successful helper exit. `GEN4_LOAD` means Gen4 was observed under load after the request. `RECOVERED` can also occur without intervention. `STILL_GEN1`, `UNCLEAR`, `BUSY` and `ERROR` do not establish recovery. Windows can suppress silent notification banners in full-screen games. Use the files as the record.

Review timestamps, device names and process names before sharing logs. Guardian only retains matching Hunt and LDE process names in its CSV. Logs are not rotated automatically. Delete old sessions when no longer needed.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| No heartbeat | Run in a terminal, check the selected Python interpreter, PCI address and NVML availability. A second monitor exits immediately. |
| No request | Confirm `--trial`, `--any-load` or `hunt_focus=1`, the thresholds and cooldown. A running Lenovo diagnostics server blocks a new request. |
| Helper exits with 1, 2, 3 or 4 | Respectively an exception, unavailable video module, no named video device, or an existing Lenovo server. Run `.\Inventory.exe` in a terminal for details. |
| Still on Gen1 | Save the event rows. The workaround may not work on your system. Stop trial mode if it affects gameplay. |

`python -I -B .\guardian.py --probe` performs a separate 64 MiB host-to-GPU copy and prints elapsed transfer time. It allocates an 8 MiB buffer and initializes a CUDA context, which can affect frame timing. Run it outside a match. Automatic recovery never runs this probe.

## Stop and uninstall

```powershell
.\Startup.ps1 -Mode Remove
.\Stop.cmd
```

Wait for the process to exit. The stop signal applies to the current user's Guardian instance, including a copy launched from another folder. Remove the project directory if desired. To erase the history, separately remove the Guardian data folder after backing up any logs you need. Guardian makes no changes to Windows power plans or NVIDIA profiles that need to be reverted.

## Development

Run `python -B -m unittest discover -s tests -v`. The tests simulate telemetry, focus changes, retries and helper results without a game, GPU or Lenovo software. GitHub Actions runs these tests on Windows with Python 3.10 and 3.14. Hardware behavior must be verified separately. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE) covers the code in this repository. Lenovo, NVIDIA and Hunt: Showdown belong to their respective owners. This independent project is unaffiliated with those companies. Vendor software is installed separately and remains subject to its own licenses.
