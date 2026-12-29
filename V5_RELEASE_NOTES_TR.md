# BYBLACK TAO RADAR V5 — Sürüm Notları

## Tamamlananlar

- V5 TCP güvenilirlik analiz motoru ve UTC kronolojik normalizasyon.
- Eksik ölçüm bileşenleri için yeniden normalize edilen risk puanı ve açık veri kalitesi etiketi.
- V3 toplu tarama kayıtlarını çoğaltmadan kullanan walk-forward backtesting.
- JSONL okuma/validasyon ve miner bazında V5 raporlama.
- FastAPI V5 rapor ve backtesting uç noktaları.
- Ana dashboard üzerinde V5 rapor paneli ve iki gözlemli keşif görünümü.
- Türkçe ve İngilizce V5 açıklamaları.
- CLI ile JSON raporu üretimi ve örnek gerçek-veri değerlendirme raporu.
- V4/V5, API, raporlama ve CLI testleri.

## API

- `GET /api/v5/miners/reliability`
- `GET /api/v5/backtesting`

## CLI

```bash
python -m v5.cli \
  --history data/latency_history_20261226.jsonl \
  --output reports/v5-evaluation-20261229.json
```

## Doğrulama özeti

Bu çalışma ortamında Bittensor SDK kurulu olmadığından SDK gerektiren altı test
modülü içe aktarılamadı. Bittensor SDK gerektirmeyen diğer 105 test başarılı oldu.
Dashboard JavaScript sözdizimi ve Python derleme kontrolleri de başarılı.

Dahil edilen geçmişte 150 miner, miner başına üç snapshot ve 2.250 başarılı TCP
denemesi vardır. Gerçek arıza örneği bulunmadığı için V5 arıza tahmin performansı
henüz doğrulanmış değildir. 100% accuracy bu veri setinde tek başına anlamlı
performans kanıtı sayılmaz.

## Güvenli teslim

- V3 ve V4 kaynakları korunmuştur.
- Git geçmişi bu yedek arşivine dahil değildir.
- Otomatik commit, push veya PR oluşturulmamıştır.
- Toshiba'daki orijinal çalışma kopyası değiştirilmemiştir.
