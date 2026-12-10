#!/bin/sh
# Builds dist/fgt-dfc_<version>_all.deb  (needs only dpkg-deb)
set -eu
cd "$(dirname "$0")/.."
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' fgt_dfc/__init__.py)
PKG=fgt-dfc
ROOT=$(mktemp -d)
trap 'rm -rf "$ROOT"' EXIT

install -d "$ROOT/DEBIAN" "$ROOT/usr/bin" "$ROOT/usr/lib/$PKG/fgt_dfc/icons" \
  "$ROOT/usr/share/applications" "$ROOT/usr/share/metainfo" \
  "$ROOT/usr/share/icons/hicolor/scalable/apps" "$ROOT/usr/share/icons/hicolor/symbolic/apps" \
  "$ROOT/usr/share/man/man1" "$ROOT/usr/share/doc/$PKG"

install -m 0644 fgt_dfc/*.py "$ROOT/usr/lib/$PKG/fgt_dfc/"
install -m 0644 fgt_dfc/icons/*.svg "$ROOT/usr/lib/$PKG/fgt_dfc/icons/"
install -m 0755 data/fgt-dfc "$ROOT/usr/bin/fgt-dfc"
install -m 0644 data/io.github.fgtdfc.FgtDfc.desktop "$ROOT/usr/share/applications/"
install -m 0644 data/io.github.fgtdfc.FgtDfc.metainfo.xml "$ROOT/usr/share/metainfo/"
install -m 0644 fgt_dfc/icons/io.github.fgtdfc.FgtDfc.svg "$ROOT/usr/share/icons/hicolor/scalable/apps/"
install -m 0644 fgt_dfc/icons/io.github.fgtdfc.FgtDfc-symbolic.svg "$ROOT/usr/share/icons/hicolor/symbolic/apps/"
gzip -9n -c data/fgt-dfc.1 > "$ROOT/usr/share/man/man1/fgt-dfc.1.gz"
install -m 0644 README.md RELEASE_NOTES.md "$ROOT/usr/share/doc/$PKG/"
install -m 0644 LICENSE "$ROOT/usr/share/doc/$PKG/copyright"

SIZE=$(du -sk "$ROOT/usr" | cut -f1)
cat > "$ROOT/DEBIAN/control" <<CTRL
Package: $PKG
Version: $VERSION
Section: net
Priority: optional
Architecture: all
Installed-Size: $SIZE
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1 (>= 1.5), gir1.2-secret-1, librsvg2-common
Recommends: gnome-keyring
Maintainer: xenowood <xenowood@users.noreply.github.com>
Homepage: https://github.com/xenowood/fgt-dfc
Description: FortiGate Dynamic Firewall Control (MIT)
 GTK4/libadwaita desktop app (and fgt-dfc CLI) to enable, disable and
 query the status of selected FortiGate firewall policies through the
 FortiOS REST API. No PowerShell required.
CTRL

cat > "$ROOT/DEBIAN/postinst" <<'SH'
#!/bin/sh
set -e
python3 -m compileall -q /usr/lib/fgt-dfc/fgt_dfc >/dev/null 2>&1 || true
SH
cat > "$ROOT/DEBIAN/prerm" <<'SH'
#!/bin/sh
set -e
rm -rf /usr/lib/fgt-dfc/fgt_dfc/__pycache__
SH
chmod 0755 "$ROOT/DEBIAN/postinst" "$ROOT/DEBIAN/prerm"

mkdir -p dist
dpkg-deb --root-owner-group --build "$ROOT" "dist/${PKG}_${VERSION}_all.deb"
echo "Built dist/${PKG}_${VERSION}_all.deb"
