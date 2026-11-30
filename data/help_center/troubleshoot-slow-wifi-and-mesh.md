---
id: troubleshoot-slow-wifi-and-mesh
title: Troubleshooting slow Wi-Fi and mesh setup
region: all
category: product-help
type: troubleshooting
updated: 2026-11-19
status: current
---

# Troubleshooting slow Wi-Fi and mesh setup

This article helps when Wi-Fi is slow, drops out in some rooms, or when you set up a **Novaro Mesh 2-pack**, a **Novaro Mesh 3-pack** or a **Novaro Wi-Fi Extender AX1500**. It also helps with the Novaro AX3000, AX1800 and AX5400 routers and the Novaro 5-port Gigabit Switch. Novaro is a third-party brand. The setup of the Novaro AX3000 is in Novaro AX3000 Router quick-start guide, and the 2.4 GHz and 5 GHz basics for Kite smart home devices are in Wi-Fi basics for smart home devices (2.4 GHz and 5 GHz).

## Find out where the problem is

1. **Test by cable.** Connect a computer to a LAN port of the router with an Ethernet cable and run a speed test. If the cable is slow too, the problem is the internet line or the modem, not Wi-Fi.
2. **Test close to the router.** Stand next to the router and test over Wi-Fi. If it is fast there and slow in another room, the problem is range.
3. **Test another device.** If only one device is slow, the problem is that device.
4. **Restart in order.** Unplug the modem and the router for 30 seconds. Plug in the modem, wait 2 minutes, then plug in the router.

## Status codes in the router

Open the admin page of the router (on the AX3000 it is 192.168.8.1) and choose **Home > Status**. A message shows a code that starts with **NW-**.

| Code | Meaning | What to do |
|---|---|---|
| NW-101 | No link on the WAN port | Check the cable between the modem and the WAN port; restart the modem |
| NW-102 | Link is up, but names cannot be resolved (DNS) | Restart the router; enter your provider's DNS under **Advanced > Network** |
| NW-201 | A mesh unit lost its link to the main unit | Move the unit closer; see "Mesh placement" |
| NW-202 | A mesh unit has a weak link | Move it about halfway between the main unit and the dead zone |
| NW-210 | The extender did not pair within 2 minutes | Press the WPS button on the router first, then on the extender, within 2 minutes |
| NW-301 | The Wi-Fi channel is crowded | Choose another channel under **Advanced > Wireless**, or set it to Auto |

## Slow Wi-Fi at home

### Router position

- Put the router in a central, open place, up to a shelf's height from the floor. A router on the floor, in a cabinet or behind a TV loses range.
- Keep it away from metal, mirrors, large water tanks and a microwave.
- Walls of concrete, brick and metal block Wi-Fi more than wood.

### Bands

- **5 GHz** is faster and has a shorter range.
- **2.4 GHz** has a longer range, goes through walls better and is slower and more crowded.

Use 5 GHz in the same room or one wall away, and 2.4 GHz at a distance. If you use separate names for the two bands (on the AX3000: **Advanced > Wireless**, turn off Smart Connect), you choose the band yourself. Smart home devices such as the Kite Plug, Kite Bulb Color and Kite Strip Light need the 2.4 GHz band during setup. A Kite Cam works on both.

### Crowding and channels

Many networks in an apartment building share the same channels, and this slows all of them. Leave the channel on **Auto**, or choose the channel that the router suggests under **Advanced > Wireless**. Restart the router after a change.

### Too many devices

Each device takes some of the capacity. Disconnect devices that you do not use. A camera that uploads video all day uses a large share of the upload speed. Reserve addresses for important devices under **Advanced > Network > Reserved addresses**.

### Old devices

An old device on Wi-Fi can slow the others on the same band. If one device is slow, move it to the other band. Update the router firmware; see Novaro AX3000 firmware release notes.

### Wired parts

Use cables for TVs and computers that stay in one place. The AX3000's LAN ports run at up to 1 Gbps, and the WAN port runs at up to 2.5 Gbps. A **Novaro 5-port Gigabit Switch** adds ports at up to 1 Gbps. A damaged Ethernet cable can limit the speed to 100 Mbps; try another cable.

## Which Novaro product for which home

| Product | Coverage and speed | Best for |
|---|---|---|
| Novaro AX3000 Router | Dual band, up to 3000 Mbps combined, homes up to about 150 square meters | A single router |
| Novaro Mesh 2-pack | Wi-Fi 6, tri-band, up to about 330 square meters, 2 x 1 GbE per unit | A two-floor house |
| Novaro Mesh 3-pack | Wi-Fi 6, tri-band, up to about 500 square meters, 2 x 1 GbE per unit | A large house |
| Novaro Wi-Fi Extender AX1500 | Wi-Fi 6, dual band, up to 1500 Mbps combined, 1 x 1 GbE | One dead zone |

A single mesh unit can join the 2-pack or the 3-pack system, but Kitebox sells units only in 2- and 3-packs.

## Mesh setup

1. **Place the main unit** near your modem, and connect its WAN port to the modem with the supplied Ethernet cable. Power it on and wait until the light is solid white.
2. **Open the admin page** and run the setup wizard to set the network name and password.
3. **Place the other units** about halfway between the main unit and the dead zone. Do not put them in the dead zone itself, because they need a good link to the main unit.
4. **Power on each unit.** The light flashes while it joins and turns solid when it finds the main unit.
5. **Check the light of each unit.**

| Mesh unit light | Meaning |
|---|---|
| Pulsing white | Starting |
| Flashing white | Looking for the main unit |
| Solid blue | Good link |
| Solid amber | Weak link; move the unit closer (NW-202) |
| Solid red | No link (NW-201) |

### Mesh placement

- One floor above or below the main unit is fine if the units are not at the far ends.
- A unit behind a metal door or a big appliance has a weaker link.
- When the link is amber, move the unit 3 to 5 m closer and wait a minute.
- You can connect a unit to the main unit with an Ethernet cable. This gives the best speed. Use one of the two 1 GbE ports.
- Phones and laptops move between units by themselves. A device that stays on a far unit can be helped by turning Wi-Fi off and on.

## Extender setup

1. Plug the extender into an outlet **halfway** between the router and the weak area.
2. Press the **WPS button** on the router, then the WPS button on the extender within 2 minutes (NW-210 if you wait longer).
3. Wait for the light to turn solid blue.
4. Move it if the light is amber.

An extender repeats the signal and can halve the speed in the area it covers. If you can, use a mesh unit with a cable link.

## Kite smart home devices on the new network

If you change the router or the Wi-Fi name or password, your Kite Home devices lose their connection, and you must reset each one and set it up again. See Kite Home devices: setup and error codes. A Kite Cam Outdoor 2K far from the router can show OD-301; see Troubleshooting Kite outdoor cameras and doorbell.

## Warranty

Novaro products have a 2-year manufacturer's warranty, and the switch has 3 years. During your return window, Kitebox handles defects directly. See Warranty for other brands.
