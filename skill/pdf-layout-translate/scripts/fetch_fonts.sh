#!/bin/sh
# Noto Sans JP (可変フォント) を取得し、Regular/Medium/Bold の静的TTFを作る。
set -e
D="${1:-$(dirname "$0")/../fonts}"
ok() { for n in Regular Medium Bold; do [ -s "$D/NotoSansJP-$n.ttf" ] || return 1; done; }
ok && { echo "fonts ok: $D"; exit 0; }

# 実際に動いて fontTools を読める python を探す。
# (Windows の python3 は中身のないストア誘導用スタブのことがあるので、名前があるだけでは信用しない)
PY=""
for p in python python3 py; do
  if [ "$("$p" -c "import fontTools; print('ok')" 2>/dev/null)" = ok ]; then PY="$p"; break; fi
done
[ -n "$PY" ] || { echo "ERROR: fontTools を読み込める python が見つからない (python / python3 / py を試した)。pip install -r requirements.txt を先に実行する。" >&2; exit 1; }

mkdir -p "$D" && cd "$D"
curl -fsSL -o NotoSansJP-VF.ttf "https://raw.githubusercontent.com/google/fonts/main/ofl/notosansjp/NotoSansJP%5Bwght%5D.ttf"
"$PY" - <<'PYEOF'
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
for name, w in (("Regular", 400), ("Medium", 500), ("Bold", 700)):
    instancer.instantiateVariableFont(TTFont("NotoSansJP-VF.ttf"), {"wght": w}).save(f"NotoSansJP-{name}.ttf")
PYEOF
rm -f NotoSansJP-VF.ttf
D=.
ok || { echo "ERROR: フォントの生成に失敗した (NotoSansJP-Regular/Medium/Bold.ttf が揃っていない)。" >&2; exit 1; }
echo "fonts ok: $(pwd) (python: $PY)"
