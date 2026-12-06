"""Ollama hazır değilse: kuruluysa kendiliğinden başlatır, değilse tek düğmeyle indirip kurar (iki arayüz ortak)."""
from __future__ import annotations

import sys

import streamlit as st

from scoring import ollama_admin as oa


def ensure_ollama() -> str | None:
    """Ollama sürümünü döndürür; hazır değilse kurulum/başlatma seçeneklerini gösterip None döndürür."""
    ver = oa.version()
    if ver:
        return ver
    exe = oa.find_exe() if oa.is_local() else None
    if exe and not st.session_state.get("_ollama_start_tried"):
        st.session_state["_ollama_start_tried"] = True
        with st.spinner("Ollama başlatılıyor…"):
            if oa.start_server():
                st.rerun()
    if not oa.is_local():
        st.error(f"Ollama sunucusuna ulaşılamıyor: {oa.host()}. Adres doğru mu, sunucu açık mı?")
        return None
    if exe:
        st.error("Ollama kurulu ama çalışmıyor.")
        if st.button("▶ Ollama'yı başlat", type="primary"):
            with st.spinner("Başlatılıyor…"):
                ok = oa.start_server(60)
            if ok:
                st.rerun()
            st.error("Başlatılamadı. Başlat menüsünden **Ollama**'yı açın, sonra sayfayı yenileyin (F5).")
        return None
    st.error("Dil modeli programı **Ollama** bu bilgisayarda kurulu değil. Modeller onunla çalışır "
             "(ücretsiz; cevaplar internete gönderilmez).")
    if sys.platform == "win32":
        if st.button("⬇ Ollama'yı indir ve kur (yaklaşık 1 GB, birkaç dakika)", type="primary"):
            bar = st.progress(0.0, text="Ollama indiriliyor…")

            def prog(stage, done, total):
                if stage == "indir":
                    bar.progress(min(done / total, 1.0) if total else 0.0,
                                 text=f"Ollama indiriliyor… {done / 1e6:.0f}"
                                      + (f" / {total / 1e6:.0f} MB" if total else " MB"))
                elif stage == "kur":
                    bar.progress(1.0, text="Kuruluyor… (Windows izin sorarsa Evet deyin)")
                else:
                    bar.progress(1.0, text="Başlatılıyor…")
            try:
                oa.install_windows(prog)
                st.success("Ollama kuruldu ve çalışıyor.")
                st.rerun()
            except Exception as e:
                bar.empty()
                st.error(f"Kurulamadı: {oa.friendly_error(e)}")
                st.markdown("Elle kurmak için: [OllamaSetup.exe](https://ollama.com/download/windows) dosyasını "
                            "indirip çalıştırın, **Install**'a basın, sonra bu sayfayı yenileyin (F5).")
    elif sys.platform == "darwin":
        st.markdown("[Ollama'yı indirin](https://ollama.com/download/mac), Uygulamalar'a taşıyıp açın, sonra bu "
                    "sayfayı yenileyin.")
    else:
        st.markdown("Terminalde: `curl -fsSL https://ollama.com/install.sh | sh` — sonra bu sayfayı yenileyin.")
    return None
