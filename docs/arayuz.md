# Arayüz

## Kendi bilgisayarınızda deneme (Windows / macOS / Linux)

Sahte modellerle denemek için GPU, model indirme ya da sunucu gerekmez. Yaklaşık 1 GB disk ve internet bağlantısı
yeterlidir.

1. `puanlama.zip` dosyasını bir klasöre çıkarın (sağ tık > **Tümünü ayıkla**).
2. Klasörü açın ve işletim sisteminize göre başlatın:
   - **Windows:** `GELISMIS_ARAYUZ_Windows.bat` dosyasına çift tıklayın. Windows "korunan bilgisayar" uyarısı verirse
     **Ek bilgi > Yine de çalıştır** deyin.
   - **macOS:** `ARAYUZU_AC_Mac.command` dosyasına **sağ tıklayıp Aç**'ı seçin. İlk seferde macOS "geliştirici
     doğrulanamadı" uyarısı verirse yine **Aç**'a basın; sonraki açılışlarda çift tıklamak yeterlidir. Olmazsa
     klasörde Terminal açıp `bash arayuzu_ac.sh` yazın.
   - **Linux:** klasörde bir terminal açıp `bash arayuzu_ac.sh` yazın.
3. İlk açılışta `uv` ve Python ortamı kurulur (birkaç dakika). Ardından tarayıcıda arayüz açılır
   (`http://127.0.0.1:8501`).
4. Kenar çubuğunda **Sahte modeller** seçili kalsın. **Yanıt dene** sekmesinde bir soru seçip **Hazır örnek
   yükle** listesinden bir örnek yükleyin (ya da kendi yanıtınızı yazın), sonra **Puanla** düğmesine basın.
5. **Sentetik deneme** sekmesinde kutuyu işaretleyip düğmeye basarsanız 50 sentetik öğrenciyle tüm akış yaklaşık
   bir dakikada çalışır. Ardından **Sonuçlar** sekmesinde tablolar güncellenir.

Kapatmak için açılan siyah pencereyi kapatın. Komut satırından aynı işler: `uv run scoring demo` (sentetik
deneme) ve `uv run scoring ui --open` (arayüz).

> Sahte modeller gerçek dil modeli değildir; puanlar yalnızca akışı ve ekranları göstermek içindir.

**"LOCAL_BASE_URL tanımlı değil" ya da "sunucuya bağlanılamadı" hatası** alırsanız, kenar çubuğunda gerçek model
isteyen bir panel seçilmiştir. Kurulum yapmadan denemek için **Sahte modeller** panelini seçin.

## Kendi sorularınız, cevap anahtarı ve notlandırma

1. **Sorular** sekmesi: Soru 1 ve Soru 2'nin metnini yazın. Her soru için ölçütleri (neye puan verileceği) ve her
   ölçütün en yüksek puanını belirleyin. Varsayılan tek ölçüt "Doğruluk ve kapsam", 0–4 puandır. Satır ekleyip
   silebilirsiniz. Soru 2 istenirse kapatılabilir.
2. **Cevap anahtarı** sekmesi: Her soru için en doğru cevabı ve isteğe bağlı temel noktaları yazın.
   **Kaydet**'e basın.
   - Sorular `config/items.kullanici.yaml` dosyasına yazılır ve etkin soru dosyası olur.
   - Cevap anahtarı modellere istemde gösterilir. Modeller yanıtı onunla karşılaştırır, aynı bilgiyi farklı
     sözcüklerle veren yanıtları da doğru sayar.
   - **Hazır sorulara dön** ile halüsinasyon ve etik soruları yeniden etkin olur.
3. **Notlandır** sekmesi (en sonda): Yanıtları yazıp **Notlandır**'a basın. Seçili paneldeki modeller puanlar.
   Ölçüt puanları, gerekçeler, toplam puan ve 100 üzerinden not gösterilir.
   - Tek modelde yalnızca bağımsız puanlama yapılır.
   - İki ve daha fazla modelde iki seçenek vardır: tam puanlama (bağımsız puanlama → revizyon → birleştirici)
     ya da hızlı puanlama (yalnızca bağımsız puanlama ve ortalama).

## Büyük dil modelleri: indirme ve kullanma (Modeller sekmesi)

Modeller **Ollama** ile bilgisayarınızda çalışır; yanıtlar internete gönderilmez. İnternet yalnızca modeli bir kez
indirmek için gerekir.

1. **Ollama'yı kurun.** Modeller sekmesi, Ollama çalışmıyorsa kurulum bağlantısını gösterir.
   - **Windows:** Sekmedeki **Ollama'yı kur (winget)** düğmesini kullanın ya da
     [OllamaSetup.exe](https://ollama.com/download/windows) dosyasını indirip kurun.
   - Kurulumdan sonra **Yeniden denetle**'ye basın.
2. **Model indirin.**
   - Listeden **İndir** kutularını işaretleyip **Seçilenleri indir**'e basın; ilerleme çubuğu görünür.
   - Listede olmayan bir modeli Ollama adıyla da yazabilirsiniz.
   - Her model için bağlam uzunluğu 8192 olan bir kopya (`<ad>-ctx8k`) kendiliğinden oluşturulur. Bunun için
     `OLLAMA_CONTEXT_LENGTH` ayarı gerekmez.

   | Bilgisayarın belleği (RAM) | Öneri |
   |---|---|
   | 8 GB | `qwen2.5:7b` ya da `gemma3:4b` |
   | 16 GB | `qwen2.5:7b` + `gemma3:12b` |
   | 32 GB ve üstü | `gemma3:27b`, `qwen2.5:32b` |

3. **Kullanılacak modelleri seçin.** Bir, iki ya da daha fazla model seçin. İki ve daha fazla modelde
   birleştiriciyi (son puanı veren model) de seçin. **Bu modellerle puanla**'ya basın.
   - Panel `config/models.kullanici.yaml` dosyasına yazılır.
   - Kenar çubuğunda **Benim modellerim** olarak seçilir.
4. **Bağlantıyı sına** ile modelleri kontrol edin. Ardından **Notlandır**'a geçin.

Bilgisayarda (CPU) her model çağrısı bir-iki dakika sürebilir. Araştırma puanlaması (Gerçek veri sekmesi,
ablasyonlar) en az iki puanlayıcı model ister.

Ollama başka bir bilgisayarda (ör. 64 çekirdekli sunucuda) çalışıyorsa, kenar çubuğundaki `LOCAL_BASE_URL`
alanına adresini yazın (ör. `http://sunucu:11434/v1`). Modeller sekmesi indirmeyi o sunucuda yapar.

## Sunucuda

Tarayıcıdan kullanılan basit bir arayüz:

```bash
uv sync --extra ui          # bir kez (setup_server.sh bunu zaten yapar)
uv run scoring ui           # http://127.0.0.1:8501
```

Arayüz yalnızca sunucunun kendisinden erişilebilir (`127.0.0.1`). Kendi bilgisayarınızdan açmak için bir SSH
tüneli kurun, sonra tarayıcıda `http://localhost:8501` adresini açın:

```bash
ssh -N -L 8501:127.0.0.1:8501 kullanici@sunucu
```

## Sekmeler

| Sekme | Ne işe yarar |
|---|---|
| **Sorular** / **Cevap anahtarı** | Kendi sorularınız, ölçütleri ve en doğru cevap (yukarıya bakın). |
| **Notlandır** | Yanıtları seçili modellerle puanlayıp not verir. |
| **Gerçek veri** | Gerçek öğrenci verisiyle tüm akış, adım adım: dosya yükleme → soru eşleme ve anonimleştirme → gizli işaret taraması → altın set ve puanlayıcı Excel'leri → doldurulmuş Excel'leri yükleme, uyum, hakem dosyası → modellerle puanlama ve değerlendirme (arka planda). Ayrıntı: `docs/gercek_veri_adimlari.md`. |
| **Yanıt dene** | Bir soru seçip yanıt yapıştırırsınız (ya da hazır örnek yüklersiniz). Her modelin Katman 1 ve Katman 2 puanını, ortalama ve ortancayı, birleştiricinin nihai puanını ve tüm gerekçeleri gösterir. Yanıttaki ad, numara ve e-posta gönderilmeden önce maskelenir. |
| **Sonuçlar** | `evaluate` çıktıları: ana tablo, soru bazında QWK, Williamson ve ark. ölçütleri, koşul farkları, ağırlıklar, kararlılık, gerekçe kalitesi, Bland–Altman grafikleri. Tablolar CSV olarak indirilebilir. |
| **Modeller** | Ollama ile model indirme, kullanılacak modelleri seçme; seçili panelin bağlantı, JSON ve bağlam kesilmesi testi. |
| **Sentetik deneme** | Sentetik veriyle tek tuşla uçtan uca çalıştırma (`scoring demo`). Mevcut işlenmiş veriyi değiştirir; gerçek veri varsa kendini kapatır. |

Model paneli kenar çubuğundan seçilir:

- **Sahte modeller:** Kurulum gerektirmez. Yalnızca arayüzü ve akışı denemek içindir; puanlar anlamlı değildir.
- **Gerçek yerel modeller:** Model sunucularının açık olması gerekir. 64 çekirdekli sunucuda tek yanıt denemesi
  için dördünü birlikte başlatın:

```bash
bash scripts/cpu64/start_all_for_ui.sh       # durdurmak: bash scripts/cpu64/stop_servers.sh all
```

CPU'da tek bir yanıtın üç katmandan geçmesi birkaç dakika sürebilir.

## Kayıt ve veri

- Her deneme diğer çalıştırmalar gibi `logs/<çalıştırma>/calls.jsonl` dosyasına kaydedilir ve önbelleğe girer.
- Denemeler araştırma verisine (`data/derived/raw_scores.csv`) ve `results/` klasörüne **yazılmaz**.
- Toplu puanlama için arayüz değil, `scripts/cpu64/run_study.sh` kullanılır.
