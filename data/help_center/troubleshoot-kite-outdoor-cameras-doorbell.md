---
id: troubleshoot-kite-outdoor-cameras-doorbell
title: Troubleshooting Kite outdoor cameras and doorbell
region: all
category: product-help
type: troubleshooting
updated: 2026-11-19
status: current
---

# Troubleshooting Kite outdoor cameras and doorbell

This article covers the **Kite Cam Outdoor 2K** and the wiring and setup of the **Kite Doorbell 2K**. It is about cameras that go offline, drain the battery, give too many alerts, show a white picture at night or fail to record. For the setup codes E01 to E07 in the Kite Home app, see Kite Home devices: setup and error codes. Those codes keep their meaning. This article adds the **OD-** codes that only the outdoor devices show.

## Where to find the code

Open the **Kite Home** app, select the camera, then choose **Settings > Device info > Diagnostics**. The last 10 events are listed. A code that starts with **OD-** is specific to the outdoor camera.

| Code | Meaning | What to do |
|---|---|---|
| OD-301 | The Wi-Fi signal at the camera is weak (one bar or none) | Move the router closer, add a mesh unit, or use 2.4 GHz, which reaches farther |
| OD-302 | The camera woke, but the connection took too long | Check the router; restart it; reduce the number of Wi-Fi devices |
| OD-310 | The battery is below 20% | Charge the camera |
| OD-311 | The battery is too cold to record | The camera works from -20 to 45 degrees Celsius; bring it indoors to warm, or mount it out of the wind |
| OD-312 | The battery is too hot to charge | Move it into the shade; charge it indoors |
| OD-320 | The microSD card cannot be written | Format the card in the app, or use another card of up to 256 GB |
| OD-321 | The microSD card is full of locked clips | Delete clips; format the card |
| OD-330 | The mounting plate sensor reports the camera was moved | Check that the camera is clicked onto the plate and aim it again |
| OD-340 | An update failed | Keep the camera on a charger and try again; after 3 failures reset it |

## The camera is offline

1. Check that the camera has battery. The app shows the level; below 20% charge it.
2. Check that the Wi-Fi is on and that your internet works with another device.
3. Walk to the camera with your phone. If your phone has one bar at the camera, the camera has the same signal. See OD-301.
4. Restart the router, wait 2 minutes, and wake the camera by opening live view in the app.
5. If you changed your Wi-Fi name or password, set the camera up again.
6. Factory reset: press the reset hole next to the microSD slot with a pin for 10 seconds, until you hear "Ready to connect".

### Wi-Fi at the far end of the house

Outdoor cameras are often farther from the router than any other device. 5 GHz is faster but does not reach as far. The camera supports both bands. If the signal is weak, choose the 2.4 GHz network, and add a mesh system; see Troubleshooting slow Wi-Fi and mesh setup. A Novaro Wi-Fi Extender AX1500 or a Novaro Mesh unit near the wall that the camera is on can fix OD-301.

## The battery drains too fast

The camera is made for about 3 months on a charge with typical use. If it lasts only a few days:

- Reduce the **motion zones** to the area that matters. A road in view causes hundreds of events a day.
- Lower the sensitivity, or choose **Detection type > People**.
- Use **Settings > Power mode > Battery saver**.
- Watch live video less. Live view keeps the camera awake and uses the most power.
- Improve the Wi-Fi signal. A camera with a weak signal uses much more power.
- In cold weather expect shorter life.
- Update the firmware. See Kite Cam Outdoor 2K firmware release notes.

Check the battery graph under **Settings > Device info > Battery** to see the days when the drain was fastest.

## Too many or too few alerts

| Problem | Fix |
|---|---|
| Alerts from trees, a flag or a road | Draw up to 4 motion zones that leave these areas out |
| Alerts from every passing car | Set the detection type to People |
| Alerts at night from insects | Lower the sensitivity; clean spider webs from the lens |
| No alerts | Check that notifications are allowed for the Kite Home app in your phone, check quiet hours and check that the camera is online |
| Alerts are late | The camera wakes on motion and then connects; a weak signal adds delay |

## The picture is white or blurry at night

- Clean the lens and the infrared window around it. Spider webs and dust reflect the infrared light.
- Do not mount the camera close to a wall, a pillar or a window. They bounce the light back.
- Check **Settings > Night vision**. Choose **Auto**, not **On**.
- The night picture is black and white, and night vision reaches up to 8 m.

## Recording problems

- Format the microSD card in the app if it is new or unreadable. Formatting erases the card.
- Cards above 256 GB are not supported.
- With a **Kite Cloud** plan, clips are stored for 30 days. A plan covers one camera. See Kite Cloud billing, cancellation and refunds.
- Without a card or a plan the camera shows only live video.

## The camera moved or fell

Click the camera onto the mounting plate and pull gently to check it. If the plate is loose, use the supplied screws in a surface that can hold them. OD-330 is shown when the camera has been moved. Aim it again and save the position.

## Kite Doorbell 2K: before it ships

The **Kite Doorbell 2K** is a pre-order and ships for delivery around **January 15, 2027**. It is wired and uses your existing **12 to 24 V** doorbell wiring. It does not run on a battery. While you wait, check:

1. **Your doorbell transformer.** Look at the label on the transformer or the chime box. It should say a voltage from 12 to 24 V. If it says less, or if you have no doorbell wiring, the doorbell will not work for you; you can cancel a pre-order at any time before it ships.
2. **Wi-Fi at the door.** The doorbell works on 2.4 GHz and 5 GHz. Check the signal on your phone at the door.
3. **Storage.** The doorbell stores video in **Kite Cloud**. There is no microSD card.

The box has a mounting bracket, screws and a wiring kit. Switch off the doorbell power at the breaker before you touch the wires. If you are not comfortable, ask a qualified electrician. See Pre-orders.

## When to contact us

Contact us with your order number, the camera model, the firmware version and the latest OD- code. If the camera is within its warranty, make a warranty claim. A battery that holds under 70% of its capacity during the warranty is covered. Do not open the camera.
