# BYBLACK TAO RADAR V3 — Özel GitHub deposu hazırlığı

## Güvenlik kararı
Depo oluşturuldu ve GitHub'da **Private (özel)** olarak tutuluyor: https://github.com/black1771/BYBLACK-TAO-RADAR-V3. Kodun yarışma öncesi kopyalanma riskini azaltmak için görünürlük Private kalır; resmi şartlar açık depo gerektiriyorsa görünürlük yalnızca son teslim aşamasında yeniden değerlendirilir.

## 1. GitHub'da özel depo oluştur
1. GitHub → New repository.
2. Repository name: `BYBLACK-TAO-RADAR-V3`
3. Visibility: **Private**.
4. README, .gitignore ve lisans seçeneklerini GitHub tarafında ayrıca oluşturma; dosyalar bu pakette var.
5. Create repository.

## 2. NetHunter/Kali üzerinden yükleme
ZIP'i telefonda İndirilenler'e koyduktan sonra:

```bash
mkdir -p ~/projects/BYBLACK-TAO-RADAR-V3
cd ~/projects/BYBLACK-TAO-RADAR-V3
unzip /sdcard/Download/BYBLACK-TAO-RADAR-V3-PRIVATE-PREP.zip
cd BYBLACK-TAO-RADAR-V3
```

Önce dosyaları incele. Sonra:

```bash
git init
git branch -M main
git add .
git status --short
```

`git status` çıktısında `.env`, özel anahtar, cüzdan dosyası, token veya parola bulunmadığını doğrula. Ardından:

```bash
git commit -m "Initial private project snapshot - 2026-12-26"
git remote add origin https://github.com/USERNAME/BYBLACK-TAO-RADAR-V3.git
git push -u origin main
```

`USERNAME` kısmını kendi GitHub kullanıcı adınla değiştir. Kimlik doğrulamayı yalnızca resmi GitHub arayüzü/credential manager üzerinden yap; token veya parolanı paylaşma.

## 3. Kanıt ve sürüm kaydı
- Orijinal 26 Aralık yedeğini değiştirme.
- Bu paketin SHA256 değerini ayrı yerde sakla.
- İlk commit hash'ini ve deponun Private olduğunu gösteren ekran görüntüsünü sakla.
- Her önemli geliştirmeden sonra tarihli commit oluştur.
- Git geçmişi ve SHA256 tek başına hukuki sahiplik garantisi değildir; sürüm/bütünlük kayıtlarını destekler.

## 4. Yarışma öncesi
Resmî hackathon şartları herkese açık GitHub deposu istiyorsa, yalnızca gerekli teslim aşamasında görünürlük değişikliğini değerlendir. Öncesinde README, veri, anahtar ve lisans kontrolü yap. Bu pakette açık lisans seçilmedi.

## 5. Test
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

GitHub Actions üzerinde merge commit `9101795` için 100/100 unit test ve compileall kontrolü başarılıdır. Canlı Finney miner taraması bu doğrulamanın kapsamında değildir.
