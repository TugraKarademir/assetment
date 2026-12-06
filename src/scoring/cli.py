"""Komut satırı arayüzü:  uv run scoring --help"""
from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Optional

import pandas as pd
import typer
from dotenv import load_dotenv

from .config import items_path, load_experiment, load_items, load_models

load_dotenv()
app = typer.Typer(add_completion=False, pretty_exceptions_show_locals=False,
                  help="Katmanlı çok modelli puanlama çerçevesi")

ModelsOpt = typer.Option("config/models.yaml", "--models", help="Model yapılandırma dosyası")


@app.command("gen-key")
def gen_key():
    """Eşleme dosyası için yeni bir Fernet anahtarı üretir (.env > MAPPING_KEY)."""
    from .anonymize import generate_key
    typer.echo(f"MAPPING_KEY={generate_key()}")
    typer.echo("Bu satırı .env dosyasına ekleyin; anahtarı kaybederseniz eşleme tablosu açılamaz.", err=True)


@app.command("inspect-export")
def inspect_export_cmd(export: Path = typer.Argument(..., help="Moodle dışa aktarımı (CSV/XLSX)"),
                       columns: Path = typer.Option("config/moodle_columns.yaml")):
    """Dışa aktarımın yapısını gösterir (sütunlar, yanıt sayıları, soru metinlerinin başı). Öğrenci yanıtlarını ve
    kimlik bilgilerini YAZDIRMAZ. Hangi 'Yanıt N' sütununun hangi soru olduğunu belirlemek için kullanın."""
    from .moodle_io import inspect_export, load_column_map
    from .utils import df_to_markdown
    info = inspect_export(export, load_column_map(columns))
    typer.echo(f"Satır (deneme) sayısı: {info['n_rows']}")
    typer.echo("Kimlik sütunları: " + (", ".join(f"{k}={v}" for k, v in info["identity"].items()) or "BULUNAMADI"))
    typer.echo("Yanıt sütunları:")
    typer.echo(df_to_markdown(pd.DataFrame(info["responses"]), ".1f"))
    if info["other_columns"]:
        typer.echo("Okunmayacak (atılacak) diğer sütunlar: " + ", ".join(map(str, info["other_columns"])))
    items = load_items()
    typer.echo(f"Kullanılacak soru dosyası: {items_path()} -> sorular: {', '.join(items.ids)}")
    typer.echo("Eşleme örneği (Moodle soru no = soru kodu):  --item-map \"5=S1,6=S2\"  "
               "(ya da config/moodle_columns.yaml > item_map)")


@app.command()
def anonymize(export: Optional[Path] = typer.Option(None, help="Moodle dışa aktarımı (CSV/XLSX)"),
              columns: Path = typer.Option("config/moodle_columns.yaml"),
              consent: Optional[Path] = typer.Option(None, help="Onay veren öğrencilerin listesi (CSV/XLSX; "
                                                     "e-posta / öğrenci no / kullanıcı adı). data/private/ altında tutun."),
              no_consent_filter: bool = typer.Option(False, "--no-consent-filter",
                                                     help="Onam filtresi uygulama (onam listesi kullanılmıyorsa)"),
              item_map: Optional[str] = typer.Option(None, help='Moodle soru no -> soru kodu, ör. "5=S1,6=S2"')):
    """Moodle dışa aktarımını okur, yalnızca onay verenleri alır, kimlikleri koda çevirir, metin içi kişisel verileri maskeler."""
    from .anonymize import anonymize_records
    from .moodle_io import load_column_map, parse_item_map, read_moodle_export
    exp = load_experiment()
    export = export or exp.path("raw_export")
    colmap = load_column_map(columns)
    imap = parse_item_map(item_map, colmap)
    unknown = set(imap.values()) - set(load_items().ids)
    if unknown:
        raise typer.BadParameter(f"Eşlemede soru dosyasında olmayan kodlar var: {unknown} (soru dosyası: {items_path()})")
    records = read_moodle_export(export, colmap, imap)
    if consent:
        from .consent import filter_records, load_consent
        records, st = filter_records(records, load_consent(consent, colmap))
        typer.echo(f"Onam: dışa aktarımdaki {st['students_in_export']} öğrenciden {st['students_consented']} onaylı; "
                   f"{st['students_excluded_no_consent']} öğrenci onam vermediği için ALINMADI. "
                   f"Onam listesinde olup dışa aktarımda bulunmayan: {st['consent_ids_not_in_export']}.")
        if not records:
            raise typer.Exit("Onaylı öğrenci yanıtı bulunamadı; onam dosyasındaki tanımlayıcıları kontrol edin.")
    elif not no_consent_filter:
        typer.echo("Gerçek veride onam filtresi zorunludur: --consent data/private/onam.csv  "
                   "(sentetik veri için: --no-consent-filter)", err=True)
        raise typer.Exit(1)
    df = anonymize_records(records, exp.path("mapping"), exp.path("responses"),
                           exp.path("pii_report_private"), exp.path("pii_summary"))
    typer.echo(f"{df.student_code.nunique()} öğrenci, {len(df)} yanıt anonimleştirildi -> {exp.path('responses')}")
    typer.echo("Soru başına yanıt: " + str(df[~df.is_empty].groupby("item_id").size().to_dict()))
    typer.echo(f"Maskelenen öğe: {int(df.n_masked.sum())} ({(df.n_masked > 0).sum()} yanıtta); "
               f"maskelenmeyip işaretlenen: {int(df.n_flagged_unmasked.sum())}")
    typer.echo(f"Gizli ayrıntılı rapor (elle kontrol edin): {exp.path('pii_report_private')}  |  Özet: {exp.path('pii_summary')}")


@app.command("sample-gold")
def sample_gold_cmd(per_item: Optional[int] = typer.Option(None, help="Soru başına altın set büyüklüğü"),
                    synthetic: bool = typer.Option(False, help="Sentetik deneme boyutunu kullan (experiment.yaml)"),
                    labelstudio: bool = typer.Option(True, help="Label Studio JSON'u da yaz")):
    """Altın seti katmanlı seçkisiz örnekler; katları ve puanlayıcı dosyalarını yazar."""
    from .data import load_human_scores, load_responses, official_scores
    from .sampling import assign_folds, sample_gold, write_labelstudio, write_rating_sheet
    exp, bank = load_experiment(), load_items()
    responses = load_responses(exp.path("responses"))
    hs_path = exp.path("human_scores")
    official = official_scores(load_human_scores(hs_path)) if hs_path.exists() else None
    if official is None or official.empty:
        typer.echo("Resmî not bulunamadı: katmanlar yanıt uzunluğuna göre oluşturulacak.")
    n = per_item or exp.gold["synthetic_per_item" if synthetic else "per_item"]
    seed = exp.seeds["gold_sampling"]
    anchor_sources = {a.source_response_id for it in bank.items for a in it.anchors if a.source_response_id}
    gold = sample_gold(responses, official, bank, n, exp.gold["strata_bins"], seed, anchor_sources)
    folds = assign_folds(gold, exp.gold["n_folds"], exp.seeds["folds"])
    gold.assign(seed=seed).to_csv(exp.path("gold_sample"), index=False)
    folds.to_csv(exp.path("gold_folds"), index=False)
    write_rating_sheet(gold, responses, bank, exp.path("gold_excel"), seed)
    msg = f"Altın set: {len(gold)} yanıt ({gold.groupby('item_id').size().to_dict()}), tohum={seed}"
    if labelstudio:
        cfg = write_labelstudio(gold, responses, bank, exp.path("gold_labelstudio"), seed)
        msg += f"\nLabel Studio: {exp.path('gold_labelstudio')} (+ {cfg.name})"
    typer.echo(msg + f"\nPuanlayıcı dosyası: {exp.path('gold_excel')}\nKatlar: {exp.path('gold_folds')}")


def _item_of_map(responses) -> dict:
    return dict(zip(responses.response_id, responses.item_id))


@app.command("calibration-sheet")
def calibration_sheet_cmd(round_no: int = typer.Option(1, "--round", help="Kalibrasyon turu (1, 2, ...)"),
                          per_item: int = typer.Option(10, help="Soru başına yanıt (kılavuz: 10)")):
    """Puanlayıcı kalibrasyonu için altın sete GİRMEYEN yanıtlardan Excel üretir (önce sample-gold çalıştırın)."""
    from .data import load_responses
    from .ratings import sample_calibration
    from .sampling import write_rating_sheet
    exp, bank = load_experiment(), load_items()
    responses = load_responses(exp.path("responses"))
    gold = set(pd.read_csv(exp.path("gold_sample"), dtype=str).response_id)
    prev = set()
    for f in Path("data/derived").glob("calibration_round*.csv"):
        if f.stem != f"calibration_round{round_no}":
            prev |= set(pd.read_csv(f, dtype=str).response_id)
    cal = sample_calibration(responses, gold, per_item, seed=exp.seeds["gold_sampling"] + 1000 + round_no, exclude=prev)
    cal.to_csv(f"data/derived/calibration_round{round_no}.csv", index=False)
    out = Path(f"data/derived/calibration_round{round_no}.xlsx")
    write_rating_sheet(cal.assign(stratum=0), responses, bank, out, exp.seeds["gold_sampling"] + round_no)
    typer.echo(f"Kalibrasyon turu {round_no}: {len(cal)} yanıt ({cal.groupby('item_id').size().to_dict()}) -> {out}\n"
               f"Her puanlayıcıya bir kopya verin; doldurulunca: scoring import-ratings --file ... --set calibration{round_no}")


@app.command("import-ratings")
def import_ratings_cmd(file: Path = typer.Option(..., help="Doldurulmuş puanlayıcı Excel dosyası"),
                       rater_id: str = typer.Option(..., help="Puanlayıcı kodu, ör. H1 (ad yazmayın)"),
                       role: str = typer.Option(..., help="rater1 | rater2 | adjudicator | official"),
                       set_name: str = typer.Option("gold", "--set", help="gold | official | calibration1 | calibration2 ...")):
    """Doldurulmuş puanlayıcı/hakem Excel'ini data/human_scores.csv dosyasına aktarır (eksik ve geçersizleri raporlar)."""
    from .data import load_responses
    from .ratings import completeness, merge_into_human_scores, read_rating_workbook
    if role not in ("rater1", "rater2", "adjudicator", "official"):
        raise typer.BadParameter("role: rater1 | rater2 | adjudicator | official")
    exp, bank = load_experiment(), load_items()
    responses = load_responses(exp.path("responses"))
    item_of = _item_of_map(responses)
    scores, warnings = read_rating_workbook(file, bank)
    unknown = sorted(set(scores.response_id) - set(item_of))
    if unknown:
        warnings.append(f"Bilinmeyen yanıt kodları atlandı: {unknown[:10]}{' …' if len(unknown) > 10 else ''}")
        scores = scores[scores.response_id.isin(item_of)]
    for w in warnings:
        typer.echo("UYARI: " + w, err=True)
    if role in ("rater1", "rater2"):
        if set_name == "gold":
            expected = set(pd.read_csv(exp.path("gold_sample"), dtype=str).response_id)
        elif set_name.startswith("calibration"):
            expected = set(pd.read_csv(f"data/derived/calibration_round{set_name[11:]}.csv", dtype=str).response_id)
        else:
            expected = set(scores.response_id)
        miss = completeness(scores, expected, bank, item_of)
        if miss:
            typer.echo(f"UYARI: {len(miss)} yanıtta eksik puan var, ör.: {miss[:5]}", err=True)
    merge_into_human_scores(exp.path("human_scores"), scores, rater_id, role, set_name)
    typer.echo(f"{len(scores)} puan aktarıldı ({rater_id}, {role}, {set_name}) -> {exp.path('human_scores')}")


@app.command("rater-agreement")
def rater_agreement_cmd(set_name: str = typer.Option("gold", "--set", help="gold | calibration1 | calibration2 ...")):
    """İki puanlayıcı arasındaki uyum (tam/bitişik uyum, QWK) ve kalibrasyon hedefleri (tam ≥ %70, QWK ≥ .80)."""
    from .data import load_human_scores, load_responses
    from .ratings import disagreements, rater_agreement
    from .utils import df_to_markdown
    exp, bank = load_experiment(), load_items()
    human = load_human_scores(exp.path("human_scores"))
    item_of = _item_of_map(load_responses(exp.path("responses")))
    t = rater_agreement(human, set_name, bank, item_of)
    if t.empty:
        typer.echo(f"'{set_name}' için iki puanlayıcının (rater1, rater2) puanları bulunamadı.", err=True)
        raise typer.Exit(1)
    typer.echo(df_to_markdown(t, ".3f"))
    n_dis = len(disagreements(human, set_name))
    typer.echo(f"Ayrışan yanıt × ölçüt sayısı: {n_dis}" + ("   -> hakem dosyası: scoring adjudication-sheet"
                                                        if set_name == "gold" and n_dis else ""))


@app.command("adjudication-sheet")
def adjudication_sheet_cmd():
    """İki puanlayıcının ayrıştığı altın set yanıtları için hakem Excel'i (puanlayıcı puanları gösterilmez)."""
    from .data import load_human_scores, load_responses
    from .ratings import disagreements, write_adjudication_sheet
    exp, bank = load_experiment(), load_items()
    dis = disagreements(load_human_scores(exp.path("human_scores")), "gold")
    if dis.empty:
        typer.echo("Ayrışma yok; hakem puanlaması gerekmiyor.")
        return
    out = Path("data/derived/adjudication_sheet.xlsx")
    n = write_adjudication_sheet(dis, load_responses(exp.path("responses")), bank, out, exp.seeds["gold_sampling"] + 7)
    typer.echo(f"{n} yanıt ({len(dis)} ölçüt) hakeme -> {out}\n"
               "Doldurulunca: scoring import-ratings --file ... --rater-id H3 --role adjudicator --set gold")


@app.command("check-leakage")
def check_leakage_cmd():
    """Çapa yanıtların altın setten gelmediğini denetler (ihlalde çıkış kodu 1)."""
    from .data import load_responses
    from .leakage import LeakageError, check_leakage
    exp, bank = load_experiment(), load_items()
    gold = pd.read_csv(exp.path("gold_sample"), dtype=str)
    try:
        for n in check_leakage(bank, load_responses(exp.path("responses")), set(gold.response_id)):
            typer.echo(n)
        typer.echo("Sızıntı yok.")
    except LeakageError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1)


def _prepare(subset: str, models_path: Path, limit: Optional[int] = None):
    """Ortak hazırlık: yapılandırma, yanıt alt kümesi ve (her zaman) sızıntı denetimi."""
    from .data import load_responses
    from .leakage import check_leakage
    exp, bank, models = load_experiment(), load_items(), load_models(models_path)
    if len(models.scorers) < 2:
        raise typer.BadParameter("Araştırma puanlaması (katmanlı çerçeve ve ablasyonlar) en az iki puanlayıcı model "
                                 "ister. Tek modelle yalnızca arayüzdeki 'Notlandır' kullanılabilir.")
    responses = load_responses(exp.path("responses"))
    gold_path = exp.path("gold_sample")
    gold_ids = set(pd.read_csv(gold_path, dtype=str).response_id) if gold_path.exists() else set()
    check_leakage(bank, responses, gold_ids)
    if subset == "gold":
        if not gold_ids:
            raise typer.BadParameter("Altın set yok: önce `scoring sample-gold` çalıştırın.")
        responses = responses[responses.response_id.isin(gold_ids)]
    # Aynı sorunun yanıtları art arda: rubrik + çapalardan oluşan ortak önek sunucuda önbellekten okunur (prefix caching)
    responses = responses[~responses.is_empty].sort_values(["item_id", "response_id"])
    if limit:
        responses = responses.groupby("item_id").head(limit)
    return exp, bank, models, responses


def _confirm_cost(est: pd.DataFrame, yes: bool) -> None:
    from .utils import df_to_markdown
    typer.echo(df_to_markdown(est, ".2f"))
    total = est.est_cost_usd.sum()
    typer.echo(f"TAHMİNİ TOPLAM MALİYET: ${total:,.2f} (çağrı: {int(est.calls.sum())}, önbellekte: "
               f"{int(est.cached.sum())}; Katman 2/3 tahmini kabadır)")
    if not yes and not typer.confirm("Devam edilsin mi?", default=False):
        raise typer.Exit(1)


@app.command("estimate-cost")
def estimate_cost_cmd(condition: str = typer.Option("ablation"), subset: str = typer.Option("gold"),
                      models: Path = ModelsOpt, replicate: int = 1):
    """Bir çalıştırmanın çağrı sayısını ve maliyetini, istemleri oluşturarak tahmin eder."""
    from .pipeline import CONDITION_PLANS, estimate_cost
    exp, bank, mcfg, responses = _prepare(subset, models)
    est = estimate_cost(responses, bank, mcfg, exp, CONDITION_PLANS[condition], replicate)
    _confirm_cost(est, yes=True)


@app.command()
def score(condition: str = typer.Option("full", help="full | panel_vote | single_anchored | ablation | stability ..."),
          subset: str = typer.Option("gold", help="gold | all"),
          models: Path = ModelsOpt,
          replicate: int = typer.Option(1, help="Kararlılık için 2 (önbellek ayrı tutulur)"),
          yes: bool = typer.Option(False, "--yes", "-y", help="Maliyet onayını atla"),
          no_batch: bool = typer.Option(False, help="Toplu (batch) API kullanma"),
          limit: Optional[int] = typer.Option(None, help="Soru başına en fazla N yanıt (deneme için)"),
          sequential_models: bool = typer.Option(False, help="Modelleri aynı anda değil sırayla çağır (tek GPU / Ollama)"),
          only_models: Optional[str] = typer.Option(None, help="Virgülle ayrılmış model anahtarları: yalnızca bunlar "
                                                    "çağrılır, diğerleri yalnızca önbellekten okunur (tek GPU / vLLM)"),
          max_layer: int = typer.Option(3, help="Bu katmandan sonrasını çalıştırma (1, 2 ya da 3)")):
    """LLM katmanlarını çalıştırır ve ham puanları depoya ekler."""
    from .manifest import new_run_id, write_manifest
    from .pipeline import CONDITION_PLANS, estimate_cost, run_pipeline, store_raw_scores
    if condition not in CONDITION_PLANS:
        raise typer.BadParameter(f"Bilinmeyen koşul: {condition}. Seçenekler: {list(CONDITION_PLANS)}")
    exp, bank, mcfg, responses = _prepare(subset, models, limit)
    plan = CONDITION_PLANS[condition]
    _confirm_cost(estimate_cost(responses, bank, mcfg, exp, plan, replicate), yes)
    run_id = new_run_id(f"{condition}_r{replicate}")
    write_manifest(run_id, exp.path("logs_dir"), exp.path("results_dir"),
                   [str(items_path()), str(models), "config/experiment.yaml", "config/moodle_columns.yaml"],
                   exp.seeds, {"condition": condition, "subset": subset, "replicate": replicate,
                               "n_responses": len(responses), "models": mcfg.model_dump(mode="json"),
                               "plan": plan.__dict__})
    only = set(only_models.split(",")) if only_models else None
    if only and not only <= set(mcfg.models):
        raise typer.BadParameter(f"Bilinmeyen model anahtarı: {only - set(mcfg.models)}")
    new, notes = asyncio.run(run_pipeline(responses, bank, mcfg, exp, plan, replicate, run_id, condition,
                                          use_batch=not no_batch, sequential_models=sequential_models,
                                          only_models=only, max_layer=max_layer))
    store_raw_scores(exp.path("raw_scores"), new)
    typer.echo(f"Çalıştırma {run_id} tamamlandı. Kayıt: logs/{run_id}/calls.jsonl")
    for k, v in notes.items():
        typer.echo(f"  {k}: {v}")


@app.command("check-models")
def check_models_cmd(models: Path = ModelsOpt,
                     keys: Optional[str] = typer.Option(None, help="Virgülle ayrılmış model anahtarları (varsayılan: tümü)")):
    """Her modelin uç noktasına ulaşılabildiğini ve geçerli JSON döndürdüğünü küçük bir istekle sınar."""
    from .providers import LLMRequest, make_provider
    mcfg = load_models(models)

    async def probe(key):
        spec = mcfg.spec(key)
        try:
            prov = make_provider(spec)
            served = None
            if spec.provider == "openai_compat":
                served = [m.id async for m in prov.client.models.list()]
            res = await prov.complete(LLMRequest(key, "Yalnızca JSON döndür.",
                                                 [{"role": "user", "content": 'Şunu aynen döndür: {"ok": true}'}]))
            status = "HATA: " + res.error if res.error else ("JSON tamam" if '"ok"' in res.text else f"beklenmeyen: {res.text[:80]}")
            # Bağlam uzunluğu testi: istemin EN BAŞINA bir kod konur, ~3.500 token dolgu eklenir.
            # Sunucu bağlamı kesiyorsa (ör. Ollama varsayılan num_ctx) kod kaybolur -> rubrik de kaybolur.
            filler = " ".join(["Bu cümle bağlam uzunluğu testi için eklenmiş dolgu metnidir."] * 200)
            long = await prov.complete(LLMRequest(key, "Yalnızca JSON döndür.", [{"role": "user", "content":
                   f"GİZLİ KOD: KESTANE-7351.\n{filler}\nMetnin EN BAŞINDA verilen gizli kodu "
                   '{"kod": "<kod>"} biçiminde döndür.'}]))
            ctx_ok = "7351" in (long.text or "")
            status += f" | uzun istem ({long.input_tokens} token): " + ("bağlam TAMAM" if ctx_ok else
                      "BAĞLAM KESİLİYOR olabilir — sunucuda bağlam uzunluğunu ≥ 8192 yapın")
            return key, spec.model, res.model_version_returned, served, status, round(res.latency_s, 2)
        except Exception as e:
            return key, spec.model, None, None, f"HATA: {type(e).__name__}: {str(e)[:150]}", None

    async def run_all():
        ks = keys.split(",") if keys else list(dict.fromkeys([*mcfg.scorers, mcfg.aggregator]))
        return [await probe(k) for k in ks]

    for key, model, returned, served, status, lat in asyncio.run(run_all()):
        typer.echo(f"[{key}] {model} -> {status} (dönen sürüm: {returned}, gecikme: {lat}s)")
        if served is not None and model not in served:
            typer.echo(f"   UYARI: sunucuda sunulan modeller: {served}")


@app.command()
def benchmark(models: Path = ModelsOpt,
              n: int = typer.Option(2, help="Soru başına ölçüm yanıtı sayısı (model başına çağrı = n × soru sayısı)"),
              n_gold: int = typer.Option(1200, help="Planlanan altın set büyüklüğü (gerçek çalışma: 4 × 300)"),
              n_all: int = typer.Option(3200, help="Planlanan toplam yanıt sayısı"),
              condition: str = typer.Option("ablation", help="ablation | ablation_core"),
              keys: Optional[str] = typer.Option(None, help="Yalnızca bu modelleri ölç (ör. tek sunucuda önce "
                                                 "puanlayıcılar, birleştirici ayrı)")):
    """Her modelin CPU sunucusundaki hızını ölçer ve tüm çalışmanın süresini tahmin eder."""
    from .benchmark import measure, project, workload
    from .engine import CallEngine
    from .layers import PromptRenderer
    from .manifest import new_run_id, write_manifest
    from .utils import df_to_markdown, write_table
    exp, bank, mcfg, responses = _prepare("all", models)
    sample = responses.groupby("item_id").head(n)
    run_id = new_run_id("benchmark")
    write_manifest(run_id, exp.path("logs_dir"), exp.path("results_dir"),
                   [str(items_path()), str(models), "config/experiment.yaml"], exp.seeds,
                   {"condition": "benchmark", "n_per_item": n, "models": mcfg.model_dump(mode="json")})
    engine = CallEngine(mcfg, run_id, exp.path("cache"), exp.path("logs_dir"))
    renderer = PromptRenderer(rationale_style=exp.prompt_options.get("rationale_style", "standard"))
    speed = asyncio.run(measure(sample, bank, mcfg, engine, renderer, run_id,
                                keys.split(",") if keys else None))
    typer.echo("ÖLÇÜLEN HIZ (gerçek istemler, Katman 1):\n" + df_to_markdown(speed, ".1f"))
    if (speed.valid < speed.calls).any():
        typer.echo("UYARI: bazı ölçüm çağrıları geçersiz/başarısız (first_error sütunu). Önce `check-models` çalıştırın.",
                   err=True)
    layer, phase = project(workload(n_gold, n_all, mcfg.scorers, mcfg.aggregator, condition), speed)
    typer.echo("KATMAN BAŞINA DUVAR SAATİ (puanlayıcılar ayrı sunucularda paralel):\n" + df_to_markdown(layer, ".1f"))
    typer.echo("TAHMİNİ TOPLAM SÜRE:\n" + df_to_markdown(phase, ".1f"))
    out = exp.path("results_dir") / "benchmark"
    write_table(speed, out / "speed")
    write_table(layer, out / "projection_by_layer")
    write_table(phase, out / "projection_total")
    typer.echo(f"Not: K2/K3 istemleri K1'den ~%30 uzundur; tahmin K1 hızına dayanır. Kayıt: logs/{run_id}/")


@app.command()
def demo(n_students: int = typer.Option(50, help="Sentetik öğrenci sayısı"),
         models: Path = typer.Option("config/models.mock.yaml", "--models", help="Model paneli (varsayılan: sahte)"),
         real_embeddings: bool = typer.Option(False, help="Gerçek gömme modelleri (Hugging Face; ~10 GB indirir)")):
    """Sentetik veriyle UÇTAN UCA deneme (Windows/macOS/Linux). Mevcut işlenmiş veriyi ve sonuçları değiştirir."""
    import subprocess
    import sys
    raw, truth = Path("data/raw/moodle_export.csv"), Path("data/synthetic/latent_truth.csv")
    if raw.exists() and not truth.exists():
        typer.echo("data/raw/moodle_export.csv sentetik görünmüyor; gerçek verinin üzerine yazmamak için durdu.", err=True)
        raise typer.Exit(1)
    env_path = Path(".env")
    if "MAPPING_KEY=" not in (env_path.read_text(encoding="utf-8") if env_path.exists() else "") or \
            not os.environ.get("MAPPING_KEY"):
        from .anonymize import generate_key
        key = os.environ.get("MAPPING_KEY") or generate_key()
        text = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
        text = "\n".join(ln for ln in text.splitlines() if not ln.startswith("MAPPING_KEY="))
        env_path.write_text((text + "\n" if text else "") + f"MAPPING_KEY={key}\n", encoding="utf-8")
        os.environ["MAPPING_KEY"] = key
    _fetch_dictionary()
    # Sentetik deneme her zaman sentetik 4 soruluk rubrikle çalışır (gerçek çalışmanın soru dosyasından bağımsız)
    os.environ["SCORING_ITEMS"] = "config/items.yaml"

    def step(title: str, args: list[str]):
        typer.echo(f"\n== {title} ==")
        code = subprocess.call(args)
        if code != 0:
            typer.echo(f"Adım başarısız: {title} (çıkış {code})", err=True)
            raise typer.Exit(code)

    py, cli = sys.executable, [sys.executable, "-m", "scoring.cli"]
    step("1/9 Sentetik sınav dışa aktarımı", [py, "scripts/make_synthetic.py", "--n-students", str(n_students)])
    step("2/9 Anonimleştirme ve maskeleme", [*cli, "anonymize", "--no-consent-filter"])
    step("3/9 Sentetik resmî not", [py, "scripts/simulate_human_scores.py", "--stage", "official"])
    step("4/9 Altın set ve katlar", [*cli, "sample-gold", "--synthetic"])
    step("5/9 Sentetik iki puanlayıcı + hakem", [py, "scripts/simulate_human_scores.py", "--stage", "gold"])
    step("6/9 Ablasyon koşulları", [*cli, "run-ablation", "--models", str(models), "-y", "--no-evaluate",
                                    *([] if real_embeddings else ["--offline-embedding-demo"])])
    step("7/9 Kararlılık (2. puanlama)", [*cli, "score", "--condition", "stability", "--replicate", "2",
                                          "--models", str(models), "-y"])
    step("8/9 Değerlendirme", [*cli, "evaluate"])
    step("9/9 Yanlılık verisi", [*cli, "export-bias-data"])
    typer.echo("\nBitti. Sonuçlar: results/   Arayüz: uv run scoring ui --open")


def _fetch_dictionary() -> None:
    """Türkçe Hunspell sözlüğü (yazım hatası sayımı için); indirilemezse sayım NA olur."""
    import urllib.request
    dest = Path("data/resources/hunspell_tr")
    if (dest / "index.dic").exists():
        return
    dest.mkdir(parents=True, exist_ok=True)
    base = "https://raw.githubusercontent.com/wooorm/dictionaries/main/dictionaries/tr/"
    try:
        for f in ("index.aff", "index.dic", "license"):
            urllib.request.urlretrieve(base + f, dest / f)
    except Exception as e:  # ağ yoksa deneme yine çalışır
        typer.echo(f"Sözlük indirilemedi ({type(e).__name__}); yazım hatası sayımı NA olacak.", err=True)


def _streamlit(script: str, port: int, host: str, open_browser: bool):
    import subprocess
    import sys
    try:
        import streamlit  # noqa: F401
    except ImportError:
        typer.echo("Arayüz için: uv sync --extra ui", err=True)
        raise typer.Exit(1)
    app_path = Path(__file__).with_name(script)
    url = f"http://{host}:{port}"
    typer.echo(f"Arayüz: {url}   (uzak sunucuda: ssh -N -L {port}:127.0.0.1:{port} kullanici@sunucu)")
    if open_browser:
        # Streamlit'in "headless=false" kipi ilk açılışta e-posta sorar; bunun yerine tarayıcıyı kendimiz açıyoruz.
        import threading
        import webbrowser
        threading.Timer(3.0, lambda: webbrowser.open(url)).start()
    raise typer.Exit(subprocess.call([sys.executable, "-m", "streamlit", "run", str(app_path),
                                      "--server.address", host, "--server.port", str(port),
                                      "--server.headless", "true",
                                      "--browser.gatherUsageStats", "false",
                                      "--client.toolbarMode", "minimal"]))


@app.command()
def ui(port: int = typer.Option(8501, help="Arayüz portu"),
       host: str = typer.Option("127.0.0.1", help="Yalnızca yerel erişim için 127.0.0.1 bırakın"),
       open_browser: bool = typer.Option(False, "--open", help="Tarayıcıyı otomatik aç (masaüstü bilgisayar)")):
    """Gelişmiş araştırma arayüzü: gerçek veri akışı, sonuç tabloları, model testi, sentetik deneme."""
    _streamlit("ui.py", port, host, open_browser)


@app.command()
def basit(port: int = typer.Option(8501, help="Arayüz portu"),
          host: str = typer.Option("127.0.0.1", help="Yalnızca yerel erişim için 127.0.0.1 bırakın"),
          open_browser: bool = typer.Option(False, "--open", help="Tarayıcıyı otomatik aç")):
    """Basit puanlama ekranı: sorular + doğru cevaplar + öğrenci cevapları -> puanlar (tek sayfa)."""
    _streamlit("basit.py", port, host, open_browser)


def _gold_context():
    from .data import gold_consensus, load_human_scores, load_responses
    exp, bank = load_experiment(), load_items()
    responses = load_responses(exp.path("responses"))
    folds = pd.read_csv(exp.path("gold_folds"), dtype={"response_id": str, "student_code": str})
    consensus = gold_consensus(load_human_scores(exp.path("human_scores")), exp.gold["consensus"],
                               exp.aggregation["rounding"])
    consensus = consensus[consensus.response_id.isin(folds.response_id)]
    return exp, bank, responses, folds, consensus


@app.command("embed-baseline")
def embed_baseline_cmd(offline_demo: bool = typer.Option(False, help="HuggingFace erişimi yoksa TF-IDF DEMO kodlayıcı"),
                       models_subset: Optional[str] = typer.Option(None, help="Virgülle ayrılmış model adları (alt küme)")):
    """Gömme tabanlı karşılaştırma koşulu (altın set, aynı katlar)."""
    from .data import criteria_frame
    from .embedding_baseline import (SentenceTransformerEncoder, TfidfDemoEncoder, cv_embedding_scores,
                                     log_embedding_run, similarity_features)
    from .leakage import check_leakage
    from .manifest import new_run_id, write_manifest
    exp, bank, responses, folds, consensus = _gold_context()
    check_leakage(bank, responses, set(folds.response_id))
    gold = responses[responses.response_id.isin(folds.response_id)]
    emb = exp.embedding
    if offline_demo:
        corpus = list(responses.text) + [a.text for it in bank.items for a in it.anchors] + \
                 [it.reference_answer or "" for it in bank.items]
        encoders, condition = [TfidfDemoEncoder(corpus=corpus)], "embedding_tfidf_demo"
    else:
        specs = emb["models"]
        if models_subset:
            keep = set(models_subset.split(","))
            specs = [m for m in specs if m["name"] in keep]
        encoders = [SentenceTransformerEncoder(m["name"], m.get("query_prefix", ""), m.get("passage_prefix", ""),
                                               cache_dir="data/derived/embedding_cache",
                                               forbidden=emb.get("forbidden_patterns"), revision=m.get("revision"))
                    for m in specs]
        condition = "embedding"
    run_id = new_run_id(condition)
    write_manifest(run_id, exp.path("logs_dir"), exp.path("results_dir"),
                   [str(items_path()), "config/experiment.yaml"], exp.seeds,
                   {"condition": condition, "encoders": [{"name": e.name, "revision": getattr(e, "revision", None)}
                                                          for e in encoders]})
    feats = similarity_features(gold, bank, encoders, emb.get("softmax_temperature", 0.05))
    y = consensus[["response_id", "criterion_id", "consensus"]].rename(columns={"consensus": "y"})
    preds, coefs = cv_embedding_scores(feats, y, folds, criteria_frame(bank)[["item_id", "criterion_id", "score_min", "score_max"]],
                                       level=emb.get("ordinal_level", "item"), l2=emb.get("ordinal_l2", 1.0))
    preds = log_embedding_run(run_id, exp.path("logs_dir"), preds, [e.name for e in encoders], condition)
    preds.assign(condition=condition).to_csv("data/derived/embedding_preds.csv", index=False)
    coefs.to_csv(exp.path("results_dir") / "embedding_ordinal_coefficients.csv", index=False)
    typer.echo(f"{condition}: {preds.pred.notna().sum()} / {len(preds)} ölçüt puanı tahmin edildi (run {run_id})")


@app.command("build-conditions")
def build_conditions_cmd(models: Path = ModelsOpt, replicate: int = 1):
    """Ham puanlardan tüm ablasyon koşullarının puanlarını (aynı katlarla) üretir."""
    from .ablation import build_condition_scores, summarize_weights
    from .pipeline import load_raw_scores
    from .utils import write_table
    exp, bank, responses, folds, consensus = _gold_context()
    mcfg = load_models(models)
    raw = load_raw_scores(exp.path("raw_scores"))
    emb_path = Path("data/derived/embedding_preds.csv")
    emb, emb_cond = None, "embedding"
    if emb_path.exists():
        emb = pd.read_csv(emb_path, dtype={"response_id": str, "call_id": str})
        emb_cond = emb.condition.iloc[0]
    cond, weights = build_condition_scores(raw, consensus, folds, responses, bank, mcfg.scorers, mcfg.aggregator,
                                           exp.aggregation["rounding"], exp.aggregation["weights_level"],
                                           replicate, emb, emb_cond)
    cond.to_csv(exp.path("condition_scores"), index=False)
    if not weights.empty:
        weights.to_csv(exp.path("results_dir") / "weights_by_fold.csv", index=False)
        write_table(summarize_weights(weights), exp.path("results_dir") / "weights_variability")
    typer.echo(f"{cond.condition.nunique()} koşul -> {exp.path('condition_scores')}")
    typer.echo("Koşullar: " + ", ".join(sorted(cond.condition.unique())))


@app.command("run-ablation")
def run_ablation(models: Path = ModelsOpt, yes: bool = typer.Option(False, "--yes", "-y"),
                 no_batch: bool = False, offline_embedding_demo: bool = typer.Option(False),
                 skip_embedding: bool = False, evaluate_after: bool = typer.Option(True, "--evaluate/--no-evaluate"),
                 limit: Optional[int] = None, sequential_models: bool = typer.Option(False)):
    """Tüm ablasyon koşullarını tek komutla üretir: LLM katmanları + gömme koşulu + koşul puanları (+ değerlendirme)."""
    score(condition="ablation", subset="gold", models=models, replicate=1, yes=yes, no_batch=no_batch, limit=limit,
          sequential_models=sequential_models, only_models=None, max_layer=3)
    if not skip_embedding:
        embed_baseline_cmd(offline_demo=offline_embedding_demo, models_subset=None)
    build_conditions_cmd(models=models, replicate=1)
    if evaluate_after:
        evaluate_cmd(bootstrap_reps=None)


@app.command("evaluate")
def evaluate_cmd(bootstrap_reps: Optional[int] = typer.Option(None, help="Varsayılan: experiment.yaml (2000)")):
    """Tüm koşullar için uyum metrikleri, GA'lar, W-X-B tablosu, eşleştirilmiş farklar ve grafikler -> results/."""
    from .engine import load_call_ids
    from .evaluate import enforce_logged, evaluate
    from .pipeline import load_raw_scores
    exp, bank, responses, folds, consensus = _gold_context()
    ev = exp.evaluation
    cond = pd.read_csv(exp.path("condition_scores"), dtype={"response_id": str, "call_ids": str})
    cond, excluded = enforce_logged(cond, load_call_ids(exp.path("logs_dir")))
    if len(excluded):
        typer.echo(f"UYARI: kaydı olmayan {len(excluded)} puan raporlamadan çıkarıldı (results/excluded_unlogged.csv)", err=True)
    excluded.to_csv(exp.path("results_dir") / "excluded_unlogged.csv", index=False)
    wpath = exp.path("results_dir") / "weights_by_fold.csv"
    tables = evaluate(cond, consensus, responses, bank, exp.path("results_dir"),
                      bootstrap_reps or ev["bootstrap_reps"], exp.seeds["bootstrap"], ev["ci"], ev["reference"],
                      ev["thresholds"], ev["paired_comparisons"], raw=load_raw_scores(exp.path("raw_scores")),
                      manifests_dir=exp.path("results_dir") / "manifests",
                      weights=pd.read_csv(wpath) if wpath.exists() else None)
    from .utils import df_to_markdown
    typer.echo(df_to_markdown(tables["summary_total_pooled"]))
    typer.echo(f"Tablolar ve grafikler: {exp.path('results_dir')}/")


@app.command("check-canary")
def check_canary_cmd(canary_file: Path = typer.Option("config/canary.local.yaml", help="Gizli işaret dosyası")):
    """Yanıtlarda gizli işaret (kanarya) izlerini arar: soru bir YZ'ye kopyalanıp yapıştırılmış olabilir."""
    from .canary import flag_responses, load_canaries, summary
    from .data import load_responses
    from .utils import df_to_markdown, write_table
    canaries = load_canaries(canary_file)
    if not canaries:
        typer.echo(f"İşaret dosyası yok ya da boş: {canary_file} (örnek: config/canary.example.yaml)", err=True)
        raise typer.Exit(1)
    exp = load_experiment()
    responses = load_responses(exp.path("responses"))
    responses = responses[~responses.is_empty]
    flags = flag_responses(responses, canaries)
    out = Path("data/derived/canary_flags.csv")       # yanıt kodlu liste: gizli (gitignore)
    out.parent.mkdir(parents=True, exist_ok=True)
    flags.to_csv(out, index=False)
    summ = summary(flags)
    write_table(summ, exp.path("results_dir") / "canary_summary")   # yalnızca sayımlar
    typer.echo(df_to_markdown(summ, ".1f"))
    typer.echo(f"İşaretli yanıt listesi (gizli): {out}\nNot: eşleşme kanıt değil, işarettir.")


@app.command("export-bias-data")
def export_bias_data_cmd():
    """R'daki karma model için düz yanlılık veri dosyası (+ metin öznitelikleri)."""
    from .evaluate import export_bias_data
    from .text_features import SpellChecker, text_features
    exp, bank, responses, folds, consensus = _gold_context()
    cond = pd.read_csv(exp.path("condition_scores"), dtype={"response_id": str})
    gold = responses[responses.response_id.isin(folds.response_id)]
    checker = SpellChecker()
    feats = text_features(gold, checker)
    from .canary import flag_responses, load_canaries
    canaries = load_canaries()
    if canaries:   # gizli işaret izi taşıyan yanıtlar analizde ayrıca ele alınabilsin
        feats = feats.merge(flag_responses(gold, canaries)[["response_id", "canary_hit"]], on="response_id", how="left")
    p1, p2 = export_bias_data(cond, consensus, responses, bank, feats, exp.path("results_dir") / "bias", checker.method)
    typer.echo(f"Yazım denetimi: {checker.method}\n-> {p1}\n-> {p2}\nÖrnek R betiği: scripts/bias_model.R")


@app.command("final-scores")
def final_scores_cmd(models: Path = ModelsOpt):
    """Tam çerçeve ile operasyonel puanlar: altın set için kat dışı (CV) tahminler, diğer yanıtlar için tüm altın
    set üzerinde öğrenilen ağırlıklar. Önce `score --condition full --subset all` çalıştırılmalıdır."""
    from .ablation import build_condition_scores
    from .aggregation import full_data_weights, round_clip_series, weighted_predict
    from .data import criteria_frame
    from .pipeline import load_raw_scores
    exp, bank, responses, folds, consensus = _gold_context()
    mcfg = load_models(models)
    raw = load_raw_scores(exp.path("raw_scores"))
    raw = raw[(raw.replicate == 1) & (raw.variant == "anchored") & (raw.layer == 2) & raw.score.notna()]
    crit = criteria_frame(bank)
    wide = (raw.pivot_table(index=["response_id", "criterion_id"], columns="model_key", values="score", aggfunc="first")
            .reset_index().merge(responses[["response_id", "item_id"]], on="response_id")
            .merge(crit, on=["item_id", "criterion_id"]))
    cols = [m for m in mcfg.scorers if m in wide]
    gw = wide[wide.response_id.isin(folds.response_id)].merge(
        consensus[["response_id", "criterion_id", "consensus"]].rename(columns={"consensus": "y"}))
    W = full_data_weights(gw, cols, exp.aggregation["weights_level"])
    level = exp.aggregation["weights_level"]
    wide["group"] = {"item": wide.item_id, "item_criterion": wide.item_id + "/" + wide.criterion_id,
                     "global": pd.Series("all", index=wide.index)}[level]
    preds = pd.Series(float("nan"), index=wide.index)
    for g, idx in wide.groupby("group").groups.items():
        w = W[W.group == g].set_index("model_key").weight.reindex(cols).to_numpy()
        preds[idx] = weighted_predict(wide.loc[idx, cols].to_numpy(), w)
    wide["score"] = round_clip_series(preds, wide.score_min, wide.score_max, exp.aggregation["rounding"])
    wide["source"] = "tüm-altın-set-ağırlıkları"
    cond, _ = build_condition_scores(load_raw_scores(exp.path("raw_scores")), consensus, folds, responses, bank,
                                     mcfg.scorers, mcfg.aggregator, exp.aggregation["rounding"], level)
    cv = cond[cond.condition == "full"].set_index(["response_id", "criterion_id"]).score
    is_gold = wide.response_id.isin(folds.response_id)
    wide.loc[is_gold, "score"] = [cv.get((r, c)) for r, c in zip(wide.response_id[is_gold], wide.criterion_id[is_gold])]
    wide.loc[is_gold, "source"] = "altın-set-kat-dışı-CV"
    out = wide[["response_id", "item_id", "criterion_id", "score", "source"]]
    out.to_csv("data/derived/final_scores.csv", index=False)
    W.to_csv(exp.path("results_dir") / "weights_full_gold.csv", index=False)
    typer.echo(f"{out.response_id.nunique()} yanıt -> data/derived/final_scores.csv")


def main():
    app()


if __name__ == "__main__":
    main()
