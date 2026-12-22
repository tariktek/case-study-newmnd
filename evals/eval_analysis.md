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
