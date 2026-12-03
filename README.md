# Stadiacast Tray

A Windows tray app for [Stadiacast](https://github.com/jkfran/stadiacast) by [@jkfran](https://github.com/jkfran), which lets Stadia controllers play over Wi-Fi on your own PC. Controller artwork by [@steb-git](https://github.com/steb-git/stadiacon-inputoverlay). Unofficial.

![Mockup of the tray menu and controllers panel on a Windows desktop](docs/images/hero.png)

- Starts and stops Stadiacast in the background
- Shows connected controllers, battery level and live button presses
- Adds new controllers: finds them over Bluetooth and sends them your Wi-Fi details
- Tests rumble, and notifies on connect, disconnect and low battery
- Remembers a name and color for each controller. You pick the color; it isn't detected.

## Thank you

This app exists because of two other projects:

- **[Stadiacast](https://github.com/jkfran/stadiacast)** by **[Francisco Jiménez Cabrera (@jkfran)](https://github.com/jkfran)** and [its contributors](https://github.com/jkfran/stadiacast/graphs/contributors). Stadiacast does the real work: it's what brings the controller's Wi-Fi mode back. This app is only a front end for it.
- **[stadiacon-inputoverlay](https://github.com/steb-git/stadiacon-inputoverlay)** by **[Staven Geoff Kho (@steb-git)](https://github.com/steb-git)**. All the controller artwork in this app comes from it, shared with everyone under CC0.

If you enjoy this app, please star their projects too. Neither author is affiliated with this app.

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
   | Stadiacast program | Filled in automatically if you used `C:\Stadiacast`. Otherwise, `stadiacast.exe` from step 2. |
   | This PC's IP | This PC's address, such as `192.168.1.10`. Reserve it in your router so it doesn't change. |
   | Controller network | Can be empty if the box above is filled in. Otherwise, one address, a CIDR (`192.168.50.0/24`) or a wildcard (`192.168.50.*`). It only finds the right network adapter and is not an allowlist. |
   | Upstream DNS | Your router, such as `192.168.1.1`. Required for the DNS setup below. |
   | Log folder | Any folder you can write to |

5. Choose **Save**, then **Start Stadiacast** from the tray menu.

## Set up the network

1. **Point DNS at this PC.** The controllers must use this PC as their DNS server. Use a separate Wi-Fi network for them and set its DHCP DNS server to this PC's IP. Don't do this for your whole LAN, because it would break Google services on your other devices.
2. **Allow it through Windows Firewall.** Right-click **Start**, choose **Terminal (Admin)**, and go to the extracted folder that contains `setup-firewall.ps1` (adjust the path to match yours):

   ```powershell
   cd "$HOME\Downloads\stadiacast-tray-main"
   ```

   Then run the script with your controllers' network in place of `192.168.50.0/24`:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\setup-firewall.ps1 -Network 192.168.50.0/24
   ```

   [The script](setup-firewall.ps1) explains each step. It opens the ports for four controllers, to that network only. For more, add `-Controllers 8`. Running it again replaces its earlier rules. To undo it:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\setup-firewall.ps1 -Remove
   ```
3. **Route between the networks,** if they're separate. Your router must let the controller network reach this PC.
4. **Add the controller.** Choose **Add controller** from the tray menu and follow the steps: put it in setup mode, scan, enter the Wi-Fi details, then pick its color and name. This needs Bluetooth on this PC. The Wi-Fi password isn't saved.

   The same thing from a terminal, in Stadiacast's folder: `.\stadiacast-provision.exe scan`, then `.\stadiacast-provision.exe provision --address <ADDR> --ssid <your Wi-Fi name>`.
5. **Next time,** turn it on by holding the Stadia button for about a second, until the first vibration. Two short rumbles and a steady light mean it's connected.
More detail: [Stadiacast's setup guide](https://github.com/jkfran/stadiacast/blob/main/docs/setup.md).

## More than one controller

Several controllers can connect at once with the same settings. There is no per-controller IP to enter: each one is found when it connects and becomes its own player. Names and colors are saved by serial number. Xbox 360 style (XInput) games usually support up to four.

## Screenshots

These show the app with simulated controllers.

| Controllers | Pick a color |
|---|---|
| ![Controllers panel](docs/images/panel.png) | ![Color picker](docs/images/picker.png) |

| Add controller, settings | Color, waiting for a controller |
|---|---|
| ![Add controller: setup mode](docs/images/add-scan.png) | ![Add controller: color](docs/images/add-color.png) |
| ![Settings window](docs/images/settings.png) | ![Empty panel](docs/images/empty.png) |

## Troubleshooting

- **"Another program is using a port Stadiacast needs":** close anything else using ports 53, 80, 443 or 8008.
- **Time server doesn't start:** Windows Time may hold UDP 123. Run `Stop-Service w32time` in an administrator PowerShell. It starts again at the next boot.
- **The light stays blinking:** check that the controller's DNS server is this PC, and check the firewall rules. If you ever chose **Cancel** on a Windows Firewall prompt for Stadiacast, delete the block rule it created: block rules override the script.
- **Steady light but no rumble:** check UDP 40000 and up in the firewall.

## Update or uninstall

To update, quit the app, download the new ZIP and run **Install.cmd** again. To uninstall, remove the firewall rules as shown above, quit the app and run **Uninstall.cmd** in `%LOCALAPPDATA%\Programs\StadiacastTray`. Settings stay in `%APPDATA%\StadiacastTray`.

## Security

Stadiacast listens on your network without a password, so use it only on a network you trust. This app talks to it only on your own PC.

## Status

Windows only so far. Add controller has been tested only with a simulated controller. One physical controller has been tested; two have been tested only with simulated controllers. macOS and Linux need a tray class like `stadiacast_tray/tray_win.py`.

Run the tests with `python tests/test_core.py`.

## License

This app is [MIT](LICENSE) licensed. The controller artwork by @steb-git is [CC0](stadiacast_tray/assets/LICENSE-artwork.txt). Stadiacast by @jkfran is a separate MIT-licensed project and isn't included here; see [its notices](https://github.com/jkfran/stadiacast/blob/main/NOTICE). Not affiliated with Google; Stadia is a trademark of Google LLC.
