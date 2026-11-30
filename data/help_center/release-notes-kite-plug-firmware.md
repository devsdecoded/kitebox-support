---
id: release-notes-kite-plug-firmware
title: Kite Plug firmware release notes
region: all
category: product-help
type: release-notes
updated: 2026-10-14
status: current
---

# Kite Plug firmware release notes

This page lists the firmware versions for the **Kite Plug** (model KP1, also sold as the Kite Plug 4-pack) and the **Kite Plug Outdoor** (model KPO). The two plugs have separate version lines. A Kite Plug version starts with **1.** and a Kite Plug Outdoor version starts with **2.** Both plugs have the same load limits in every version: US 15 A, 1800 W; EU 10 A, 2300 W.

The latest Kite Plug version is **1.3.2** (2026-10-14). The latest Kite Plug Outdoor version is **2.1.1** (2026-09-22).

## How to check and update

1. Open the **Kite Home** app and select the plug.
2. Choose **Device info**. The **Firmware** line shows the version.
3. Choose **Update** if one is available. Keep the plug in its outlet and the router on. An update takes about 5 minutes, and the plug switches the output off briefly and restarts. It keeps its schedules.

If an update fails, the app shows **E05**. Try again, and after 3 failures reset the plug (hold the button for 6 seconds). The E01 to E07 codes keep their meaning in every version; see Kite Home devices: setup and error codes.

## Kite Plug (KP1)

| Version | Date | Highlights |
|---|---|---|
| 1.3.2 | 2026-10-14 | Overload recovery; schedule drift fix |
| 1.3.0 | 2026-05-12 | Away mode; energy history |
| 1.2.3 | 2025-10-07 | Wi-Fi reconnect fix |
| 1.1.0 | 2025-03-11 | Countdown timer; sunrise and sunset schedules |
| 1.0.5 | 2024-10-01 | Launch version |

### 1.3.2 (2026-10-14)

**Fixes**
- PLUG-1342: After an overload has made the plug overheat (error **E07**), the plug now restarts its output only when you switch it on again. Before, a plug that cooled down could switch on by itself.
- PLUG-1345: Schedules drifted by up to 3 minutes after a power cut. The time now corrects when the plug reconnects.
- PLUG-1348: The energy reading showed 0 W for a device below 2 W. It now shows low values to 1 W.

**Known issues**
- PLUG-1350: The energy history graph can show a gap for the hour of a power cut. This is a display issue only.

### 1.3.0 (2026-05-12)

**New**
- PLUG-1301: **Away mode** switches the output on and off at slightly different times each day.
- PLUG-1304: The Kite Home app keeps energy history for 12 months.

**Fixes**
- PLUG-1309: The button had to be pressed twice after a Wi-Fi outage. Fixed.

### 1.2.3 (2025-10-07)

**Fixes**
- PLUG-1221: The plug stayed offline after the router changed its Wi-Fi channel. It now reconnects in about 30 seconds.
- PLUG-1224: The plug light stayed solid blue when the router was off.

**Known issues**
- PLUG-1226: A plug on a mesh system may connect to a faraway unit. Workaround: restart the plug near the unit you want. Improved in 1.3.0.

### 1.1.0 (2025-03-11)

**New**
- PLUG-1101: A **countdown timer** from 1 minute to 24 hours.
- PLUG-1104: Schedules at sunrise and sunset.

### 1.0.5 (2024-10-01)

The launch version, with on and off control, schedules and energy monitoring on a 2.4 GHz network.

## Kite Plug Outdoor (KPO)

| Version | Date | Highlights |
|---|---|---|
| 2.1.1 | 2026-09-22 | Cold-weather restart fix |
| 2.1.0 | 2026-06-02 | Heat protection; After a power cut setting |
| 2.0.2 | 2025-12-09 | Schedule fix |
| 2.0.0 | 2025-05-19 | Launch version |

### 2.1.1 (2026-09-22)

**Fixes**
- PLUGO-2111: At -10 degrees Celsius and below the plug could restart once an hour. Fixed.
- PLUGO-2114: The light stayed red for 30 seconds after an overload was removed.

**Known issues**
- PLUGO-2117: With a motor load such as a pump, a very short start surge can switch the plug off. Workaround: use a load with a lower start surge, or contact us.

### 2.1.0 (2026-06-02)

**New**
- PLUGO-2101: The plug switches the output off when it is too hot, and switches it back on after it cools down, if the setting **After a power cut** is on.
- PLUGO-2104: The setting **After a power cut** lets you choose on, off or last state.

### 2.0.2 (2025-12-09)

**Fixes**
- PLUGO-2021: A schedule that ended at midnight ran for one extra minute.

### 2.0.0 (2025-05-19)

The launch version. It has IP44 splash resistance, energy monitoring and schedules on a 2.4 GHz network.

## Questions customers ask

**Does updating erase my schedules?**
No. The schedules stay.

**My plug stays on 1.2.3. Why?**
The plug updates when you choose Update in the app, and it needs to be online. Check the Wi-Fi.

**Can I install the Outdoor firmware on the Kite Plug?**
No. Each plug receives only its own firmware.
