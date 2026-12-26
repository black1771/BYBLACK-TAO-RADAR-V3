# GitHub yayın notları

## Yayın öncesi kararlar

- Depo adı önerisi: `BYBLACK-TAO-RADAR-V3`
- Görünürlük: Hackathon değerlendirmesi ve açık kaynak incelemesi için Public düşünülebilir; yayın kararı kullanıcıya aittir.
- Lisans: Henüz eklenmedi. Hak sahibinin açık onayı olmadan MIT/Apache/GPL gibi bir lisans seçilmemelidir. Lisans eklenene kadar GitHub deposu otomatik olarak açık kaynak lisanslı sayılmaz.
- Gizli bilgiler: Kaynak kodunda yaygın anahtar/parola kalıpları tarandı; yayın öncesi GitHub secret scanning ve son manuel kontrol yine yapılmalıdır.
- Veri: Yalnızca aktif 26 Aralık snapshot ve ilgili geçmiş verisi pakete alındı. Eski yedekler ve eski tarama çıktıları yayın paketinden çıkarıldı.

## GitHub'a yükleme (kullanıcı hesabında)

```bash
unzip BYBLACK-TAO-RADAR-V3-GITHUB-READY.zip
cd BYBLACK-TAO-RADAR-V3

git init
git branch -M main
git add .
git status --short
git commit -m "Initial public release: BYBLACK TAO RADAR V3"
```

GitHub üzerinde boş bir repository oluşturduktan sonra GitHub'ın verdiği gerçek URL ile:

```bash
git remote add origin <GITHUB_REPOSITORY_URL>
git push -u origin main
```

`<GITHUB_REPOSITORY_URL>` yer tutucusunu gerçek URL ile değiştirmeden komutu çalıştırmayın. İlk push öncesi `git status` ve dosya listesini kontrol edin.
