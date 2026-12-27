<p align="center"><strong>English</strong>　·　<a href="README.zh-CN.md">简体中文</a></p>

<h1 align="center">
  <img src="src/rog.svg" width="72" alt="" /><br />
  ROG Linux Control Center
</h1>

<p align="center">Set RGB lighting, build AniMe Vision playlists and choose what happens when you close the lid.</p>

<p align="center">
  <a href="https://github.com/HanWangyang/rog-linux-control-center/releases/tag/v1.24.3-preview.1"><img alt="Preview 1.24.3" src="https://img.shields.io/badge/Preview-1.24.3-dc3450?style=flat" /></a>
  <a href="docs/INSTALL.md"><img alt="Board G835LW" src="https://img.shields.io/badge/Board-G835LW-6256ba?style=flat" /></a>
  <a href="docs/INSTALL.md"><img alt="Ubuntu 24.04 LTS" src="https://img.shields.io/badge/Ubuntu-24.04_LTS-d3542b?style=flat" /></a>
  <a href="docs/INSTALL.md"><img alt="Desktop GNOME" src="https://img.shields.io/badge/Desktop-GNOME-306cb4?style=flat" /></a>
  <a href="LICENSE"><img alt="License GPLv3 only" src="https://img.shields.io/badge/License-GPLv3_only-167967?style=flat" /></a>
</p>

<p align="center"><a href="https://github.com/HanWangyang/rog-linux-control-center/releases/tag/v1.24.3-preview.1"><strong>Download preview</strong></a>　·　<a href="docs/INSTALL.md"><strong>Installation</strong></a>　·　<a href="docs/INSTALL.md#first-run"><strong>First run</strong></a>　·　<a href="CHANGELOG.md"><strong>Changelog</strong></a></p>

![A moving neon wave on the keyboard and light bar, a red lid logo and LINUX on the matrix](docs/images/lighting.gif)

**Tested hardware** · ROG Strix SCAR 18 **G835LW** on Ubuntu 24.04 LTS (amd64) with GNOME. Other boards open in preview mode only. This independent community project is not affiliated with or endorsed by ASUS.

## Get started

1. [Download the 1.24.3 preview](https://github.com/HanWangyang/rog-linux-control-center/releases/tag/v1.24.3-preview.1). Under **Assets**, save the `.deb` and `SHA256SUMS` in the same folder.
2. [Verify and install the package](docs/INSTALL.md#package). Open **ROG Linux Control Center** from the app menu or run `rogcc`.
3. Select a zone in the laptop preview. Pick an effect, then click **Apply**. The first hardware change asks for permission. You can try effects and save presets before granting access.

Want a look without touching the hardware? Run `rogcc --preview` after installation. Its presets are temporary.

## Inside the app

| RGB lighting | AniMe Vision |
| :--- | :--- |
| [![Neon wave on the keyboard and light bar with a solid red lid logo](docs/images/rgb-en.png)](docs/images/rgb-en.png) | [![An 810-LED heart and a four-item playlist with individual timers](docs/images/matrix-en.png)](docs/images/matrix-en.png) |
| Set the keyboard, wraparound light bar and lid logo independently. Preview color, direction and speed. | Mix text, pixel art and clocks on 810 LEDs. Give each item its own duration and play in order or shuffle. |
| **Presets & tray** | **Power & lid** |
| [![Saving a Coding preset for only the keyboard and matrix](docs/images/preset-en.png)](docs/images/preset-en.png) | [![Light theme with separate plugged-in and battery profiles](docs/images/power-en.png)](docs/images/power-en.png) |
| Save just the keyboard and matrix in a Coding preset. Pin it to the tray to switch without changing the other lights. | Keep a task running while plugged in, and sleep on battery. Configure each profile separately. |

*Select a screenshot for the full view. The preview and screenshots use the real desktop UI with simulated device data.*

> **Closing the lid** · Keep running locks the screen and leaves the computer awake. Keep vents clear and suspend or shut down before putting it in a bag. During suspend, software animations stop. The matrix can turn off or show a firmware animation.

<details>
<summary><strong>Send a status to the lid from a script</strong></summary>

In **AniMe Matrix**, select **Live input** and apply it. From the same desktop account, show a message for 30 seconds.

```bash
python3 /opt/rog-lighting/live.py text 'Coding' --motion sand --ttl 30
```

Apply another matrix mode to stop live input. See the [command and JSON examples in Chinese](docs/LIVE.md).

</details>

## Project

[Build from source](docs/INSTALL.md#build) · [Upgrade](docs/INSTALL.md#upgrade) · [Uninstall](docs/INSTALL.md#uninstall) · [Contribute](CONTRIBUTING.md) · [Report a vulnerability privately](SECURITY.md)

Original project code is licensed under [GPL-3.0-only](LICENSE). The device illustration and pixel fonts retain their respective notices. Trademarks belong to their owners. [Copyright](docs/COPYRIGHT.md) · [Third-party credits](docs/THIRD_PARTY.md)
