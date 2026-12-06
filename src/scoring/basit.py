"""BASİT PUANLAMA — tek sayfa:  uv run scoring basit --open

1) Model durumu (gerekirse tek tuşla indirir)  2) Sorular ve doğru cevaplar  3) Öğrenci cevapları (dosya ya da elle)
4) Puanla -> tablo + Excel. Her şey bu bilgisayarda çalışır; cevaplar internete gönderilmez.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)
load_dotenv()

from scoring import ollama_admin as oa  # noqa: E402
from scoring.config import load_models  # noqa: E402

st.set_page_config(page_title="Cevap puanlama", page_icon="📝", layout="centered")
SAVE = Path("config/basit_sorular.json")
PANEL = oa.USER_PANEL
OUT_DIR = Path("PUANLAR")            # puan Excel dosyaları proje klasöründe buraya kaydedilir


def ram_gb() -> float:
    try:
        if sys.platform == "win32":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("m", ctypes.c_ulong), ("t", ctypes.c_ulonglong),
                            ("a", ctypes.c_ulonglong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                            ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("e", ctypes.c_ulonglong)]
            m = MS()
            m.l = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return m.t / 2**30
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    except Exception:
        return 8.0


def default_model() -> str:
    return "qwen2.5:7b" if ram_gb() >= 12 else "qwen2.5:3b"


def load_saved() -> dict:
    try:
        return json.loads(SAVE.read_text(encoding="utf-8"))
    except Exception:
        return {"questions": [{"text": "", "answer": "", "max_points": 10} for _ in range(2)]}


st.title("📝 Cevap puanlama")
st.caption("Soruları ve doğru cevapları yazın, öğrenci cevaplarını yükleyin, **Puanla**'ya basın. Her şey bu "
           "bilgisayarda çalışır; cevaplar internete gönderilmez.")

# ============================================================================ 1. MODEL
st.header("1. Model")
models_path = None
ver = oa.version()
mock = False
if ver is None:
    st.error("Dil modeli programı (Ollama) çalışmıyor.")
    st.markdown("Bu klasördeki **PUANLAMA_BASLAT_Windows.bat** dosyasını çalıştırın: Ollama'yı ve modeli "
                "kendiliğinden kurar. Kurduysanız Ollama'yı Başlat menüsünden açıp sayfayı yenileyin.")
    mock = st.checkbox("Şimdilik model olmadan dene (sahte puanlar; yalnızca ekranı görmek için)")
else:
    inst = oa.installed()
    ready = [m["name"] for m in inst if oa.CTX_SUFFIX in m["name"]]
    if not ready:
        dm = default_model()
        st.warning(f"Henüz model indirilmemiş. Önerilen: **{dm}** (bilgisayarınızın belleğine göre seçildi).")
        if st.button(f"⬇ {dm} modelini indir ve kur", type="primary"):
            bar = st.progress(0.0, text="İndiriliyor…")
            try:
                for ev in oa.pull(dm):
                    tot, done = ev.get("total"), ev.get("completed")
                    if tot and done:
                        bar.progress(min(done / tot, 1.0), text=f"İndiriliyor… {done / 1e9:.1f} / {tot / 1e9:.1f} GB")
                oa.make_ctx_copy(dm)
                st.rerun()
            except Exception as e:
                st.error(f"İndirilemedi: {oa.friendly_error(e)}")
        mock = st.checkbox("Şimdilik model olmadan dene (sahte puanlar)")
    else:
        names = {n: n.replace(oa.CTX_SUFFIX, "").replace(":latest", "") for n in ready}
        agg_default = next((n for n in ready if n.startswith("aya")), None)
        scorer_default = [n for n in ready if n != agg_default][:3] or ready[:1]
        use = st.multiselect("Puanlayacak model(ler)", ready, default=scorer_default, format_func=names.get,
                             key="use_" + "|".join(ready),
                             help="Bir model: model tek başına puanlar. İki ve daha fazla model: modeller önce ayrı "
                                  "puanlar, sonra birbirinin puanını görüp düzeltir, sonunda birleştirici model son "
                                  "puanı verir (katmanlı sistem).")
        agg = None
        if len(use) >= 2:
            opts = ready
            agg = st.selectbox("Son puanı veren model (birleştirici)", opts, format_func=names.get,
                               index=opts.index(agg_default) if agg_default else opts.index(use[0]),
                               key="agg_" + "|".join(ready),
                               help="Puanlayıcıların puanlarını ve gerekçelerini okuyup son puanı verir. "
                                    "Puanlayıcılardan biri de olabilir.")
        if use:
            oa.write_panel(use, agg or use[0], {m["name"]: m["digest"] for m in inst})
            models_path = str(PANEL)
            st.success("✅ Hazır: " + ", ".join(names[u] for u in use)
                       + (f" · birleştirici: {names[agg]} · katmanlı puanlama" if agg else " · tek model"))
        with st.expander("Başka bir model ekle"):
            extra = st.selectbox("Model", [c["model"] for c in oa.CATALOG],
                                 format_func=lambda m: next(f"{c['model']} — {c['boyut_gb']} GB, en az {c['ram_gb']} GB "
                                                            f"RAM. {c['not']}" for c in oa.CATALOG if c["model"] == m))
            if st.button("⬇ İndir ve kur"):
                bar = st.progress(0.0, text="İndiriliyor…")
                try:
                    for ev in oa.pull(extra):
                        tot, done = ev.get("total"), ev.get("completed")
                        if tot and done:
                            bar.progress(min(done / tot, 1.0),
                                         text=f"İndiriliyor… {done / 1e9:.1f} / {tot / 1e9:.1f} GB")
                    oa.make_ctx_copy(extra)
                    st.rerun()
                except Exception as e:
                    st.error(f"İndirilemedi: {oa.friendly_error(e)}")
if mock:
    models_path = "config/models.mock.yaml"
    st.info("Sahte model seçili: puanlar anlamsızdır.")

# ============================================================================ 2. SORULAR
st.header("2. Sorular ve doğru cevaplar")
saved = load_saved()
n_q = st.number_input("Soru sayısı", 1, 5, len(saved["questions"]) or 2)
questions = []
for i in range(int(n_q)):
    prev = saved["questions"][i] if i < len(saved["questions"]) else {"text": "", "answer": "", "max_points": 10}
    st.subheader(f"Soru {i + 1}")
    t = st.text_area("Soru", prev["text"], key=f"q{i}", height=90)
    a = st.text_area("Doğru cevap (tam puan alacak cevap)", prev["answer"], key=f"a{i}", height=120)
    mp = st.number_input("Tam puan", 1, 10, int(prev.get("max_points") or 10), key=f"m{i}")
    questions.append({"text": t, "answer": a, "max_points": int(mp)})
if questions != saved["questions"]:
    SAVE.write_text(json.dumps({"questions": questions}, ensure_ascii=False, indent=1), encoding="utf-8")
q_ok = all(q["text"].strip() and q["answer"].strip() for q in questions)
if not q_ok:
    st.caption("Her soru için soru metnini ve doğru cevabı yazın.")

# ============================================================================ 3. CEVAPLAR
st.header("3. Öğrenci cevapları")
mode = st.radio("Cevaplar", ["Dosyadan (Excel / CSV)", "Elle yaz (tek öğrenci)"], horizontal=True,
                label_visibility="collapsed")
answers = None
label_col = None
if mode.startswith("Elle"):
    vals = {f"S{i + 1}": st.text_area(f"Soru {i + 1} cevabı", key=f"hand{i}", height=110) for i in range(int(n_q))}
    if any(v.strip() for v in vals.values()):
        answers = pd.DataFrame([{"satir": 1, **vals}])
else:
    up = st.file_uploader("Cevap dosyası (Moodle 'Yanıtlar' raporu ya da her soru için bir sütun içeren tablo)",
                          type=["xlsx", "xls", "csv", "numbers"])
    if up is not None and up.name.lower().endswith(".numbers"):
        st.error("Bu bir Apple Numbers dosyası. Numbers'ta açıp Dosya → Şuraya Dışa Aktar → Excel ile kaydedin "
                 "ya da Moodle'dan raporu Excel olarak indirin.")
    elif up is not None:
        from scoring.moodle_io import clean_text, norm_header, read_table
        tmp = Path("data/raw") / ("basit_yuklenen" + Path(up.name).suffix.lower())
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(up.getvalue())
        try:
            df = read_table(tmp)
        except Exception as e:
            st.error(f"Dosya okunamadı: {e}")
            df = None
        if df is not None:
            cols = list(df.columns)
            ans_like = [c for c in cols if re.search(r"(yanit|cevap|response|answer)", norm_header(c))]
            guess = ans_like[-int(n_q):] if len(ans_like) >= n_q else cols[:int(n_q)]
            st.caption(f"{len(df)} satır, {len(cols)} sütun bulundu.")
            pick = {}
            for i in range(int(n_q)):
                pick[f"S{i + 1}"] = st.selectbox(f"Soru {i + 1} cevapları hangi sütunda?", cols,
                                                 index=cols.index(guess[i]) if i < len(guess) else 0, key=f"col{i}")
            nh = {c: norm_header(c) for c in cols}
            first_n = next((c for c in cols if nh[c] in ("adi", "ad", "first name")), None)
            last_n = next((c for c in cols if nh[c] in ("soyadi", "soyad", "last name", "surname")), None)
            if first_n and last_n:
                df["Ad Soyad"] = df[first_n].astype(str) + " " + df[last_n].astype(str)
                cols = cols + ["Ad Soyad"]
                nh["Ad Soyad"] = "ad soyad"
            pri = ["e-posta", "eposta", "email", "ad soyad", "kullanici", "numara", "ogrenci"]
            id_like = sorted([c for c in cols if any(k in nh[c] for k in pri)],
                             key=lambda c: min(i for i, k in enumerate(pri) if k in nh[c]))
            label_col = st.selectbox("Öğrenciyi gösteren sütun (sonuç tablosunda görünür)", ["(yok)"] + cols,
                                     index=(cols.index(id_like[0]) + 1) if id_like else 0)
            label_col = None if label_col == "(yok)" else label_col
            df = df[~df[pick["S1"]].astype(str).str.contains("Genel ortalama|Overall average", case=False)]
            answers = pd.DataFrame({"satir": range(1, len(df) + 1),
                                    **{k: df[c].astype(str).map(clean_text).values for k, c in pick.items()}})
            if label_col:
                answers.insert(1, "Öğrenci", df[label_col].astype(str).values)
            first = st.radio("Kaç cevap puanlansın?", ["İlk 5 (hızlı deneme)", "Tümü"], horizontal=True)
            if first.startswith("İlk"):
                answers = answers.head(5)

# ============================================================================ 4. PUANLA
st.header("4. Puanla")
n_models = len(load_models(models_path).scorers) if models_path else 0
if answers is not None and models_path:
    calls = len(answers) * int(n_q) * (1 if n_models == 1 else 2 * n_models + 1)
    st.caption(f"{len(answers)} öğrenci × {int(n_q)} soru · yaklaşık {calls} model çağrısı"
               + ("" if mock else " · bilgisayarda (GPU olmadan) çağrı başına yaklaşık 1 dakika"))
go = st.button("📝 Puanla", type="primary", disabled=not (models_path and q_ok and answers is not None))
if not models_path:
    st.caption("Önce 1. adımda bir model hazırlayın.")
if go:
    from scoring.simple_score import make_bank, score_answers
    bank = make_bank(questions)
    bar = st.progress(0.0, text="Puanlanıyor…")
    try:
        res, run_id = score_answers(bank, answers, load_models(models_path),
                                    progress=lambda k, n: bar.progress(k / max(n, 1),
                                                                       text=f"Puanlanıyor… {k}/{n}"))
        if "Öğrenci" in answers:
            res.insert(1, "Öğrenci", answers["Öğrenci"].values)
        st.session_state["basit_res"] = (res, run_id, [q["max_points"] for q in questions], list(questions))
        st.session_state.pop("basit_xlsx", None)
    except Exception as e:
        st.error(f"Puanlama yapılamadı: {type(e).__name__}: {e}")
    bar.empty()

if "basit_res" in st.session_state:
    res, run_id, maxes, qs = st.session_state["basit_res"]
    show = res.drop(columns=["satir"]).rename(
        columns={**{f"S{i + 1}": f"Soru {i + 1} ({m})" for i, m in enumerate(maxes)},
                 **{f"S{i + 1}_gerekce": f"Soru {i + 1} gerekçe" for i in range(len(maxes))},
                 "Toplam": f"Toplam ({sum(maxes)})"})
    if "basit_xlsx" not in st.session_state:          # puanlama bitince Excel kendiliğinden kaydedilir
        from datetime import datetime

        from scoring.simple_score import write_excel
        out = OUT_DIR / f"puanlar_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
        st.session_state["basit_xlsx"] = (out, write_excel(show, qs, out))
    out, data = st.session_state["basit_xlsx"]
    st.success(f"Puanlama bitti. Excel dosyası kaydedildi: **{out.resolve()}**")
    st.dataframe(show, hide_index=True, width="stretch")
    tot = pd.to_numeric(res["Toplam"], errors="coerce")
    if tot.notna().any():
        st.metric("Ortalama toplam puan", f"{tot.mean():.1f} / {sum(maxes)}")
    c1, c2 = st.columns(2)
    c1.download_button("⬇ Excel olarak indir", data, out.name, type="primary",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if sys.platform == "win32" and c2.button("📂 Klasörü aç"):
        os.startfile(str(OUT_DIR.resolve()))  # noqa: S606 (yerel bilgisayarda Gezgin'i açar)
    st.caption(f"Tüm model çağrıları kayıtlı: logs/{run_id}/calls.jsonl")

st.divider()
st.caption("Araştırma için gelişmiş arayüz (altın set, puanlayıcı uyumu, ablasyonlar): GELISMIS_ARAYUZ_Windows.bat "
           "ya da `uv run scoring ui`.")
