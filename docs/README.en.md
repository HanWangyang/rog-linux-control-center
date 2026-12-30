<p align="center"><a href="https://github.com/HanWangyang/rog-linux-control-center#readme">简体中文</a>　·　<strong>English</strong></p>

<h1 align="center">
  <img src="../src/rog.svg" width="68" alt="" /><br />
  ROG Linux Control Center
</h1>

<p align="center">Set RGB lighting, build AniMe Vision playlists and choose what happens when you close the lid.</p>

<p align="center">
  <a href="https://github.com/HanWangyang/rog-linux-control-center/releases/tag/v1.25.0"><img alt="Release 1.25.0" src="badges/release.svg" /></a>
  <a href="INSTALL.md"><img alt="Board G835LW" src="badges/board.svg" /></a>
  <a href="INSTALL.md"><img alt="Ubuntu 24.04 LTS" src="badges/ubuntu.svg" /></a>
  <a href="INSTALL.md"><img alt="GNOME desktop" src="badges/desktop.svg" /></a>
  <a href="../LICENSE"><img alt="GPL-3.0-only" src="badges/license.svg" /></a>
</p>

<p align="center"><a href="https://github.com/HanWangyang/rog-linux-control-center/releases/download/v1.25.0/rog-linux-control-center-1.25.0.deb"><strong>Download for Ubuntu ↓</strong></a>　·　<a href="#inside-the-app">Features</a>　·　<a href="INSTALL.md">Installation</a>　·　<a href="INSTALL.md#first-run">First run</a></p>

![Neon wave across the keyboard and light bar, with a red lid logo and LINUX on the matrix](images/lighting.gif)

**Supported hardware** · ROG Strix SCAR 18 (G835LW) · Ubuntu 24.04 LTS (amd64) · GNOME. Other boards open in preview mode only.

## Quick install

[Download the 1.25.0 DEB](https://github.com/HanWangyang/rog-linux-control-center/releases/download/v1.25.0/rog-linux-control-center-1.25.0.deb). Right-click in the download folder, select **Open in Terminal** and run this command.

```bash
sudo apt install ./rog-linux-control-center-1.25.0.deb
```

Open **ROG Linux Control Center** from the app menu. Select a zone in the laptop preview, choose an effect and click **Apply**. The first device change asks for permission. To explore offline, run `rogcc --preview`.

## Inside the app

[RGB lighting](#rgb-lighting)　·　[AniMe Vision](#anime-vision)　·　[Presets and tray](#presets-and-tray)　·　[Power and lid](#power-and-lid)

### RGB lighting

Run a rainbow wave across the keyboard and light bar while the lid logo stays red. Pick any zone to preview changes to its color, direction and speed.

![The keyboard and wraparound light bar share a wave while the lid logo stays red](images/rgb-en.png)

**Lighting demos**　Each title pairs an effect with a palette. The left view shows the keyboard and wraparound light bar. The right shows the lid logo and matrix.

**Wings · Neon**　Two beams meet in the middle and sweep back out along the light bar. Increase the speed difference between rows to let the bottom row lead.

![Violet bands close in and blue bands open out around a gamepad on the lid](images/wings.gif)

**Vortex · Sunset**　Amber and violet spin around the center of the keyboard. Move the center toward the arrow keys to shift the swirl to the right.

![Warm colors spiral around the keyboard and light bar with a lightning bolt on the lid](images/vortex.gif)

**Stars · Ocean**　Keys and sections of the light bar twinkle independently. The lid logo pulses softly in blue.

![Blue and teal points of light twinkle around the entire deck beside a crescent moon on the lid](images/stars.gif)

**Aurora · Lime**　A green band rises and falls as it crosses the keys. A music note stays lit on the lid.

![Green light rolls over the keyboard, wraparound light bar and lid logo beside a music note](images/aurora.gif)

**Ripple · Rainbow**　Place the origin near the upper left of the keyboard and watch each ring of color reach the edges.

![Concentric waves spread from the upper left to the light bar beside a smiling face on the lid](images/ripple.gif)

**Comet · Mono**　A red streak races from left to right, leaving a fading trail along the light bar.

![Red light streaks across the keys and light bar with a car on the lid](images/comet.gif)

<details>
<summary><strong>More effects · Sweep, Cycle and Breathing</strong></summary>

**Sweep · Ocean**　Two blue bands sweep diagonally from the upper left to the lower right.

![Diagonal blue beams cross the keyboard and light bar beside LINUX on the lid](images/sweep.gif)

**Cycle · Rainbow**　The keyboard, bar and logo change color together while a white heart stays on the lid.

![All RGB zones cycle through the same colors beside a white heart](images/cycle.gif)

**Breathing · Mono**　Choose a warm amber and let all three RGB zones fade in and out together.

![Amber light breathes across the keyboard, light bar and logo beside a coffee cup](images/breath.gif)

</details>

### AniMe Vision

Display a meeting status, pixel art or a live clock on 810 LEDs. Choose a heart and the falling sand effect to build the picture one row at a time.

![The lid and expanded matrix show the same heart forming from falling pixels](images/matrix-sand.gif)

Give each item its own duration. Drag to reorder, then loop the list or switch to shuffle.

![A playlist of text, a heart, a clock and animated text with individual durations](images/matrix-en.png)

<details>
<summary>Send a 30-second status to the lid from a script</summary>

In **AniMe Matrix**, select **Live input** and apply it. Run this command from the same desktop account.

```bash
python3 /opt/rog-lighting/live.py text 'Coding' --motion sand --ttl 30
```

Apply another matrix mode to stop live input. See the [command and JSON examples in Chinese](LIVE.md).

</details>

### Presets and tray

Pair Aurora with a music note, or Stars with a crescent moon. Save both combinations and pin them to the tray for quick switching.

![Two example presets pair a lime aurora with a music note and blue stars with a crescent moon](images/presets.gif)

Save just the zones you want to change. This Coding preset updates the keyboard and matrix while leaving the light bar and lid logo alone.

![The Coding preset includes only the keyboard and matrix and is pinned to the tray](images/preset-en.png)

### Power and lid

Choose separate actions for AC and battery. For example, closing the lid while plugged in can lock the screen, keep tasks running and flash “Zzz…” on the lid. On battery, closing the lid can suspend the laptop instead.

![Light mode showing independent plugged-in and battery profiles](images/power-en.png)

> Keep vents clear while the laptop is running. Suspend or shut down before putting it in a bag. Software animations pause during suspend. The matrix can turn off or show a firmware animation.

*The animations and screenshots show the actual desktop interface with simulated device data.*

## Project

<a href="https://github.com/HanWangyang"><img src="https://avatars.githubusercontent.com/u/28434250?v=4" width="40" height="40" align="middle" alt="" />　<strong>HanWangyang</strong></a> · Author and maintainer

[Release notes](https://github.com/HanWangyang/rog-linux-control-center/releases/tag/v1.25.0) · [Source ZIP](https://github.com/HanWangyang/rog-linux-control-center/releases/download/v1.25.0/rog-linux-control-center-1.25.0.zip) · [Build](INSTALL.md#build) · [Upgrade](INSTALL.md#upgrade) · [Uninstall](INSTALL.md#uninstall) · [Contribute](../CONTRIBUTING.md) · [Report a vulnerability privately](../SECURITY.md)

ROG Linux Control Center is an independent community project with no affiliation with or endorsement from ASUS. Original project code is licensed under [GPL-3.0-only](../LICENSE). The device illustration and pixel fonts retain their own notices. Trademarks belong to their owners. [Copyright](COPYRIGHT.md) · [Third-party credits](THIRD_PARTY.md)
