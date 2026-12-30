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


## 5-bosqich: pulli majburiy kanal yoki guruh

Foydalanuvchi `➕ Majburiy kanal qo'shish` menyusidan kanal/guruh ulashni boshlaydi:
- Narx: 40 000 so'm; amal qilish muddati: 14 kun.
- Jami 7 ta joy: asosiy post kanali + 6 ta pulli joy.
- Avval bo'sh joy tekshiriladi. Joylar to'la bo'lsa, eng yaqin faol pulli kanalning tugash sanasi ko'rsatiladi; faqat to'lov tekshiruvlari band qilgan bo'lsa, keyinroq urinib ko'rish so'raladi.
- Foydalanuvchi botni kanal/guruhga admin qiladi, so'ng @username yoki forward qilingan post yuboradi.
- Bot o'zining admin huquqini va yuboruvchining kanal/guruh admini ekanini tekshiradi.
- Yopiq kanal/guruhda botda taklif havolasi yaratish huquqi bo'lishi shart.
- Tekshiruvdan keyin joy 30 daqiqaga band qilinadi. Chek kelgach, so'rov admin qaroriga qadar joyni band qiladi.
- 30 daqiqadan keyin chek kelsa, joy qayta tekshiriladi. Joy qolmagan bo'lsa, admin bilan bog'lanish tugmasi ko'rsatiladi.
- Admin `/pending` yoki chek xabaridagi tugmalar orqali to'lovni tasdiqlaydi/rad etadi.
- Tasdiqlanganda kanal 14 kun majburiy obunoga qo'shiladi. Tugashiga 2 kun qolganda egasiga eslatma boradi; muddat tugagach avtomatik chiqariladi.
- `/channels` — faol pulli kanallar; har birida `⏹ To'xtatish` tugmasi bor.

Pulli joylar bazada `channels` va `channel_requests` jadvallarida hisoblanadi. Joy band qilish PostgreSQL advisory lock bilan ketma-ket bajariladi. To'xtatilgan yoki muddati tugagan kanal keyin qayta ulanishi mumkin.


## 6-bosqich: reklama va ommaviy yuborish

Foydalanuvchi `📣 Reklama` menyusidan reklama buyurtma qiladi:
- Narx: 30 000 so'm; xizmat muddati: 7 kun.
- Reklama bitta xabar ko'rinishida bo'ladi: matn, rasm, video, animatsiya yoki fayl (rasm/video izohi bilan ham).
- Material avval `STORAGE_CHANNEL_ID` ombor kanaliga nusxalanadi, foydalanuvchiga namuna ko'rsatiladi.
- Foydalanuvchi chekni rasm yoki PDF ko'rinishida yuboradi. Admin `/pending` orqali namuna va chekni ko'rib chiqib tasdiqlaydi yoki rad etadi.
- Tasdiqlangach, 14 ta yuborish vaqti yaratiladi: Toshkent vaqti bilan har kuni 10:00 va 20:00, 7 kun davomida.
- Bir vaqtda bir nechta reklama bo'lsa, rejalashtirilgan yuborishlar orasida kamida 20 daqiqa saqlanadi.
- Ommaviy yuborish bitta navbatda bajariladi. Har bir xabardan keyin oxirgi foydalanuvchi ID va yetdi/yetmadi hisoblari bazaga yoziladi; jarayon qayta ishga tushsa davom etadi.
- Botni bloklagan foydalanuvchilar `faol=False` qilinadi. Telegram `RetryAfter` javobida ko'rsatilgan muddat kutiladi.
- `/ads` — faol reklamalar va qolgan yuborishlar. `⏹ To'xtatish` tugmasi qolgan yuborishlarni bekor qiladi.
- 14 ta yuborish tugagach, reklama egasi va adminlarga yetkazilgan/yetkazilmagan xabarlari bo'yicha hisobot yuboriladi.

Reklama materialini saqlash uchun bot `STORAGE_CHANNEL_ID` kanalida admin bo'lishi kerak. To'lov uchun `CARD_NUMBER` va `CARD_HOLDER` Railway Variables'da sozlangan bo'lishi kerak.
