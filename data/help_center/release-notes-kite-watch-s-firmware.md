---
id: release-notes-kite-watch-s-firmware
title: Kite Watch S firmware release notes
region: all
category: product-help
type: release-notes
updated: 2026-10-27
status: current
---

# Kite Watch S firmware release notes

This page lists the firmware versions for the **Kite Watch S** (model KWS1), newest first. The **Kite Band 2** has separate firmware. The latest version is **1.5.0**, released on **2026-10-27**.

## How to check and update

1. Open the **Kite** app and select the watch.
2. Choose **Device info**. The **Firmware** line shows the version, such as 1.5.0. On the watch, the same line is under **Settings > System > About**.
3. If an update is available, choose **Update**. Keep the watch on its charging puck or above **30%** battery, keep the phone close and leave the app open.
4. An update takes about 10 minutes, and the watch restarts. Your workouts and settings stay on the watch.

Updates are free and cannot be reversed. If an update fails the app shows **WR-550**; see Troubleshooting Kite Watch S and Kite Band 2.

## Version summary

| Version | Date | Highlights |
|---|---|---|
| 1.5.0 | 2026-10-27 | Faster GPS start; sleep tracking fix; battery saver tuning |
| 1.4.2 | 2026-08-18 | Heart-rate fix during swimming; notification fix |
| 1.3.0 | 2026-04-14 | Water lock improvements; new workouts |
| 1.1.0 | 2026-01-20 | Battery saver mode; strap detection |
| 1.0.2 | 2025-11-04 | Launch version |

## 1.5.0 (2026-10-27)

**New**
- WATCH-3301: The GPS icon turns solid sooner on a clear day. A first fix typically takes under a minute; if there is no fix after 60 seconds the watch shows a hint (WR-520 in the Kite app).
- WATCH-3305: **Settings > Battery > Battery saver** shows the expected remaining days.

**Fixes**
- WATCH-3312: Sleep tracking did not end in the morning if the watch had been below 20% battery in the night. Fixed.
- WATCH-3316: A bright-sun reading made the always-on display too dim for a moment.
- WATCH-3318: Workouts imported twice into the Kite app after a long Bluetooth break.

**Known issues**
- WATCH-3322: Naps shorter than 20 minutes are not recorded as sleep. Workaround: start a workout of type **Rest** for a short nap, or ignore the gap in the Sleep screen.
- WATCH-3324: After the update, the first heart-rate reading in the morning can take 15 seconds. Wear the watch snugly and it settles.

## 1.4.2 (2026-08-18)

**Fixes**
- WATCH-3221: The heart rate stopped updating during a pool swim when water lock was on. Fixed.
- WATCH-3224: Notifications from a phone in another time zone arrived with the wrong time.
- WATCH-3227: The watch turned on its screen while charging on the puck at night. Fixed.

**Known issues**
- WATCH-3230: Strap detection can show "Strap not detected" after a quick-release strap change. Workaround: press the strap pin again until it clicks. Fixed in 1.5.0 for most straps.

## 1.3.0 (2026-04-14)

**New**
- WATCH-3101: Water lock starts by itself when you start a swimming workout. You can still turn it on from the watch face.
- WATCH-3108: New workouts: rowing and hiking.

**Fixes**
- WATCH-3112: The touch screen responded to water drops after swimming. Fixed.
- WATCH-3115: The watch did not reconnect to the phone after a phone restart in 1 of 20 cases.

**Known issues**
- WATCH-3120: Rowing laps can double count in an indoor session. Workaround: end the session and start it again.

## 1.1.0 (2026-01-20)

**New**
- WATCH-3001: **Battery saver**, which gives about 10 days by turning off the always-on display, background heart-rate readings and wrist-raise wake.
- WATCH-3004: The watch tells you when a strap is not locked.

**Fixes**
- WATCH-3008: A delay of up to 20 seconds when the watch woke after charging.

## 1.0.2 (2025-11-04)

The version shipped on the watch at launch, with 5 ATM water resistance, built-in GPS, heart-rate tracking and a 7-day battery.

## Questions customers ask

**My watch shows 1.4.2. Do I have to update?**
No, but 1.5.0 fixes a sleep-tracking problem and starts GPS faster.

**Does updating change my warranty?**
No. Updating does not change your warranty.

**Can I go back to an older version?**
No.
