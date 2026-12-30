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


## 4-bosqich: pulli obuna va to'lovlar

Foydalanuvchi `💎 Obuna` menyusidan tarif tanlaydi:
- 1 hafta — 20 000 so'm (7 kun)
- 1 oy — 30 000 so'm (30 kun)

To'lov rekvizitlari `CARD_NUMBER` va `CARD_HOLDER` orqali Railway Variables'da beriladi. Foydalanuvchi chekni rasm yoki PDF qilib yuboradi. Bot to'lov yozuvini `payments` jadvaliga saqlaydi va adminlarga tasdiqlash/rad etish tugmalari bilan yuboradi.

Admin:
- `/pending` — kutilayotgan to'lovlar ro'yxati.
- `✅ Tasdiqlash` — to'lovni bir marta tasdiqlaydi va obunani faollashtiradi.
- `❌ Rad etish` — to'lovni rad etadi va foydalanuvchiga xabar yuboradi.

Obuna muddati:
- Yangi obuna hozirgi vaqtdan boshlanadi.
- Faol obuna ustiga yana obuna olinsa, yangi muddat eski tugash vaqtiga qo'shiladi.
- Muddati o'tgan obuna qayta sotib olinsa, yangi muddat hozirgi vaqtdan boshlanadi.
- Tugashiga 24 soatdan kam qolganda foydalanuvchiga bir marta eslatma yuboriladi.\n- Pulli obunachidan faqat asosiy post kanaliga a'zolik so'raladi; boshqa majburiy kanallar talab qilinmaydi.
- Reklama xabarlari obunachilarga ham yuborilishi haqidagi ogohlantirish tarif sahifasida ko'rsatiladi.

Railway Variables'da `CARD_NUMBER` va `CARD_HOLDER` ni to'ldiring. Karta raqamini GitHub'ga yoki chatga yubormang.
