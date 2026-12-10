# FortiGate Dynamic Firewall Control

FortiGate Dynamic Firewall Control (`fgt-dfc`) is a desktop app for Ubuntu that switches selected
FortiGate firewall policies on and off and shows their live status. It talks to the FortiOS REST API
directly, so it replaces a PowerShell script like `dynfw.ps1` without needing PowerShell.

Save the policies you toggle often (for example a BitTorrent or DC++ inbound rule) once. After
that, opening the app shows whether each one is enabled, and one click changes it.

<p align="center">
  <img src="docs/screenshot-main.png" alt="Main window with the connection card, three saved rules with status badges and the Enable, Disable and Status buttons" width="760">
</p>
<p align="center"><em>The running app, connected to a test FortiGate.</em></p>

## Highlights

- **Live status on start**: every saved rule is checked as soon as the window opens
- **Enable, Disable, Status** for the selected rule, with a confirmation message
- **Add rules by name**, or pick them from the policy list loaded from the firewall
- **Connection settings in the app**: IP or hostname, port, API token, TLS check, timeout
- **API token in the GNOME keyring**, not in a plain text file
- **Command line** too: `fgt-dfc enable torrent`, `fgt-dfc list`, …
- Native GTK 4 / libadwaita look, light and dark, on Wayland and X11

## Requirements

- Ubuntu 26.04 (any system with Python 3.10+, GTK 4 and libadwaita 1.5+ should work)
- `python3-gi`, `gir1.2-gtk-4.0`, `gir1.2-adw-1`, `gir1.2-secret-1`, which the `.deb` installs for you
- A FortiGate with a REST API admin (see [FortiGate setup](#fortigate-setup))

## Install

Download `fgt-dfc_1.0.1_all.deb` from the [Releases](../../releases) page, then:

```bash
sudo apt install ./fgt-dfc_1.0.1_all.deb
```

Start **FortiGate Dynamic Firewall Control** from the app grid, or run `fgt-dfc` in a terminal.
To uninstall: `sudo apt remove fgt-dfc`.

## Quick start

1. On first start the **Connection** dialog opens. Enter the FortiGate IP or hostname, the HTTPS
   port and the API token, click **Test**, then **Save**.
2. Click **+** and type the exact policy name, or pick it from the list. A label such as "Torrent"
   is optional.
3. Select the rule and click **Enable**, **Disable** or **Status**.

No rules are added by default.

## Features

### Rules and status

Each saved rule shows its label, its policy name and ID, and a status badge:

| Badge | Meaning |
|---|---|
| **Enabled** / **Disabled** | Current state on the FortiGate |
| **Checking…**, **Enabling…**, **Disabling…** | A request is running |
| **Not found** | No policy with that name exists on the firewall |
| **Unknown** / **Error** | The firewall couldn't be reached or answered with an error, shown in the connection card and as a message |

**Refresh** (or F5) checks all rules again. The trash button removes a rule from the list only.
The policy on the FortiGate isn't changed.

### Connection

The connection card shows the firewall's address, whether it's online and when it was last checked.
**Edit…** opens the connection settings:

| Setting | Default | Notes |
|---|---|---|
| IP or hostname | – | `https://` is added automatically |
| HTTPS port | 443 | Use the FortiGate's admin HTTPS port (`admin-sport`) |
| API token | – | Stored in the GNOME keyring |
| Verify TLS certificate | off | Off accepts self-signed certificates, the same as `-SkipCertificateCheck` |
| Request timeout | 10 s | |

Requests always go straight to the firewall. Proxy settings are ignored.

### About

**About** in the main menu (F1) has three tabs: **About** (version, project link, credits),
**Shortcuts** and **License**.

## Keyboard shortcuts

| Key | Action |
|---|---|
| Ctrl+R / F5 | Refresh the status of all rules |
| Ctrl+N | Add a rule |
| Ctrl+E | Enable the selected rule |
| Ctrl+D | Disable the selected rule |
| Ctrl+I | Query the status of the selected rule |
| Ctrl+, | Connection settings |
| Ctrl+? | Show the shortcuts |
| F1 | About |
| Ctrl+Q | Quit |

The same list is shown in **About**, tab **Shortcuts**.

## Command line

```bash
fgt-dfc                      # open the GUI
fgt-dfc list                 # saved rules and their live status
fgt-dfc status  torrent      # by label or by policy name
fgt-dfc enable  torrent
fgt-dfc disable FILESHARE-IN-APEXDC
```

The command line uses the same connection settings, token and rules as the app. It exits with code 1
on errors, so you can use it in scripts. `man fgt-dfc` has a short reference.

## FortiGate setup

1. **System → Administrators → Create New → REST API Admin.**
2. Use an admin profile with **read/write** access to **Firewall → Policy**.
3. Add your PC's IP to **Trusted Hosts**. Requests from other addresses get *HTTP 403*.
4. Copy the generated token into the app's **Connection** dialog.

The app makes these calls:

- `GET /api/v2/cmdb/firewall/policy?format=policyid|name|status`
- `PUT /api/v2/cmdb/firewall/policy/<id>` with `{"status": "enable"}` or `{"status": "disable"}`

## Troubleshooting

| Message | What to check |
|---|---|
| `HTTP 401: Unauthorized` | The API token is wrong or expired |
| `HTTP 403: Forbidden` | Your IP isn't in the API admin's trusted hosts, or the profile lacks policy write access |
| `Cannot reach https://…: Connection refused` / timed out | Wrong address or port. If SSL-VPN uses 443, the admin GUI is often on another port, such as 8443 or 10443 |
| `TLS certificate could not be verified` | Turn off **Verify TLS certificate**, or install the FortiGate's CA |
| Rule shows **Not found** | The policy name must match exactly, including upper and lower case |

To get a detailed log in the terminal, run `FGT_DFC_DEBUG=1 fgt-dfc`.

## Files the app writes

| File | Content |
|---|---|
| `~/.config/fgt-dfc/config.json` | Address, port, TLS and timeout settings, and the saved rules |
| GNOME keyring, entry "FortiGate Dynamic Firewall Control API token" | The API token |

If no keyring is available, the token is saved in `config.json` instead (mode 0600) and the app
tells you.

## Design mockups

The UI was designed as a mockup first and built after approval. These are the original mockups.
The finished app follows them closely.

| Main window | Connection settings | Add rule |
|---|---|---|
| <img src="docs/mockup-main.png" alt="Mockup of the main window" width="400"> | <img src="docs/mockup-settings.png" alt="Mockup of the connection settings dialog" width="240"> | <img src="docs/mockup-addrule.png" alt="Mockup of the add rule dialog" width="240"> |

And the finished dialogs:

| Add rule | Connection | About | Error, dark style |
|---|---|---|---|
| <img src="docs/screenshot-addrule.png" alt="Add rule dialog" width="240"> | <img src="docs/screenshot-settings.png" alt="Connection dialog" width="240"> | <img src="docs/screenshot-about.png" alt="About window" width="240"> | <img src="docs/screenshot-error-dark.png" alt="Main window in dark style showing an HTTP 401 error" width="240"> |

## Run from source

```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-secret-1
python3 -m fgt_dfc
```

## Build the .deb

```bash
./packaging/build-deb.sh      # -> dist/fgt-dfc_1.0.1_all.deb
```

Building only needs `dpkg-deb`, which Ubuntu already includes. The version comes from `__version__`
in `fgt_dfc/__init__.py`.

## Project layout

```
fgt_dfc/__init__.py        version, names, About texts, license text
fgt_dfc/api.py             FortiOS REST API client (standard library only)
fgt_dfc/config.py          config file and GNOME keyring
fgt_dfc/cli.py             command line; starts the GUI when run without arguments
fgt_dfc/ui.py              GTK 4 / libadwaita interface
fgt_dfc/icons/             app icon and symbolic icon (SVG)
data/                      launcher, .desktop entry, AppStream metainfo, man page
packaging/build-deb.sh     assembles the .deb
docs/                      mockups and screenshots used in this README
RELEASE_NOTES.md           notes for the latest release
CLAUDE.md                  how the project was made and tested with Claude, and notes for working on it
```

## License

Released under the [MIT License](LICENSE).

## About

FortiGate Dynamic Firewall Control was created and tested with the help of
[Claude](https://claude.ai), an AI assistant made by Anthropic. See [CLAUDE.md](CLAUDE.md) for what
was generated and how it was tested.

FortiGate and FortiOS are trademarks of Fortinet, Inc. This project isn't affiliated with or endorsed
by Fortinet.
