# FortiGate Dynamic Firewall Control 1.0.1

## Fixes

- The window no longer stays on **Checking…** when the firewall can't be reached or rejects the request.
  The error is now shown in the connection card and as a message ("HTTP 401: Unauthorized – check the API
  token", "Connection refused", …), and the rules switch to **Unknown**.
- Requests now go straight to the firewall and ignore any system or `https_proxy` proxy setting.
- Error text that contains `<` or `&` is now shown correctly.

## New

- **About** window (main menu or F1) with three tabs: **About**, **Shortcuts** and **License**.
- MIT license, `CLAUDE.md`, and a README with the design mockups and screenshots.
- `FGT_DFC_DEBUG=1 fgt-dfc` prints a detailed error log in the terminal.

## Install

```bash
sudo apt install ./fgt-dfc_1.0.1_all.deb
```
