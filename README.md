# SWCHECK

**English** · [Русский](README.ru.md)

SWCHECK checks physical network cabling against an Excel plan. It connects to switches over SSH, compares LLDP neighbors with the expected host and port, and adds interface state and optical readings to the report. The desktop app and CLI use the same checks on Windows and Linux.

**[Download a release](https://github.com/manwithwine/swcheck/releases)** · [Excel template](data/com_table_sample.xlsx) · [Architecture (Russian)](ARCHITECTURE.md)

## Choose a language

SWCHECK starts in Russian. Open **Settings** in the sidebar, select **English** in the language dropdown and save. You can also start in English by placing a plain text file named `language.txt` containing `en` in the [data directory](#workspaces-and-cli) before launch.

The interface updates immediately. Finish or stop an active check before switching. The desktop app and CLI share the preference when using the same data directory. Override it for one command with `--lang en` or `--lang ru` before the subcommand.

```powershell
.\SWCHECK-CLI.exe --lang en --help
.\SWCHECK-CLI.exe --lang en object list
.\SWCHECK-CLI.exe --lang en retry demo-lab
```

New reports use the selected language. Existing workspaces and reports need no conversion. Retry reads reports in either language, including older workbooks. Device output, technical column names, reason codes and user data keep their original values.

## First check

1. On Windows, extract the complete GUI archive if available in the release. Keep `SWCHECK.exe` and `_internal` together. Alternatively, [run from source](#run-from-source).
2. Prepare management IPs (one per line) and SSH credentials with permission to run the driver's commands. Check that the switches receive LLDP advertisements from their neighbors. For Linux servers, verify the hostname and port advertised by the LLDP agent.
3. Create a workspace, enter the switch IPs and credentials, and load a copy of the [template](data/com_table_sample.xlsx). Use one row per planned link, for example:

| local_host | local_port | remote_host | remote_port |
|---|---|---|---|
| leaf-01 | ce1 | spine-01 | ce29 |

4. Run **Full check**. Open **Results**, filter by status or search by host, port, rack or cable. Select **Copy for installer** to include the cable number, racks, units and patch panels when supplied.
5. After repairs, use **Retry** to recheck problem rows. Finish with a full check to catch changes to previously correct links.

**History** shows earlier runs and lets you open a workbook or retry a selected run. **No workspace** runs a one-off check without a workspace.

### Import existing plans

Use **Import plan** to convert one or more files of the same type. Installation workbooks use the `L1 links` sheet. For cable schedules, the importer scans the first 30 rows of each sheet for the [original Russian headers](README.ru.md#импорт-ик-и-кж) in any order. Switching languages does not change the import format.

## Read the report

| Sheet | Contents |
|---|---|
| Problems | Links requiring attention. Opens first. |
| All | All links checked in this run, including successful matches. |
| Devices | Device IP, hostname, vendor, polling status and error details. |
| Unplanned | When present, LLDP neighbors on unplanned ports and their expected location. |

- A failed device poll is reported separately from a missing LLDP neighbor. Check device errors before changing cabling.
- Names are case insensitive. DNS suffixes can be removed while embedded dots such as those in `leaf-1.1-r10u34` are preserved. When multiple neighbors share a port, a matching host and port pair takes precedence.
- Use CLI interface names. For example, `port20` can match `ce20` but does not imply `100GE1/0/20`.
- TX and RX are assessed across measured lanes. The default acceptable range is −7 to +7 dBm. All measurements at or below −40 dBm produce `No Signal`. A lane outside the range otherwise produces `BAD`. Missing readings (`No Data`) alone do not flag an otherwise healthy link. See [thresholds](classes/excel_handler.py).

## Switch drivers

[Drivers](classes/vendors/) cover Huawei, Cisco NX-OS, B4COM, B4TECH (including Aquarius AQ-N3000), Aquarius AQ-N6000 and YADRO Kornfeld. Exact command support depends on firmware and transceiver capabilities.

SWCHECK waits for a CLI prompt after the SSH banner, checks version output and disables paging. The driver collects hostname, LLDP, interface status and optical power. The [Russian guide](README.ru.md) lists commands by vendor.

## Run from source

Use Python 3.11 or 3.12. From the repository root:

```bash
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# Linux (instead of the PowerShell line)
source .venv/bin/activate
```

```bash
python -m pip install -r requirements.txt
python swcheck.py
```

For a CLI-only installation use `python -m pip install -r requirements-cli.txt`. Excel and PySide6 are not required for the CLI. To preview the GUI with demo data, run `python tools/render_screens.py --show` with GUI dependencies installed.

## Workspaces and CLI

Double-clicking `SWCHECK-CLI.exe` in Windows Explorer displays help and examples. Press Enter to close the window. To run checks, open PowerShell in the extracted CLI folder and start with `.\SWCHECK-CLI.exe object list`. Commands and explicit help exit without a pause.

Set `SWCHECK_HOME` to a writable data directory before launching either interface. Defaults are the project directory for source runs, `%LOCALAPPDATA%\SWCHECK` for Windows builds and `$XDG_DATA_HOME/SWCHECK` or `~/.local/share/SWCHECK` for Linux builds.

For CLI use, create a private `.env` in the data directory. Replace the placeholders and restrict file access to your account.

```dotenv
DEVICE_USERNAME1=<username>
DEVICE_PASSWORD1=<password>
```

Each workspace has its own plan, IP list and run history. Credentials and integration settings are shared. Replace `python swcheck_cli.py` with the packaged CLI executable when using a release.

```bash
python swcheck_cli.py object create DEMO-LAB --table ./com_table.xlsx --ips ./devices.txt
python swcheck_cli.py object list
python swcheck_cli.py object show demo-lab
python swcheck_cli.py check demo-lab --workers 4
python swcheck_cli.py retry demo-lab
python swcheck_cli.py history demo-lab
python swcheck_cli.py object set-table demo-lab ./updated.xlsx
python swcheck_cli.py object set-ips demo-lab ./devices.txt
python swcheck_cli.py --projects-dir ./projects object list
```

Retry uses the last completed run's problem rows and cached vendor information. IPs without a known hostname are still polled. Use `--all-devices` or `--no-vendor-cache` to override these optimizations.

For one-off checks from source:

```bash
python main.py com_table.xlsx --ips devices.txt --workers 4
python main.py com_result_v3.xlsx --retry-problems --ips devices.txt
```

### Diagnostics and integrations

Workspace reports live in `projects/<workspace>/runs/<run>/com_result.xlsx`. Add `--debug` to save raw device output in the run's `debug/` directory. Keep credentials, logs, configuration and real project data private.

GitLab and NetBox are optional. Once configured, `python swcheck_cli.py check demo-lab --publish-gitlab` publishes results to the workspace's GitLab issue. Local history remains available without integrations.

## Build and test

Build on the target OS. Run `build_windows.bat` on Windows or `bash build_linux.sh` on Linux. For Linux CLI only, run `bash build_linux_cli.sh`. Use a build host with a compatible glibc version.

Distribute the **entire** `dist/SWCHECK/` or `dist/SWCHECK-CLI/` directory. Each contains the launcher and its runtime dependencies.

```bash
python -m unittest discover -s tests -v
```

[MIT license](LICENSE) · [IBM Plex font license](assets/fonts/OFL-IBM-Plex.txt)
