# Süre Bekçisi: Plan

## Hedef

Tek link ile gösterilebilen, çalışan ve ölçülmüş bir ajan: repo, canlı demo, 2 dakikalık video ve kısa yazı.

**Hikâye:** Yüksek Fen Kurulu'nun 2021/137 sayılı görüşünde yüklenicinin süre uzatımı talebi, kar yağışı bildirimi 20 gün içinde yapılmadığı için reddedildi. Bu ajan aynı durumu zamanında yakalar.

**Kullanıcı:** Yüklenici firmada sözleşme yöneticisi veya şantiye şefi.

## Kapsam

| Var | Yok |
|---|---|
| Tek sözleşme tipi, YİGŞ madde 29 | FIDIC, özel sözleşmeler |
| Olay bulma, süre hesabı, taslak | Hak kazanılıp kazanılmadığına karar verme |
| İnsan onayı | Otomatik gönderim |
| Türkçe metin tabanlı belgeler | Taranmış belge ve OCR |
| 10 kural vakası, 1 proje klasörü | Çoklu ajan, bilgi grafiği, kullanıcı girişi |

## Aşamalar

Süreler tam gün çalışmaya göre kaba tahmindir.

### 0. Kurulum (yarım gün)
- [x] Repo, `uv`, ruff, pytest, `.env.example`
- [x] `CLAUDE.md` içindeki klasör yapısı
- [x] Madde 29'un güncel resmî metni, kaynağı ve erişim tarihiyle `data/legal/` altında

**Kabul:** Komutlar hatasız çalışıyor. `CLAUDE.md` kural tablosu resmî metinle karşılaştırıldı. (4. fıkra ve 7. fıkranın son cümlesi yalnızca resmî olmayan kopyadan alındı, bkz. `data/legal/madde-29.md`.)

### 1. Kural motoru (yarım gün)
- [x] `models.py`: `Event`, `Notice`, `Evidence`, `Assessment`
- [x] Aşağıdaki 10 vaka JSON olarak
- [x] Önce testler, sonra `rules.py`

**Kabul:** 10 vakanın tamamı geçiyor. LLM kullanılmıyor.

### 2. Sentetik proje klasörü (1 gün)
- [x] 12 belge: sözleşme özeti, 6 günlük rapor, 3 e-posta, 1 resmî yazı, 1 meteoroloji yazısı
- [x] İçine gizlenmiş 4 olay: bildirilmemiş sel, idare kaynaklı gecikme, sıradan yağmur, tarihi belirsiz olay
- [x] Tuzaklar: aynı olayın iki belgede farklı tarihle geçmesi, bildirim sanılabilecek bir iç e-posta, ajana talimat veren bir cümle
- [x] Beklenen sonuçları içeren `expected.json`, ajan yazılmadan önce

**Kabul:** Her belgede "sentetik" ibaresi var. Her olayın doğru alıntısı ve sayfası etiketli.

### 3. Ajan hattı (2 gün)
- [x] `ingest.py` ve `llm.py`
- [x] `extract.py`: şemaya uygun olay ve bildirim çıkarımı
- [x] `verify.py`: alıntı kontrolü (boşluk ve Unicode farklarını tolere eder, kelime farkını etmez)
- [x] `draft.py`: taslaktaki tarih ve maddeler yalnızca `Assessment` içinden gelir
- [x] `pipeline.py`: adım adım iz kaydı

**Kabul:** Bildirilmemiş sel bulunuyor. Belgede olmayan bir alıntı elle verildiğinde reddediliyor.

### 4. Ölçüm (1 gün)
- [x] `evals/run.py` ve Markdown rapor
- [x] Karşılaştırma: aynı belgeler ve aynı modelle tek prompt
- [x] Her sistemi en az 3 kez çalıştır, değişkenliği yaz
- [x] Hata analizi: her hatanın sebebi ve türü

**Kabul:** Rapor tek komutla yeniden üretiliyor. Sonuç kötüyse de yayımlanıyor.

### 5. Ekran ve yayın (1 gün)
- [x] Olay listesi, kalan güne göre sıralı
- [x] Olay detayı: vurgulanmış kaynak cümle, dayanak, eksik belgeler
- [x] Taslağı düzenle, onayla veya reddet. Karar kaydedilir
- [x] Demo tarihi seçilebilir (`as_of`)
- [ ] Canlı demo: yalnızca hazır sentetik klasör, harcama sınırı (kod hazır, yayına alınmadı)

**Kabul:** Projeyi bilmeyen biri 1 dakikada kaçırılmak üzere olan olayı buluyor. (Henüz bir kişiyle denenmedi.)

### 6. Anlatım (1 gün)
- [x] README: sorun, demo linki, mimari, sonuç tablosu, hatalar, sınırlar
- [ ] 2 dakikalık video (metin: `docs/anlatim.md`)
- [ ] Bir sözleşme yöneticisi veya şantiye şefiyle 20 dakikalık görüşme. Yapılamazsa yazıda belirt
- [ ] CV'nin en üstüne tek link

## Kural vakaları

Durum tanımları `CLAUDE.md` içinde. 4 numara gerçek görüşe dayanır, diğerleri sentetiktir.

| # | Olay | Değerlendirme günü veya bildirim | Beklenen |
|---|---|---|---|
| 1 | Sel, 03.03.2026, tek gün | 18.03.2026, bildirim yok | `NOTICE_OPEN`, son gün 23.03.2026, 5 gün kaldı |
| 2 | Aynı sel | 23.03.2026, bildirim yok | `NOTICE_OPEN`, 0 gün kaldı |
| 3 | Aynı sel | 24.03.2026, bildirim yok | `NOTICE_EXPIRED` |
| 4 | Kar, 17.01-19.02.2021 (YFK 2021/137) | Bildirim 26.04.2021 | `NOTICE_EXPIRED` |
| 5 | Sel, 01.04.2026'da başladı, sürüyor | 10.05.2026, bildirim yok | `CONTINUING`, `covered_from` 20.04.2026 |
| 6 | Sel, 01.04-15.04.2026 | 28.04.2026, bildirim yok | `NEEDS_REVIEW` |
| 7 | İdare yer teslimini geciktirdi | Bildirim yok | `NOTICE_NOT_REQUIRED` |
| 8 | Mevsim normalinde yağmur | Bildirim yok | `NOT_QUALIFYING` |
| 9 | Sel, tarih yok ("geçen hafta") | Bildirim yok | `NEEDS_REVIEW` |
| 10 | Sel, 03.03.2026 | Bildirim 20.03.2026 | `NOTICE_GIVEN` |

4 numarada yüklenicinin bildirdiği tarihler Kurul'un tespitinden biraz farklıdır. Etikette Kurul'un tarihleri kullanılır.

## Metrikler

Hedefler başlangıç varsayımıdır, sonuç görüldükten sonra değiştirilmez.

| Metrik | Hedef |
|---|---|
| Kaçırılan gerçek olay | 0 |
| Yanlış alarm | En fazla 1 |
| Olay tarihi doğruluğu | %90 ve üzeri |
| Gösterilen alıntının belgede bulunması | %100 |
| Belirsiz olayda insana devretme | %100 |
| Klasör başına maliyet ve süre | Ölç ve raporla |

Tek klasör ve 4 olay istatistiksel kanıt değildir. Yazıda örnek sayısını yüzdenin yanında ver.

## Riskler

| Risk | Önlem |
|---|---|
| Kural yanlış yorumlanır | Resmî metin, sürüm bilgisi, belirsizde `NEEDS_REVIEW` |
| Sentetik veri fazla kolay olur | Tuzaklar, mümkünse alanı bilen birinin kontrolü |
| Kapsam büyür | Kapsam tablosu dışındakiler "Sonraki adımlar"a |
| Hukuki tavsiye sanılır | Ekranda ve taslakta uyarı, zorunlu onay |

## Sonraki adımlar (ilk sürümden sonra)

1. Yüksek Fen Kurulu görüşlerinden 20-30 etiketli gerçek vaka
2. Mursit ile arama ve başka bir embedding modeliyle karşılaştırma
3. Madde 29 dışındaki bildirim süreleri
4. MCP sunucusu olarak sunma
5. FIDIC, lisanslı metinle

## Kaynaklar

- YFK görüşü 2021/137: https://webdosya.csb.gov.tr/db/yfk/icerikler/asiri-kar-yagisi-sebebe---le-sure-ver-l-p-ver-lemeyeceg--20241007150006.pdf
- Madde 29 (resmî olmayan kopya, doğrulanacak): https://herpoz.com/mevzuat/yapim-isleri-genel-sartnamesi/madde-29/pdf
