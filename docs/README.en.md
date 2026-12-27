<p align="center"><a href="https://github.com/HanWangyang/rog-linux-control-center#readme">简体中文</a>　·　<strong>English</strong></p>

<h1 align="center">
  <img src="../src/rog.svg" width="68" alt="" /><br />
  ROG Linux Control Center
</h1>

<p align="center">Set RGB lighting, build AniMe Vision playlists and choose what happens when you close the lid.</p>

<p align="center">
  <a href="https://github.com/HanWangyang/rog-linux-control-center/releases/tag/v1.24.3-preview.1"><img alt="Preview 1.24.3" src="badges/preview.svg" /></a>
  <a href="INSTALL.md"><img alt="Board G835LW" src="badges/board.svg" /></a>
  <a href="INSTALL.md"><img alt="Ubuntu 24.04 LTS" src="badges/ubuntu.svg" /></a>
  <a href="INSTALL.md"><img alt="GNOME desktop" src="badges/desktop.svg" /></a>
  <a href="../LICENSE"><img alt="GPL-3.0-only" src="badges/license.svg" /></a>
</p>

<p align="center"><a href="https://github.com/HanWangyang/rog-linux-control-center/releases/download/v1.24.3-preview.1/rog-linux-control-center-1.24.3.deb"><strong>Download for Ubuntu ↓</strong></a>　·　<a href="#inside-the-app">Features</a>　·　<a href="INSTALL.md">Installation</a>　·　<a href="INSTALL.md#first-run">First run</a></p>

![Neon wave across the keyboard and light bar, with a red lid logo and LINUX on the matrix](images/lighting.gif)

**Tested hardware** · ROG Strix SCAR 18 (G835LW) · Ubuntu 24.04 LTS (amd64) · GNOME. Other boards currently open in preview mode only.

## Quick install

[Download the 1.24.3 preview DEB](https://github.com/HanWangyang/rog-linux-control-center/releases/download/v1.24.3-preview.1/rog-linux-control-center-1.24.3.deb). Right-click in the download folder, select **Open in Terminal** and run this command.

```bash
sudo apt install ./rog-linux-control-center-1.24.3.deb
```

Open **ROG Linux Control Center** from the app menu. Select a zone in the laptop preview, choose an effect and click **Apply**. The first device change asks for permission. To explore offline, run `rogcc --preview`.

## Inside the app

[RGB lighting](#rgb-lighting)　·　[AniMe Vision](#anime-vision)　·　[Presets and tray](#presets-and-tray)　·　[Power and lid](#power-and-lid)

### RGB lighting

Run a rainbow wave across the keyboard and light bar while the lid logo stays red. Pick any zone to preview changes to its color, direction and speed.

![The keyboard and wraparound light bar share a wave while the lid logo stays red](images/rgb-en.png)

**Wings · Neon**　Two bands of light meet in the middle and fan back out. Adjust the speed difference between rows to let the bottom row lead.

<p align="center"><img src="images/wings.gif" width="100%" alt="Pink and violet bands close in from both sides, then open out in cyan and blue" /></p>

**Vortex · Sunset**　Amber and violet spin around a point you choose. Move the center toward the arrow keys to shift the swirl to the right.

<p align="center"><img src="images/vortex.gif" width="100%" alt="Amber, gold and violet rotate across the keyboard" /></p>

**Stars · Ocean**　Blue and teal points fade in and out on individual keys. Sections of the light bar sparkle independently.

<p align="center"><img src="images/stars.gif" width="100%" alt="Individual keys twinkle in shades of blue and teal" /></p>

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

[Release notes and source](https://github.com/HanWangyang/rog-linux-control-center/releases/tag/v1.24.3-preview.1) · [Build](INSTALL.md#build) · [Upgrade](INSTALL.md#upgrade) · [Uninstall](INSTALL.md#uninstall) · [Contribute](../CONTRIBUTING.md) · [Report a vulnerability privately](../SECURITY.md)

ROG Linux Control Center is an independent community project with no affiliation with or endorsement from ASUS. Original project code is licensed under [GPL-3.0-only](../LICENSE). The device illustration and pixel fonts retain their own notices. Trademarks belong to their owners. [Copyright](COPYRIGHT.md) · [Third-party credits](THIRD_PARTY.md)
