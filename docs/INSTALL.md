# Install ROG Linux Control Center

[Overview](../README.md) · English / [简体中文](INSTALL.zh-CN.md) · [Upgrade](#upgrade) · [Uninstall](#uninstall)

**Tested on** ROG Strix SCAR 18 **G835LW** with Ubuntu 24.04 LTS (amd64) and GNOME.

Check the board name and architecture in a terminal.

```bash
cat /sys/class/dmi/id/board_name
dpkg --print-architecture
```

Expect `G835LW` and `amd64`. If the board is different or cannot be identified, the app opens in preview mode with no hardware access or lid control.

<a id="package" name="package"></a>

## Download and install

Open the [1.24.3 preview release](https://github.com/HanWangyang/rog-linux-control-center/releases/tag/v1.24.3-preview.1). Under **Assets**, download these two files into the same empty folder.

- `rog-linux-control-center-1.24.3.deb` · Desktop package
- `SHA256SUMS` · Checksum list

The ZIP is optional. If the release is unavailable, [build from source](#build).

Check the repository name and release version first. Then open a terminal in the download folder and verify the file integrity.

```bash
sha256sum --check --strict --ignore-missing SHA256SUMS
```

Continue only if the **DEB** is listed as `OK`. APT also installs missing runtime dependencies.

```bash
sudo apt install ./rog-linux-control-center-1.24.3.deb
```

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

Start in a writable folder. Install the build tools, then clone the public repository.

```bash
sudo apt update
sudo apt install git build-essential python3.12-dev apparmor desktop-file-utils
git clone https://github.com/HanWangyang/rog-linux-control-center.git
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
