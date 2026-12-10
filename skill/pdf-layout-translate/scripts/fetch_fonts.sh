#!/bin/sh
# Noto Sans JP (可変フォント) を取得し、Regular/Medium/Bold の静的TTFを作る。
set -e
D="${1:-$(dirname "$0")/../fonts}"
[ -f "$D/NotoSansJP-Bold.ttf" ] && { echo "fonts ok: $D"; exit 0; }
mkdir -p "$D" && cd "$D"
curl -sSL -o NotoSansJP-VF.ttf "https://raw.githubusercontent.com/google/fonts/main/ofl/notosansjp/NotoSansJP%5Bwght%5D.ttf"
python3 - <<'PY'
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
for name, w in (("Regular", 400), ("Medium", 500), ("Bold", 700)):
    instancer.instantiateVariableFont(TTFont("NotoSansJP-VF.ttf"), {"wght": w}).save(f"NotoSansJP-{name}.ttf")
PY
rm -f NotoSansJP-VF.ttf
echo "fonts ok: $(pwd)"
