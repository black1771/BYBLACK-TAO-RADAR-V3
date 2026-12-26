# BYBLACK TAO RADAR V3 — Tarama Kullanımı

## Tarama motorunun sınırları
- Varsayılan tarama: en fazla 20 miner.
- İzin verilen üst sınır: 150 miner.
- Varsayılan eşzamanlı worker: 8 (üst sınır 20).
- Miner başına varsayılan TCP denemesi: 5.
- Global bağlantı hızı varsayılanı: saniyede en fazla 20 bağlantı başlangıcı.
- Yalnızca `data/miner_probe.json` içindeki adaylar kullanılır. Varsayılan olarak önceki probe kaydında TCP durumu `open` olanlar seçilir.

TCP latency, yalnızca TCP bağlantısının kurulma süresidir. AI yanıt gecikmesi, model kalitesi, validator güvenilirliği veya Bittensor protokol doğrulaması anlamına gelmez.

## 1. Önce risksiz planı kontrol et

```bash
python latency_benchmark.py --dry-run --max-miners 150 --workers 8 --attempts 3 --timeout 1 --delay 0.1 --max-rps 10
```

`dry-run` ağ bağlantısı açmaz ve çıktı/geçmiş dosyası yazmaz. Yalnızca seçilecek miner sayısını ve ayarları gösterir.

## 2. İsteğe bağlı olarak probe verisini yenile

`miner_probe.json` eskiyse, Bittensor Python ortamında güncel probe üret:

```bash
python miner_probe.py --netuids 79,32,5,13,18 --top 30 --timeout 3
```

Bu komut `data/miner_probe.json` dosyasını yeniler. Ağdan güncel metagraph bilgisi alır ve aday endpoint'leri TCP açısından kontrol eder.

## 3. Önce küçük ve kontrollü tarama yap

```bash
python latency_benchmark.py --max-miners 20 --workers 4 --attempts 3 --timeout 3 --delay 0.4 --max-rps 5
```

Her şey beklenen şekilde çalışırsa 150 miner'a kadar çıkılabilir:

```bash
python latency_benchmark.py --max-miners 150 --workers 8 --attempts 3 --timeout 3 --delay 0.4 --max-rps 10
```

Tarama canlı TCP bağlantıları kurar. `--max-rps` bağlantı başlangıç hızını, `--workers` aynı anda çalışan işçi sayısını sınırlar. Büyük tarama öncesi probe verisinin güncel olduğundan emin ol.

## 4. API ve arayüz

```bash
uvicorn api:app --host 127.0.0.1 --port 8000
```

Yerel adresler:
- Dashboard: `http://127.0.0.1:8000/dashboard`
- Akıllı seçim: `http://127.0.0.1:8000/smart-selection`
- API belgeleri: `http://127.0.0.1:8000/docs`

Tarama CLI'sinin varsayılan çıktı dosyaları `data/latency_benchmark.json` ve `data/latency_history.jsonl` dosyalarıdır. Özel konum vermek için `--output-file` ve `--history-file` seçenekleri kullanılabilir.

**Önemli: CLI çıktısı ile API'nin okuduğu paket verisi farklıdır.** Bu depodaki API, `api.py` içinde tanımlanan `data/radar_snapshot_20261226.json` ve `data/latency_history_20261226.jsonl` dosyalarını okur. CLI'nin varsayılan `latency_history.jsonl` dosyasına yazması API'nin kullandığı tarihli geçmişi otomatik olarak güncellemez. Yeni tarama sonuçlarını API'de göstermek için veri dosyalarının kontrollü biçimde eşleştirilmesi ve snapshot'ın yeniden oluşturulması gerekir; yalnızca CLI taramasını çalıştırmak yeterli değildir.

Geçmiş endpoint'i istenen en yeni kayıtları döndürür; kümülatif confidence geçmişinde limit yalnızca dönen kayıt sayısını sınırlar, hesaplama tüm geçmiş üzerinden yapılır.

## Tekilleştirme notu

Her taramaya zaman damgası tabanlı bir `scan_id` verilir. Aynı `--scan-id` tekrar kullanılırsa o tarama kimliğiyle eşleşen miner kayıtları geçmişe ikinci kez eklenmez. Normal kullanımda özel `--scan-id` vermemek önerilir.

## Henüz yapılmamış doğrulama

Bu paket üzerinde birim testleri, loopback TCP testi ve dry-run gerçekleştirilmiştir. Ayrıca 26 Aralık 2026'da GitHub Actions üzerinden 5 subnet/5 endpoint kapsamlı sınırlı Finney TCP smoke testi yapılmıştır; 4 endpoint erişilebilir bulunmuş, erişilebilir 4 miner için 8/8 benchmark bağlantı denemesi başarılı olmuştur. Bu test 150 miner'lık tam tarama değildir.


## V3 Confidence ve risk uyarıları

Confidence Score'a göre sıralama: `/api/miners/smart-selection?sort_by=confidence_score`

Risk uyarılarını görüntüleme: `/api/miners/risk-alerts?confidence_below=60&limit=100`

Akıllı seçim ekranında risk uyarı paneli otomatik yenilenir. Uyarılar veri/TCP/sağlık sinyalleridir; AI kalite veya arıza tahmini değildir.
