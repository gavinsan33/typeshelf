#!/bin/sh
# Builds gnome/dist/typeshelf-*.noarch.rpm from the working tree.
set -eu
cd "$(dirname "$0")/.."
version=$(sed -n 's/^Version: *//p' gnome/typeshelf.spec)
top=$(mktemp -d)
trap 'rm -rf "$top"' EXIT
mkdir -p "$top/SOURCES" gnome/dist
tar -czf "$top/SOURCES/typeshelf-$version.tar.gz" --exclude=gnome/dist --exclude=__pycache__ \
  --transform "s,^,typeshelf-$version/," books covers fr-gender.json gnome
rpmbuild -bb --define "_topdir $top" gnome/typeshelf.spec
cp "$top"/RPMS/noarch/*.rpm gnome/dist/
ls gnome/dist/*.rpm
