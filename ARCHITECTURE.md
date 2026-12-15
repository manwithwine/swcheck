# SWCHECK Architecture

## Layers

```text
GUI / Object CLI / Legacy CLI
            |
        Workspace
            |
       Check Engine
            |
      Vendor Drivers
            |
      Device / SSH
```

Integration layer is optional:

```text
Workspace -----> Local runs      (always)
    |
    +----------> GitLab          (optional)
    `----------> NetBox          (future/optional)
```

## Workspace

A workspace is the durable unit of user work. It owns expected topology, device IPs and run history.

```text
projects/<key>/
  workspace.json
  ips.txt
  source/com_table.xlsx
  runs/run-XXXX/
    run.json
    com_result.xlsx
    debug/
```

GitLab identifiers are metadata of a workspace, never global workflow state.

## Run model

Every full check or retry is immutable and gets a new run directory.

`run.json` records parent run, Full/Retry, timestamps, device counters and summary.

## GitLab model

One GitLab repository/project can store all SWCHECK objects.

One SWCHECK object maps to one GitLab Issue. Multiple runs append notes to that Issue and publish immutable files to Generic Package Registry.

GitLab disabled/unavailable never prevents local run creation.

## Vendor boundary

Core code does not contain vendor-specific commands or parsers. Those belong under `classes/vendors/`.

Detection is a shared compatibility layer because the device family is not yet known before a driver can be selected.
