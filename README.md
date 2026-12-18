# fuser-edid

A small open-source, cross-platform (Windows, Linux, macOS) command-line alternative to the closed
"EDID Injector" utility used with some serial-configured HDMI/DP video fusers.

> **Status: experimental and not yet confirmed on any hardware.** The protocol was recovered by static
> analysis of one injector build. The only unit tried so far (DCKJ DC241DH) sent **no reply**, so it
> may use a different protocol. Reports for other models are welcome.

## Download

The [Releases page](https://github.com/affectioned/fuser-edid/releases) has a single-file GUI program for
Windows and Linux (x64) and a zipped app for macOS (Apple silicon). The builds are unsigned, so your
system may warn before running them.

The GUI can load a 256-byte file or generate a **basic** EDID (one CVT reduced-blanking timing, no
audio or HDR data, up to 655 MHz) from a few parameters. It does not reproduce the original tool's presets.

## Install from source

Python 3.10 or newer, with Tk for the GUI.

```
python -m pip install .
```

## Use

```
fuser-edid ports
fuser-edid info my-monitor.bin
fuser-edid write my-monitor.bin --slot 2 --port COM14          # dry run
fuser-edid write my-monitor.bin --slot 2 --port COM14 --yes    # sends
```

Port names look like `COM14` (Windows), `/dev/ttyUSB0` (Linux) or `/dev/cu.wchusbserial*` (macOS).
On Linux your user may need to be in the `dialout` or `uucp` group.

| Slot | Resolution of the original tool's built-in preset |
|------|-----------|
| 1 | 1920x1080 |
| 2 | 2560x1440 |
| 3 | 3840x2160 |
| 4 | 2560x1080 |
| 5 | 3440x1440 |

## Before you write

- `--yes` **overwrites the slot**, and there is no known way to read the old contents back.
- The file must be exactly 256 bytes with valid checksums. Longer EDIDs are refused rather than
  truncated, because cutting one can drop high-refresh modes.
- An EDID only changes what is advertised. It cannot raise the hardware's bandwidth limit.
- `info` decodes detailed timings from the base and CTA blocks, not DisplayID or short video codes.

## Protocol

115200 8N1.

| Direction | Bytes |
|-----------|-------|
| Request | `AA 55 00 01 01 <slot>` + 256-byte EDID + `5A`, in 60-byte chunks 30 ms apart |
| Reply | `AA 55 0A 00 02 4F 4B` |

This project is not affiliated with any fuser vendor and contains no vendor code or EDID files.

## Test

```
python -m unittest discover -s tests -t .
```
