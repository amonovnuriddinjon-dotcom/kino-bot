# Kino bot

Telegram kino boti. Foydalanuvchi interfeysi o'zbek tilida.

## Railway sozlamalari

Railway Variables ichida quyidagilar bo'lishi kerak:

- `BOT_TOKEN` — BotFather tokeni
- `ADMIN_IDS` — admin Telegram ID, bir nechta bo'lsa vergul bilan
- `ADMIN_USERNAME` — admin username
- `DATABASE_URL` — Railway PostgreSQL reference
- `REDIS_URL` — Railway Redis service'ining private connection URL'i (FSM holatlari qayta ishga tushganda saqlanishi uchun majburiy)
- `POST_CHANNEL_ID` — asosiy post kanali ID'si
- `STORAGE_CHANNEL_ID` — yopiq ombor kanali ID'si

Botni ikkala kanalga ham admin qiling. Post kanalida xabar yuborish, ombor kanalida xabar nusxalash huquqi bo'lishi kerak. Railway'da Redis service yarating va uning private URL qiymatini bot service Variables ichida `REDIS_URL` nomi bilan ulang. Redis ulanmasa bot ataylab ishga tushmaydi: bu FSM jarayonlari yo'qolib ketishining oldini oladi.\nDockerfile ishga tushishda `alembic upgrade head` bajaradi.

## Admin buyruqlari

### /addmovie
Video yoki video fayl yuboring, nomini kiriting, yakka kino/serial turini va huquq holatini tanlang, post rasmini yuboring yoki o'tkazib yuboring, so'ng namunani tasdiqlang. Video ombor kanalida saqlanadi va kino kodi yaratiladi.

### /delmovie
Kino kodini yuboring va o'chirishni tasdiqlang. Kino bazada o'chirilgan deb belgilanadi; ombordagi video arxivda qoladi.

### /pending, /ads, /channels
- `/pending` — kutilayotgan to'lovlar.
- `/ads` — faol reklamalar va ularni to'xtatish.
- `/channels` — faol pulli kanallar va ularni to'xtatish.

## 7-bosqich: yordam, statistika, ommaviy xabar va zaxira

- `ℹ️ Yordam` — kino olish, pulli obuna, kanal ulash va reklama bo'yicha o'zbekcha ko'rsatma. Admin bilan bog'lanish tugmasi `ADMIN_USERNAME` dan olinadi.
- `/stats` — jami/bugungi/7 kunlik foydalanuvchilar, faol obunalar, bugungi/oylik/jami tasdiqlangan tushum, faol kanallar/reklamalar/kinolar va eng ko'p so'ralgan 10 ta kino.
- `/sendusers` — admin bitta xabar yuboradi; bot uni ombor kanaliga saqlaydi, namunasini ko'rsatadi va tasdiqdan keyin barcha faol foydalanuvchilarga navbat orqali yuboradi. Yakunda yetdi/yetmadi hisoboti yuboriladi. `/cancel` bilan bekor qilish mumkin.
- Kunlik PostgreSQL zaxirasi Toshkent vaqti bilan 00:30 da `pg_dump` orqali olinadi va adminlarga Telegram fayli sifatida yuboriladi. Zaxira maxsus formatdagi `.dump` fayl bo'ladi.

### Zaxiradan tiklash

Zaxira faylini xavfsiz joyga yuklab oling. PostgreSQL tiklash uchun PostgreSQL client o'rnatilgan muhitda:

```bash
pg_restore --clean --if-exists --no-owner --no-privileges --dbname="$DATABASE_URL" kino-bot-backup.dump
```

Tiklashdan oldin mavjud bazaning alohida nusxasini oling. `DATABASE_URL` maxfiy ma'lumot; uni chatga yoki GitHub'ga joylamang.

## Bekor qilish

Adminning ko'p bosqichli jarayonida `/cancel` yuborib bekor qilish mumkin.


## 8-bosqich: Reels Worker

Worker alohida VPS'da ishlaydi; Telegram bot Railway'da qoladi. Ikkalasi bitta PostgreSQL bazasidan foydalanadi.

### Reels jarayoni

1. Admin `/addmovie` orqali video fayl yoki huquqi bor video havolasini yuboradi.
2. Video ombor kanalida saqlanadi yoki Worker `yt-dlp` orqali havoladan yuklaydi (playlist emas, 2 GB gacha).
3. Worker Telethon orqali ombor kanalidan videoni yuklab oladi, FFmpeg bilan audioni 16 kHz mono FLAC qiladi.
4. Avval faqat dastlabki 5 daqiqa Gemini (`GEMINI_API_KEY` bo'lsa, aks holda Groq Whisper `whisper-large-v3`) bilan matnga olinadi va DeepSeek orqali o'zbekchaga tarjima qilinadi. `REELS_AUTO_APPROVE=true` (standart) bo'lsa, namuna admin tasdig'isiz davom etadi. `false` qilinsa, namuna adminlarga yuboriladi.
5. Tarjima tasdiqlangach (avtomatik yoki admin), Worker butun filmni transkripsiya va tarjima qiladi; so'ng sahna chegaralari va audio RMS cho'qqilarini tahlil qilib, 30–60 soniyalik 2 ta lavhani tanlaydi.
6. Har lavha avval manbadagi qora hoshiyalardan tozalanadi, so'ng kinoning o'z nisbati saqlanadi. Kenglik 1920 dan, landshaft balandligi 1080 dan oshmaydi; o'lchamlar juft. Subtitr va suv belgisi yozilmaydi. Tayyor videolar adminlarga yuboriladi. Kino kodini Instagram'da admin o'zi yozadi.

Faqat public domain, litsenziyalangan yoki o'zingizga tegishli kontentni yuklang. DRM yoki boshqa himoyani aylanib o'tish amalga oshirilmaydi.

### Worker VPS talablari

- Ubuntu 22.04/24.04 yoki Docker.
- Kamida 4 GB RAM, 10 GB bo'sh disk; tavsiya etilgan disk: 40 GB NVMe.
- FFmpeg, Python 3.12 va loyiha `requirements.txt`.
- `API_ID`, `API_HASH`, `BOT_TOKEN`, `DATABASE_URL`, `STORAGE_CHANNEL_ID`, `ADMIN_IDS`, `GEMINI_API_KEY` (yoki zaxira sifatida `GROQ_API_KEY`), `DEEPSEEK_API_KEY`. Ixtiyoriy: `REELS_AUTO_APPROVE` (standart `true`).
- VPS Railway'dan tashqarida bo'lsa, `DATABASE_URL` uchun Railway PostgreSQL'ning tashqi/public ulanish manzilidan foydalaning. Ichki Railway host tashqi VPS'dan ochilmasligi mumkin.

### Ishga tushirish

Loyiha kodini VPS'ga joylashtirib, Python 3.12 muhitida `pip install -r requirements.txt` bajaring. `ffmpeg` tizimga o'rnatilgan bo'lishi kerak. Kerakli Variables'ni VPS muhitiga kiriting va:

```bash
python -m reels.worker
```

Docker ishlatilsa, shu repodagi Dockerfile FFmpeg va PostgreSQL client'ni o'rnatadi; container start command sifatida `python -m reels.worker` belgilanadi. Bot Railway'da migratsiyani bajarganidan keyin Worker'ni ishga tushiring.

Worker Telethon bot sessiyasini birinchi ulanishda yaratadi va `worker_sessions` jadvalida bot tokenidan hosil qilingan kalit bilan shifrlab saqlaydi. Shu sababli bazadagi zaxira nusxasida sessiya ochiq ko'rinishda bo'lmaydi. PostgreSQL ulanish ma'lumotlari ham maxfiy hisoblanadi. `/reels` oxirgi 10 ta vazifa holatini ko'rsatadi. `REELS_AUTO_APPROVE=false` bo'lsa, tarjima namunasi admin tasdig'ini kutadi.


## 9-bosqich: sharhli Reels

Admin /addcommentary KINO_KODI buyrug'i bilan omborda mavjud faol kino uchun sharhli Reels vazifasini yaratadi.

1. Worker mavjud o'zbekcha transkriptni ishlatadi; topilmasa to'liq transkripsiya va tarjima qiladi.
2. DeepSeek transkriptga asoslanib, voqealar tartibida 90–120 soniyaga mo'ljallangan sharh ssenariysini yozadi. Yakuniy sirni ochish va transkriptda yo'q voqealarni to'qish taqiqlanadi.
3. Ssenariy adminlarga vaqt belgilari va bo'lak raqamlari bilan yuboriladi. Admin tasdiqlashi, `3: yangi matn` shaklida bo'lakni tahrirlashi, qayta yozdirishi, syujet izohi qo'shishi yoki bekor qilishi mumkin.
4. Tasdiqlangan matn Edge TTS `uz-UZ-SardorNeural` ovoziga aylantiriladi.
5. FFmpeg kinodan tegishli lavhalarni qora 1080×1920 fon markaziga joylaydi; asl kino ovozi ishlatilmaydi, faqat sharhlovchi ovozi eshitiladi.
6. Video 90–120 soniya oralig'ida bo'lishi va 50 MB Telegram limitidan past bo'lishi tekshiriladi; tayyor video adminlarga yuboriladi.

Sharhli Reels uchun ham faqat foydalanish huquqi bor kontentdan foydalaning.


## 10-bosqich: yakuniy tekshiruv va tiklash sinovi

- GitHub Actions unit testlardan tashqari PostgreSQL 18 bilan haqiqiy `pg_dump → pg_restore` sinovini ham bajaradi.
- Tiklash faqat alohida `kino_restore_*` bazasiga amalga oshiriladi; manba baza o'zgartirilmaydi.
- Tekshiruv jadvallar soni, Alembic versiyasi va nazorat ma'lumotining tiklanganini tasdiqlaydi.
- Railway va VPS loglarini ko'rish, xatolarni aniqlash hamda nosozlikdan keyingi nazorat ro'yxati: [docs/OPERATIONS.md](docs/OPERATIONS.md).

**Muhim:** CI'dagi tiklash sinovi production bazani emas, vaqtinchalik PostgreSQL bazasini tekshiradi. Haqiqiy production tiklash faqat alohida zaxira va operator nazorati bilan bajariladi.


## 11-bosqich: ishonchlilik va barqarorlik

- Ommaviy yuborish worker'i PostgreSQL session-level advisory lock bilan himoyalangan: bir vaqtning o'zida faqat bitta bot nusxasi reklama yoki `/sendusers` navbatini bajaradi. Jarayon yoki DB ulanishi uzilsa, lock avtomatik bo'shaydi.
- Fon vazifalari nazoratchi orqali ishlaydi. Kutilmagan xato bo'lsa, log yoziladi va kutish oralig'i oshirib borilgan holda qayta ishga tushadi.
- Bot ishga tushganda `POST_CHANNEL_ID` va `STORAGE_CHANNEL_ID` bo'yicha admin huquqi hamda kanalga post joylash huquqi tekshiriladi. Muammo bo'lsa adminlarga ogohlantirish yuboriladi.
- FSM ma'lumotlari Redis'da saqlanadi. `REDIS_URL` majburiy; Redis ulanmasa bot ishga tushmaydi.
- To'lov cheklari `admin_payment_notifications` navbatiga to'lov bilan bir tranzaksiyada yoziladi. Admin xabari vaqtincha yuborilmasa, navbat qayta urinadi (10 urinishgacha); yuborilgan xabar holati bazada saqlanadi.
- Telegram yuborish amali va DB yozuvi orasida uzilish bo'lsa, qayta urinish ayrim xabarlarni takror yuborishi mumkin; Telegram Bot API bilan mutlaq exactly-once kafolati mavjud emas.
