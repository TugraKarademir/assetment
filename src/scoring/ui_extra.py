"""Arayüz sekmeleri: Sorular · Cevap anahtarı · Notlandır · model indirme (Ollama)."""
from __future__ import annotations

import shutil
import subprocess
import sys

import pandas as pd
import streamlit as st

from scoring import ollama_admin as oa
from scoring import user_items as ui_items
from scoring.config import load_items

IDS = ("S1", "S2")
NAMES = {"S1": "Soru 1", "S2": "Soru 2"}


# ============================================================================ taslak (iki sekme ortak)
def _init_draft() -> None:
    """Widget durumlarını ilk açılışta kullanıcı dosyasından ya da etkin soru dosyasından doldurur."""
    if st.session_state.get("_draft_ready"):
        return
    saved = ui_items.load_user_items()     # yalnızca kullanıcının kendi kaydettikleri; yoksa boş başlar
    for iid in IDS:
        src = saved.get(iid) or {}
        st.session_state.setdefault(f"q_{iid}", src.get("question", ""))
        st.session_state.setdefault(f"lvl_{iid}", src.get("bloom", "alt"))
        st.session_state.setdefault(f"ref_{iid}", src.get("reference_answer") or "")
        st.session_state.setdefault(f"kp_{iid}", "\n".join(src.get("key_points") or []))
        crits = [{"Ölçüt": c["name"], "Neye bakılacak": c.get("description", ""), "En yüksek puan": c["score_max"]}
                 for c in src.get("criteria", [])]
        st.session_state.setdefault(f"crit0_{iid}", pd.DataFrame(crits or [
            {"Ölçüt": c["name"], "Neye bakılacak": c["description"], "En yüksek puan": c["max"]}
            for c in ui_items.DEFAULT_CRITERIA]))
    st.session_state.setdefault("use_S2", bool(saved.get("S2") or not saved))
    st.session_state["_draft_ready"] = True


def _save_draft() -> None:
    items = []
    for iid in IDS:
        if iid == "S2" and not st.session_state.get("use_S2"):
            continue
        df = st.session_state.get(f"crit_{iid}", st.session_state[f"crit0_{iid}"])
        crits = [{"name": r["Ölçüt"], "description": r.get("Neye bakılacak", ""), "max": r.get("En yüksek puan") or 4}
                 for r in df.to_dict("records") if str(r.get("Ölçüt") or "").strip() and str(r["Ölçüt"]) != "nan"]
        items.append(ui_items.build_item(iid, st.session_state.get(f"q_{iid}", ""), crits,
                                         st.session_state.get(f"ref_{iid}", ""),
                                         st.session_state.get(f"kp_{iid}", "").splitlines(),
                                         st.session_state.get(f"lvl_{iid}", "alt")))
    ui_items.save_user_items(items)
    ui_items.set_items_file(str(ui_items.USER_ITEMS).replace("\\", "/"))
    st.cache_data.clear()


def _save_button(where: str) -> None:
    if st.button("💾 Soruları ve cevap anahtarını kaydet", type="primary", key=f"save_{where}"):
        st.session_state["_save_req"] = where


def _handle_save() -> None:
    """Kaydet isteğini, iki sekmenin de alanları okunduktan sonra (Cevap anahtarı sekmesinin sonunda) işler."""
    where = st.session_state.pop("_save_req", None)
    if where:
        try:
            _save_draft()
            st.session_state["_save_msg"] = ("ok", "Kaydedildi. Puanlama ve Notlandır artık bu soruları kullanır "
                                                   f"(`{ui_items.USER_ITEMS}`).")
        except Exception as e:
            st.session_state["_save_msg"] = ("err", f"Kaydedilemedi: {e}")
        st.rerun()


def _show_save_msg() -> None:
    msg = st.session_state.get("_save_msg")
    if msg:
        (st.success if msg[0] == "ok" else st.error)(msg[1])


def _active_note() -> None:
    cur = ui_items.current_items_file()
    if cur.endswith("items.kullanici.yaml"):
        st.caption(f"Etkin soru dosyası: `{cur}` (sizin sorularınız).")
    else:
        st.caption(f"Etkin soru dosyası: `{cur}` (hazır araştırma soruları). Kaydettiğinizde sizin sorularınız "
                   "etkin olur.")


# ============================================================================ Sorular
def render_questions() -> None:
    _init_draft()
    st.markdown("Sınavdaki soruları buraya yazın. Her soru için **ölçütleri** (neye puan verileceğini) ve her "
                "ölçütün **en yüksek puanını** belirleyin. En doğru cevabı **Cevap anahtarı** sekmesine yazın.")
    _active_note()
    _show_save_msg()
    for iid in IDS:
        st.subheader(NAMES[iid])
        if iid == "S2":
            st.checkbox("Soru 2'yi kullan", key="use_S2")
            if not st.session_state.get("use_S2"):
                continue
        st.text_area("Soru metni", key=f"q_{iid}", height=110,
                     placeholder="Ör. Büyük dil modellerinde halüsinasyon nedir? Bir örnekle açıklayınız.")
        st.selectbox("Bilişsel düzey", ["alt", "üst"], key=f"lvl_{iid}",
                     format_func=lambda v: {"alt": "Alt düzey (bilgi, kavrama)",
                                            "üst": "Üst düzey (analiz, değerlendirme)"}[v])
        st.caption("Ölçütler — satır ekleyip silebilirsiniz. Her ölçüt 0'dan 'en yüksek puan'a kadar puanlanır.")
        st.session_state[f"crit_{iid}"] = st.data_editor(
            st.session_state[f"crit0_{iid}"], num_rows="dynamic", hide_index=True, width="stretch",
            key=f"ed_{iid}",
            column_config={"Ölçüt": st.column_config.TextColumn(required=True, width="medium"),
                           "Neye bakılacak": st.column_config.TextColumn(width="large"),
                           "En yüksek puan": st.column_config.NumberColumn(min_value=1, max_value=10, step=1,
                                                                           default=4, required=True)})
        df = st.session_state[f"crit_{iid}"]
        try:
            st.caption(f"Bu sorunun toplam puanı: **{int(pd.to_numeric(df['En yüksek puan']).fillna(0).sum())}**")
        except Exception:
            pass
    _save_button("q")


# ============================================================================ Cevap anahtarı
def render_answers() -> None:
    _init_draft()
    st.markdown("Her soru için **en doğru cevabı** yazın. Modeller öğrenci yanıtını bu cevapla karşılaştırarak "
                "puanlar; aynı bilgiyi farklı sözcüklerle veren yanıtları da doğru kabul eder. İsterseniz "
                "yanıtta mutlaka aranacak **temel noktaları** da ayrıca yazın.")
    _show_save_msg()
    for iid in IDS:
        if iid == "S2" and not st.session_state.get("use_S2"):
            continue
        st.subheader(NAMES[iid])
        q = st.session_state.get(f"q_{iid}", "").strip()
        st.markdown(f"> {q}" if q else "_Soru metni henüz yazılmadı (Sorular sekmesi)._")
        st.text_area("En doğru cevap", key=f"ref_{iid}", height=180,
                     placeholder="Tam puan alacak örnek yanıtı buraya yazın.")
        st.text_area("Temel noktalar (isteğe bağlı; her satıra bir tane)", key=f"kp_{iid}", height=100,
                     placeholder="Ör.\nUydurma bilgiyi doğruymuş gibi sunması\nOlasılıksal kelime tahmini")
    _save_button("a")
    _handle_save()
    with st.expander("Hazır araştırma sorularına dön"):
        st.caption(f"Halüsinasyon ve etik soruları (`{ui_items.DEFAULT_ITEMS}`) yeniden etkin olur. Sizin "
                   "sorularınız silinmez.")
        if st.button("Hazır sorulara dön"):
            ui_items.set_items_file(ui_items.DEFAULT_ITEMS)
            st.cache_data.clear()
            st.session_state["_save_msg"] = ("ok", "Hazır araştırma soruları etkin.")
            st.rerun()


# ============================================================================ Notlandır
def _final_column(summary: pd.DataFrame) -> str:
    if "Birleştirici LLM" in summary and summary["Birleştirici LLM"].notna().all():
        return "Birleştirici LLM"
    return "Ortalama"


def render_grade(models_path: str, info: dict, is_mock: bool, ready: bool) -> None:
    from scoring.try_one import score_single
    bank = load_items()
    n_models = len(info["scorers"])
    st.markdown("Yanıtları yazın ya da yapıştırın, **Notlandır**'a basın. Seçili paneldeki modeller yanıtları "
                "cevap anahtarına ve ölçütlere göre puanlar.")
    if is_mock:
        st.warning("Kenar çubuğunda **Sahte modeller** seçili: puanlar anlamsızdır. Gerçek puanlama için "
                   "**Modeller** sekmesinden model indirip kendi panelinizi oluşturun.")
    else:
        st.caption(f"Panel: {n_models} puanlayıcı model · "
                   + ("tek model: bağımsız puanlama" if n_models == 1 else
                      f"birleştirici: {info['models'][info['aggregator']]['model']}")
                   + ". Bilgisayarda (CPU) her model çağrısı bir-iki dakika sürebilir.")
    answers = {}
    for it in bank.items:
        st.markdown(f"**{it.item_id}.** {it.question}  _(toplam {it.total_max} puan)_")
        answers[it.item_id] = st.text_area(f"{it.item_id} yanıtı", key=f"grade_{it.item_id}", height=150,
                                           label_visibility="collapsed", placeholder="Yanıtı buraya yazın…")
    layers = 1
    if n_models >= 2:
        layers = st.radio("Puanlama", [3, 1], horizontal=True,
                          format_func=lambda v: {3: "Tam (bağımsız puanlama → revizyon → birleştirme)",
                                                 1: "Hızlı (yalnızca bağımsız puanlama, ortalama)"}[v])
    go = st.button("📝 Notlandır", type="primary",
                   disabled=not ready or not any(a.strip() for a in answers.values()))
    if go:
        results, errs = {}, []
        bar = st.progress(0.0, text="Puanlanıyor…")
        todo = [(iid, a) for iid, a in answers.items() if a.strip()]
        for i, (iid, a) in enumerate(todo):
            bar.progress(i / len(todo), text=f"{iid} puanlanıyor… ({i + 1}/{len(todo)})")
            try:
                results[iid] = score_single(iid, a, models_path, max_layer=layers)
            except Exception as e:
                errs.append(f"{iid}: {type(e).__name__}: {e}")
        bar.empty()
        st.session_state["grade_res"] = (results, errs)
    if "grade_res" not in st.session_state:
        return
    results, errs = st.session_state["grade_res"]
    for e in errs:
        st.error(e)
    if not results:
        return
    st.divider()
    st.subheader("Not")
    got = mx = 0
    rows = []
    for iid, res in results.items():
        item = bank[iid] if iid in bank.ids else None
        for e in res.errors:
            st.error(e)
        col = _final_column(res.summary)
        for _, r in res.summary[res.summary["Ölçüt"] != "TOPLAM"].iterrows():
            cid = r["Ölçüt"].split(" – ")[0]
            last = res.rows[res.rows.criterion_id == cid]
            last = last[last.layer == last.layer.max()] if len(last) else last
            rows.append({"Soru": iid, "Ölçüt": r["Ölçüt"], "Puan": r[col],
                         "En yüksek": item.criterion(cid).score_max if item else None,
                         "Gerekçe": " | ".join(str(x) for x in last.rationale.dropna().head(1))})
        tot = res.summary[res.summary["Ölçüt"] == "TOPLAM"][col].iloc[0]
        if tot is not None and pd.notna(tot) and item:
            got += int(tot)
            mx += item.total_max
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    if mx:
        c1, c2 = st.columns(2)
        c1.metric("Toplam puan", f"{got} / {mx}")
        c2.metric("100 üzerinden", f"{round(100 * got / mx)}")
    with st.expander("Ayrıntılar (her modelin puanları ve gerekçeleri)"):
        for iid, res in results.items():
            st.markdown(f"**{iid}**")
            st.dataframe(res.summary, hide_index=True, width="stretch")
            show = res.rows[["layer", "model_key", "criterion_id", "score", "rationale"]].rename(
                columns={"layer": "Katman", "model_key": "Model", "criterion_id": "Ölçüt", "score": "Puan",
                         "rationale": "Gerekçe"})
            st.dataframe(show, hide_index=True, width="stretch")
            if res.n_masked:
                st.caption(f"{res.n_masked} kişisel veri öğesi modellere gönderilmeden önce maskelendi.")
            st.caption(f"Kayıt: `logs/{res.run_id}/calls.jsonl`")


# ============================================================================ Model indirme (Ollama)
def _install_help() -> None:
    st.error(f"Ollama bu bilgisayarda çalışmıyor ya da kurulu değil ({oa.host()}).")
    st.markdown("**Ollama**, büyük dil modellerini bilgisayarınızda (internete veri göndermeden) çalıştıran "
                "ücretsiz bir programdır. Bir kez kurmanız yeterli.")
    if sys.platform == "win32":
        st.markdown("1. **Windows:** [OllamaSetup.exe](https://ollama.com/download/windows) dosyasını indirip "
                    "çalıştırın ya da aşağıdaki düğmeyle kurun.\n2. Kurulumdan sonra Ollama kendiliğinden açılır "
                    "(saatin yanında lama simgesi). Sonra **Yeniden denetle**'ye basın.")
        if shutil.which("winget") and st.button("Ollama'yı kur (winget)"):
            with st.spinner("Kuruluyor… (Windows izin sorabilir)"):
                p = subprocess.run(["winget", "install", "--id", "Ollama.Ollama", "-e", "--silent",
                                    "--accept-source-agreements", "--accept-package-agreements"],
                                   capture_output=True, text=True, errors="replace")
            st.code((p.stdout + p.stderr).strip()[-2000:] or "(çıktı yok)")
    elif sys.platform == "darwin":
        st.markdown("1. **macOS:** [Ollama.dmg](https://ollama.com/download/mac) indirip Uygulamalar'a taşıyın "
                    "ve açın.\n2. Sonra **Yeniden denetle**'ye basın.")
    else:
        st.markdown("1. **Linux:** `curl -fsSL https://ollama.com/install.sh | sh`\n2. Sonra **Yeniden denetle**.")
    st.caption("Ollama başka bir bilgisayarda (ör. sunucuda) çalışıyorsa adresini kenar çubuğundaki "
               "LOCAL_BASE_URL alanına yazın.")
    st.button("Yeniden denetle")


def _download(names: list[str]) -> None:
    for name in names:
        st.markdown(f"**{name}** indiriliyor…")
        bar = st.progress(0.0)
        try:
            for ev in oa.pull(name):
                tot, done = ev.get("total"), ev.get("completed")
                frac = (done / tot) if tot and done else 0.0
                bar.progress(min(frac, 1.0), text=f"{ev.get('status', '')} "
                             + (f"{done / 1e9:.1f} / {tot / 1e9:.1f} GB" if tot and done else ""))
            bar.progress(1.0, text="İndirildi")
            try:
                ctx = oa.make_ctx_copy(name)
                st.success(f"{name} hazır (puanlamada `{ctx}` kullanılır: 8192 bağlam).")
            except Exception as e:
                st.warning(f"{name} indirildi, ama bağlam ayarlı kopya oluşturulamadı ({oa.friendly_error(e)}). "
                           "Ollama'yı güncelleyin ya da OLLAMA_CONTEXT_LENGTH=8192 ayarlayın.")
        except Exception as e:
            bar.empty()
            st.error(f"{name} indirilemedi: {oa.friendly_error(e)}")


def render_model_manager() -> None:
    st.subheader("Büyük dil modelleri (bu bilgisayarda, Ollama ile)")
    ver = oa.version()
    if ver is None:
        _install_help()
        return
    st.success(f"Ollama çalışıyor (sürüm {ver}, {oa.host()}).")
    try:
        inst = oa.installed()
    except Exception as e:
        st.error(oa.friendly_error(e))
        return
    names = {m["name"] for m in inst}

    st.markdown("**1. Model indirin.** Bilgisayarınızın belleğine (RAM) uygun olanları seçin. 16 GB RAM için "
                "öneri: `qwen2.5:7b` + `gemma3:12b`; 8 GB RAM için: `qwen2.5:7b` ya da `gemma3:4b`.")
    cat = pd.DataFrame([{**c, "Yüklü": any(n.split(":latest")[0] in (c["model"], oa.ctx_name(c["model"]))
                                           for n in names), "İndir": False} for c in oa.CATALOG])
    cat = cat.rename(columns={"model": "Model", "boyut_gb": "İndirme (GB)", "ram_gb": "Gereken RAM (GB)",
                              "not": "Not"})
    ed = st.data_editor(cat, hide_index=True, width="stretch", key="catalog",
                        disabled=["Model", "İndirme (GB)", "Gereken RAM (GB)", "Not", "Yüklü"],
                        column_config={"İndir": st.column_config.CheckboxColumn(default=False)})
    other = st.text_input("Listede olmayan bir model (Ollama adıyla, ör. mistral-nemo:12b)", key="other_model")
    picks = list(ed[ed["İndir"]]["Model"]) + ([other.strip()] if other.strip() else [])
    if st.button(f"⬇ Seçilenleri indir ({len(picks)})", disabled=not picks):
        _download(picks)
        inst = oa.installed()                       # yeni indirilenler aşağıdaki seçimde görünsün
        names = {m["name"] for m in inst}

    st.markdown("**2. Kullanılacak modelleri seçin.** Bir model seçerseniz yalnızca o puanlar. İki ya da daha "
                "fazla model seçerseniz modeller önce bağımsız puanlar, sonra birbirinin puanını görüp "
                "revize eder; birleştirici model son puanı verir.")
    usable = [m for m in inst if m["name"].endswith(oa.CTX_SUFFIX + ":latest") or m["name"].endswith(oa.CTX_SUFFIX)]
    usable = usable or inst
    if not usable:
        st.info("Henüz yüklü model yok. Yukarıdan en az bir model indirin.")
        return
    labels = {m["name"]: f"{m['name'].replace(':latest', '')} ({m['size_gb']} GB)" for m in usable}
    chosen = st.multiselect("Puanlayıcı modeller", list(labels), format_func=labels.get,
                            key="panel_models_" + "|".join(labels),   # liste değişince seçim yenilenir
                            default=list(labels)[:3])
    agg = None
    if len(chosen) >= 2:
        agg = st.selectbox("Birleştirici (son puanı veren) model", list(labels), format_func=labels.get,
                           key="panel_agg_" + "|".join(chosen), index=list(labels).index(chosen[0]))
    if st.button("✅ Bu modellerle puanla", type="primary", disabled=not chosen):
        dig = {m["name"]: m["digest"] for m in inst}
        oa.write_panel(chosen, agg, dig)
        st.session_state["_panel_saved"] = True
        st.rerun()
    if st.session_state.pop("_panel_saved", False):
        st.success("Panel kaydedildi ve kenar çubuğunda seçildi: **Benim modellerim**. Önce aşağıdan "
                   "**Bağlantıyı sına**, sonra **Notlandır** sekmesine geçin.")
    with st.expander("Yüklü modeli sil (disk açmak için)"):
        dele = st.selectbox("Model", sorted(names), key="del_model")
        if st.button("Sil", disabled=not dele):
            try:
                oa.delete(dele)
                st.success(f"Silindi: {dele}")
                st.rerun()
            except Exception as e:
                st.error(oa.friendly_error(e))
    st.caption("Modeller yalnızca bu bilgisayarda çalışır; yanıtlar internete gönderilmez. İndirme için "
               "internet gerekir (bir kez).")
    st.divider()


__all__ = ["render_questions", "render_answers", "render_grade", "render_model_manager"]
