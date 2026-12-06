"""Arayüzden girilen sorular ve cevap anahtarı -> config/items.kullanici.yaml

Kullanıcı her soru için soru metnini, ölçütleri (ad, neye bakılacağı, en yüksek puan), en doğru cevabı ve
isteğe bağlı temel noktaları girer. Puan düzeyi tanımlayıcıları ölçütün en yüksek puanına göre genel ifadelerle
üretilir; cevap anahtarı ve temel noktalar modellere istemde gösterilir (reference_in_prompt: true).
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from .config import ItemBank

USER_ITEMS = Path("config/items.kullanici.yaml")
EXPERIMENT = Path("config/experiment.yaml")
DEFAULT_ITEMS = "config/items.halusinasyon_etik.yaml"

DEFAULT_CRITERIA = [{"name": "Doğruluk ve kapsam",
                     "description": "Yanıt, cevap anahtarındaki temel bilgileri doğru ve eksiksiz içeriyor mu?",
                     "max": 4}]


def level_descriptors(score_max: int) -> dict[int, str]:
    """0..score_max için genel puan düzeyi tanımlayıcıları (cevap anahtarına göre)."""
    out = {0: "Yanıt yok, tamamen yanlış ya da bu ölçütle ilgisiz."}
    for k in range(1, score_max):
        frac = k / score_max
        if frac <= 0.34:
            d = "Çok sınırlı: beklenenlerin küçük bir kısmı var ya da önemli yanlışlar içeriyor."
        elif frac <= 0.67:
            d = "Kısmen doğru: beklenenlerin yaklaşık yarısı var; belirgin eksikler var."
        else:
            d = "Büyük ölçüde doğru: beklenenlerin çoğu var; küçük eksikler ya da belirsizlikler var."
        out[k] = d
    out[score_max] = "Cevap anahtarına göre tam ve doğru; önemli bir eksik ya da yanlış yok."
    return out


def build_item(item_id: str, question: str, criteria: list[dict], reference: str, key_points: list[str],
               bloom: str = "alt") -> dict:
    question = (question or "").strip()
    if not question:
        raise ValueError(f"{item_id}: soru metni boş.")
    crits = []
    for i, c in enumerate([c for c in criteria if str(c.get("name") or "").strip()], start=1):
        mx = int(c.get("max") or 4)
        if not 1 <= mx <= 10:
            raise ValueError(f"{item_id}: ölçüt '{c['name']}' için en yüksek puan 1–10 arasında olmalı.")
        crits.append({"criterion_id": f"C{i}", "name": str(c["name"]).strip(),
                      "description": str(c.get("description") or "").strip(),
                      "score_min": 0, "score_max": mx, "levels": level_descriptors(mx)})
    if not crits:
        raise ValueError(f"{item_id}: en az bir ölçüt gerekli.")
    return {"item_id": item_id, "bloom": bloom if bloom in ("alt", "üst") else "alt", "question": question,
            "reference_answer": (reference or "").strip() or None, "reference_in_prompt": True,
            "key_points": [k.strip() for k in key_points if k and k.strip()], "criteria": crits, "anchors": []}


def save_user_items(items: list[dict], path: Path = USER_ITEMS) -> Path:
    ItemBank(items=items)                       # doğrulama (hata varsa ValueError)
    header = ("# Arayüzün 'Sorular' ve 'Cevap anahtarı' sekmelerinden üretildi. Elle de düzenlenebilir.\n"
              "# Cevap anahtarı ve temel noktalar modellere istemde gösterilir (reference_in_prompt: true).\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header + yaml.safe_dump({"items": items}, allow_unicode=True, sort_keys=False, width=110),
                    encoding="utf-8")
    return path


def load_user_items(path: Path = USER_ITEMS) -> dict[str, dict]:
    if not path.exists():
        return {}
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {it["item_id"]: it for it in raw.get("items", [])}


def current_items_file() -> str:
    if EXPERIMENT.exists():
        f = (yaml.safe_load(EXPERIMENT.read_text(encoding="utf-8")) or {}).get("items_file")
        if f:
            return str(f)
    return "config/items.yaml"


def set_items_file(path: str) -> None:
    """experiment.yaml > items_file satırını değiştirir (yorumlar korunur)."""
    text = EXPERIMENT.read_text(encoding="utf-8")
    if re.search(r"(?m)^items_file:.*$", text):
        text = re.sub(r"(?m)^items_file:.*$", f"items_file: {path}", text)
    else:
        text = f"items_file: {path}\n" + text
    EXPERIMENT.write_text(text, encoding="utf-8")
