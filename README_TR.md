# BYBLACK TAO RADAR V3

**Bittensor subnet ve miner izleme prototipi.**

Proje; subnet/miner metaverisini toplar, miner TCP uç noktalarını kontrol eder,
TCP bağlantı kurulum süresini ölçer, geçmiş sağlık sinyallerini analiz eder ve
sonuçları FastAPI servisi ile web panelinde sunar.

## Mevcut ölçümler

- Subnet keşfi ve subnet metaverisi.
- Miner uç noktalarının erişilebilirliği ve TCP bağlantı kurulum süresi.
- Geçmiş TCP başarı oranı, bağlantı kopmaları, gecikme değişimleri ve endpoint değişiklikleri.
- Kanıt yeterliliği/güncelliği için Confidence Score.
- Açıklanabilir miner seçimi, eleme gerekçeleri ve API risk uyarıları.

**Önemli sınır:** TCP latency yalnızca TCP bağlantısının kurulma süresidir.
Model inference süresi, model kalitesi, protokol başarısı veya validator güvenilirliği
anlamına gelmez. Confidence Score da miner performans puanı değil, mevcut kanıtın
yeterliliğini ve güncelliğini açıklar.

## Dahil edilen veri

26 Aralık 2026 tarihli paket; 142 subnet için metaveri, bunların beşinde test
edilmiş 150 miner ve 450 TCP benchmark geçmiş kaydı içerir. Bunlar paketteki tarihsel ölçümlerdir;
minerların şu anda çevrimiçi olduğunu göstermez.

## Kurulum

Python 3.10+ ve Bittensor SDK `>=11,<12` gerekir.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## API ve paneli çalıştırma

```bash
uvicorn api:app --host 127.0.0.1 --port 8000
```

- Panel: `http://127.0.0.1:8000/dashboard`
- Akıllı seçim: `http://127.0.0.1:8000/smart-selection`
- API belgeleri: `http://127.0.0.1:8000/docs`

`api.py` içindeki veri yolu ayarları, pakette bulunan 26 Aralık snapshot ve
benchmark geçmiş dosyalarına işaret eder.

## V5 Miner Güvenilirlik Motoru

V5, V3 toplu TCP tarama geçmişini kullanarak kanıta duyarlı miner güvenilirlik
analizi ve geçmişe dönük walk-forward değerlendirmesi sunar. V5 motoru V3/V4
puanlama yollarının yerine geçmez; ayrı API uç noktaları ve dashboard paneli
olarak çalışır.

- V5 paneli: `/dashboard` sayfasındaki **V5 Miner Reliability Engine** bölümü.
- Miner raporu: `/api/v5/miners/reliability`.
- Walk-forward backtesting: `/api/v5/backtesting`.
- Komut satırı raporu: `python -m v5.cli --output reports/v5-report.json`.
- Ayrıntılı dokümantasyon: [Türkçe V5 rehberi](v5/README_TR.md) ve [English V5 guide](v5/README.md).

**V5 veri sınırı:** Risk puanı kalibre edilmiş arıza olasılığı değildir. Dahil
edilen 26 Aralık geçmişinde 150 miner için üçer snapshot ve 2.250 başarılı TCP
denemesi vardır; gerçek arıza örneği bulunmadığından tahmin gücü doğrulanmış
sayılmaz. Varsayılan sekiz gözlem eşiği bu veriyle `insufficient_data` üretir.

## Testler

```bash
python -m unittest discover -s tests -v
```

Birim testleri ve `compileall` kontrolü GitHub Actions üzerinde doğrulanır.

## Güvenli kullanım

Canlı taramadan önce test/dry-run seçeneklerini kullanın. Ağ taraması üçüncü taraf
miner uç noktalarına trafik gönderir; eşzamanlılık ve timeout değerlerini makul
tutun ve ağ kurallarına uyun. TCP tabanlı sıralamayı model kalitesi veya ekonomik
değer tavsiyesi olarak yorumlamayın.

## Lisans

Bu proje MIT License altında yayımlanır. Ayrıntılar için depodaki LICENSE dosyasına bakın.

## Yarışma çalışması ve önceki çalışmaların açıklaması

Bu herkese açık depo BYBLACK TAO RADAR V3'ün geliştirme geçmişini ve 26 Aralık 2026 tarihli veri anlık görüntüsünü içerir. Proje için 21 Aralık 2026 tarihli bir yedek ve daha önceki geliştirme/ölçüm çalışmaları bulunmaktadır. 2026 Bittensor Global Hackathon başvurusunda bu mevcut çalışma açıkça beyan edilmeli; değerlendirmeye sunulan yeni özellikler ve geliştirmeler ilgili commit/tarihleriyle ayrıca ayrıştırılmalıdır. Bu proje yeni bir Bittensor subnet'i değildir; Developer Tools & Infrastructure kategorisinde subnet izleme, TCP performans ölçümü ve geliştirici gözlemlenebilirlik aracı olarak sunulması hedeflenir.
