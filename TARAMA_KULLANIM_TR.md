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

Tarama sonuçları `data/latency_benchmark.json` dosyasına, geçmiş kayıtları `data/latency_history.jsonl` dosyasına eklenir. Geçmiş endpoint'i en yeni kayıtları istenen limit kadar bellekte tutar.

## Tekilleştirme notu

Her taramaya zaman damgası tabanlı bir `scan_id` verilir. Aynı `--scan-id` tekrar kullanılırsa o tarama kimliğiyle eşleşen miner kayıtları geçmişe ikinci kez eklenmez. Normal kullanımda özel `--scan-id` vermemek önerilir.

## Henüz yapılmamış doğrulama

Bu paket üzerinde birim testleri, loopback TCP testi ve dry-run gerçekleştirilmiştir. Gerçek Finney miner'larına tam 150 miner canlı taraması bu denetim sırasında çalıştırılmamıştır.

\n## V3 Confidence ve risk uyarıları\n\nConfidence Score'a göre sıralama: `/api/miners/smart-selection?sort_by=confidence_score`\n\nRisk uyarılarını görüntüleme: `/api/miners/risk-alerts?confidence_below=60&limit=100`\n\nAkıllı seçim ekranında risk uyarı paneli otomatik yenilenir. Uyarılar veri/TCP/sağlık sinyalleridir; AI kalite veya arıza tahmini değildir.\n