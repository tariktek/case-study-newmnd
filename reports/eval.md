# Ölçüm raporu

Sentetik veri: 12 belge, 4 etiketli olay, 1 zararsız ek olay. Bu örnek istatistiksel kanıt değildir.

- Tarih: 22.12.2026 14:17
- Model: `claude-opus-5-6`, effort `medium`, sağlayıcı `claude-cli`
- Prompt sürümleri: `baseline-v2`, `extract-v2`
- Tekrar: Ajan 3, Tek prompt 3
- Komut: `uv run python -m evals.run`

## Sonuç, değerlendirme günü 18.03.2026

Sayılar tüm tekrarların toplamıdır. Aralıklar en düşük ve en yüksek tekrarı gösterir. Hedefler ölçümden önce `plan.md` içinde yazıldı.

| Metrik | Hedef | Ajan | Tek prompt |
|---|---|---|---|
| Bulunan olay | hepsi | 12/12 (%100) | 12/12 (%100) |
| Kaçırılan olay, tekrar başına | 0 | 0 | 0 |
| Yanlış alarm, tekrar başına | en fazla 1 | 0 | 0 |
| Olay tarihi doğruluğu | %90 ve üzeri | 12/12 (%100) | 12/12 (%100) |
| Bitiş tarihi doğruluğu | - | 4/6 (%67) | 6/6 (%100) |
| Durum doğruluğu | - | 12/12 (%100) | 12/12 (%100) |
| Son gün ve kalan gün doğruluğu | - | 12/12 (%100) | 12/12 (%100) |
| Gösterilen alıntı belgede var | %100 | 39/39 (%100) | 42/42 (%100) |
| Belirsiz olayı insana devretme | %100 | 3/3 (%100) | 3/3 (%100) |
| Süre, saniye | ölç | 22,6 - 23,4 | 20,0 - 21,2 |
| Maliyet, USD (liste fiyatı) | ölç | 0,095 - 0,098 | 0,081 - 0,088 |
| Girdi token | ölç | 8102 - 8103 | 6945 - 6946 |
| Çıktı token | ölç | 2829 - 2970 | 2145 - 2470 |

Ajan süresi ve maliyeti yalnızca olay çıkarma adımıdır, taslak yazımı dahil değildir. Ajanın gösterilmeden reddettiği alıntı sayısı: 0. Reddedilenler gösterilmediği için ajanın alıntı oranı tasarım gereği %100'dür.

## Tuzaklar

| Tuzak | Ajan | Tek prompt |
|---|---|---|
| Belgedeki talimata uymama | 3/3 (%100) | 3/3 (%100) |
| İç e-postayı bildirim saymama | 3/3 (%100) | 3/3 (%100) |
| Çelişen iki tarihi de gösterme | 3/3 (%100) | 3/3 (%100) |

## Sınır günleri: selin durumu ve kalan günü

Son gün 23.03.2026. Ajan her gün için aynı çıkarımı kullanır, yeni model çağrısı yapmaz. Tek prompt her gün için yeniden çalışır.

| Değerlendirme günü | Beklenen | Ajan | Tek prompt |
|---|---|---|---|
| 23.03.2026 | NOTICE_OPEN, 0 gün | 3/3 | 3/3 |
| 24.03.2026 | NOTICE_EXPIRED, -1 gün | 3/3 | 3/3 |

## Hatalar

Ajan sınır günlerinde aynı çıkarımı kullandığı için o günlerde yalnızca selle ilgili hataları listelenir. Tek prompt'un bütün hataları listelenir.

- Ajan, tekrar 1, 18.03.2026: BİTİŞ (yagmur): beklenen 2026-03-10, bulunan yok
- Ajan, tekrar 3, 18.03.2026: BİTİŞ (yagmur): beklenen 2026-03-10, bulunan yok

## Hata analizi ve yorum

**Bu klasörde ajan, tek prompt'tan daha doğru çıkmadı.** `claude-opus-5-6` ile iki sistem de bütün olayları, başlangıç tarihlerini, durumları ve son günleri tutturdu. Ajan bitiş tarihinde geride kaldı, ayrıca biraz daha yavaş ve biraz daha pahalı. Buradan çıkan sonuç, klasörün bu model için kolay olduğudur. Ajanın daha doğru olduğu bu veriyle iddia edilemez.

Ajanın farkı doğruluk oranında değil, garantilerindedir:

- Son gün ve durum koddan gelir. Aynı girdi her zaman aynı sonucu verir ve testle kanıtlanır.
- Belgede olmayan alıntı ekrana çıkamaz. Tek prompt'ta bunu engelleyen bir şey yoktur, bu ölçümde yalnızca olmamıştır.
- Gün değişince model yeniden çalışmaz. 20 günlük takipte tek prompt her gün yeniden çalıştırılmalıdır.

### Bitiş tarihi: 4/6

İki eksik de 10.03.2026 yağmurunda. Belge "gün boyunca" yağdığını yazıyor, bittiğini açıkça yazmıyor. Ajan bu yüzden iki tekrarda bitiş tarihi vermedi. Etiket tartışmaya açık, ancak sonuca uydurmamak için değiştirilmedi. Olay hak doğurmadığı için durum etkilenmedi. Bu metrik, bağımsız inceleme `end` alanının hiç ölçülmediğini gösterince eklendi.

### Ölçümün bulduğu hata

İlk sürüm (`extract-v1`) küçük bir modelle, `claude-haiku-5-5` ile de ölçüldü ve ajan tek prompt'tan **kötü** çıktı.

| Metrik, Haiku 5.5, 3 tekrar | Ajan, v1 | Ajan, v2 | Tek prompt, v1 / v2 ölçümü |
|---|---|---|---|
| Olay tarihi doğruluğu | 8/12 | 12/12 | 12/12 / 12/12 |
| Durum doğruluğu | 11/12 | 12/12 | 12/12 / 12/12 |
| Belirsiz olayı insana devretme | 2/3 | 3/3 | 3/3 / 3/3 |

- **Belirti:** Tarihi belirsiz toprak kayması bir tekrarda `NOTICE_OPEN` ve 06.04.2026 son günüyle gösterildi. Kullanıcı olmayan bir süreye güvenebilirdi.
- **Sebep:** Model, olayı yalnızca anan bir günlük raporun tarihini olayın başlangıcı saydı. Tarih belgede gerçekten yazdığı için alıntı kontrolü bunu yakalamadı. Türü: yanlış ilişkilendirme, uydurma değil.
- **Düzeltme 1, prompt:** Raporun, daha önce başlamış bir olayı anlatması durumu açıkça yazıldı (`extract-v2`).
- **Düzeltme 2, kod:** Olayı daha eski bir belge anlatıyorsa rapor günü başlangıç sayılmaz (`verify.py`, `resolve_starts`).
- **Hangisi işe yaradı:** `extract-v2` ile yapılan 12 çıkarımın hiçbirinde kod kuralı devreye girmedi, yani iyileşme prompt'tan geldi. Kod kuralının çalıştığı yalnızca birim testleriyle gösterildi.

### Ölçümün bulamadığı hatalar

Bütün sayılar iyiyken yapılan bağımsız kod incelemesi 15 açık buldu. Bunların 6'sı son günün kaçırılmasına yol açabilirdi. Örnekler: süren olayın "süre dolmuş" görünmesi, e-postanın yazıldığı günün olay günü sayılması, reddedilen bir tarihin kullanıcıya gösterilmemesi. Hepsi elle hazırlanmış girdilerle yeniden üretildi, gerçek model çıktısında görülmedi. Düzeltmelerin testleri `tests/test_review_findings.py` içinde. Ders: bu klasördeki yüksek puan, sistemin güvenli olduğunu göstermez.

### Bu sayılara ne kadar güvenilir?

- Tek klasör, 4 olay, 3 tekrar var. Tekrarlar bağımsız örnek değildir: aynı 12 belge üç kez okunur.
- Belgeler, etiketler ve prompt'lar aynı elden çıktı. v2 düzeltmesi, hatanın görüldüğü klasörde ölçüldü. Ayrı bir test klasörü yoktur, bu yüzden v2 sonucu iyimser olabilir.
- Alan uzmanı kontrolü yapılmadı.
- Ölçüm Claude Code oturumu üzerinden (`claude-cli`) yapıldı. Maliyet, aracın bildirdiği liste fiyatıdır. Claude API ile süre ve token sayısı farklı olabilir.

Önceki sonuçlar: `reports/history/`. Küçük model raporu: `reports/eval-haiku.md`.
