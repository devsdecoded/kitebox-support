---
id: troubleshoot-storage-ssd-microsd
title: Troubleshooting portable SSDs and microSD cards
region: all
category: product-help
type: troubleshooting
updated: 2026-11-13
status: current
---

# Troubleshooting portable SSDs and microSD cards

This article covers the **Torvik Portable SSD** (500 GB, 1 TB and 2 TB) and the **Torvik microSD Card 128 GB**, and how they work with Kite laptops, tablets, docks and cameras. It helps when a drive does not appear, shows read-only, is slow, or a camera does not accept a card. Torvik is a third-party brand. Its warranty is **3 years** on the portable SSDs and **5 years** on memory cards, and during your return window Kitebox handles defects directly. See Warranty for other brands.

## What you have

| Product | Key facts |
|---|---|
| Torvik Portable SSD 500 GB, 1 TB, 2 TB | USB-C, cable included, fits in a pocket; the 500 GB and 1 TB models read at up to 1000 MB/s, and the 2 TB model at up to 2000 MB/s with a 20 Gbps port |
| Torvik microSD Card 128 GB | Speed class U3, V30; SD adapter included |

The SSD comes with a USB-C to USB-C cable (0.3 m, 20 Gbps) and a USB-C to USB-A cable (0.3 m, 10 Gbps). Use the USB-C to USB-C cable on a 20 Gbps port for the full 2000 MB/s of the 2 TB model. A **Kite Cable C-C 1 m (100 W, 20 Gbps)** also works. Other Kite cables carry data at USB 2.0 speed (480 Mbps) only, so they work but make the drive slow.

## Storage notices

On a Kite Book, open **Settings > Storage > Drives**. On a Kite Tab 11, open **Settings > Storage > External**. A notice shows a code that starts with **ST-**.

| Code | Meaning | What to do |
|---|---|---|
| ST-601 | The drive or card is not recognized | Try another cable and port; see "The drive does not appear" |
| ST-602 | The drive keeps disconnecting and reconnecting | Use a shorter cable and a port that gives full power; avoid a hub |
| ST-610 | The drive is read-only | Copy your files to another drive; check the drive for errors |
| ST-611 | The drive needs formatting | Do not format it if it has your files; try another computer first |
| ST-620 | A camera does not accept the card | Format the card in the camera app; check its size |
| ST-621 | The card is larger than 256 GB | Use a card of up to 256 GB in Kite cameras |
| ST-630 | Writing is much slower than expected | Use a faster cable or port; see "It is slow" |

## The drive does not appear

1. Unplug the drive, wait 10 seconds and plug it in again. The drive light should glow.
2. Use the cable from the box. Try the other cable in the box (USB-C to USB-A) on a USB-A port.
3. Try another port. On the Kite Book 14 Pro, any of the three USB-C ports works.
4. Connect the drive directly to the computer, not through a hub. A dock or hub can share power. See Kite Dock 9-in-1 user guide.
5. Open the disk tool of your computer (Disk Management on Windows, Disk Utility on a Mac) to see whether the drive is listed but has no letter or name.
6. Restart the computer.
7. Try the drive on another computer. If it works there, the first computer's port or driver is the problem.

If the drive does not glow on any computer and any cable, contact us for a warranty claim.

## ST-602: the drive keeps disconnecting

The drive draws power from the port. A weak port, a long cable, a hub without its own power or a laptop in battery saver mode can cut it. Use the 0.3 m cable from the box, connect it directly, plug in the laptop's charger and turn off USB power saving in the power settings.

## ST-610 and ST-611: read-only and formatting

- A drive turns read-only when the computer finds errors, usually after it was unplugged during a write. Always eject the drive before you unplug it.
- Run the error check of your computer on the drive.
- If the computer asks to format the drive and you have files on it, **do not format**. Try it on another computer first. Formatting erases everything.
- A drive formatted for a Mac may not be readable on Windows. Format the drive in a format that both can read (exFAT) when you have saved your files.

## It is slow

| Cause | Fix |
|---|---|
| A cable that carries only USB 2.0 data | Use the cable from the box or the Kite Cable C-C 1 m (100 W, 20 Gbps) |
| A USB-A port on the computer that is slow | Use a USB-C port |
| A hub or dock shared with many devices | Connect the drive directly |
| A drive that is nearly full | Keep 10% free; writing slows down when a drive is full |
| A large number of small files | Copy a single zip file; many small files copy slowly |
| Heat | Let the drive rest; do not leave it in the sun |

Real speeds are lower than the speed on the box. The 500 GB and 1 TB models read at up to 1000 MB/s on a fast port, and the 2 TB model at up to 2000 MB/s on a 20 Gbps port. Writes are slower.

## microSD cards in Kite cameras

The **Kite Cam Indoor 2K** and the **Kite Cam Outdoor 2K** accept microSD cards of up to **256 GB**. The Torvik microSD Card 128 GB works in both. Cards above 256 GB are not supported (ST-621).

1. Unplug the camera, or open the cover of the outdoor camera.
2. Push the card in until it clicks.
3. In the Kite Home app, open **Settings > Storage**. If the app says the card is new or unreadable, choose **Format card**. Formatting erases the card.
4. When the card is full, the camera writes over the oldest clips.

If the camera shows a storage error, format the card again, and try another card if the error stays. The outdoor camera shows OD-320 or OD-321; see Troubleshooting Kite outdoor cameras and doorbell.

### Using the card on a computer

The card comes with an **SD adapter**. Put the card in the adapter and the adapter in an SD reader, such as the SD reader of the Kite Book 14 Pro or of the Kite Dock 9-in-1. A card formatted by the camera is formatted for the camera's own use, so a computer may say the card is empty or needs formatting. Copy the clips with the Kite Home app instead of formatting.

## Keeping your files safe

- A drive is not a backup by itself. Keep important files in two places.
- Eject the drive before you unplug it.
- A drive that shows ST-610 or ST-611 should be backed up at once.
- Kitebox cannot recover files from a drive or a card.

## Before you claim

Test with another cable, port and computer. Keep your order number. Back up the files if the drive is readable. Before you send a drive in, delete or encrypt private files, because the data cannot be guaranteed to stay on a returned or replaced drive. See Wiping a device before you return, trade in or recycle it.
