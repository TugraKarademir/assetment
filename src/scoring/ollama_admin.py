"""Ollama ile yerel büyük dil modellerini indirme, listeleme, silme ve puanlama paneli oluşturma.

Yalnızca bu bilgisayardaki Ollama sunucusuyla (varsayılan http://localhost:11434) konuşur; vekil sunucu kullanmaz.
Ollama'nın varsayılan bağlam uzunluğu istemlerimiz için kısa olabildiğinden, indirilen her modelden
`num_ctx=8192` ayarlı bir kopya (`<ad>-ctx8k`) oluşturulur; puanlamada bu kopya kullanılır.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import yaml

USER_PANEL = Path("config/models.kullanici.yaml")
CTX = 8192
CTX_SUFFIX = "-ctx8k"

# Boyutlar Ollama kitaplığındaki Q4 sürümlerine göre yaklaşıktır.
CATALOG = [
    {"model": "qwen2.5:3b", "boyut_gb": 1.9, "ram_gb": 4, "not": "Çok hızlı; Türkçe orta. Deneme için."},
    {"model": "llama3.2:3b", "boyut_gb": 2.0, "ram_gb": 4, "not": "Çok hızlı; Türkçe orta."},
    {"model": "gemma3:4b", "boyut_gb": 3.3, "ram_gb": 6, "not": "Hızlı; Türkçe iyi."},
    {"model": "qwen2.5:7b", "boyut_gb": 4.7, "ram_gb": 8, "not": "Önerilen; Türkçe iyi, JSON çıktısı güvenilir."},
    {"model": "llama3.1:8b", "boyut_gb": 4.9, "ram_gb": 8, "not": "Türkçe orta-iyi."},
    {"model": "aya-expanse:8b", "boyut_gb": 5.1, "ram_gb": 8, "not": "Çok dilli; Türkçe iyi. Birleştirici için uygun."},
    {"model": "gemma3:12b", "boyut_gb": 8.1, "ram_gb": 16, "not": "Önerilen (16 GB RAM varsa); Türkçe çok iyi."},
    {"model": "qwen2.5:14b", "boyut_gb": 9.0, "ram_gb": 16, "not": "Türkçe çok iyi; yavaş."},
    {"model": "gemma3:27b", "boyut_gb": 17.0, "ram_gb": 32, "not": "Büyük; güçlü bilgisayar ya da sunucu."},
    {"model": "qwen2.5:32b", "boyut_gb": 20.0, "ram_gb": 32, "not": "Büyük; güçlü bilgisayar ya da sunucu."},
]

FAMILIES = {"qwen": "Alibaba Qwen", "gemma": "Google Gemma", "llama": "Meta Llama", "aya": "Cohere Aya",
            "mistral": "Mistral AI", "phi": "Microsoft Phi", "deepseek": "DeepSeek"}


def host() -> str:
    """LOCAL_BASE_URL'den (ör. http://localhost:11434/v1) Ollama kök adresi."""
    url = os.environ.get("LOCAL_BASE_URL") or "http://localhost:11434/v1"
    return re.sub(r"/v1/?$", "", url.rstrip("/"))


_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # yerel sunucu: vekil yok


def _call(method: str, path: str, body: dict | None = None, timeout: float = 10):
    req = urllib.request.Request(host() + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with _opener.open(req, timeout=timeout) as r:
        data = r.read().decode("utf-8")
    return json.loads(data) if data.strip() else {}


def version() -> str | None:
    """Ollama çalışıyorsa sürüm numarası, çalışmıyorsa None."""
    try:
        return _call("GET", "/api/version", timeout=3).get("version", "?")
    except Exception:
        return None


def installed() -> list[dict]:
    """[{name, size_gb, digest, family}] — bilgisayarda yüklü modeller."""
    out = []
    for m in _call("GET", "/api/tags").get("models", []):
        out.append({"name": m["name"], "size_gb": round(m.get("size", 0) / 1e9, 1),
                    "digest": m.get("digest", ""), "family": family_of(m["name"])})
    return sorted(out, key=lambda m: m["name"])


def family_of(name: str) -> str:
    low = name.lower()
    return next((v for k, v in FAMILIES.items() if low.startswith(k)), "")


def ctx_name(base: str) -> str:
    """'qwen2.5:7b' -> 'qwen2.5-7b-ctx8k'"""
    return re.sub(r"[^a-zA-Z0-9._-]", "-", base.split("/")[-1]).replace(":latest", "") + CTX_SUFFIX


def pull(name: str) -> Iterator[dict]:
    """Modeli indirir; ilerleme olaylarını ({status, total, completed}) akış olarak verir."""
    req = urllib.request.Request(host() + "/api/pull", method="POST",
                                 data=json.dumps({"model": name, "stream": True}).encode(),
                                 headers={"Content-Type": "application/json"})
    with _opener.open(req, timeout=3600) as r:
        for line in r:
            line = line.strip()
            if line:
                ev = json.loads(line)
                if ev.get("error"):
                    raise RuntimeError(ev["error"])
                yield ev


def make_ctx_copy(base: str) -> str:
    """num_ctx=8192 ayarlı kopya oluşturur ve adını döndürür."""
    new = ctx_name(base)
    _call("POST", "/api/create", {"model": new, "from": base, "parameters": {"num_ctx": CTX}, "stream": False},
          timeout=600)
    return new


def delete(name: str) -> None:
    _call("DELETE", "/api/delete", {"model": name})


def _key(name: str, used: set[str]) -> str:
    k = re.sub(r"[^a-z0-9]+", "_", name.lower().replace(":latest", "").replace(CTX_SUFFIX, "")).strip("_")[:24] \
        or "model"
    base, i = k, 2
    while k in used:
        k, i = f"{base}_{i}", i + 1
    used.add(k)
    return k


def write_panel(scorers: list[str], aggregator: str | None, digests: dict[str, str] | None = None,
                path: Path = USER_PANEL) -> Path:
    """Seçilen Ollama modellerinden puanlama paneli yazar. Tek model seçilirse yalnızca Katman 1 kullanılır."""
    if not scorers:
        raise ValueError("En az bir model seçin.")
    digests = digests or {}
    used: set[str] = set()
    keys = {name: _key(name, used) for name in scorers}
    aggregator = aggregator or scorers[0]
    if aggregator not in keys:
        keys[aggregator] = _key(aggregator, used)

    def spec(name: str) -> dict:
        return {"provider": "openai_compat", "model": name, "family": family_of(name), "open_weights": True,
                "model_revision": digests.get(name, ""), "served_by": "Ollama (bu bilgisayar)",
                "base_url_env": "LOCAL_BASE_URL", "timeout_s": 1800,
                "params": {"temperature": 0, "seed": 20261112, "max_tokens": 1000, "json_schema": True},
                "max_concurrency": 1}

    cfg = {"scorers": [keys[n] for n in scorers], "aggregator": keys[aggregator],
           "models": {keys[n]: spec(n) for n in keys},
           "retry": {"max_validation_retries": 2, "max_api_retries": 3, "backoff_initial_seconds": 2,
                     "backoff_max_seconds": 30}}
    header = ("# Arayüzün 'Modeller' sekmesinden üretildi: bu bilgisayardaki Ollama modelleri.\n"
              "# Tek model: yalnızca Katman 1 (bağımsız puanlama). İki ve daha fazla model: Katman 1–3.\n")
    path.write_text(header + yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return path


def friendly_error(e: Exception) -> str:
    if isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError):
        return f"Ollama'ya bağlanılamadı ({host()}). Ollama açık mı?"
    if isinstance(e, urllib.error.HTTPError):
        try:
            return json.loads(e.read().decode()).get("error", str(e))
        except Exception:
            return str(e)
    return str(e)


# ----------------------------------------------------------------------------- kurulum ve başlatma
SETUP_URL = "https://ollama.com/download/OllamaSetup.exe"


def find_exe() -> str | None:
    """Ollama programının yolu (kurulu değilse None)."""
    import shutil
    import sys
    p = shutil.which("ollama")
    if p:
        return p
    cands = []
    if sys.platform == "win32":
        cands += [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe",
                  Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Ollama" / "ollama.exe"]
    elif sys.platform == "darwin":
        cands += [Path("/Applications/Ollama.app/Contents/Resources/ollama"), Path("/usr/local/bin/ollama")]
    else:
        cands += [Path("/usr/local/bin/ollama"), Path("/usr/bin/ollama")]
    return next((str(c) for c in cands if c.is_file()), None)


def is_local() -> bool:
    return any(h in host() for h in ("localhost", "127.0.0.1"))


def start_server(wait_s: int = 40) -> bool:
    """Kurulu Ollama'yı arka planda başlatır ve hazır olmasını bekler."""
    import subprocess
    import sys
    import time
    if version():
        return True
    exe = find_exe()
    if not exe:
        return False
    kw = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL}
    if sys.platform == "win32":
        kw["creationflags"] = 0x08000000 | 0x00000200      # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    subprocess.Popen([exe, "serve"], **kw)
    for _ in range(wait_s):
        time.sleep(1)
        if version():
            return True
    return False


def install_windows(progress=None) -> None:
    """OllamaSetup.exe'yi indirir, sessizce kurar ve başlatır (Windows)."""
    import subprocess
    import tempfile
    dest = Path(tempfile.gettempdir()) / "OllamaSetup.exe"
    with urllib.request.urlopen(SETUP_URL, timeout=60) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while chunk := r.read(1 << 20):
            f.write(chunk)
            done += len(chunk)
            if progress:
                progress("indir", done, total)
    if progress:
        progress("kur", 0, 0)
    subprocess.run([str(dest), "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES"], check=True)
    if progress:
        progress("baslat", 0, 0)
    if not start_server(60):
        raise RuntimeError("Ollama kuruldu ama başlatılamadı. Başlat menüsünden Ollama'yı açıp sayfayı yenileyin.")
