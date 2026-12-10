# CLAUDE.md

This project was created and tested with the help of Claude (claude.ai), an AI
assistant made by Anthropic.

## What Claude did

- Turned the PowerShell script `dynfw.ps1` into a GTK 4 / libadwaita app that calls the FortiOS REST API
  directly. PowerShell is no longer needed.
- Designed the user interface together with the project owner. Claude built a mockup of the main window
  and the Connection and Add rule dialogs first (`docs/mockup-*.png`), and started the app only after the
  owner approved it.
- Wrote the application code, the command line, the app icon, the desktop entry, the AppStream metainfo,
  the man page, the Debian packaging and the documentation (`README.md`, `RELEASE_NOTES.md`, this file).
- Fixed the "stuck on Checking…" bug in 1.0.1 after the project owner reported it with a screenshot.

## How it was tested

- There is no automated test suite in this repository yet.
- A mock FortiGate was used: a small Python HTTPS server with a self-signed certificate that answers
  `GET` and `PUT` on `/api/v2/cmdb/firewall/policy` and requires a Bearer token. Tested against it:
  - the command line: `list`, `status`, `enable`, `disable`, labels and policy names, policies that don't
    exist, and the exit codes;
  - the GUI under a virtual X display (Xvfb) on Ubuntu 24.04 with GTK 4.14 and libadwaita 1.5, through a
    script that clicked through the app and took screenshots: start-up refresh, Enable, the
    Add rule dialog with the policy list from the firewall, the Connection dialog, the About tabs, light and
    dark style;
  - error handling: a wrong token (HTTP 401) and a closed port (connection refused) are shown in the
    connection card and as a message, and the rules switch to **Unknown**.
- Storing the token was tested with a real `gnome-keyring-daemon` in a D-Bus session. The token was stored
  and read back, and it didn't appear in `config.json`.
- The `.deb` was built with `packaging/build-deb.sh`, installed and removed with `apt` in the sandbox, and
  the installed `fgt-dfc` command was run.
- **Not tested by Claude:** a real FortiGate, Ubuntu 26.04, a Wayland session, and the 1.0.1 fix
  against the owner's firewall. The screenshots in `docs/screenshot-*.png` come from the sandbox (Xvfb, no
  Yaru theme), so the app looks slightly different on a real Ubuntu desktop.

## Notes for working on this code with Claude

- `fgt_dfc/api.py` and `fgt_dfc/config.py` have no GTK imports, apart from libsecret loaded lazily in
  `config.py`. Put logic there and keep `fgt_dfc/ui.py` thin, so the logic can be tried without a display.
- All network calls in the GUI go through `run_async()` in `ui.py`. It runs the call in a thread and
  hands the result or the exception to the main loop with `GLib.idle_add(_deliver, callback, value)`.
  Never capture `e` from `except ... as e` in a lambda that runs later. Python deletes that name when
  the `except` block ends, and that is what caused the 1.0.1 bug.
- Every operation that calls `_begin()` must call `_end()` on success **and** on failure, or the buttons
  stay disabled.
- `ActionRow` titles and subtitles and `Adw.Toast` titles are Pango markup. Escape text from the firewall
  or from errors with `GLib.markup_escape_text`.
- The version is defined once, in `__version__` in `fgt_dfc/__init__.py`. When you bump it, also update the
  release line in `data/io.github.fgtdfc.FgtDfc.metainfo.xml`, the install and build lines in `README.md`,
  the man page header and the heading in `RELEASE_NOTES.md`.
- Keyboard shortcuts are defined once, in `SHORTCUTS` in `fgt_dfc/ui.py`. The accelerators and the
  Shortcuts tab of the About window both read it. When you change it, update the table in `README.md` too.
- The About texts (project link, copyright, credits) and the license text are in `fgt_dfc/__init__.py`.
  `LICENSE` must stay identical to `LICENSE_TEXT`.
- The app ID `io.github.fgtdfc.FgtDfc` names the `.desktop` file, the icons and the keyring schema. On
  Wayland, the window is matched to its desktop file by this ID, so don't rename one without the others.
- No rules ship by default. Keep it that way; `FILESHARE-IN-TORRENT` and `FILESHARE-IN-APEXDC` are only
  examples in the docs.
- For UI changes, show the owner a mockup first and build only after approval.
- Don't commit `dist/` or `__pycache__/`. `.gitignore` covers them.

Licensed under the MIT license (see `LICENSE`).
