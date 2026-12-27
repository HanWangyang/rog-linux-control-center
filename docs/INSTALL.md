# Install ROG Linux Control Center

[Overview](README.en.md) · English / [简体中文](INSTALL.zh-CN.md) · [Upgrade](#upgrade) · [Uninstall](#uninstall)

**Hardware testing** · We tested lighting, matrix playlists and lid wake during development on a ROG Strix SCAR 18 **G835LW** with Ubuntu 24.04 LTS (amd64) and GNOME. Other boards are preview-only.

<a id="package" name="package"></a>

## Download and install

**[Download the 1.25.0 DEB](https://github.com/HanWangyang/rog-linux-control-center/releases/download/v1.25.0/rog-linux-control-center-1.25.0.deb)** · [Release notes](https://github.com/HanWangyang/rog-linux-control-center/releases/tag/v1.25.0)

Right-click inside the download folder, choose **Open in Terminal** and run the command below. APT installs any missing dependencies.

```bash
sudo apt install ./rog-linux-control-center-1.25.0.deb
```

<details>
<summary>Optional · Verify the download before installing</summary>

Save [SHA256SUMS](https://github.com/HanWangyang/rog-linux-control-center/releases/download/v1.25.0/SHA256SUMS) from the same release in the folder with the DEB, then run the following command.

```bash
sha256sum --check --strict --ignore-missing SHA256SUMS
```

Look for `OK` next to the DEB filename. If the check fails or the filename is missing, download the files again before installing.

</details>

<details>
<summary>How do I check my board and system architecture?</summary>

```bash
cat /sys/class/dmi/id/board_name
dpkg --print-architecture
```

The tested laptop reports `G835LW` and `amd64`. If the board is different or cannot be identified, the app does not access lighting devices or manage lid actions.

</details>

<a id="first-run" name="first-run"></a>

## First run

Open **ROG Linux Control Center** from the app menu or run `rogcc` as your desktop user. For a separate offline preview with temporary presets, run `rogcc --preview`.

1. In the normal window, choose a lighting zone and an effect. You can preview and save presets before granting access.
2. Click **Apply** and check the selected zones. **Remember lighting access for this account** is checked by default. Clear it to end access when you quit from the tray.
3. Click **Authorize & apply**. Enter your password only in Ubuntu’s authentication prompt. Installation and lighting access are separate approvals.

Remembered access lets other programs running as your account in the active local desktop session call the same limited lighting helper. The app never stores your password. To revoke access, open **Settings → Manage access → Revoke access** and authenticate. Your presets stay in place.

**Restore at login** · After applying an effect with remembered access, enable both **Start tray at login** and **Restore last effects** in **Settings → Startup**. Both are off on a fresh install.

<a id="upgrade" name="upgrade"></a>

## Upgrade

Export your settings in **Settings → Backup & restore**. Save drafts and choose **Quit Control Center** in the tray. Closing the window leaves the tray running.

Install the newer DEB directly over the existing version to keep presets, lid profiles and lighting access. Keep the previous package for rollback. For older standalone helpers and migrations, see the [packaging notes in Chinese](../packaging/README.md).

<a id="uninstall" name="uninstall"></a>

## Uninstall

Turn off **Start tray at login** and save to remove your login entry. Quit from the tray, then run the following command.

```bash
sudo apt purge rog-linux-control-center
```

This removes the app, its AppArmor profile and grants created in the app. Personal settings, presets and custom icons remain. If you installed the legacy `local-rog-lighting-access` package separately, it has its own [removal procedure](../packaging/README.md#灯控授权包).

<a id="build" name="build"></a>

## Alternative · Build from source

In a writable folder, install the build tools and clone the 1.25.0 release. You can skip the Git clone by extracting the [matching source ZIP](https://github.com/HanWangyang/rog-linux-control-center/releases/download/v1.25.0/rog-linux-control-center-1.25.0.zip) and opening the `rog-linux-control-center` folder.

```bash
sudo apt update
sudo apt install git build-essential python3.12-dev apparmor desktop-file-utils
git clone --depth 1 --branch v1.25.0 https://github.com/HanWangyang/rog-linux-control-center.git
cd rog-linux-control-center
```

Build and check the package as your regular user. Both commands run locally.

```bash
/usr/bin/python3 -IB packaging/build.py ../rog-linux-control-center.deb
/usr/bin/python3 -IB packaging/check.py ../rog-linux-control-center.deb ..
```

After the check prints `PASS`, install the package.

```bash
sudo apt install ../rog-linux-control-center.deb
```

[Open the app →](#first-run)

<a id="help" name="help"></a>

## Quick fixes

| Symptom | What to check |
| --- | --- |
| Preview only or a zone is unavailable | Launch without `--preview`. In **Settings → Device details**, check the model and detected interfaces. |
| Tray icon missing | Check that Ubuntu AppIndicators is enabled in GNOME. Run `rogcc` to reopen the window. |
| Installation refuses an existing file | Stop and check which package owns the reported path with `dpkg-query -S /path/to/file`. Avoid forcing an overwrite. |

[Report a security issue privately](../SECURITY.md) · [User guide in Chinese](GUIDE.md)
