# BYBLACK TAO RADAR V3 — API Güvenilirlik Denetimi

## Yapılan değişiklikler
- Snapshot dosyası okunamaz veya bozuk JSON ise kontrolsüz 500 yerine HTTP 503 döndürülür.
- Snapshot kök yapısı ve `miners` / `subnets` listeleri doğrulanır.
- Miner geçmişi uç noktası dosyayı satır satır tarar ve yalnızca istenen limit kadar en yeni kaydı heap üzerinde bellekte tutar.
- JSONL içindeki bozuk JSON satırları ve JSON nesnesi olmayan satırlar atlanır.
- Toplam eşleşen geçmiş kayıt sayısı korunur; dönen kayıt sayısı `limit` ile sınırlıdır.

## Tarama motoruyla birleştirme
- Tarama motoru varsayılan 20, en fazla 150 miner destekler.
- Eşzamanlı worker sayısı, TCP bağlantı hızı, timeout ve tekrar sayısı yapılandırılabilir.
- Tek miner bağlantı hatası tüm taramayı durdurmaz.
- JSON çıktı atomik yazılır; geçmiş JSONL kayıtlarında tekrar kontrolü yapılır.
- Tarama ilerlemesi, geçen süre ve yaklaşık kalan süre raporlanır.
- Bozuk probe yapısı ve geçersiz miner kimlikleri güvenli biçimde reddedilir/atlanır.
- Durdurulmuş taramada başlamamış bağlantı denemeleri yapılmış gibi sayılmaz.

## Test sonucu
`python -m unittest discover -s tests -v`

Birleştirilmiş pakette **41 test başarılı**.

## Kalan ölçeklenebilirlik konusu
Sağlık ve akıllı seçim raporları her istekte JSONL geçmişinin tamamını okuyup miner bazında gruplar. Tarama motorundaki geçmiş tekilleştirmesi de mevcut geçmiş anahtarlarını tarar. Bu denetim miner geçmişi detay API'sinin dönen kayıt belleğini sınırladı; tüm geçmiş analizine/tekilleştirmesine kalıcı indeks, SQLite veya önbellek eklemedi. Geçmiş dosyası büyüdükçe bu sonraki performans işi olarak ele alınmalıdır.

## Ölçüm dürüstlüğü
TCP bağlantı ölçümü AI yanıt süresi, model kalitesi veya Bittensor protokol doğrulaması değildir. Bu ayrım tarama motoru, API açıklamaları ve testlerde korunmuştur.
