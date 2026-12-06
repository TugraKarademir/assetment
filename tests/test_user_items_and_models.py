"""Arayüzden girilen sorular/cevap anahtarı, tek ya da çok modelli kullanıcı paneli, Ollama yardımcıları."""
from pathlib import Path

import pytest
import yaml

from scoring import ollama_admin as oa
from scoring import user_items as ui
from scoring.config import load_items, load_models
from scoring.layers import PromptRenderer


def _items():
    return [ui.build_item("S1", "Fotosentez nedir? Kısaca açıklayınız.",
                          [{"name": "Doğruluk", "description": "Tanım doğru mu?", "max": 4},
                           {"name": "Örnek", "description": "", "max": 2}],
                          "Bitkilerin ışık enerjisiyle karbondioksit ve sudan besin ve oksijen üretmesidir.",
                          ["ışık enerjisi", "oksijen üretimi", ""]),
            ui.build_item("S2", "Mitoz ile mayoz arasındaki fark nedir?", ui.DEFAULT_CRITERIA, "", [], "üst")]


def test_level_descriptors_cover_range():
    for mx in range(1, 11):
        lv = ui.level_descriptors(mx)
        assert sorted(lv) == list(range(mx + 1))


def test_build_validate_and_save(tmp_path):
    p = ui.save_user_items(_items(), tmp_path / "items.yaml")
    bank = load_items(p)
    assert bank.ids == ["S1", "S2"]
    s1 = bank["S1"]
    assert s1.total_max == 6 and s1.reference_in_prompt and s1.key_points == ["ışık enerjisi", "oksijen üretimi"]
    assert bank["S2"].reference_answer is None and bank["S2"].bloom == "üst"
    assert ui.load_user_items(p)["S1"]["question"].startswith("Fotosentez")


def test_build_errors():
    with pytest.raises(ValueError):
        ui.build_item("S1", "  ", ui.DEFAULT_CRITERIA, "x", [])
    with pytest.raises(ValueError):
        ui.build_item("S1", "Soru?", [{"name": "A", "max": 20}], "x", [])
    with pytest.raises(ValueError):
        ui.build_item("S1", "Soru?", [{"name": " "}], "x", [])


def test_reference_answer_reaches_prompt_only_for_user_items(tmp_path):
    r = PromptRenderer("prompts")
    user = load_items(ui.save_user_items(_items(), tmp_path / "items.yaml"))["S1"]
    _, txt = r.render("layer1_score.j2", item=user, anchors=[], response_id="X", response_text="metin")
    assert "CEVAP ANAHTARI" in txt and "karbondioksit" in txt and "- oksijen üretimi" in txt
    research = load_items("config/items.halusinasyon_etik.yaml")["S1"]
    _, txt2 = r.render("layer1_score.j2", item=research, anchors=research.anchors, response_id="X",
                       response_text="metin")
    assert "CEVAP ANAHTARI" not in txt2


def test_set_items_file(tmp_path, monkeypatch):
    exp = tmp_path / "experiment.yaml"
    exp.write_text("# yorum\nitems_file: config/items.halusinasyon_etik.yaml\nseeds: {a: 1}\n", encoding="utf-8")
    monkeypatch.setattr(ui, "EXPERIMENT", exp)
    ui.set_items_file("config/items.kullanici.yaml")
    assert ui.current_items_file() == "config/items.kullanici.yaml"
    assert exp.read_text(encoding="utf-8").startswith("# yorum\n")


def test_write_panel_single_and_multi(tmp_path):
    one = load_models(oa.write_panel(["qwen2.5-7b-ctx8k:latest"], None, {}, tmp_path / "m1.yaml"))
    assert len(one.scorers) == 1 and one.aggregator == one.scorers[0]
    assert one.spec(one.scorers[0]).family == "Alibaba Qwen"
    many = load_models(oa.write_panel(["qwen2.5-7b-ctx8k:latest", "gemma3-12b-ctx8k:latest"],
                                      "aya-expanse-8b-ctx8k:latest", {"gemma3-12b-ctx8k:latest": "abc"},
                                      tmp_path / "m2.yaml"))
    assert len(many.scorers) == 2 and many.aggregator not in many.scorers
    assert many.spec(many.scorers[1]).model_revision == "abc"


def test_ctx_name_and_host(monkeypatch):
    assert oa.ctx_name("qwen2.5:7b") == "qwen2.5-7b-ctx8k"
    monkeypatch.setenv("LOCAL_BASE_URL", "http://10.0.0.5:11434/v1/")
    assert oa.host() == "http://10.0.0.5:11434"


def test_ollama_down_returns_none(monkeypatch):
    monkeypatch.setenv("LOCAL_BASE_URL", "http://127.0.0.1:9/v1")
    assert oa.version() is None


def test_grade_with_user_items_and_single_mock_model(tmp_path, monkeypatch):
    from scoring.try_one import score_single
    items = ui.save_user_items(_items(), tmp_path / "items.yaml")
    monkeypatch.setenv("SCORING_ITEMS", str(items))
    cfg = yaml.safe_load(Path("config/models.mock.yaml").read_text(encoding="utf-8"))
    one = dict(cfg, scorers=cfg["scorers"][:1], aggregator=cfg["scorers"][0])
    p1 = tmp_path / "one.yaml"
    p1.write_text(yaml.safe_dump(one, allow_unicode=True), encoding="utf-8")
    r = score_single("S1", "Fotosentez, bitkilerin ışıkla besin ve oksijen üretmesidir.", p1, max_layer=3)
    assert set(r.rows.layer.astype(int)) == {1} and not r.errors
    tot = r.summary[r.summary["Ölçüt"] == "TOPLAM"].iloc[0]
    assert 0 <= tot["Ortalama"] <= 6
    r3 = score_single("S2", "Mitoz iki, mayoz dört hücre oluşturur.", "config/models.mock.yaml")
    assert set(r3.rows.layer.astype(int)) == {1, 2, 3} and not r3.errors


def test_simple_batch_scoring_with_mock():
    import pandas as pd
    from scoring.simple_score import make_bank, score_answers
    bank = make_bank([{"text": "Fotosentez nedir?", "answer": "Işıkla besin ve oksijen üretimi.", "max_points": 10},
                      {"text": "Mitoz nedir?", "answer": "İki özdeş hücre oluşturan bölünme.", "max_points": 5}])
    ans = pd.DataFrame({"satir": [1, 2, 3], "S1": ["Işıkla besin üretimi.", "-", "Bilmiyorum"],
                        "S2": ["İki hücre oluşur.", "Hücre bölünmesi", ""]})
    seen = []
    res, run_id = score_answers(bank, ans, load_models("config/models.mock.yaml"),
                                progress=lambda k, n: seen.append((k, n)))
    assert list(res.satir) == [1, 2, 3] and seen[-1] == (6, 6)
    assert res.loc[1, "S1"] == 0 and res.loc[1, "S1_gerekce"] == "Boş yanıt" and res.loc[2, "S2"] == 0
    assert res.S1.between(0, 10).all() and res.S2.between(0, 5).all()
    assert (res.Toplam == res.S1 + res.S2).all()
    assert (Path("logs") / run_id / "calls.jsonl").exists()


def test_write_excel(tmp_path):
    import openpyxl
    import pandas as pd
    from scoring.simple_score import write_excel
    t = pd.DataFrame({"Öğrenci": ["a@b.c"], "Soru 1 (10)": [7], "Soru 1 gerekçe": ["iyi"], "Toplam (10)": [7]})
    data = write_excel(t, [{"text": "S?", "answer": "C.", "max_points": 10}], tmp_path / "PUANLAR" / "p.xlsx")
    wb = openpyxl.load_workbook(tmp_path / "PUANLAR" / "p.xlsx")
    assert wb.sheetnames == ["Puanlar", "Sorular"] and wb["Puanlar"]["B2"].value == 7 and len(data) > 1000
