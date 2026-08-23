# 🎮 E-Spor Turnuva Yönetim Sistemi

E-Spor turnuvalarını, takımları, oyuncuları ve canlı maç skorlarını yönetmek için geliştirilmiş modern, güvenli ve modüler web tabanlı yönetim sistemi.

## 🛡️ Güvenlik ve Yetkilendirme Özellikleri
- **Ortam Değişkeni (Environment Variable):** Prodüksiyon ve canlı ortamlarda `SECRET_KEY` ortam değişkeni üzerinden güvenli okunur.
- **Rol Tabanlı Yetkilendirme (Role-Based Access Control):** Standart üyeler (`user` rolü) ile yönetici üyeler (`admin` rolü) kesin olarak ayrılmıştır. Yönetici paneli ve maç/takım/turnuva ekleme yetkileri yalnızca `role == 'admin'` olan üyelere açıktır.
- **Kriptografik Şifreleme:** Kullanıcı şifreleri veritabanına `werkzeug.security` (SHA-256) hash'li olarak kaydedilir.
- **Otomatik Gunicorn & Veritabanı Kurulumu:** Proje canlıya alındığında veritabanı tabloları ve varsayılan yönetici hesabı otomatik başlatılır.

## 🛠️ Kurulum ve Çalıştırma

### 1. Kütüphaneleri Yükleyin
```bash
pip install -r requirements.txt
```

### 2. Uygulamayı Başlatın
```bash
python app.py
```
veya Windows üzerinde:
```cmd
py app.py
```

Uygulama çalıştıktan sonra tarayıcınızda **http://127.0.0.1:5000** adresine gidin.

### 🔑 Varsayılan Yönetici Girişi
- **Kullanıcı Adı:** `admin`
- **Şifre:** `admin123`
- **Rol:** `admin`
