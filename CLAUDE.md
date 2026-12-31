# Kino bot + Reels tizimi (yakuniy versiya)

Telegram kino bot (foydalanuvchilar uchun) va admin uchun Reels tayyorlash tizimi.
Interfeys faqat o'zbek tilida.

## 1. Ish qoidalari (Claude uchun)
- Bir safarda faqat BITTA qism (12-bo'lim). Men "keyingisi" demagunimcha o'tma.
- Har qismni to'liq yoz: qisqartirma, "TODO" qoldirma.
- Menda noutbuk yo'q, faqat telefon. Lokal ishga tushirishni so'rama: kod GitHub'ga,
  sinov serverda alohida sinov boti bilan. Deploy va log ko'rish uchun nima bosishimni yoz.
- Muhim mantiqqa (to'lov, joy hisobi, obuna muddati) pytest testlari yoz va o'zing ishga tushir.
- Men yangi boshlovchiman: o'zbek tilida, sodda tushuntir.
- Xato chiqsa: logni o'qi (ko'ra olmasang, mendan so'ra), sababini ayt, keyin tuzat.
- Noaniq joy bo'lsa, so'ra. Bu faylni men so'rasamgina o'zgartir (12-bo'lim belgilaridan tashqari).

## 2. Stek va arxitektura
- Python 3.12, aiogram 3, SQLAlchemy 2 (async), PostgreSQL, Alembic, pydantic-settings.
- Reels: FFmpeg, Groq Whisper (`whisper-large-v3`), PySceneDetect (headless),
  DeepSeek (OpenAI bilan mos API), edge-tts, yt-dlp, Telethon.
- Deploy: Dockerfile (FFmpeg ichida). 1-7-qismlar Railway'da. 8-qismdan oldin reels serverini
  narxga qarab tanlaymiz (tavsiya: 4 GB RAM, 10 GB bo'sh disk).
- `bot` va `worker` alohida jarayonlar, baza umumiy.
- Yopiq "ombor" kanal: kinolar va reklama materiallari. Foydalanuvchiga `copyMessage` bilan
  yuboriladi. Worker kinoni Telethon (bot token + API_ID/API_HASH) bilan yuklab oladi.
  Telethon sessiyasi bazada saqlanadi (StringSession).

```
bot/     main.py, texts.py, handlers/, keyboards/, middlewares/, states/, services/
db/      models.py, repo/, migrations/
reels/   worker.py, download.py, transcribe.py, detect.py, select_clips.py,
         script.py, tts.py, render.py
tests/
storage/ vaqtinchalik fayllar
```
- Hamma bot matnlari `bot/texts.py` da.
- `.gitignore`: .env, storage/, __pycache__/, .venv/, *.session

## 3. Umumiy qoidalar
- Vaqt bazada UTC; ko'rsatish va jadvallar Asia/Tashkent (ZoneInfo).
- Kalitlar faqat `.env` / Railway Variables.
- ADMIN_IDS (bitta yoki vergul bilan bir nechta). Har admin buyrug'i VA callback tekshiriladi.
- Ko'p bosqichli jarayonlar FSM bilan, har bosqichda "❌ Bekor qilish".
  Noto'g'ri narsa yuborilsa, qayta so'raladi.
- Loglar stdout'ga. Kutilmagan xato adminga yuboriladi (bir xil xato takror emas).
- Foydalanuvchi flood'idan himoya (throttling).
- Bot ishga tushganda post va ombor kanalidagi huquqlarini tekshiradi, yetmasa adminga yozadi.

## 4. Foydalanuvchi oqimi
1. `/start` yoki post tugmasi (`t.me/<bot>?start=KOD`). Foydalanuvchi bazaga yoziladi.
2. Obuna tekshiruvi:
   - Pulli obunachi: faqat post kanali ("Bu bizning kanal, siz uchun postlar shu yerda").
   - Boshqalar: post kanali + barcha faol majburiy kanallar.
   - Tugmalar bitta ustunda, tartib bo'yicha, oxirida "✅ Tekshirish".
3. O'tsa: "Endi botdan foydalanishingiz mumkin. Kino kodini kiriting".
   Postdan kelgan bo'lsa, o'sha kino darhol yuboriladi.

- A'zolik bor: creator, administrator, member, restricted (is_member=True).
- Tekshiruv har kino so'rovida; natija 60 s keshlanadi, "Tekshirish" keshni chetlab o'tadi.
- Kanalni tekshirib bo'lmasa (bot admin emas, kanal o'chgan): foydalanuvchini to'sma,
  kanalni "xato" holatiga o'tkaz va adminga yoz.
- Menyu, to'lov va yordam obunasiz ham ochiq.
- Kod butun son ("007" = 7). Raqam bo'lmasa: "Kino kodini raqam bilan yozing".
  Topilmasa: "Bunday kodli kino topilmadi".
- Serialda "▶️ Keyingi qism" tugmasi (keyingi qism bor va o'chirilmagan bo'lsa).

## 5. Menyu: 💎 Obuna, ➕ Majburiy kanal qo'shish, 📣 Reklama, ℹ️ Yordam

### 5.1. 💎 Obuna
- 1 hafta: 20 000 so'm. 1 oy: 30 000 so'm.
- Sahifada: "Reklama xabarlari obunachilarga ham keladi".
- Tarif → karta va summa → chek (rasm yoki PDF) → admin.
- Yangi tugash = max(hozir, eski tugash) + muddat.
- Tugashiga 1 kun qolganda bir marta eslatma.

### 5.2. ➕ Majburiy kanal yoki guruh qo'shish
40 000 so'm, 14 kun. Jami 7 joy: post kanali (doimiy) + 6 pulli.
1. "Kanalingiz yoki guruhingizni botimizga ulang. Foydalanuvchilar botdan foydalanishdan
   oldin unga obuna bo'ladi. Narx: 40 000 so'm, muddat: 14 kun. Davom etasizmi?" [Ha] [Yo'q]
2. Bo'sh joy tekshiriladi. Yo'q bo'lsa: "Hozir bo'sh joy yo'q. Eng yaqin joy: <faol pulli
   kanallarning eng erta tugash sanasi>". Joylar faqat kutilayotgan so'rovlar bilan band
   bo'lsa: "Keyinroq urinib ko'ring".
3. "Botni kanalingizga admin qiling (yopiq kanalda taklif havolasi huquqi ham kerak)".
   Foydalanuvchi @username yuboradi yoki kanaldan post forward qiladi
   → [✅ Botni admin qildim].
4. Bot tekshiradi: admin ekanligi va kanal ro'yxatda yo'qligi.
5. Joy 30 daqiqaga band qilinadi → karta → chek.
6. Chek kelgach, joy admin qaror qilguncha band. Tasdiqlashda joy qayta tekshiriladi.
   30 daqiqadan keyin chek kelsa, joy qayta tekshiriladi; joy bo'lmasa admin tugmasi chiqadi.

- Band joy = faol pulli kanallar + muddati o'tmagan bandlar + tasdiq kutayotganlar.
- Tugashiga 2 kun qolganda egasiga eslatma. Tugagach kanal ro'yxatdan chiqadi
  (bazada qoladi) va egasiga xabar boradi.

### 5.3. 📣 Reklama
- 30 000 so'm, 7 kun, kuniga 2 marta (10:00 va 20:00), BARCHA faol foydalanuvchilarga.
- [Ha/Yo'q] → bitta xabar (matn, rasm, video yoki fayl, izoh bilan) → namuna → chek → admin.
- Material darhol ombor kanalga nusxalanadi.
- Tasdiqlangach, keyingi 14 ta vaqt jadvalga yoziladi.
- Bir vaqtga bir nechta reklama to'g'ri kelsa, orasi 20 daqiqa.
- Tugagach egasiga va adminga hisobot: yetdi / yetmadi.
- Admin qo'lda tekshiradi. Taqiqlangan: qimor, 18+, firibgarlik, pirat havolalar.

### 5.4. ℹ️ Yordam
Kino olish, obuna, kanal qo'shish va reklama qisqacha tushuntiriladi (narxlar settings'dan).
[👤 Admin bilan bog'lanish] (t.me/ADMIN_USERNAME) [⬅️ Orqaga]

## 6. To'lovlar
- Adminga: foydalanuvchi, xizmat, summa, chek (+ reklama materiali yoki kanal),
  [✅ Tasdiqlash] [❌ Rad etish].
- Bir marta tasdiqlash: `UPDATE payments SET holat='tasdiqlangan' WHERE id=? AND
  holat='kutilmoqda'`. Faqat 1 qator o'zgarsa, shu tranzaksiyada xizmat beriladi.
- Rad etishda sabab ixtiyoriy. Foydalanuvchiga: "So'rovingizni admin rad etdi" + sabab
  + admin bilan bog'lanish tugmasi.
- Summa to'lov paytidagi narx bilan saqlanadi.

## 7. Admin buyruqlari
- `/addmovie`: video (fayl yoki forward; link 8-qismda) → nom → serialmi (tanlash yoki yangi,
  qism raqami) → huquq holati (majburiy: public domain / litsenziya / o'z kontentim)
  → post rasmi → namuna → tasdiq.
  - Kod avtomatik (baza sequence), qayta berilmaydi.
  - Video ombor kanalga nusxalanadi.
  - Post kanaliga: rasm, nom, kod, [▶️ Kinoni ko'rish].
  - 8-qismdan boshlab reels navbatiga tushadi.
- `/delmovie`: kod → nom → tasdiq. Kino "ochirilgan" bo'ladi (qator saqlanadi), kanal posti
  o'chiriladi; o'chmasa adminga havola. Ombordagi fayl arxivda qoladi.
- `/sendusers`: bitta xabar → namuna → tasdiq → yuborish → hisobot.
- `/stats`: foydalanuvchilar (jami, bugun, 7 kun), faol obunalar, tushum (bugun, oy, jami),
  kanallar, reklamalar, kinolar soni, eng ko'p so'ralgan 10 ta.
- `/reels`: navbatda, ishlanmoqda, tasdiq kutmoqda, tayyor, xato (oxirgi 10 ta).
- `/pending`: kutilayotgan to'lovlar, tugmalari bilan.
- `/ads`, `/channels`: faol ro'yxat va to'xtatish.

## 8. Ommaviy yuborish (reklama va /sendusers)
- Bitta navbat, bir vaqtda bitta yuborish, sekundiga ~25 xabar.
- `TelegramRetryAfter`: `retry_after` soniya kut. `TelegramForbiddenError`: users.faol=False.
- Oxirgi foydalanuvchi ID saqlanadi: qayta ishga tushsa, o'sha joydan davom etadi.

## 9. Reels
### Navbat (`reels_jobs`)
- turi: yuklash, lavha, sharh. holat: pending, processing, waiting_approval, completed, failed.
- `SELECT ... FOR UPDATE SKIP LOCKED`. locked_until = +10 daqiqa, ish davomida uzaytiriladi.
  Muddati o'tsa, pending ga qaytadi.
- attempts vazifa olinganda oshadi; 3 urinishdan keyin failed va adminga xabar.
- Bir vaqtda bitta video; tugagach vaqtinchalik fayllar o'chiriladi.

### Matn olish
- Audio: 16 kHz mono FLAC, ~10 daqiqalik bo'laklar (Groq hajm limiti); vaqtlarga bo'lak
  siljishi qo'shiladi. 429 xatosida kutib qayta urin.
- Matn bazada saqlanadi (har kino uchun bir marta).
- Avval 5 daqiqalik parchada o'zbekcha sifatni menga ko'rsat.

### DeepSeek javobi
- JSON, vaqtlar soniyada: `[{"matn": "...", "boshi": 12.5, "oxiri": 20.0}]`.
- Tekshiruv: 0 <= boshi < oxiri <= video uzunligi. Xato bo'lsa qayta so'ra (3 martagacha).

### 1 va 2-reels: qiziq lavhalar
Matn + sahna chegaralari + ovoz cho'qqilari → 2 ta lavha, har biri 30-60 s.
1080x1920, xira fon, o'zbekcha subtitr, suv belgisi, oxirida "Kino kodi: N".

### 3-reels: sharhli montaj
90-120 s, qora fon, kino o'rtada, faqat sharhlovchi ovozi.
1. DeepSeek o'zbekcha sharh yozadi (matn + ixtiyoriy syujet bayoni), voqea tartibida.
   Matnda yo'q voqeani o'ylab topmasin.
2. Admin: [✅ Tasdiqlash] [✏️ Tahrirlash] ("3: yangi matn") [🔄 Qayta yozish] [📝 Syujet qo'shish].
3. Ovoz: edge-tts `uz-UZ-SardorNeural` (norasmiy kutubxona: alohida modul).
4. Har lavha o'z ovozi uzunligiga moslanadi.
5. Sirni ochma, oxiri: "...Davomi botda, kod: N" (N = kino kodi).

Tayyor video adminga yuboriladi (50 MB dan oshsa siqiladi). Instagram'ga admin joylaydi.
Link orqali yuklash (yt-dlp): faqat huquqi bor kontent, DRM aylanib o'tilmaydi, 2 GB gacha.

## 10. Baza
- users: telegram_id, username, ism, faol, created_at, last_seen
- series: id, nom
- movies: id, kod (unique), nom, series_id, qism, ombor_msg_id, post_msg_id, huquq_holati,
  holat (tayyorlanmoqda, faol, ochirilgan), sorov_soni, created_at
- channels: id, chat_id (unique), nom, havola, tartib, doimiy, owner_id, boshlanish, tugash,
  holat (faol, tugagan, xato, toxtatilgan), eslatma_yuborilgan
- channel_requests: id, user_id, chat_id, nom, havola, holat (band, kutilmoqda, tasdiqlangan,
  rad, bekor), reserved_until, created_at
- subscriptions: id, user_id, turi (hafta, oy), boshlanish, tugash, eslatma_yuborilgan
- payments: id, user_id, turi (obuna, kanal, reklama), ref_id, summa, chek_file_id,
  holat (kutilmoqda, tasdiqlangan, rad), admin_id, rad_sababi, created_at, hal_qilingan
- ads: id, user_id, ombor_msg_id, holat (kutilmoqda, faol, tugagan, toxtatilgan, rad), created_at
- broadcasts: id, turi (reklama, sendusers), ad_id, ombor_msg_id, vaqt, holat,
  last_user_id, yetdi, yetmadi
- transcripts: movie_id, segments (JSON)
- reels_jobs: id, movie_id, turi, holat, payload (JSON), attempts, error_message,
  worker_id, locked_until, created_at, started_at, completed_at
- settings: key, value (narxlar, muddatlar, kanal joylari, reklama vaqtlari, suv belgisi)

Bog'lanishlar va takrorlanmaslik cheklovlari bilan. O'zgarish faqat Alembic orqali.
Zaxira: har kuni `pg_dump`, fayl adminga Telegram'da. Tiklash yo'riqnomasi README'da.

## 11. .env
BOT_TOKEN, ADMIN_IDS, ADMIN_USERNAME, CARD_NUMBER, CARD_HOLDER, POST_CHANNEL_ID,
STORAGE_CHANNEL_ID, DATABASE_URL, REDIS_URL, API_ID, API_HASH, DEEPSEEK_API_KEY, DEEPSEEK_MODEL,
GROQ_API_KEY

## 12. Qurish tartibi
- [x] 1. Asos: config, baza, Alembic, Dockerfile, .gitignore, requirements.
      Tayyor: bot Railway'da /start ga javob beradi.
- [x] 2. Kanal tekshiruvi va kino berish (sinov uchun oddiy /addmovie: video + nom).
      Tayyor: obunasizga tugmalar chiqadi, obunadan keyin kod bo'yicha kino keladi.
- [x] 3. To'liq /addmovie, /delmovie, kanal posti, serial.
      Tayyor: post tugmasi aynan o'sha kinoni beradi.
- [x] 4. Obuna, to'lov tasdiqlash, /pending.
      Tayyor: obunachidan faqat post kanali so'raladi.
- [x] 5. Majburiy kanal, joy band qilish, /channels.
      Tayyor: joylar to'lganda chek so'ralmaydi.
- [x] 6. Reklama, yuborish navbati, /ads. Tayyor: vaqtida keladi, takrorlanmaydi.
- [x] 7. Yordam, /stats, /sendusers, kunlik zaxira. Tayyor: zaxira fayli adminga keladi.
- [x] 8. Worker: matn olish, 1 va 2-reels, /reels, link orqali yuklash.
      Tayyor: kino qo'shilgach 2 ta reels keladi.
- [x] 9. Sharhli reels. Tayyor: matn tasdiqlangach video keladi.
- [x] 10. Yakuniy tekshiruv: zaxiradan tiklash sinovi, loglar, xato holatlari.
- [x] 11. Ishonchlilik: ommaviy yuborish locki, fon vazifalari nazorati, kanal huquqlari, Redis FSM, chek xabarlari navbati va regressiya testlari.

## 13. Keyinroq (hozir qurilmaydi)
/editmovie, /ban, /unban, /maintenance

## 14. Taxminlar (o'zgartirsa bo'ladi)
- Har serial qismi o'z kodiga ega.
- Obuna muddati tugamasdan qayta olinsa, qolgan kunlarga qo'shiladi.
- Reklama vaqti 10:00 va 20:00.
- 1 va 2-reels: 30-60 s, xira fon, o'zbekcha subtitr (boshqa tildagi kino tarjima qilinadi).
- Sharhlovchi ovozi: Sardor.
- Huquq holatini tanlamasdan kino qo'shilmaydi.
- O'chirilgan kino fayli arxivda qoladi.
- /pending, /ads, /channels buyruqlari va kunlik zaxira qo'shimcha taklif.
