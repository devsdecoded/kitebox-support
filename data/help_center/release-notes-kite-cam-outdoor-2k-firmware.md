---
id: release-notes-kite-cam-outdoor-2k-firmware
title: Kite Cam Outdoor 2K firmware release notes
region: all
category: product-help
type: release-notes
updated: 2026-11-03
status: current
---

# Kite Cam Outdoor 2K firmware release notes

This page lists the firmware versions of the **Kite Cam Outdoor 2K** (model KCO2), newest first. The **Kite Cam Indoor 2K** has its own version line, and its notes are called Kite Cam Indoor 2K firmware release notes. The latest outdoor version is **1.2.3**, released on **2026-11-03**.

## How to check and update

1. Open the **Kite Home** app and select the camera.
2. Choose **Settings > Device info**. The **Firmware** line shows the version, such as 1.2.3.
3. If an update is available, choose **Update now**. The camera must have at least **30%** battery or be on a charger. An update takes about 10 minutes, and the status light flashes amber slowly.
4. Wait until the light is solid blue. An update that fails shows **OD-340** in **Diagnostics**, and **E05** during setup.

Updates are free and cannot be reversed. A camera that is offline cannot update; see Troubleshooting Kite outdoor cameras and doorbell.

## Version summary

| Version | Date | Highlights |
|---|---|---|
| 1.2.3 | 2026-11-03 | Cold-weather battery fix; faster wake |
| 1.2.0 | 2026-09-08 | Detection types; power modes |
| 1.1.0 | 2026-06-16 | Battery estimate; mounting plate check |
| 1.0.4 | 2026-04-21 | Night vision fix |
| 1.0.0 | 2026-03-17 | Launch version |

## 1.2.3 (2026-11-03)

**Fixes**
- CAMO-1231: At temperatures below -5 degrees Celsius the battery level jumped down by 10% in the app. The estimate now accounts for cold.
- CAMO-1234: The camera took up to 6 seconds to start live view after an idle night. It now takes about 3 seconds.
- CAMO-1236: **OD-302** was logged for a normal wake on a 5 GHz network.

**Known issues**
- CAMO-1240: A camera that was mounted upside down shows the picture flipped until you choose **Settings > Video > Rotate 180**. This is by design.
- CAMO-1241: The battery estimate shown in the app is 2 to 3 days too high for the first week after an update. It corrects itself.

## 1.2.0 (2026-09-08)

**New**
- CAMO-1201: **Detection type** (People, Vehicles, Animals, All motion). It needs Kite Home app 3.8.0 or later.
- CAMO-1204: **Power mode**: Balanced (default), Battery saver and Continuous. Battery saver records shorter clips and waits 60 seconds between events.

**Fixes**
- CAMO-1210: A person standing still at the edge of a zone triggered 10 alerts. Fixed.

**Known issues**
- CAMO-1214: In Battery saver, motion at night can start recording about 1 second late. This is by design to save power.

## 1.1.0 (2026-06-16)

**New**
- CAMO-1101: The app shows the days left on the battery.
- CAMO-1104: **OD-330** is logged when the camera is moved on its mounting plate.

**Fixes**
- CAMO-1108: The camera did not reconnect after a router restart when the signal was weak.
- CAMO-1111: A microSD card of exactly 256 GB was reported as unreadable.

## 1.0.4 (2026-04-21)

**Fixes**
- CAMO-1041: Night video showed a white glare when a spider web was on the infrared window. The glare is reduced, but you should clean the window.
- CAMO-1044: The charging light stayed amber after the battery was full.

**Known issues**
- CAMO-1046: Live view over 5 GHz at a distance can be blocky. Workaround: choose the 2.4 GHz network.

## 1.0.0 (2026-03-17)

The launch version, with 2K video, night vision up to 8 m, a 5,400 mAh battery, microSD up to 256 GB, Kite Cloud and a weather rating of IP65.

## Questions customers ask

**Does the update drain the battery?**
An update uses about 1% of the battery.

**Can I update while the camera is mounted?**
Yes, if the Wi-Fi signal is good. Otherwise take it off the plate and update it near the router.

**My camera says 1.1.0. Do I need 1.2.3?**
1.2.0 and later add detection types and power modes, and 1.2.3 improves cold-weather battery readings.
