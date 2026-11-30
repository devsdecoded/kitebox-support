---
id: release-notes-kite-book-firmware
title: Kite Book firmware release notes
region: all
category: product-help
type: release-notes
updated: 2026-11-10
status: current
---

# Kite Book firmware release notes

This page lists the firmware versions for the **Kite Book 14** (model KL14) and the **Kite Book 14 Pro** (model KL14P). The two laptops have separate version lines. A Kite Book 14 version starts with **1.** and a Kite Book 14 Pro version starts with **2.** Firmware is the low-level software for the battery, the keyboard, the ports and the display. It is not the same as the operating system.

The latest Kite Book 14 version is **1.8.0** (2026-11-10). The latest Kite Book 14 Pro version is **2.1.0** (2026-11-10).

## How to check and install

1. Plug in the charger, or make sure the battery is above **40%**.
2. Open the **Kite Update** app and choose **Check for updates**.
3. Choose **Install**. An update takes about 15 minutes. The laptop restarts once or twice.
4. Do not close the lid, turn the laptop off or unplug the charger during the update.

The version appears under **Settings > About > Firmware**. Updates are free and cannot be reversed. If an update fails the app shows **LT-401**; see Troubleshooting Kite laptops and tablets. For the steps for each model see Kite Book 14 user guide and Kite Book 14 Pro user guide.

## Kite Book 14 (KL14)

| Version | Date | Highlights |
|---|---|---|
| 1.8.0 | 2026-11-10 | Battery care timing fix; fan curve update |
| 1.7.2 | 2026-09-15 | Sleep drain fix; display switching |
| 1.6.0 | 2026-06-09 | Deep sleep option; dock stability |
| 1.4.0 | 2026-02-24 | Charging light fix; webcam shutter detection |
| 1.2.1 | 2025-11-11 | Battery care mode |
| 1.0.0 | 2025-09-23 | Launch version |

### 1.8.0 (2026-11-10)

**Fixes**
- BOOK-8812: Battery care sometimes stopped charging at 78% instead of 80%. It now stops at 80%.
- BOOK-8815: The fan stayed at a high speed for 2 minutes after charging a full battery. The fan curve is updated.
- BOOK-8818: The charge light stayed amber after battery care stopped charging at 80%. It now turns solid white.

**Known issues**
- BOOK-8822: After the update, the first start can take 40 seconds longer than usual. This happens once.
- BOOK-8823: With two external displays on a Kite Dock 9-in-1, the second display can go black when you wake the laptop. Workaround: press **Fn + F7** twice, or unplug and plug in the dock's USB-C cable.

### 1.7.2 (2026-09-15)

**Fixes**
- BOOK-8701: Sleep drain was up to 4% per hour with a USB device attached. Fixed; a drain of 1% to 2% per hour is normal.
- BOOK-8705: Fn + F7 switched to screen only instead of mirror in some cases.
- BOOK-8709: The headphone jack did not switch the sound back to the speakers after unplugging.

### 1.6.0 (2026-06-09)

**New**
- BOOK-8601: **Deep sleep** under **Settings > Battery**. It uses less power in sleep and takes a few seconds longer to wake.

**Fixes**
- BOOK-8604: A dock sometimes disconnected a display after 10 minutes.

### 1.4.0 (2026-02-24)

**Fixes**
- BOOK-8401: The charge light flashed red while the laptop charged on a 30 W charger. The laptop now charges slowly with a solid amber light.
- BOOK-8404: The privacy shutter was not detected after a restart in 1 of 50 cases.

### 1.2.1 (2025-11-11)

**New**
- BOOK-8201: **Battery care** stops charging at 80% under **Settings > Battery > Battery care**.
- BOOK-8204: **Charge to full once**.

### 1.0.0 (2025-09-23)

The launch version.

## Kite Book 14 Pro (KL14P)

| Version | Date | Highlights |
|---|---|---|
| 2.1.0 | 2026-11-10 | Pulsing amber charging; 90% battery care limit |
| 2.0.1 | 2026-10-13 | 120 Hz switching fix |
| 2.0.0 | 2026-09-23 | Launch version |

### 2.1.0 (2026-11-10)

**New**
- BOOK-9101: Battery care can use a limit of **80%** or **90%**.
- BOOK-9104: The charge light **pulses amber** when the laptop slows the charge because it is warm.

**Fixes**
- BOOK-9107: The laptop charged at 65 W instead of 100 W on port C1 of the Kite Charge 100 Quad when another port was in use. The charge now follows the power split of the charger.
- BOOK-9109: **Fn + F11** sometimes did nothing after waking from sleep.

**Known issues**
- BOOK-9112: With three external displays, the third display may take 10 seconds to appear after waking. Workaround: wait, or press Fn + F7.
- BOOK-9113: On the first charge after the update, the percentage can jump by up to 3%. It corrects itself after a full charge.

### 2.0.1 (2026-10-13)

**Fixes**
- BOOK-9001: The refresh rate switched back to 60 Hz after a restart when it was set to 120 Hz.
- BOOK-9005: The SD card reader did not show a card that was inserted during sleep.

### 2.0.0 (2026-09-23)

The launch version, with a 120 Hz display, 100 W charging over three USB-C ports and the 1440p webcam.

## Questions customers ask

**Which version do I need?**
The latest for your model. A Kite Book 14 Pro version never installs on a Kite Book 14.

**The update did not appear.**
The laptop is on the latest version, or the battery is below 40%. Plug in the charger and check again.

**Does the update change my files?**
No. Firmware does not change your files.
