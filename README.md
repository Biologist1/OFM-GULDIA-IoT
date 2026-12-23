# OFM–GÜLDİA | Bilişsel IoT ile mikroskopi

Bu projede OpenFlexure mikroskobundan (OFM) alınan görüntüleri bir IoT bulut platformu üzerinden GÜLDİA'ya ileterek sistemin ne zaman öğretici geri bildirim vereceğini ve ne zaman yeni görüntü isteyeceğini değerlendirmeyi amaçlıyorum.

**Aşama** — Araştırma tasarımı. Canlı OFM deneyleri henüz tamamlanmadı.

## Araştırma soruları

1. **AS1 — Sistem performansı.** OFM ile GÜLDİA arasındaki görüntü aktarım gecikmesi, uçtan uca yanıt süresi ve işlemci ile bellek kullanımı farklı görüntüleme koşullarında nasıl değişmektedir?
2. **AS2 — Otonom karar ve geri bildirim.** Farklı görüntüleme koşullarında GÜLDİA'nın seçtiği eylemler ve ürettiği geri bildirimler önceden belirlenen değerlendirme ölçütleriyle ne ölçüde uyuşmaktadır?

## Tek deney, iki ölçüm

Aynı görüş alanını üç koşulda kaydedeceğim. Her denemede hem süreleri hem de kararı aynı deneme kimliğiyle eşleştireceğim.

| Koşul | Beklenen eylem | Uygun geri bildirim örneği |
| --- | --- | --- |
| Net, yeterli ışık ve görünür hedef | Görüntüyü yorumla | Görülebilen yapıyı ayırt edici özelliğiyle açıkla. |
| Odak dışı görüntü | Yeniden odaklama iste | Netliği düzeltip yeni görüntü almayı öner. |
| Yetersiz ışık | Aydınlatma ayarı iste | Işığı artırıp görüntüyü yenilemeyi öner. |

- **AS1** için çekim isteğinden ilk geri bildirime kadar geçen süreyi ve aktarım süresini ayrı kaydedeceğim. Koşul bazında medyan süreyi, CPU ve bellek kullanımını, başarısız deneme sayısını raporlayacağım.
- **AS2** için beklenen eylemi sistem yanıtını görmeden belirleyeceğim. Eylem doğruluğunu ve geri bildirimin uygunluğunu ayrı puanlayacağım. Uygun bir yanıt, görüntünün desteklemediği bir biyolojik iddia içermemeli ve koşula uygun bir açıklama veya uygulanabilir bir öneri sunmalıdır.

## İlerleme

- [x] Proje isterlerini ve mevcut GÜLDİA kayıtlarını inceledim.
- [x] Araştırmayı iki soruya indirdim ve ortak deney planını hazırladım.
- [ ] İlgili çalışmalarla karşılaştırma yapıp özgün katkıyı tanımla.
- [ ] OFM, ağ protokolü, bulut depolama ve GÜLDİA arasındaki veri akışını doğrula.
- [ ] Tekrar sayısını ve puanlama kurallarını kesinleştir, pilot denemeyi çalıştır.
- [ ] Deneyleri yürüt ve iki soru için sonuçları ayrı raporla.
- [ ] Makaleyi, İş Modeli Kanvası'nı ve sunumu tamamla.
