# V5 Miner Güvenilirlik Motoru

V5; kanıta duyarlı TCP güvenilirlik analizi, walk-forward backtesting, JSONL raporu,
FastAPI uç noktaları ve web panelinde V5 görünümü ekler. Mevcut V3 toplu tarama
geçmişini kullanır; V3 ve V4 analiz yollarını değiştirmez.

## Ölçüm sınırı

- TCP ölçümü uç noktanın erişilebilirliğini ve TCP bağlantı kurulum süresini ölçer;
  inference süresi, protokol doğruluğu, validator kalitesi veya model kalitesi değildir.
- `risk_score`, 0–100 arası sezgisel bir puandır; kalibre edilmiş arıza olasılığı değildir.
- `confidence_level`, gözlem sayısına dayalı açıklayıcı etikettir; istatistiksel güven aralığı değildir.
- Her V3 toplu taraması tek gözlemdir. Denemeler bağımsız gözlemlermiş gibi çoğaltılmaz.

## Risk bileşenleri

| Bileşen | Ağırlık | Anlamı |
|---|---:|---|
| Başarısızlık oranı | %60 | Son penceredeki başarısız taramalar |
| Gecikme istikrarsızlığı | %25 | Başarılı son ölçümlerin popülasyon CV değeri |
| Gecikme bozulması | %15 | Önceki eşit büyüklükteki pencereye göre medyan artışı |

Yalnızca ölçülebilen bileşenler puana katılır ve ağırlıkları yeniden normalize edilir.

## Veri kalitesi

- `complete`: Üç risk bileşeninin tamamı hesaplandı.
- `partial`: İki bileşen hesaplandı.
- `limited`: Yalnızca başarısızlık oranı hesaplandı; puan görünür, genel risk seviyesi `unknown` kalır.
- `insufficient`: Asgari gözlem sayısı yoktur; risk puanı `None` olur.

## CLI raporu

Proje kökünde:

```bash
python -m v5.cli \
  --history data/latency_history_20261226.jsonl \
  --min-observations 8 \
  --recent-window 8 \
  --risk-threshold 35 \
  --output reports/v5-report.json
```

## API uç noktaları

API'yi başlat:

```bash
uvicorn api:app --host 127.0.0.1 --port 8000
```

- `GET /api/v5/miners/reliability`: Miner bazında V5 analizi. `netuid`,
  `min_observations`, `recent_window` ve `limit` parametreleri desteklenir.
- `GET /api/v5/backtesting`: Walk-forward metrikleri. `netuid` ve
  `risk_threshold` parametreleri desteklenir.
- `/dashboard`: Varsayılan sekiz gözlemli V5 paneli ve keşif amaçlı iki gözlem modu.

## Dahil edilen veriyle değerlendirme

`data/latency_history_20261226.jsonl` dosyasında 450 toplu kayıt, 150 miner ve
miner başına üç snapshot bulunur. Toplam 2.250 TCP denemesinin tamamı başarılıdır.
Bu nedenle backtesting 150 tahmin üretir ancak gerçek arıza örneği bulamaz.
Precision, recall ve F1 hesaplanamaz. %100 accuracy, sınıf dengesizliğinin
sonucudur ve arıza tahmininin doğrulandığını göstermez.

Varsayılan sekiz gözlem eşiği, üç snapshot içeren veri setinde doğru biçimde
yetersiz veri döndürür. Paneldeki iki gözlem modu yalnızca keşif amaçlıdır.

## Testler

```bash
python -m unittest \
  tests.test_v5_reliability_engine \
  tests.test_v5_backtesting \
  tests.test_v5_reporting_api \
  tests.test_v5_cli -v
```
