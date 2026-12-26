# BYBLACK TAO RADAR V3 — FINAL PAKET

## Tamamlananlar
- Confidence Score: veri kanıtının yeterliliğini 0–100 aralığında açıklar; miner performans puanı değildir.
- Confidence Score'a göre bağımsız sıralama (`sort_by=confidence_score`).
- Miner detayında TCP geçmişi ve tahmini Confidence Score geçmişi grafikleri.
- Otomatik risk uyarıları API'si: düşük güven puanı, yetersiz veri, TCP kopması/gecikme anomalisi, eski ölçüm, endpoint değişikliği ve sağlık durumu.
- Dashboard üzerinde risk uyarı paneli ve miner detayına geçiş.
- API giriş doğrulaması ve geçmiş kayıt kontrolleri korunmuştur.

## Risk uyarısı
`GET /api/miners/risk-alerts?confidence_below=60&limit=100`

Uyarılar gözlenen veri ve TCP/sağlık sinyallerini gösterir. Arıza, AI kalitesi veya gelecekteki performans tahmini değildir.

## Çalıştırma
```bash
pip install fastapi uvicorn
uvicorn api:app --host 127.0.0.1 --port 8000
```
Tarama motoru için `TARAMA_KULLANIM_TR.md` yönergelerini takip edin. Canlı tarama öncesi dry-run yapın.

## Doğrulama
- GitHub Actions (26 Aralık 2026, merge commit `9101795`): 100/100 unit test başarılı.
- `python -m compileall -q .`: başarılı.
- Önceki paket doğrulamasında dashboard JavaScript syntax check ve ZIP bütünlük kontrolü başarılı.
- ZIP bütünlük kontrolü: başarılı.

## Ölçüm sınırları
TCP latency yalnızca TCP bağlantı kurulum süresidir. AI yanıt süresi, model kalitesi, protokol başarısı veya validator güvenilirliği anlamına gelmez. Confidence Score ise yalnızca mevcut değerlendirmenin dayandığı kanıtın yeterliliğini açıklar.


## GitHub sürümü
- Özel depo: https://github.com/black1771/BYBLACK-TAO-RADAR-V3
- PR #1 squash merge edildi; merge commit: `91017957d7a3f3a68e90ccc4438a3cc753f8e5bf`.
- Merge sonrası GitHub Actions test ve compile job'u başarılı.
- Depo Private kalır; yarışma şartları açıklık gerektirirse yayınlama kararı teslimden hemen önce ayrıca verilmelidir.

## Canlı ağ doğrulaması
Bu sürüm için bu oturumda Finney miner uç noktalarına canlı TCP taraması çalıştırılmadı. Birim testleri içindeki loopback TCP testi gerçek yerel soket kullanır, fakat bu canlı Bittensor miner testi değildir. Yarışma gönderiminden önce küçük kapsamlı, izin verilen canlı smoke test sonucu eklenmelidir.
