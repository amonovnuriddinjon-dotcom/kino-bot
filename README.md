# Kino bot — 1-bosqich: asos

Loyiha Python 3.12, aiogram 3, SQLAlchemy 2 (async), PostgreSQL va Alembic asosida ishlaydi. Bot va keyingi bosqichlarda qo'shiladigan worker alohida jarayonlar bo'ladi.

## 1. GitHub va Railway orqali sinovga chiqarish

Lokal kompyuter kerak emas. Kod GitHub'da saqlanadi, sinov esa Railway'dagi alohida Telegram bot bilan amalga oshiriladi.

1. Telegram'da @BotFather orqali **sinov uchun yangi bot** yarating va tokenini oling.
2. Railway'da yangi project oching.
3. **New → Database → PostgreSQL** orqali PostgreSQL qo'shing.
4. **New → GitHub Repo** orqali ushbu repozitoriyani ulang.
5. Bot service → **Variables** bo'limida quyidagilarni kiriting:
   - `BOT_TOKEN` — sinov botining tokeni.
   - `ADMIN_IDS` — admin Telegram ID raqami. Bir nechta admin bo'lsa: `123456,789012`.
   - `ADMIN_USERNAME` — admin username'i, `@` belgisiz.
   - `DATABASE_URL` — Railway PostgreSQL service reference variable'i. Odatda: `${{Postgres.DATABASE_URL}}`. PostgreSQL service nomi boshqacha bo'lsa, o'sha nomdan foydalaning.
6. Bot service → **Settings → Deploy** orqali deploy qiling yoki GitHub branch'ga yangi commit tushishini kuting.
7. Deployments → eng oxirgi deploy → **View Logs** ni oching. Avval migratsiya bajariladi, keyin logda `PostgreSQL bilan aloqa muvaffaqiyatli` va `Bot ishga tushdi` chiqishi kerak.
8. Telegram'da sinov botiga `/start` yuboring. Salomlashish va menyu tugmalari chiqishi kerak.

## 2. Xatoni tekshirish

Railway → bot service → **Deployments** → oxirgi deployment → **View Logs**. Xato bo'lsa, logning oxirgi 30–50 qatorini nusxalab yuboring. Token yoki boshqa maxfiy qiymatlarni yubormang.

## 3. Muhit o'zgaruvchilari

1-bosqichda majburiy: `BOT_TOKEN`, `DATABASE_URL`, `ADMIN_IDS`.

Keyingi bosqichlar uchun config quyidagi ixtiyoriy qiymatlarni ham taniydi: `ADMIN_USERNAME`, `CARD_NUMBER`, `CARD_HOLDER`, `POST_CHANNEL_ID`, `STORAGE_CHANNEL_ID`, `API_ID`, `API_HASH`, `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL`, `GROQ_API_KEY`.

Barcha maxfiy qiymatlar faqat Railway Variables yoki lokal `.env` orqali beriladi. `.env` GitHub'ga yuklanmaydi.

## 4. Baza migratsiyasi

Container ishga tushganda `alembic upgrade head` avtomatik bajariladi. Jadvallarni qo'lda o'zgartirmang; keyingi sxema o'zgarishlari Alembic migratsiyasi orqali kiritiladi.

## 5. Testlar

GitHub Actions har bir branch'ga push bo'lganda va `main` uchun pull request ochilganda pytest testlarini bajaradi. Natija GitHub → **Actions** bo'limida ko'rinadi.
