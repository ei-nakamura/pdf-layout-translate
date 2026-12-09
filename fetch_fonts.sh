#!/bin/sh
# Noto Sans JP (可変フォント) を取得し、Regular/Medium/Bold の静的TTFを作る。
set -e
mkdir -p "${1:-fonts}" && cd "${1:-fonts}"
curl -sSL -o NotoSansJP-VF.ttf "https://raw.githubusercontent.com/google/fonts/main/ofl/notosansjp/NotoSansJP%5Bwght%5D.ttf"
python3 - <<'PY'
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
for name, w in (("Regular", 400), ("Medium", 500), ("Bold", 700)):
    instancer.instantiateVariableFont(TTFont("NotoSansJP-VF.ttf"), {"wght": w}).save(f"NotoSansJP-{name}.ttf")
PY
