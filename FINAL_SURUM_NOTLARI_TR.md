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
- Python unit testleri: 51 başarılı.
- Python compileall: başarılı.
- Dashboard JavaScript syntax check: başarılı.
- ZIP bütünlük kontrolü: başarılı.

## Ölçüm sınırları
TCP latency yalnızca TCP bağlantı kurulum süresidir. AI yanıt süresi, model kalitesi, protokol başarısı veya validator güvenilirliği anlamına gelmez. Confidence Score ise yalnızca mevcut değerlendirmenin dayandığı kanıtın yeterliliğini açıklar.
