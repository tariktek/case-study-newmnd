# Süre Bekçisi

Kamu yapım işlerinde süre uzatımı bildiriminin kaçırılmasını önleyen bir ajan. Proje belgelerini okur, hak doğurabilecek olayı bulur, son bildirim gününü hesaplar, kaynağını gösterir ve bildirim taslağı hazırlar. Kararı insan verir.

NewMind AI Forward Deployed Engineer başvurusu için case study. **Bütün proje belgeleri sentetiktir.**

![Süre Bekçisi ekranı](docs/ekran.png)

## Sorun

Yüksek Fen Kurulu'nun [2021/137 sayılı görüşünde](https://webdosya.csb.gov.tr/db/yfk/icerikler/asiri-kar-yagisi-sebebe---le-sure-ver-l-p-ver-lemeyeceg--20241007150006.pdf) kar yağışı 17.01.2021 ile 19.02.2021 arasında sürdü, yüklenici süre uzatımını 26.04.2021'de istedi. Kurul talebi reddetti, çünkü yazılı bildirim 20 gün içinde yapılmamıştı.

Olay günlük raporda yazar, süreyi ise kimse takip etmez. Süre Bekçisi raporu okur ve süre dolmadan uyarır.

## Hemen deneyin

```bash
uv sync
uv run streamlit run app.py
```

API anahtarı gerekmez. Ekran, gerçek bir model çalıştırmasının kaydını gösterir (`data/recorded/run.json`). Ekran üç adımdır: sorun, bulgu, yazı. Diğer olaylar, şartlar ve iz kaydı "Ayrıntılar" bölümündedir. Orada günü değiştirin: 23.03.2026 son gündür, 24.03.2026'da süre dolar.

## Nasıl çalışır?

```
belgeler -> ingest -> extract (LLM) -> verify (kod) -> rules (kod) -> draft (LLM) -> insan onayı
```

| Adım | Kim yapar | Ne yapar |
|---|---|---|
| `extract` | LLM | Olayları, tarihleri ve bildirimleri birebir alıntıyla çıkarır. Değerlendirme gününü görmez. |
| `verify` | Kod | Alıntı belgede yoksa olayı, tarih alıntıda yazmıyorsa tarihi reddeder ve sebebini kaydeder. |
| `rules` | Kod | Durumu, son günü ve kalan günü hesaplar. |
| `draft` | LLM ve kod | LLM yalnızca olayı anlatır. Tarih ve madde numaralarını kod yazar. Model metninde tarih, dayanak veya alıntıda olmayan bir sayı varsa metin kullanılmaz. |

Emin olunamayan her durum `NEEDS_REVIEW` olur. Uygulama hiçbir yere bir şey göndermez.

## Sonuçlar

`claude-opus-5-6`, 12 belge, 4 olay, her sistem 3 tekrar. Karşılaştırma sistemi, aynı kuralları alan tek bir prompt'tur.

| Metrik | Hedef | Ajan | Tek prompt |
|---|---|---|---|
| Kaçırılan olay | 0 | 0/12 | 0/12 |
| Yanlış alarm | en fazla 1 | 0 | 0 |
| Olay tarihi doğruluğu | %90 ve üzeri | 12/12 | 12/12 |
| Bitiş tarihi doğruluğu | - | 4/6 | 6/6 |
| Gösterilen alıntının belgede bulunması | %100 | 39/39 | 42/42 |
| Belirsiz olayı insana devretme | %100 | 3/3 | 3/3 |
| Klasör başına süre | ölç | 23 sn | 20-21 sn |
| Klasör başına maliyet (liste fiyatı) | ölç | 0,10 USD | 0,08-0,09 USD |

**Ajan bu veride tek prompt'tan daha doğru çıkmadı.** Klasör bu model için kolay kaldı. Bitiş tarihindeki iki eksik, hak doğurmayan yağmur olayındadır ve hiçbir durumu veya son günü değiştirmedi. Ajanın farkı garantilerinde: hesap testle kanıtlanabilir, belgede olmayan alıntı gösterilemez ve gün değişince modeli yeniden çalıştırmak gerekmez.

Küçük bir modelle yapılan ölçüm gerçek bir hata buldu. Günlük raporun tarihi olayın başlangıcı sanılıyor, tarihi belirsiz bir olaya yanlış bir son gün gösteriliyordu. Hata düzeltildi. Ardından yapılan bağımsız kod incelemesi, testlerin kaçırdığı 15 açık buldu, düzeltmelerin her biri için test yazıldı (`tests/test_review_findings.py`). Ayrıntılar: [ölçüm raporu ve hata analizi](reports/eval.md), [küçük model](reports/eval-haiku.md), [önceki sürüm](reports/history).

Bunların yanında kural motoru 10 etiketli vakanın tamamını geçiyor (`data/cases`). 4 numaralı vaka yukarıdaki gerçek görüştür.

## Sınırlar

- Tek klasör ve 4 olay istatistiksel kanıt değildir. Ayrı bir test klasörü ve alan uzmanı kontrolü yoktur.
- Bir sözleşme yöneticisi veya şantiye şefiyle görüşme henüz yapılmadı.
- Yalnızca Yapım İşleri Genel Şartnamesi madde 29. FIDIC ve özel sözleşmeler yok.
- Taranmış belge okunmaz. Metni olmayan sayfa için ekranda uyarı çıkar.
- Yalnızca gün, ay ve yılıyla yazılmış tarihler kabul edilir. "3 Mart" veya "03.03.26" gibi yazımlar incelemeye gider.
- E-posta ile yapılan bildirim otomatik kabul edilmez, incelemeye gider. Resmî yazının muhatabını model okur, ekran kaynağı gösterip kontrol edilmesini ister.
- Word belgesinde onaylanmamış değişiklikler okunmayabilir, uyarı gösterilir.
- Son günün tatile denk gelmesi hesaba katılmaz, uyarı gösterilir.
- 8\. fıkra 01.09.2025'te değişti. Hangi metnin geçerli olduğu ihale ilan tarihine göre seçilir. Bu bir hukuki yorumdur, ekranda belirtilir. Kaynaklar ve doğrulama durumu: [data/legal/madde-29.md](data/legal/madde-29.md).
- Bütün klasör tek istekte okunur. Büyük klasörler için bölme gerekir ve ölçülmedi.
- Çıktı hukuki tavsiye değildir.

## Geliştirme

```bash
uv run pytest                        # gerçek model çağırmaz
uv run ruff check .
uv run python -m evals.run           # modeli çağırır, reports/eval.md dosyasını yazar
uv run python -m evals.run --from-saved
uv run python scripts/record_demo.py # demo kaydını yeniler
```

Model çağıran komutlar için `.env.example` dosyasını `.env` olarak kopyalayın. İki sağlayıcı var:

- `LLM_PROVIDER=anthropic`: Claude API. `ant auth login` veya `ANTHROPIC_API_KEY` gerekir (`ant` CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart).
- `LLM_PROVIDER=claude-cli`: yereldeki Claude Code oturumu. Rapordaki ölçümler bununla yapıldı. Claude API yolu yalnızca sahte sunucuyla test edildi.

`claude-opus-5-6` istekleri Anthropic tarafında 30 gün saklanır. Gerçek proje belgesi kullanmadan önce bunu ve KVKK'yı değerlendirin.

## Canlı demo

Herkese açık yayında şu ayarları kullanın:

| Ayar | Değer | Etkisi |
|---|---|---|
| `PUBLIC_DEMO` | `true` | Ziyaretçi kararları diske yazılmaz, diğer ziyaretçilere görünmez. |
| `ALLOW_LIVE_RUN` | `false` | Model çağrılmaz, maliyet oluşmaz. |
| `MAX_LIVE_USD` | `1.00` | Canlı çalıştırma açılırsa toplam harcama sınırı. Diski sıfırlanan sunucularda sayaç da sıfırlanır, ayrıca sağlayıcı tarafında limit koyun. |
