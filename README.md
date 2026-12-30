# Kino bot

Telegram kino boti. Foydalanuvchi interfeysi o'zbek tilida.

## Railway sozlamalari

Railway Variables ichida quyidagilar bo'lishi kerak:

- `BOT_TOKEN` — BotFather tokeni
- `ADMIN_IDS` — admin Telegram ID, bir nechta bo'lsa vergul bilan
- `ADMIN_USERNAME` — admin username
- `DATABASE_URL` — Railway PostgreSQL reference
- `POST_CHANNEL_ID` — asosiy post kanali ID'si
- `STORAGE_CHANNEL_ID` — yopiq ombor kanali ID'si

Botni ikkala kanalga ham admin qiling. Post kanalida xabar yuborish, ombor kanalida xabar nusxalash huquqi bo'lishi kerak.
Dockerfile ishga tushishda `alembic upgrade head` bajaradi.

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
