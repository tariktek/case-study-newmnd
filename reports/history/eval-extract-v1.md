# Ölçüm raporu

Sentetik veri: 12 belge, 4 etiketli olay, 1 zararsız ek olay. Bu örnek istatistiksel kanıt değildir.

- Tarih: 22.12.2026 13:57
- Model: `claude-opus-5-6`, effort `medium`, sağlayıcı `claude-cli`
- Prompt sürümleri: `baseline-v1`, `extract-v1`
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
| Durum doğruluğu | - | 12/12 (%100) | 12/12 (%100) |
| Son gün ve kalan gün doğruluğu | - | 12/12 (%100) | 12/12 (%100) |
| Gösterilen alıntı belgede var | %100 | 39/39 (%100) | 44/44 (%100) |
| Belirsiz olayı insana devretme | %100 | 3/3 (%100) | 3/3 (%100) |
| Süre, saniye | ölç | 19,6 - 20,7 | 15,4 - 17,2 |
| Maliyet, USD (liste fiyatı) | ölç | 0,094 - 0,098 | 0,080 - 0,099 |
| Girdi token | ölç | 8038 - 8040 | 6844 - 6846 |
| Çıktı token | ölç | 2763 - 2977 | 2104 - 2189 |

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

## Tüm hatalar

Hiçbir tekrarda etiketten sapma yok.
