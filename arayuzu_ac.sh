#!/usr/bin/env bash
# macOS / Linux: kurulum + basit puanlama ekranı.   bash arayuzu_ac.sh            (basit ekran)
#                                                   bash arayuzu_ac.sh gelismis   (araştırma arayüzü)
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v uv >/dev/null; then
  echo "[1/4] uv kuruluyor..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
# Dil modeli (Ollama): varsa başlat ve gerekirse belleğe uygun modeli indir
if [ -d /Applications/Ollama.app ] && ! command -v ollama >/dev/null; then
  export PATH="/Applications/Ollama.app/Contents/Resources:$PATH"
fi
if command -v ollama >/dev/null; then
  if ! curl -s --max-time 2 http://127.0.0.1:11434/api/version >/dev/null; then
    (ollama serve >/dev/null 2>&1 &) ; sleep 4
  fi
  if ! ollama list | grep -q ctx8k; then
    if [ "$(uname)" = Darwin ]; then ram=$(( $(sysctl -n hw.memsize) / 1073741824 )); else
      ram=$(( $(awk '/MemTotal/ {print $2}' /proc/meminfo) / 1048576 )); fi
    model=qwen2.5:7b; [ "$ram" -lt 12 ] && model=qwen2.5:3b
    echo "[2/4] Bellek: ${ram} GB. Model indiriliyor: $model (ilk seferde uzun sürer)..."
    ollama pull "$model"
    mf=$(mktemp); printf 'FROM %s\nPARAMETER num_ctx 8192\n' "$model" > "$mf"
    ollama create "${model/:/-}-ctx8k" -f "$mf"; rm -f "$mf"
  fi
  echo "[2/4] Model hazır."
else
  echo "[2/4] Ollama bulunamadı. Gerçek modelle puanlamak için https://ollama.com/download adresinden kurup"
  echo "      bu betiği yeniden çalıştırın. (Ekran yine açılır; sahte modelle deneyebilirsiniz.)"
fi
echo "[3/4] Python ortamı hazırlanıyor..."
uv sync --extra ui --extra spelling
echo "[4/4] Ekran açılıyor: http://127.0.0.1:8501  (kapatmak için Ctrl+C)"
if [ "${1:-}" = gelismis ]; then uv run scoring ui --open; else uv run scoring basit --open; fi
