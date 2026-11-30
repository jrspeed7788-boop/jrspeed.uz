# JRSpeed

## Lokal ishga tushirish

```powershell
python -m pip install -r requirements.txt
python app.py
```

Brauzerda `http://localhost:9008` manzilini oching.

## Vercel.com ga deploy qilish

Loyiha ildizida `vercel.json` `app.py` faylidagi Flask `app` obyektini Function sifatida belgilaydi. CSS va JavaScript Vercel xizmat qiladigan `public/static/` ichida joylashgan.

1. Vercel'da **Add New Project** orqali GitHub repozitoriysini ulang.
2. **Environment Variables** bo'limiga `SECRET_KEY` nomli maxfiy qiymat va aloqa sahifasida ko'rsatiladigan `CONTACT_EMAIL` manzilini qo'shing.
3. Build Command talab qilinmaydi; Vercel `requirements.txt` dan kutubxonalarni o'rnatib, `app.py` ni avtomatik aniqlaydi.
4. **Deploy** дарна.

**Ma'lumot saqlash cheklovi:** Vercel'da SQLite bazasi va foydalanuvchi fayllari vaqtinchalik `/tmp` papkasida saqlanadi. Serverless instance almashishi yoki qayta ishga tushishida ma'lumotlar saqlanib qolishiga kafolat yo'q. Haqiqiy foydalanish uchun managed PostgreSQL va Vercel Blob kabi doimiy saqlash xizmatini ulang.

## GitHub'ga yangi repository yuklash

GitHub'da bo'sh yangi repository yarating. Quyidagi `USERNAME` qismini GitHub profilingizga moslab o'zgartiring:

```powershell
git init
git add .
git commit -m "Prepare JRSpeed for Vercel"
git branch -M main
git remote add origin "https://github.com/USERNAME/jrspeed.git"
git push -u origin main
```

Yangi foydalanuvchilar ro'yxatdan o'tib kirgach reyting, profil va chatdan foydalanadi. Profilga matn, rasm, video joylash; chatda matn, rasm, video, emoji-stiker va ovozli xabar yuborish mumkin. Chat AJAX orqali yangilanadi.
