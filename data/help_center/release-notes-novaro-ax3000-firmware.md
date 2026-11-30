---
id: release-notes-novaro-ax3000-firmware
title: Novaro AX3000 firmware release notes
region: all
category: product-help
type: release-notes
updated: 2026-10-06
status: current
---

# Novaro AX3000 firmware release notes

Novaro publishes the firmware for the **Novaro AX3000 Router** (model NV-AX3000). Kitebox lists the versions for customers who bought the router from us. Other Novaro routers, the mesh units and the extender have their own firmware. The latest version is **1.4.2**, released on **2026-10-06**.

## Check the version and update

1. Open the admin page at **192.168.8.1** and sign in.
2. Go to **Advanced > Administration > Firmware**. The page shows the installed version, for example 1.4.2.
3. Choose **Check for updates**, and then **Update**. Keep the router powered. The status light flashes amber, and the router restarts after about 4 minutes.
4. With **Automatic updates** on, the router installs updates between 3 a.m. and 5 a.m.

Updates cannot be reversed. Your settings stay, but make a backup first under **Advanced > Administration > Backup**. The setup steps for the router are in Novaro AX3000 Router quick-start guide, and the speed and mesh steps are in Troubleshooting slow Wi-Fi and mesh setup. The router has a 2-year manufacturer's warranty from Novaro. See Warranty for other brands.

## Version summary

| Version | Date | Highlights |
|---|---|---|
| 1.4.2 | 2026-10-06 | NW- status codes; channel fix |
| 1.4.0 | 2026-06-23 | Guest network time limit; reserved address list |
| 1.3.1 | 2026-01-20 | Separate band names fix |
| 1.2.0 | 2025-08-26 | Automatic updates; WPS fix |
| 1.1.0 | 2025-02-11 | Parental controls |
| 1.0.9 | 2024-08-12 | Launch version |

## 1.4.2 (2026-10-06)

**New**
- ROUT-1421: **Home > Status** shows a code that starts with **NW-** when there is a problem, such as **NW-101** (no link on the WAN port) or **NW-301** (a crowded channel). The codes are listed in Troubleshooting slow Wi-Fi and mesh setup.

**Fixes**
- ROUT-1424: With the channel set to **Auto**, the router did not leave a crowded channel until it restarted. It now changes the channel at 3 a.m. when it sees a crowded one.
- ROUT-1427: The status light stayed solid amber for 30 seconds after the internet line returned.
- ROUT-1429: A very long Wi-Fi name with emoji could stop the 5 GHz network from starting. Use a simple name.

**Known issues**
- ROUT-1433: When you turn off **Smart Connect**, the 5 GHz channel width can go back to 80 MHz. Set it again under **Advanced > Wireless**.
- ROUT-1435: After the update, smart home devices on 2.4 GHz can take up to 2 minutes to reconnect. Wait, and restart a device only if it stays offline.

## 1.4.0 (2026-06-23)

**New**
- ROUT-1401: **Guest network** can have a time limit from 1 hour to 7 days.
- ROUT-1404: **Reserved addresses** lists all devices that are connected now, so you can choose one.

**Fixes**
- ROUT-1409: The guest network could see the printer of the main network. Fixed.

## 1.3.1 (2026-01-20)

**Fixes**
- ROUT-1301: With **Smart Connect** off, the new band names did not save after a restart. Fixed. Separate band names are set under **Advanced > Wireless**, and the 2.4 GHz band can be used for smart home devices that need it, such as the Kite Plug.
- ROUT-1304: The LED button did not dim the lights after a restart.

**Known issues**
- ROUT-1307: A device that was connected to the old shared name needs to join the new band name again.

## 1.2.0 (2025-08-26)

**New**
- ROUT-1201: **Automatic updates** between 3 a.m. and 5 a.m.

**Fixes**
- ROUT-1205: The WPS button did not start WPS when pressed for less than 1 second. A short press now works, and the blue light stays on for 2 minutes.
- ROUT-1208: The speed test on the Home page showed 2.5 Gbps on a 1 Gbps line.

## 1.1.0 (2025-02-11)

**New**
- ROUT-1101: **Advanced > Security > Parental controls** with schedules.

**Fixes**
- ROUT-1106: A restart every few weeks after a long uptime.

## 1.0.9 (2024-08-12)

The launch version, with Wi-Fi 6 on two bands, one 2.5 GbE WAN port and four 1 GbE LAN ports.

## Questions customers ask

**Does the update reset my Wi-Fi name and password?**
No. Your settings stay. Back them up first.

**The update stops at 99%.**
Wait 5 minutes. If the router does not restart, unplug it for 10 seconds. The status light should turn solid white.

**Can I go back to an older version?**
No.
