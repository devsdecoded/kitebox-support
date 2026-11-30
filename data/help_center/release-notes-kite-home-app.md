---
id: release-notes-kite-home-app
title: Kite Home app release notes
region: all
category: product-help
type: release-notes
updated: 2026-11-18
status: current
---

# Kite Home app release notes

The **Kite Home** app sets up and controls the Kite Plug, Kite Plug Outdoor, Kite Bulb Color, Kite Bulb White, Kite Strip Light, Kite Sensor Door, Kite Sensor Motion, Kite Cam Indoor 2K, Kite Cam Outdoor 2K and, when it ships, the Kite Doorbell 2K. Audio devices and the watch use the **Kite** app; see Kite app release notes. The latest version of the Kite Home app is **3.9.2**, released on **2026-11-18**.

## How to update

Update the app in your phone's app store. The app version is under **Account > About**. Your devices and their settings are stored in your account, so an update does not remove them. The setup error codes **E01 to E07** keep their meaning in every version; see Kite Home devices: setup and error codes.

## Version summary

| Version | Date | Highlights |
|---|---|---|
| 3.9.2 | 2026-11-18 | Hub range hint; E03 help text; sensor fix |
| 3.9.0 | 2026-10-14 | OD- diagnostics for the outdoor camera |
| 3.8.0 | 2026-07-07 | Detection types; power modes |
| 3.7.0 | 2026-03-17 | Kite Cam Outdoor 2K support |
| 3.6.0 | 2026-01-27 | Kite Strip Light support |
| 3.5.0 | 2025-09-16 | Kite Sensor Door and Kite Sensor Motion support |

## 3.9.2 (2026-11-18)

**New**
- HOME-3920: When a sensor loses its hub, the app suggests moving the sensor closer to the Kite Cam or Kite Plug. The range is about 10 m in open space.
- HOME-3922: The help text for **E03** explains that a 2.4 GHz network is needed, with a button to open the Wi-Fi basics article. The code and its meaning are unchanged.

**Fixes**
- HOME-3925: A door sensor showed **Open** for 30 seconds after the door closed when the hub was busy.
- HOME-3928: Schedules that cross midnight in the countdown view showed the wrong end time.
- HOME-3929: The energy price field of the Kite Plug Outdoor rejected a price with a comma. It accepts a comma or a period now.

**Known issues**
- HOME-3933: Two cameras with the same name can swap places in the list. Workaround: give each camera a unique name.
- HOME-3934: A Kite Strip Light scene saved from a cut strip may light fewer segments after you cut the strip again. Workaround: save the scene again.

## 3.9.0 (2026-10-14)

**New**
- HOME-3901: **Settings > Device info > Diagnostics** shows the last 10 events of a Kite Cam Outdoor 2K with **OD-** codes. See Troubleshooting Kite outdoor cameras and doorbell.
- HOME-3905: The camera screen shows the battery level in percent and the days left.

**Fixes**
- HOME-3910: The sharing list of a camera did not update after removing a person.
- HOME-3912: **Format card** showed no progress for large cards.

## 3.8.0 (2026-07-07)

**New**
- HOME-3801: For a Kite Cam Outdoor 2K, **Detection type** can be set to People, Vehicles, Animals or All motion.
- HOME-3804: **Power mode** can be set to Balanced, Battery saver or Continuous.

**Fixes**
- HOME-3809: A motion zone with a very small area could not be saved.
- HOME-3811: Notifications for the offline status of a camera arrived twice.

## 3.7.0 (2026-03-17)

**New**
- HOME-3701: Setup, live view, clips and sharing for the **Kite Cam Outdoor 2K**.
- HOME-3704: A Wi-Fi signal check during setup, with bars at the camera.

**Known issues**
- HOME-3710: The QR code scanner can fail in bright sun. Workaround: shade the code with your hand.

## 3.6.0 (2026-01-27)

**New**
- HOME-3601: Setup, colors, scenes and schedules for the **Kite Strip Light 2 m** and **5 m**.
- HOME-3604: Segment colors for strips.

## 3.5.0 (2025-09-16)

**New**
- HOME-3501: Setup and alerts for the **Kite Sensor Door** and the **Kite Sensor Motion**.
- HOME-3504: A device can use a sensor event as a trigger, for example a Kite Plug that switches on when a door opens.

## Questions customers ask

**Why does the app say E03?**
Your phone used the 5 GHz band for a 2.4 GHz-only device. Connect the phone to the 2.4 GHz network and try again. See Wi-Fi basics for smart home devices (2.4 GHz and 5 GHz).

**Does the Kite Home app work with the Kite Buds?**
No. Earbuds, headphones, speakers and the watch use the Kite app.

**Will I lose my camera clips after an update?**
No. Clips on the card and in Kite Cloud stay.
