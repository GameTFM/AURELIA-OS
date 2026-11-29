#!/bin/sh
# Remove an installation made by install.sh. User data is left alone.
set -eu
PREFIX="${PREFIX:-/usr}"

rm -f "$PREFIX/bin/aurelia-intelligence"
rm -f "$PREFIX/share/applications/aurelia-intelligence.desktop"
rm -f "$PREFIX/share/icons/hicolor/scalable/apps/aurelia-intelligence.svg"
rm -rf "$PREFIX/lib/aurelia-intelligence"

echo "Removed Aurelia Intelligence from $PREFIX."
echo "Conversations and memories live in ~/.config/Aurelia Intelligence and were not touched."
