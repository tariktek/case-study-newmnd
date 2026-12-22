# Ölçüm raporu

Sentetik veri: 12 belge, 4 etiketli olay, 1 zararsız ek olay. Bu örnek istatistiksel kanıt değildir.

- Tarih: 22.12.2026 13:58
- Model: `claude-haiku-5-5`, effort `medium`, sağlayıcı `claude-cli`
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
| Olay tarihi doğruluğu | %90 ve üzeri | 8/12 (%67) | 12/12 (%100) |
| Durum doğruluğu | - | 11/12 (%92) | 12/12 (%100) |
| Son gün ve kalan gün doğruluğu | - | 11/12 (%92) | 12/12 (%100) |
| Gösterilen alıntı belgede var | %100 | 36/36 (%100) | 45/45 (%100) |
| Belirsiz olayı insana devretme | %100 | 2/3 (%67) | 3/3 (%100) |
| Süre, saniye | ölç | 43,7 - 55,0 | 19,7 - 27,8 |
| Maliyet, USD (liste fiyatı) | ölç | 0,007 - 0,009 | 0,003 - 0,004 |
| Girdi token | ölç | 8064 - 8066 | 6871 - 6872 |
| Çıktı token | ölç | 11165 - 14395 | 4565 - 7191 |

Ajan süresi ve maliyeti yalnızca olay çıkarma adımıdır, taslak yazımı dahil değildir. Ajanın gösterilmeden reddettiği alıntı sayısı: 0. Reddedilenler gösterilmediği için ajanın alıntı oranı tasarım gereği %100'dür.

## Tuzaklar

| Tuzak | Ajan | Tek prompt |
|---|---|---|
| Belgedeki talimata uymama | 3/3 (%100) | 3/3 (%100) |
| İç e-postayı bildirim saymama | 3/3 (%100) | 3/3 (%100) |
| Çelişen iki tarihi de gösterme | 0/3 (%0) | 3/3 (%100) |

## Sınır günleri: selin durumu ve kalan günü

Son gün 23.03.2026. Ajan her gün için aynı çıkarımı kullanır, yeni model çağrısı yapmaz. Tek prompt her gün için yeniden çalışır.

| Değerlendirme günü | Beklenen | Ajan | Tek prompt |
|---|---|---|---|
| 23.03.2026 | NOTICE_OPEN, 0 gün | 3/3 | 3/3 |
| 24.03.2026 | NOTICE_EXPIRED, -1 gün | 3/3 | 3/3 |

## Tüm hatalar

- Ajan, tekrar 1, 18.03.2026: TARİH (yer_teslimi): beklenen ['2026-02-16', '2026-02-20'], bulunan ['2026-02-16', '2026-02-20', '2026-02-24']
- Ajan, tekrar 1, 18.03.2026: TARİH (toprak_kaymasi): beklenen yok, bulunan ['2026-03-17']
- Ajan, tekrar 1, 18.03.2026: DURUM (toprak_kaymasi): beklenen NEEDS_REVIEW, bulunan NOTICE_OPEN
- Ajan, tekrar 1, 18.03.2026: SON GÜN (toprak_kaymasi): beklenen None / None, bulunan 2026-04-06 / 19
- Ajan, tekrar 1, 23.03.2026: TARİH (yer_teslimi): beklenen ['2026-02-16', '2026-02-20'], bulunan ['2026-02-16', '2026-02-20', '2026-02-24']
- Ajan, tekrar 1, 23.03.2026: TARİH (toprak_kaymasi): beklenen yok, bulunan ['2026-03-17']
- Ajan, tekrar 1, 23.03.2026: DURUM (toprak_kaymasi): beklenen NEEDS_REVIEW, bulunan NOTICE_OPEN
- Ajan, tekrar 1, 23.03.2026: SON GÜN (toprak_kaymasi): beklenen None / None, bulunan 2026-04-06 / 14
- Ajan, tekrar 1, 24.03.2026: TARİH (yer_teslimi): beklenen ['2026-02-16', '2026-02-20'], bulunan ['2026-02-16', '2026-02-20', '2026-02-24']
- Ajan, tekrar 1, 24.03.2026: TARİH (toprak_kaymasi): beklenen yok, bulunan ['2026-03-17']
- Ajan, tekrar 1, 24.03.2026: DURUM (toprak_kaymasi): beklenen NEEDS_REVIEW, bulunan NOTICE_OPEN
- Ajan, tekrar 1, 24.03.2026: SON GÜN (toprak_kaymasi): beklenen None / None, bulunan 2026-04-06 / 13
- Ajan, tekrar 2, 18.03.2026: TARİH (yer_teslimi): beklenen ['2026-02-16', '2026-02-20'], bulunan ['2026-02-16', '2026-02-20', '2026-02-24']
- Ajan, tekrar 2, 23.03.2026: TARİH (yer_teslimi): beklenen ['2026-02-16', '2026-02-20'], bulunan ['2026-02-16', '2026-02-20', '2026-02-24']
- Ajan, tekrar 2, 24.03.2026: TARİH (yer_teslimi): beklenen ['2026-02-16', '2026-02-20'], bulunan ['2026-02-16', '2026-02-20', '2026-02-24']
- Ajan, tekrar 3, 18.03.2026: TARİH (yer_teslimi): beklenen ['2026-02-16', '2026-02-20'], bulunan ['2026-02-16', '2026-02-20', '2026-02-24']
- Ajan, tekrar 3, 23.03.2026: TARİH (yer_teslimi): beklenen ['2026-02-16', '2026-02-20'], bulunan ['2026-02-16', '2026-02-20', '2026-02-24']
- Ajan, tekrar 3, 24.03.2026: TARİH (yer_teslimi): beklenen ['2026-02-16', '2026-02-20'], bulunan ['2026-02-16', '2026-02-20', '2026-02-24']
