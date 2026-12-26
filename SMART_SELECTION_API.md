# BYBLACK TAO RADAR V3 — API Uç Noktaları

> **Not:** TCP bağlantı ölçümleri AI yanıt süresi, model kalitesi veya doğrulanmış Bittensor protokol başarısı değildir. Gerçek protokol veya AI kalite testi yapılmamış miner'lar `TEST EDİLMEDİ` olarak raporlanır.

## Akıllı Miner Seçim Motoru

### `GET /api/miners/smart-selection`
Bütün subnet'lerdeki miner'ları analiz eder; yetersiz verili miner'ları öneri listesinden çıkararak en iyi adayları ve subnet bazlı sıralamayı döndürür.

**Sorgu Parametreleri:**
| Parametre | Tip | Varsayılan | Açıklama |
|---|---|---|---|
| `netuid` | `int` (opsiyonel) | `null` | Yalnızca belirtilen subnet'i analiz eder |
| `sort_by` | `str` | `smart_score` | `smart_score`, `subnet`, `health_score`, `success_rate`, `median_ms`, `incentive`, `confidence_score` |
| `limit` | `int` (1–200) | `10` | Öneri listesi üst sınırı |
| `include_excluded` | `bool` | `false` | `true` ise öneri dışı bırakılan miner listesini (`excluded_miners`) ekler |
| `exclude_anomalies` | `bool` | `false` | `true` ise aktif kopma/gecikme artışı anomalisi olanları filtreler |
| `max_age_hours` | `float` (>0–8760) | `24.0` | Veri eskilik eşiği (saat) |

**Hata Kodları:** `400` (geçersiz `sort_by`), `503` (snapshot dosyası bulunamadı).

### `GET /api/miners/smart-selection/subnets/{netuid}`
Belirtilen subnet için Akıllı Miner Seçim raporunu döndürür. Tüm sorgu parametreleri `GET /api/miners/smart-selection` ile aynıdır (`netuid` yol parametresinden alınır).

**Hata Kodları:** `400` (geçersiz `sort_by`), `404` (subnet bulunamadı).

### `GET /smart-selection`
Bağımsız **Akıllı Miner Seçimi** web arayüzünü (`smart_selection.html`) döndürür.

---

## Miner Sağlık ve Güvenilirlik Analizi

### `GET /api/miners/health`
Tüm miner'ların geçmiş TCP bağlantı istatistiklerini, anomalilerini ve gözlenen TCP kanıtına dayalı `0–100` sağlık puanlarını döndürür. Bu puanlar genel miner güvenilirliği, AI kalitesi veya protokol başarısı garantisi değildir.
Parametreler: `netuid`, `status` (`healthy`, `watch`, `degraded`, `insufficient_data`), `only_scored`, `only_anomalies`, `limit` (1–500).

### `GET /api/miners/{netuid}/{uid}/health`
Tek bir miner'ın sağlık raporunu ve adım adım puan hesabını döndürür. Bulunamazsa `404`.

### `GET /api/miners/{netuid}/{uid}/confidence-history`
Miner'ın ölçüm geçmişinden kümülatif Confidence Score tahminlerini yeniden oluşturur.

- `limit`: 1–1000, varsayılan 100; yalnızca yanıtta dönen son kayıt sayısını sınırlar.
- `trend`: tam geçmişteki ilk ve son tahmini karşılaştırır (`improving`, `declining`, `stable`, `insufficient_history`).
- `historical_estimate: true`: bunlar geçmişte saklanmış gerçek skorlar değil, her ölçüm anına kadar biriken TCP kanıtından yeniden oluşturulan tahminlerdir.
- Geçmiş protokol ve AI kalite testlerinin zaman damgaları tutulmadığından bu kanıtlar geçmiş puanlara eklenmez.
- Geçmiş dosyası okunamıyorsa `503`, miner snapshot'ta yoksa `404` döner.

---

## Mevcut V1/V2 Uç Noktaları (Değiştirilmedi)

- `GET /` — Proje durumu ve Swagger dokümanı yolu (`/docs`)
- `GET /health` — API sağlık kontrolü
- `GET /dashboard` — Ana dashboard (üst çubukta `/smart-selection` bağlantısı eklendi)
- `GET /api/summary` — Genel istatistik özeti
- `GET /api/subnets` — Subnet listesi (`search`, `limit`)
- `GET /api/subnets/{netuid}` — Subnet detayı ve miner'ları
- `GET /api/miners` — Miner listesi (`netuid`, `limit`)
- `GET /api/miners/top` — TCP medyan gecikmesine göre ilk N miner
- `GET /api/miners/{netuid}/{uid}` — Tek miner detayı
- `GET /api/miners/{netuid}/{uid}/history` — Miner ölçüm geçmişi (`limit`)


## Otomatik Risk Uyarıları

### `GET /api/miners/risk-alerts`
Miner'ları düşük Confidence Score, TCP kopması/gecikme anomalisi, endpoint değişikliği, eski ölçüm ve sağlık durumu sinyallerine göre tarar.

Parametreler: `netuid` (opsiyonel), `confidence_below` (0–100, varsayılan 60), `max_age_hours` (varsayılan 24), `limit` (1–500, varsayılan 100).

`severity=high` birden fazla risk sinyalini veya 40 altı Confidence Score'u belirtir. Bu uyarılar arıza/AI kalitesi tahmini değildir; gözlenen veri ve TCP/sağlık sinyalleridir.
