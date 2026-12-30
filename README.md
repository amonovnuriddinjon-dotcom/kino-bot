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

1. Video yoki video fayl yuboring.
2. Kino nomini yuboring.
3. Yakka kino yoki serial ekanini tanlang.
4. Serial bo'lsa, serial nomi va qism raqamini kiriting.
5. Huquq holatini tanlang: Public domain, litsenziya yoki o'z kontentim.
6. Post rasmi yuboring yoki o'tkazib yuboring.
7. Namuna ma'lumotni tekshirib, tasdiqlang.

Tasdiqlangach, video ombor kanalida saqlanadi, bazaga noyob kino kodi yoziladi va post kanaliga kino posti chiqariladi. Postdagi tugma botga aynan shu kod bilan olib kiradi.

### /delmovie

Kino kodini yuboring va o'chirishni tasdiqlang. Kino bazada `ochirilgan` holatiga o'tadi. Post kanaldagi xabar o'chiriladi. Ombordagi video arxivda qoladi.

### Serial

Serial qismlari alohida kino kodiga ega. Keyingi qism mavjud bo'lsa, kino yuborilgandan so'ng `▶️ Keyingi qism` tugmasi ko'rsatiladi.

### Bekor qilish

Adminning ko'p bosqichli jarayonida `/cancel` yuborib bekor qilish mumkin.

## Zaxira va tiklash

Kunlik Telegram zaxira yuborish keyingi bosqichda qo'shiladi. PostgreSQL uchun Railway backup funksiyasidan foydalaning.
