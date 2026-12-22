# Ölçüm raporu

Sentetik veri: 12 belge, 4 etiketli olay, 1 zararsız ek olay. Bu örnek istatistiksel kanıt değildir.

- Tarih: 22.12.2026 14:17
- Model: `claude-haiku-5-5`, effort `medium`, sağlayıcı `claude-cli`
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
| Bitiş tarihi doğruluğu | - | 6/6 (%100) | 6/6 (%100) |
| Durum doğruluğu | - | 12/12 (%100) | 12/12 (%100) |
| Son gün ve kalan gün doğruluğu | - | 12/12 (%100) | 12/12 (%100) |
| Gösterilen alıntı belgede var | %100 | 36/36 (%100) | 44/44 (%100) |
| Belirsiz olayı insana devretme | %100 | 3/3 (%100) | 3/3 (%100) |
| Süre, saniye | ölç | 51,1 - 59,0 | 23,9 - 26,7 |
| Maliyet, USD (liste fiyatı) | ölç | 0,006 - 0,008 | 0,003 - 0,004 |
| Girdi token | ölç | 8128 | 6972 - 6973 |
| Çıktı token | ölç | 12422 - 14920 | 5911 - 6002 |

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

Hiçbir tekrarda etiketten sapma yok.
