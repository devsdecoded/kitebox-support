---
id: release-notes-arcwell-monitor-firmware
title: Arcwell monitor firmware release notes
region: all
category: product-help
type: release-notes
updated: 2026-10-30
status: current
---

# Arcwell monitor firmware release notes

Arcwell publishes firmware for its monitors, and Kitebox lists the versions for the monitors it sells so that customers can find them. This page covers the **Arcwell 27Q Monitor** (model ARC-27Q, also the Open-box and Renewed versions) and the **Arcwell 32U Monitor** (model ARC-32U, also the Open-box version). The 27Q uses version numbers that start with **V1.**, and the 32U uses numbers that start with **V2.** Other Arcwell monitors have their own firmware and are not listed here.

The latest 27Q version is **V1.06** (2026-10-30). The latest 32U version is **V2.03** (2026-09-17).

## Check the version

1. Press the joystick to open the menu.
2. Choose **Setup > Firmware version**. The screen shows the version, for example V1.04.

## How to update

Monitor firmware is installed from a USB drive. Kitebox does not install it for you.

1. Format a USB drive as **FAT32** on a computer.
2. Download the file for your model from Arcwell and copy it to the **top folder** of the drive. Do not rename it.
3. Turn the monitor off. Plug the drive into the **service port** on the back of the monitor.
4. Turn the monitor on. The power light flashes white while it updates. This takes about 3 minutes.
5. Do not turn off the monitor or remove the drive until the picture returns. Then remove the drive.

Updates cannot be reversed. If the update stops, the monitor shows **AW-30** (firmware update failed). Try again with a FAT32 drive of 32 GB or less. See Troubleshooting monitors: no signal and flicker.

Updating firmware does not change your warranty. The Arcwell monitors have a 3-year manufacturer's warranty from Arcwell; the Renewed model has 90 days from Kitebox. See Warranty for other brands.

## Arcwell 27Q (ARC-27Q)

| Version | Date | Highlights |
|---|---|---|
| V1.06 | 2026-10-30 | HDMI 144 Hz stability; menu lock fix |
| V1.05 | 2026-08-12 | Adaptive sync flicker fix |
| V1.04 | 2026-03-24 | Overdrive tuning; refresh rate display |
| V1.02 | 2025-09-30 | Black level fix |
| V1.00 | 2025-02-17 | Launch version |

### V1.06 (2026-10-30)

**Fixes**
- MON-1061: Over HDMI at 144 Hz the picture dropped out for 1 second after 20 to 30 minutes with some laptops. Fixed. It runs at up to 144 Hz at 2560 x 1440 over HDMI 2.0.
- MON-1064: **Menu lock** could not be turned off in 1 of 10 tries. Holding the joystick for 10 seconds now always unlocks.
- MON-1066: The power light stayed amber for 3 seconds after a signal returned.

**Known issues**
- MON-1070: After the update, **Overdrive** can reset to Normal. Set it again under **Gaming > Response time**.
- MON-1072: With **Auto source** on and two computers, switching can take 5 seconds. Turn Auto source off and choose the input.

### V1.05 (2026-08-12)

**Fixes**
- MON-1051: With **Adaptive sync** on, the screen flickered in loading screens and menus with some graphics cards. Fixed. If it flickers on your setup, turn Adaptive sync off to test.
- MON-1054: The on-screen menu could stay open when the timeout was 5 seconds.

**Known issues**
- MON-1057: Over DisplayPort, a long cable of more than 3 m can show sparkles at 165 Hz. Use the supplied DisplayPort cable.

### V1.04 (2026-03-24)

**New**
- MON-1041: **Refresh rate display** under Gaming shows the current rate on screen.
- MON-1044: Overdrive levels are Off, Normal, Fast and Extreme.

**Fixes**
- MON-1047: A color tint in dark scenes at Black level 8 or higher.

### V1.02 (2025-09-30)

**Fixes**
- MON-1021: Black level changes did not save after turning the monitor off.

### V1.00 (2025-02-17)

The launch version.

## Arcwell 32U (ARC-32U)

| Version | Date | Highlights |
|---|---|---|
| V2.03 | 2026-09-17 | USB-C charging stability |
| V2.01 | 2026-02-04 | USB-C video wake fix |
| V2.00 | 2025-06-30 | Launch version |

### V2.03 (2026-09-17)

**Fixes**
- MON-2031: A laptop on USB-C charging stopped and started again every 10 minutes when the screen was dimmed. Fixed. The USB-C port gives up to 90 W.
- MON-2034: The monitor showed **AW-11** (input out of range) for 3 seconds after a laptop woke.

**Known issues**
- MON-2036: A laptop that needs more than 90 W charges more slowly from the monitor. Use the laptop's own charger for full speed.

### V2.01 (2026-02-04)

**Fixes**
- MON-2011: The picture did not return over USB-C after a laptop slept. Fixed.

### V2.00 (2025-06-30)

The launch version, at 3840 x 2160 and 60 Hz.

## Questions customers ask

**Can I update my Arcwell 27F or 27U here?**
No. This page lists the 27Q and the 32U only.

**The monitor shows the version V1.04. Do I have to update?**
Not if you have no problem. V1.05 and V1.06 fix flicker and the HDMI dropout.
