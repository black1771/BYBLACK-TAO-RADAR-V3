# BYBLACK TAO RADAR V3 — Yarışma Teslim Notu

## Kısa tanım
BYBLACK TAO RADAR V3, Bittensor subnet ve miner verilerini toplayıp TCP uç noktalarının erişilebilirliğini ve bağlantı kurulum süresini izleyen; geçmiş TCP sinyallerinden sağlık/kanıt yeterliliği çıkaran; sonuçları FastAPI ve web panelleriyle sunan bir izleme prototipidir.

## Problem ve yaklaşım
Miner adaylarını yalnızca tek seferlik gecikmeye göre sıralamak yanıltıcı olabilir. RADAR; geçmiş ölçümleri, bağlantı başarı oranını, kopmaları, gecikme değişimlerini, endpoint değişikliklerini ve veri güncelliğini birlikte görünür kılar. Yetersiz kanıtı olan adayları açıkça işaretler ve seçim gerekçelerini API üzerinden sunar.

## Teknik bileşenler
- Bittensor SDK 11.x ile subnet/metagraph metadata erişimi.
- Kontrollü TCP probe ve latency benchmark motoru.
- JSON/JSONL geçmiş verisi, tekilleştirme ve atomik rapor yazımı.
- Miner health ve Confidence Score hesaplamaları.
- FastAPI uç noktaları, dashboard ve akıllı miner seçim ekranı.
- Hata/bozuk veri durumları için otomatik testler.

## Doğrulanmış test kanıtı
- 26 Aralık 2026 tarihli tam test raporu: 100/100 unit test başarılı.
- Python compileall kontrolü başarılı.
- 28 Aralık 2026 tarihli ana dal CI run #312 başarılı: JavaScript sözdizimi, unit test ve Python derleme adımları geçti.
- Dashboard ve Smart Selection için EN/TR masaüstü ve 390 px mobil tarayıcı kontrolleri 8/8 geçti; yatay taşma görülmedi.
- PR #3 squash merge commit: f628cc673189888c168b04b9e59ac95fc69c056e.
- Kod deposu Public ve MIT lisanslıdır: https://github.com/black1771/BYBLACK-TAO-RADAR-V3.

## Ölçüm sınırları ve dürüstlük
TCP latency yalnızca TCP bağlantısının kurulma süresidir; model inference süresi, model kalitesi, protokol doğruluğu veya validator güvenilirliği değildir. Confidence Score miner performans puanı değil, değerlendirmeyi destekleyen kanıtın yeterliliği/güncelliğidir. Paket içindeki tarihli snapshot ve geçmiş kayıtlar geçmiş ölçümlerdir; güncel çevrimiçi olma garantisi vermez.

## Teslim öncesi tamamlanması gereken kanıt
- [x] Yarışmanın resmî adı, kategori ve başvuru bağlantısı doğrulandı.
- [x] Resmî şartlar; repo görünürlüğü, MIT lisansı, demo ve teslim formatı kontrol edildi.
- [x] İzin verilen kapsamda küçük ölçekli canlı Finney smoke test çalıştırıldı ve tarihli sonuç eklendi.
- [ ] Gerçek terminal/panel ekran kaydı alınarak herkese açık demo bağlantısı eklendi.
- [x] Açık kaynak ve public repository şartı karşılandı; repo MIT lisanslı ve herkese açıktır.

## Canlı Finney smoke-test kanıtı (26 Aralık 2026)
GitHub Actions run: https://github.com/black1771/BYBLACK-TAO-RADAR-V3/actions/runs/51949024199

- Finney metagraph sorgusu 5 subnet'te başarılı: 79, 32, 5, 13, 18.
- Her subnet'ten bir üst-incentive axon seçildi; toplam 5 endpoint TCP ile denendi.
- 4/5 endpoint TCP bağlantısını kabul etti; 1 endpoint erişilemedi.
- Erişilebilir dört miner için benchmark: 2 deneme/miner, 2/2 başarılı; toplam 4/4 miner tamamlandı.
- Benchmark bağlantı kurulum medyanları: SN5 UID77 33.25 ms; SN32 UID90 43.45 ms; SN18 UID224 122.54 ms; SN13 UID0 130.88 ms.
- SN79 UID173 (84.32.220.92:8203) bu test anında erişilemedi.
- 2 worker ve saniyede 1 bağlantı başlangıcı sınırı kullanıldı; tarama yaklaşık 7.1 saniye sürdü.
- JSON kanıtı Actions artifact olarak yüklendi. Bu küçük kapsamlı TCP smoke testidir; model inference, kalite, protokol doğruluğu veya validator güvenilirliği testi değildir.

## Resmî başvuru
HackQuest'in duyurduğu resmî Typeform: https://xsxo494365r.typeform.com/bittensor
Etkinlik: https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon

## Teslim durumu
Teknik kod tabanı main dalında birleştirilmiş, CI ve küçük kapsamlı canlı Finney TCP smoke testi başarılıdır. Depo artık Public görünürlüktedir ve MIT lisansı eklenmiştir. Typeform başvurusu kullanıcı tarafından gönderilmiştir. Başvuru sürecinde animasyonlu tanıtım videosu hazırlanmıştır. Final teslimi için gerçek çalışan API/panel üzerinde İngilizce anlatımlı, herkese açık 3–4 dakikalık ekran kaydı hâlâ hazırlanmalıdır. Kayıt planı DEMO_SCRIPT_EN.md dosyasındadır. İngilizce pitch ve teslim özeti PITCH_EN.md ve HACKATHON_SUBMISSION_EN.md dosyalarına eklenmiştir.
