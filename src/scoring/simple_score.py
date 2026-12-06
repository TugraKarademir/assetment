"""Basit toplu puanlama: sorular + doğru cevaplar + öğrenci cevapları -> puanlar.

Katmanlı çerçeve aynen kullanılır: tek modelde bağımsız puanlama; iki ve daha fazla modelde bağımsız puanlama ->
revizyon -> birleştirici. Her çağrı logs/<çalıştırma>/calls.jsonl dosyasına kaydedilir; araştırma verisine yazılmaz.
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable

import pandas as pd

from .config import Item, ItemBank, ModelsConfig, load_experiment
from .manifest import new_run_id, write_manifest
from .pipeline import CONDITION_PLANS, run_pipeline
from .try_one import mask_text
from .user_items import build_item
from .utils import round_score

EMPTY = {"", "-", "nan", "none", "yanıt verilmedi", "yanit verilmedi", "cevap yok"}


def make_bank(questions: list[dict]) -> ItemBank:
    """questions: [{text, answer, max_points}] -> S1, S2, ... (tek ölçüt: Doğruluk ve kapsam)."""
    items = []
    for i, q in enumerate(questions, start=1):
        items.append(build_item(f"S{i}", q["text"],
                                [{"name": "Doğruluk ve kapsam",
                                  "description": "Yanıt, cevap anahtarındaki bilgileri doğru ve eksiksiz içeriyor mu?",
                                  "max": int(q.get("max_points") or 10)}],
                                q.get("answer", ""), []))
    return ItemBank(items=items)


def _final(rows: pd.DataFrame, item: Item, rule: str) -> tuple[int | None, str]:
    ok = rows[rows.score.notna()]
    if ok.empty:
        err = rows.error.dropna().astype(str)
        return None, ("HATA: " + err.iloc[0][:200]) if len(err) else "HATA"
    last = ok[ok.layer == ok.layer.max()]
    total, why = 0, []
    for c in item.criteria:
        d = last[last.criterion_id == c.criterion_id]
        if d.empty:
            return None, "HATA: eksik ölçüt"
        total += int(round_score(float(d.score.astype(float).mean()), rule))
        why += [str(r) for r in d.rationale.dropna().head(1)]
    return total, " ".join(why)


def score_answers(bank: ItemBank, answers: pd.DataFrame, models: ModelsConfig, max_layer: int = 3,
                  progress: Callable[[int, int], None] | None = None) -> tuple[pd.DataFrame, str]:
    """answers: sütunlar 'satir' ve her soru için soru kodu (S1, S2 ...). Dönen tablo: satir, S1, S1_gerekce, ..."""
    exp = load_experiment()
    if len(models.scorers) == 1:
        max_layer = 1
    rule = exp.aggregation["rounding"]
    run_id = new_run_id("basit")
    write_manifest(run_id, exp.path("logs_dir"), exp.path("results_dir"), ["config/experiment.yaml"], exp.seeds,
                   {"condition": "basit_puanlama", "items": bank.model_dump(mode="json"),
                    "models": models.model_dump(mode="json"), "n_rows": len(answers)}, copy_to_results=False)
    jobs = [(r.satir, it) for r in answers.itertuples() for it in bank.items]
    out: dict = {r: {"satir": r} for r in answers.satir}
    for n, (row, it) in enumerate(jobs):
        if progress:
            progress(n, len(jobs))
        text = str(answers.loc[answers.satir == row, it.item_id].iloc[0] or "").strip()
        if text.lower() in EMPTY:
            out[row][it.item_id], out[row][f"{it.item_id}_gerekce"] = 0, "Boş yanıt"
            continue
        masked, _ = mask_text(text)
        resp = pd.DataFrame([{"response_id": f"R{row}-{it.item_id}", "student_code": f"R{row}",
                              "item_id": it.item_id, "text": masked, "is_empty": False}])
        rows, _ = asyncio.run(run_pipeline(resp, bank, models, exp, CONDITION_PLANS["full"], 1, run_id,
                                           "basit_puanlama", use_batch=False, max_layer=max_layer))
        out[row][it.item_id], out[row][f"{it.item_id}_gerekce"] = _final(rows, it, rule)
    if progress:
        progress(len(jobs), len(jobs))
    res = pd.DataFrame(list(out.values()))
    ids = bank.ids
    res["Toplam"] = res[ids].apply(lambda r: None if r.isna().any() else int(r.sum()), axis=1)
    return res, run_id
