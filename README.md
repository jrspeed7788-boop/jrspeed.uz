# JRSpeed

## Lokal ishga tushirish

```powershell
python -m pip install -r requirements.txt
python app.py
```

Brauzerda `http://localhost:9008` manzilini oching.

## Render.com ga deploy qilish

GitHub repozitoriysini Render'da **New Web Service** orqali ulang va quyidagilarni kiriting:

- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `gunicorn --bind 0.0.0.0:$PORT app:app`
- **Environment Variable:** `SECRET_KEY` uchun Render'da kuchli maxfiy qiymat yarating.

Sayt GPS va mikrofon funksiyalarini ishlatishi uchun HTTPS kerak; Render HTTPS beradi.

**Ma'lumotlarni saqlash eslatmasi:** SQLite bazasi va yuklangan fayllar hozir loyiha papkasida saqlanadi. Render'ning vaqtinchalik fayl tizimi restart yoki deploy vaqtida tozalanishi mumkin. Doimiy ma'lumot uchun persistent disk yoki PostgreSQL va alohida fayl saqlash xizmatini sozlang.

## GitHub'ga yangi repository yuklash

GitHub'da bo'sh yangi repository yarating. Quyidagi `USERNAME` qismini GitHub profilingizga moslab o'zgartiring:

```powershell
git init
git add .
git commit -m "Prepare JRSpeed for Render"
git branch -M main
git remote add origin "https://github.com/USERNAME/jrspeed.git"
git push -u origin main
```

Yangi foydalanuvchilar ro'yxatdan o'tib kirgach reyting, profil va chatdan foydalanadi. Profilga matn, rasm, video joylash; chatda matn, rasm, video, emoji-stiker va ovozli xabar yuborish mumkin. Chat AJAX orqali yangilanadi.
