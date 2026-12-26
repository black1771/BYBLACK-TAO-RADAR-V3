# BYBLACK TAO RADAR V3 — Kısa Yarışma Pitch'i

## Kategori
2026 Bittensor Global Hackathon — Developer Tools & Infrastructure

## Tek cümle
BYBLACK TAO RADAR V3, Bittensor subnet ekiplerinin miner uç noktalarını, TCP erişilebilirliğini ve zaman içindeki bağlantı davranışını tek bir API ve panel üzerinden gözlemlemesini sağlayan geliştirici altyapısıdır.

## Problem
Subnet geliştiricileri ve operatörleri, miner endpoint'lerinin erişilebilirliğini ve bağlantı performansını takip etmek için farklı komutlar, zincir sorguları ve dağınık geçmiş kayıtları kullanmak zorunda kalabilir. Tek seferlik ping veya gecikme ölçümü, zaman içindeki değişimi ve kanıt eksikliğini tek başına açıklamaz.

## Çözüm
RADAR subnet/metagraph metadata'sını alır, miner axon endpoint'lerini sınırlı TCP probe ile kontrol eder, tekrarlı benchmark sonuçlarını geçmişte tutar ve API/dashboard üzerinden görünür kılar. Health sinyalleri, Confidence Score, açıklanabilir miner seçimi ve risk uyarıları operatöre ölçümün neyi gösterdiğini ve neyi göstermediğini açıkça sunar.

## Bittensor ile ilişkisi
Araç Bittensor SDK üzerinden Finney subnet/metagraph verisini okur ve subnet miner endpoint'lerini izler. Yeni subnet veya validator teşvik mekanizması değildir; Bittensor ekosisteminin geliştirilmesi ve işletilmesi için izleme/performans değerlendirme altyapısıdır.

## Mevcut prototip kanıtı
- 142 subnet için tarihsel metadata snapshot'ı.
- 150 miner ve 450 tarihsel TCP benchmark kaydı içeren paket.
- 100/100 otomatik test ve Python compileall doğrulaması.
- 26 Aralık 2026 Finney canlı smoke testinde 5 subnet sorgulandı; 5 endpoint TCP probe edildi, 4 erişilebilir çıktı. Erişilebilir 4 miner'ın her birinde iki TCP benchmark denemesi başarılı oldu.
- Canlı test kanıtı: https://github.com/black1771/BYBLACK-TAO-RADAR-V3/actions/runs/51949024199

## Ölçüm dürüstlüğü
TCP bağlantı kurulum süresi model inference gecikmesi, model kalitesi, protokol doğruluğu veya validator güvenilirliği değildir. Confidence Score miner kalite puanı değil, mevcut kanıtın yeterliliği ve güncelliğidir. Bu sınırlar ürün arayüzünde ve belgelerde belirtilir.

## Hedef kullanıcılar
- Bittensor subnet geliştiricileri ve operatörleri.
- Miner/validator altyapısını gözlemlemek isteyen teknik ekipler.
- Subnet performans değerlendirme ve hata ayıklama araçlarına ihtiyaç duyan geliştiriciler.

## Kullanım ve sürdürülebilirlik hipotezi
İlk aşamada açık kaynak geliştirici aracı olarak benimsenme hedeflenir. İlerleyen aşamada ekip içi dağıtım, gelişmiş geçmiş saklama, çoklu ortam/uyarı entegrasyonları ve barındırılan dashboard gibi ücretli operasyonel katmanlar değerlendirilebilir. Bunlar henüz gelir elde edildiği anlamına gelmez; doğrulanması gereken iş modeli hipotezleridir.

## Yol haritası
1. Canlı TCP probe ve benchmark kapsamını farklı subnet/operatör ortamlarında genişletmek.
2. TCP metriklerini inference/iş yükü ölçümlerinden açıkça ayıran, eklenti tabanlı gerçek performans değerlendirmeleri geliştirmek.
3. Dashboard kurulumunu kolaylaştırmak, veri kaynaklarını ve API sözleşmelerini belgelemek.
4. Uyarı entegrasyonları, çoklu subnet karşılaştırması ve dağıtım otomasyonu eklemek.
5. Kullanıcı geri bildirimi ve saha kullanımına göre barındırılan/kurumsal özellikleri doğrulamak.

## Proje geçmişi açıklaması
Bu çalışma 21 Aralık 2026 tarihli yedek ve 26 Aralık 2026 tarihli snapshot dahil olmak üzere hackathon son tesliminden önce mevcut geliştirme ve ölçüm geçmişine sahiptir. Başvuru formunda bu geçmiş doğru şekilde beyan edilmeli; etkinlik süresince eklenen geliştirmeler commit geçmişiyle ayrıştırılmalıdır.
