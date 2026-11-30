---
id: release-notes-kite-buds-2-pro-firmware
title: Kite Buds 2 Pro firmware release notes
region: all
category: product-help
type: release-notes
updated: 2026-11-05
status: current
---

# Kite Buds 2 Pro firmware release notes

This page lists every firmware version for the **Kite Buds 2 Pro** (model KB2P), newest first. The **Kite Buds 2** and the **Kite Buds Sport** have their own firmware and different version numbers. The latest version is **2.4.1**, released on **2026-11-05**.

## How to check and update

1. Open the **Kite** app and select the earbuds.
2. Choose **Device info**. The line **Firmware** shows the version, for example 2.4.1, and the line **Case firmware** shows the case version, for example C-2.4.1.
3. If an update is available, choose **Update**. Keep both earbuds in the case with the lid open, the case battery above **30%**, and your phone close.
4. An update takes about 10 minutes. The earbuds restart when it is done.

Updates are free and cannot be reversed. If you skipped versions, the app installs the newest one directly. General steps are in Installing firmware updates on Kite devices.

## Version summary

| Version | Date | Highlights |
|---|---|---|
| 2.4.1 | 2026-11-05 | Fixes a Multipoint switch delay and a case-lid sensor fault |
| 2.4.0 | 2026-09-29 | Ear tip fit test improvements; faster reconnect |
| 2.3.0 | 2026-07-14 | Transparency mode update; Find earbuds tone |
| 2.0.0 | 2026-02-10 | Reworked Multipoint; new touch control options |
| 1.2.0 | 2025-11-18 | Charging case battery reporting |
| 1.0.4 | 2025-09-03 | Launch version |

## 2.4.1 (2026-11-05)

**Fixes**
- BUDS-2188: Audio took up to 4 seconds to move from the laptop to the phone when a call came in with Multipoint on. It now takes about 1 second.
- BUDS-2191: The case-lid sensor sometimes reported "lid open" while the lid was closed, which kept the case light on. Fixed.
- BUDS-2195: The diagnostic code **AU-110** was logged twice for one Multipoint conflict.

**Known issues**
- BUDS-2202: After the update, the ear tip fit test may say "Seal not detected" once. Run the test again and it gives the correct result.
- BUDS-2203: On some phones the battery of the left earbud shows 1% lower than the right for a day after the update. This is a display difference and does not change playtime.

## 2.4.0 (2026-09-29)

**New**
- BUDS-2150: The ear tip fit test now plays a shorter tone and shows a result for each ear.
- BUDS-2154: The earbuds reconnect in about 3 seconds after you take them out of the case.

**Fixes**
- BUDS-2161: A rare crackle when the phone was moving between Wi-Fi networks. Fixed; see also AU-102 in Troubleshooting Kite audio and sound problems.

**Known issues**
- BUDS-2170: Touch controls can stop responding after a very long call (over 4 hours). Workaround: put both earbuds in the case for 10 seconds. Fixed in 2.4.1 for most cases.

## 2.3.0 (2026-07-14)

**New**
- BUDS-2102: Transparency mode lets in more of the speech of the person you talk to and less wind. You can switch the old behavior back under **Controls > Transparency > Classic**.
- BUDS-2108: The **Find earbuds** tone now plays from one earbud at a time.

**Fixes**
- BUDS-2111: The case light stayed amber after the case was fully charged on a wireless charger. Fixed.
- BUDS-2113: Noise cancelling dropped out for a second when you pressed the touch area twice quickly.

**Known issues**
- BUDS-2120: With Multipoint on and two phones, the earbuds may pick the older phone for a notification sound. Workaround: pause the older phone. Improved in 2.4.1.

## 2.0.0 (2026-02-10)

**New**
- BUDS-2001: **Multipoint** was reworked: the earbuds now play from the device that played last, and keep both connections steady.
- BUDS-2004: Touch controls can be changed in the Kite app under **Controls**.
- BUDS-2009: The first version of the ear tip fit test.

**Fixes**
- BUDS-2013: One earbud sometimes stayed silent after a reset. Fixed.

**Known issues**
- BUDS-2020: Multipoint does not remember the second device after a factory reset; pair it again.

## 1.2.0 (2025-11-18)

- BUDS-1105: The Kite app shows the case battery level.
- BUDS-1109: Fixed a case that sometimes showed a solid green light below 80%.
- BUDS-1112: A shorter pairing time with the Kite app.

## 1.0.4 (2025-09-03)

The version shipped on the earbuds when sales began. It has noise cancelling, Transparency mode, Multipoint, wireless charging case support and the 15-second reset described in Troubleshooting Kite Buds.

## Questions customers ask

**My earbuds say 2.3.0. Is that old?**
2.3.0 works, but 2.4.1 fixes the Multipoint delay. Update from the Kite app.

**Can I go back to an older version?**
No. Updates cannot be reversed.

**The update fails in the middle.**
Keep the earbuds in the case, check the case battery is above 30% and try again. After 3 failures, reset the earbuds and update again, or contact us.
