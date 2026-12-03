# Stadiacast Tray

A Windows tray app for [Stadiacast](https://github.com/jkfran/stadiacast), which lets Stadia controllers play over Wi-Fi on your own PC. Unofficial.

![Mockup of the tray menu and controllers panel on a Windows desktop](docs/images/hero.png)

- Starts and stops Stadiacast in the background
- Shows connected controllers, battery level and live button presses
- Tests rumble, and notifies on connect, disconnect and low battery
- Remembers a name and color for each controller. You pick the color; it isn't detected.

## What you need

- Windows 10 or 11
- [Python 3.11 or newer](https://www.python.org/downloads/windows/), with the default options (tcl/tk is included). No other Python packages are needed.
- A Stadia controller still on its **Wi-Fi firmware**. If it was switched to Bluetooth mode, see [Stadiacast's requirements](https://github.com/jkfran/stadiacast#requirements). This app doesn't flash controllers.
- A 2.4 GHz or 5 GHz Wi-Fi network with **WPA2**, not WPA3

## Install

1. **Install the gamepad driver:** [ViGEmBus 1.22.0](https://github.com/nefarius/ViGEmBus/releases), or run `winget install ViGEm.ViGEmBus`.
2. **Get Stadiacast:** download the Windows zip from [its releases](https://github.com/jkfran/stadiacast/releases) and extract it somewhere permanent, such as `C:\Stadiacast`.
3. **Get this app:** choose **Code > Download ZIP** on this page, extract it, and double-click **Install.cmd**. It installs for your user only, needs no admin rights, and adds a Start menu shortcut.
4. **Fill in Settings:** right-click the tray icon (it may be under the **^** arrow) and choose **Settings**.

   | Setting | What to enter |
   |---|---|
   | Stadiacast program | `stadiacast.exe` from step 2 |
   | This PC's IP | This PC's address, such as `192.168.1.10`. Reserve it in your router so it doesn't change. |
   | Controller network | Can be empty if the box above is filled in. Otherwise, one address, a CIDR (`192.168.50.0/24`) or a wildcard (`192.168.50.*`). It only finds the right network adapter and is not an allowlist. |
   | Upstream DNS | Your router, such as `192.168.1.1`. Required for the DNS setup below. |
   | Log folder | Any folder you can write to |

5. Choose **Save**, then **Start Stadiacast** from the tray menu.

## Set up the network

1. **Point DNS at this PC.** The controllers must use this PC as their DNS server. Use a separate Wi-Fi network for them and set its DHCP DNS server to this PC's IP. Don't do this for your whole LAN, because it would break Google services on your other devices.
2. **Allow it through Windows Firewall.** Allow inbound UDP 53 and 123, TCP 443, and UDP from 40000 up, two ports per controller (40000-40007 for four). Allow only your controllers' network.
3. **Route between the networks,** if they're separate. Your router must let the controller network reach this PC.
4. **Put the controller on the Wi-Fi network** with `stadiacast-provision`, included with Stadiacast:

   ```powershell
   .\stadiacast-provision.exe scan
   .\stadiacast-provision.exe provision --address <ADDR> --ssid <your Wi-Fi name>
   ```

5. **Turn it on.** Hold the Stadia button for about a second, until the first vibration. Two short rumbles and a steady light mean it's connected.

More detail: [Stadiacast's setup guide](https://github.com/jkfran/stadiacast/blob/main/docs/setup.md).

## More than one controller

Several controllers can connect at once with the same settings. There is no per-controller IP to enter: each one is found when it connects and becomes its own player. Names and colors are saved by serial number. Xbox 360 style (XInput) games usually support up to four.

## Screenshots

These show the app with simulated controllers.

| Controllers | Pick a color |
|---|---|
| ![Controllers panel](docs/images/panel.png) | ![Color picker](docs/images/picker.png) |

| Settings | Waiting for a controller |
|---|---|
| ![Settings window](docs/images/settings.png) | ![Empty panel](docs/images/empty.png) |

## Troubleshooting

- **"Another program is using a port Stadiacast needs":** close anything else using ports 53, 80, 443 or 8008.
- **Time server doesn't start:** Windows Time may hold UDP 123. Run `Stop-Service w32time` in an administrator PowerShell. It starts again at the next boot.
- **The light stays blinking:** check that the controller's DNS server is this PC, and check the firewall rules.
- **Steady light but no rumble:** check UDP 40000 and up in the firewall.

## Update or uninstall

To update, quit the app, download the new ZIP and run **Install.cmd** again. To uninstall, quit the app and run **Uninstall.cmd** in `%LOCALAPPDATA%\Programs\StadiacastTray`. Settings stay in `%APPDATA%\StadiacastTray`.

## Security

Stadiacast listens on your network without a password, so use it only on a network you trust. This app talks to it only on your own PC.

## Status

Windows only so far. One physical controller has been tested; two have been tested only with simulated controllers. macOS and Linux need a tray class like `stadiacast_tray/tray_win.py`.

Run the tests with `python tests/test_core.py`.

## License and credits

[MIT](LICENSE). Controller artwork is from [steb-git/stadiacon-inputoverlay](https://github.com/steb-git/stadiacon-inputoverlay), [CC0](stadiacast_tray/assets/LICENSE-artwork.txt). Stadiacast is a separate project and isn't included. Not affiliated with Google; Stadia is a trademark of Google LLC.
