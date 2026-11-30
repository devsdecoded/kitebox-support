---
id: release-notes-kite-cam-indoor-2k-firmware
title: Kite Cam Indoor 2K firmware release notes
region: all
category: product-help
type: release-notes
updated: 2026-10-21
status: current
---

# Kite Cam Indoor 2K firmware release notes

This page lists the firmware versions of the **Kite Cam Indoor 2K** (model KCI2), newest first. The **Kite Cam Outdoor 2K** has its own firmware and its own notes. The latest version is **3.4.0**, released on **2026-10-21**.

## How to check and update

1. Open the **Kite Home** app and select the camera.
2. Choose **Settings > Device info**. The **Firmware** line shows the version, such as 3.4.0.
3. The camera updates over Wi-Fi. If an update is available, choose **Update now**. The status light flashes amber slowly while it installs.
4. Keep the camera powered until the light is solid blue again. An update takes about 10 minutes.

If an update fails, the app shows **E05**. Keep the camera powered and try again; after 3 failures, reset it. The codes are explained in Kite Home devices: setup and error codes and their meaning has not changed in any version. Updates are free and cannot be reversed. See also Installing firmware updates on Kite devices.

## Version summary

| Version | Date | Highlights |
|---|---|---|
| 3.4.0 | 2026-10-21 | Faster reconnect after a router restart; echo fix |
| 3.3.1 | 2026-06-30 | microSD error handling; night vision fix |
| 3.2.0 | 2026-01-27 | Privacy mode schedules; status light option |
| 3.1.0 | 2025-09-09 | Sharing with up to 5 people; motion zone editor |
| 3.0.1 | 2025-05-05 | Launch version |

## 3.4.0 (2026-10-21)

**New**
- CAMI-4410: After your router restarts, the camera reconnects in about 20 seconds instead of up to 2 minutes.
- CAMI-4413: The live view shows the Wi-Fi signal in bars (1 to 4).

**Fixes**
- CAMI-4418: An echo in two-way talk when the volume was above 80%. Fixed. You can still lower the volume in the app.
- CAMI-4421: A rare restart when a sharing member opened live view while the camera updated.
- CAMI-4424: The status light stayed solid amber after privacy mode was switched off by a schedule. Fixed.

**Known issues**
- CAMI-4430: For up to 2 minutes after an update the camera may show as offline in the app. Wait; it comes back by itself. If it does not, unplug it for 10 seconds.
- CAMI-4431: With a microSD card from a very old camera, **Format card** can take 3 minutes. Do not unplug the camera.

## 3.3.1 (2026-06-30)

**Fixes**
- CAMI-4301: A storage error after a power cut when the card was nearly full. The camera now repairs the card index on start.
- CAMI-4306: Night video had a pink tint with some window glass nearby. Reduced.
- CAMI-4309: Alerts for sound arrived 30 seconds late at the lowest sensitivity.

**Known issues**
- CAMI-4312: Cards above 256 GB are still not supported; the app says the card is unreadable. Use a card of up to 256 GB. This is by design.

## 3.2.0 (2026-01-27)

**New**
- CAMI-4201: **Privacy mode** can run on a schedule under **Settings > Privacy mode**.
- CAMI-4205: The status light can be switched off at night under **Settings > Status light**. It stays on during setup.

**Fixes**
- CAMI-4209: Motion alerts from a ceiling fan in a zone with high sensitivity.
- CAMI-4212: **E05** appeared when the router blocked the update server for a short time; the camera now retries three times.

## 3.1.0 (2025-09-09)

**New**
- CAMI-4101: A camera can be shared with up to 5 people.
- CAMI-4104: A motion zone editor with up to 4 zones, each with its own sensitivity.

**Fixes**
- CAMI-4108: The camera did not wake the live view over 5 GHz after a router restart.

**Known issues**
- CAMI-4110: Zones drawn on a phone in landscape can be shifted. Redraw them in portrait. Fixed in 3.2.0.

## 3.0.1 (2025-05-05)

The version shipped on the camera at launch, with 2K video, night vision up to 8 m, two-way talk, microSD up to 256 GB and Kite Cloud.

## Questions customers ask

**My camera shows 3.1.0. Will it update by itself?**
The camera downloads updates in the Kite Home app when you choose Update now. Check that the camera is online.

**Does the update delete my recordings?**
No. Clips on the card and in Kite Cloud stay.

**Does updating change the Wi-Fi bands?**
No. The camera works on 2.4 GHz and 5 GHz in every version.
