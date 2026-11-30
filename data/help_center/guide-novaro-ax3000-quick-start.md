---
id: guide-novaro-ax3000-quick-start
title: Novaro AX3000 Router quick-start guide
region: all
category: product-help
type: guide
updated: 2026-11-15
status: current
---

# Novaro AX3000 Router quick-start guide

This is the quick-start guide for the **Novaro AX3000 Router** (model NV-AX3000), published by Kitebox for customers who bought the router from us. The router is made by **Novaro**, not by Kitebox, and the instructions here are the manufacturer's setup steps with notes from our support team. It is a dual-band Wi-Fi 6 router for homes up to about 150 square meters. The guide covers setup, the lights, the admin pages, the separate band names that smart home devices need, firmware updates and a reset.

## At a glance

| | Novaro AX3000 Router |
|---|---|
| Model | NV-AX3000 |
| Wi-Fi | Wi-Fi 6, dual band (2.4 GHz and 5 GHz) |
| Speed | Up to 3000 Mbps combined |
| Ports | 1 x 2.5 GbE WAN, 4 x 1 GbE LAN |
| Coverage | Homes up to about 150 square meters |
| Separate band names | Supported, under Advanced > Wireless |
| Color | Black |
| Warranty | 2 years from Novaro |

"Up to 3000 Mbps combined" is the sum of the two bands. No single device gets 3000 Mbps, and your real speed is also limited by your internet plan, by the device and by the distance to the router.

## In the box

- Router
- Power adapter
- Ethernet cable

The antennas are built in. A modem is not included; you need an internet connection from your provider.

## Ports and buttons

| Part | Location | What it is for |
|---|---|---|
| WAN port (2.5 GbE) | Back, blue | Connect to your modem or the wall socket from your provider |
| LAN ports 1 to 4 (1 GbE) | Back, black | Computers, TVs, a switch or a mesh unit |
| Power port | Back | Power adapter |
| Reset button | Back, in a small hole | Restart or factory reset |
| WPS button | Side | Joins a device to Wi-Fi without typing the password |
| LED button | Side | Dims the lights |

The **WAN** port runs at up to 2.5 Gbps and the **LAN** ports run at up to 1 Gbps. Use the WAN port for the internet line, never one of the LAN ports.

## Setup in 6 steps

1. **Turn off your modem.** Unplug the power from the modem and wait 30 seconds.
2. **Connect the router to the modem.** Use the Ethernet cable from the modem's LAN port to the router's **WAN** port.
3. **Power on the modem** and wait 2 minutes. Then connect the router's power adapter and wait for the status light to turn solid white.
4. **Connect your phone or laptop** to the Wi-Fi network named on the label on the bottom of the router. The password is on the same label.
5. **Open the admin page.** Type **192.168.8.1** into a browser. The setup wizard starts.
6. **Follow the wizard.** It detects your connection type, asks you for a new network name and password, and asks you to choose a new admin password. Write the admin password down, because only a reset can recover it.

The router restarts when the wizard finishes. This takes about 90 seconds. Reconnect your devices with the new name and password.

If the wizard does not appear, check that your phone has not switched to mobile data, disable the VPN and try again. If the internet light stays red, see the troubleshooting section.

## Router lights

The router has one status light on the top and a row of port lights on the back.

| Light | Meaning |
|---|---|
| Solid white | Online and working |
| Pulsing white | Starting up; wait 2 minutes |
| Solid amber | Connected to the modem, but no internet |
| Flashing amber | Firmware update in progress; do not unplug |
| Solid red | No WAN connection; check the cable to the modem |
| Flashing red | Hardware error; restart, and reset if it continues |
| Blue | WPS is active for 2 minutes |
| Off | No power, or the LED button has dimmed the lights |

## Network names: 2.4 GHz and 5 GHz

By default the router shows both bands under **one network name**, and your phone picks the band. Some smart home devices, such as the Kite Plug, the Kite Plug Outdoor, the Kite Bulb Color and the Kite Strip Light, work only on 2.4 GHz and show error E03 if setup happens on 5 GHz. The AX3000 supports **separate band names**.

1. Open **192.168.8.1** and sign in with your admin password.
2. Go to **Advanced > Wireless**.
3. Turn off **Smart Connect** (the setting that joins the two bands). Two sections appear.
4. Rename the 2.4 GHz network, for example "Home-2G", and the 5 GHz network "Home-5G". Save.
5. Connect your phone to "Home-2G" and set up the smart home device.
6. Reconnect your phone to "Home-5G" afterwards for speed.

A device that is already set up keeps working only while the network it joined keeps its name and password. If a device joined a network whose name you change, reset the device and set it up again. See Wi-Fi basics for smart home devices (2.4 GHz and 5 GHz) and Kite Home devices: setup and error codes.

## Admin menus

| Menu | What you find there |
|---|---|
| Home | Status, connected devices, internet speed test |
| Wi-Fi | Network names, passwords, guest network |
| Advanced > Wireless | Separate band names, channel, Smart Connect |
| Advanced > Network | WAN settings, DHCP, reserved addresses |
| Advanced > Security | Firewall, remote access, parental controls |
| Advanced > Administration | Admin password, firmware update, backup, reset |

### Guest network

Under **Wi-Fi > Guest network** you can create a separate network for visitors. Guests get internet only, and they cannot see your other devices. Set a different password, and choose a time limit of 1 hour to 7 days, if you wish.

### Reserved addresses

If you want a camera or a computer to keep the same address, go to **Advanced > Network > Reserved addresses**, choose the device and save.

## Updating the firmware

1. Sign in at 192.168.8.1.
2. Open **Advanced > Administration > Firmware**.
3. Select **Check for updates**, and if a version is shown, select **Update**.
4. Keep the router powered. The status light flashes amber, and the router restarts after about 4 minutes.

You can turn on **Automatic updates** in the same place, and the router installs updates between 3 a.m. and 5 a.m. The version history is in Novaro AX3000 firmware release notes. Updates cannot be reversed.

## Restart and reset

- **Restart:** press the reset button briefly with a pin, or unplug the router for 10 seconds.
- **Factory reset:** hold the reset button for **10 seconds**, until the status light pulses white. Everything is erased: names, passwords and settings. You must run the setup again.

Back up your settings first under **Advanced > Administration > Backup** if you want to restore them later.

## Troubleshooting

### No internet

Check that the modem is online. Restart the modem, wait 2 minutes, then restart the router. Check that the cable is in the WAN port. If your provider needs a user name, enter it under **Advanced > Network > WAN**. See Troubleshooting slow Wi-Fi and mesh setup.

### Wi-Fi is slow

Move the router to a central, open place, higher than the floor, and away from metal and a microwave. Update the firmware. Connect a computer by cable to see whether the line is the problem. See the same article for more steps.

### I forgot the admin password

Only a factory reset removes the admin password. Hold the reset button for 10 seconds and run the setup again.

## Warranty and support

The router has a 2-year manufacturer's warranty from Novaro. During your return window, Kitebox handles defects directly. In the EU, the 2-year legal guarantee also applies. For help beyond this guide, contact Kitebox support with your order number. See Warranty for other brands.

## Questions customers ask

**Does the router cover my whole home?**
It is made for homes up to about 150 square meters. For a larger home, see Troubleshooting slow Wi-Fi and mesh setup.

**Which port do I use for the modem?**
The WAN port, the blue one that runs at 2.5 Gbps.

**Can I give the 2.4 GHz and 5 GHz bands different names?**
Yes. Open Advanced > Wireless and turn off Smart Connect.
