#!/usr/bin/env bash
# Builds the Windows package: one folder with Python, Node, PostgreSQL, the app and double-click start files.
# Runs on Linux with node, unzip, zip and uv. Usage: desktop/build_windows.sh OUTPUT.zip
set -euo pipefail
PYTHON=3.13.17 NODE_WHEEL=24.19.0 PG_WHEEL=0.7.2
root="$(cd "$(dirname "$0")/.." && pwd)"
out="$(realpath -m "$1")"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
app="$work/SalesTaxApp"
mkdir -p "$app/program" "$work/dl" "$work/web"

echo "Python"
curl -fsSL "https://api.nuget.org/v3-flatcontainer/python/$PYTHON/python.$PYTHON.nupkg" -o "$work/dl/python.zip"
unzip -q "$work/dl/python.zip" 'tools/*' -d "$work/py"
mv "$work/py/tools" "$app/program/python"
rm -rf "$app/program/python/Lib/"{test,idlelib,tkinter,ensurepip,turtledemo}
uv pip install --quiet --python-platform x86_64-pc-windows-msvc --python-version 3.13 --only-binary :all: --target "$app/program/python/Lib/site-packages" -r "$root/backend/requirements.txt"
rm -rf "$app/program/python/Lib/site-packages/bin"

echo "PostgreSQL and Node"
uv pip install --quiet --python-platform x86_64-pc-windows-msvc --python-version 3.13 --only-binary :all: --no-deps --target "$work/extra" "pixeltable-pgserver==$PG_WHEEL" "nodejs-wheel-binaries==$NODE_WHEEL"
pg="$work/extra/pixeltable_pgserver/pginstall"
mkdir -p "$app/program/postgres" "$app/program/node"
cp -r "$pg/bin" "$pg/share" "$app/program/postgres/"
mkdir "$app/program/postgres/lib"
cp -r "$pg/lib/." "$app/program/postgres/lib/"
rm -rf "$app/program/postgres/lib/postgresql/pgxs" "$app/program/postgres/lib/pkgconfig"
find "$app/program/postgres/lib" -name '*.a' -delete
cp "$work/extra/nodejs_wheel/node.exe" "$app/program/node/"
find "$work/extra/nodejs_wheel" -maxdepth 1 -iname 'LICENSE*' -exec cp {} "$app/program/node/" \;

echo "Web pages"
(cd "$root/frontend" && git ls-files -z . | xargs -0 cp --parents -t "$work/web")
(cd "$work/web" && npm ci --silent && API_URL=http://127.0.0.1:8765 npx next build >"$work/build.log" 2>&1) || { tail -30 "$work/build.log"; exit 1; }
cp -r "$work/web/.next/standalone" "$app/program/web"
cp -r "$work/web/.next/static" "$app/program/web/.next/static"
[ -d "$work/web/public" ] && cp -r "$work/web/public" "$app/program/web/public"
rm -rf "$app/program/web/node_modules/@img" "$app/program/web/node_modules/sharp"  # built for Linux; the app has no images to resize

echo "App"
(cd "$root/backend" && git ls-files -z app migrations alembic.ini | xargs -0 cp --parents -t "$(mkdir -p "$app/program/backend" && echo "$app/program/backend")")
cp "$root/desktop/launcher.py" "$app/program/"
cp "$root/desktop/windows/"* "$app/"
cp -r "$root/docs" "$app/docs"
sed -i 's/\r$//; s/$/\r/' "$app/READ ME FIRST.txt"

longest="$(cd "$work" && find SalesTaxApp -type f | awk '{ if (length($0) > n) n = length($0) } END { print n }')"
echo "Longest path inside the package: $longest characters"
[ "$longest" -lt 190 ] || { echo "Too long for Windows, which allows 260 in all" >&2; exit 1; }
rm -f "$out"
(cd "$work" && zip -qr -9 "$out" SalesTaxApp)
ls -lh "$out"
