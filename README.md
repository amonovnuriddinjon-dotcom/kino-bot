# Kino bot

Telegram kino boti. Interfeys o'zbek tilida.

## Railway sozlamalari

Railway Variables ichida quyidagilarni kiriting:

- `BOT_TOKEN` — BotFather tokeni
- `ADMIN_IDS` — admin Telegram ID, bir nechta bo'lsa vergul bilan
- `ADMIN_USERNAME` — admin username
- `DATABASE_URL` — Railway PostgreSQL reference
- `POST_CHANNEL_ID` — asosiy post kanali ID'si (masalan, -100...)
- `STORAGE_CHANNEL_ID` — yopiq ombor kanali ID'si (masalan, -100...)

Bot ishga tushishidan oldin PostgreSQL migratsiyalari Dockerfile orqali bajariladi.

## 2-bosqich: kanal tekshiruvi va kino yuborish

1. Botni post kanali va ombor kanaliga admin qiling.
2. Botga `/addmovie` yuboring, video yoki video faylni yuboring, keyin kino nomini yuboring.
3. Bot qaytargan kodni saqlang.
4. Foydalanuvchi botga kod yuboradi. Obuna shartlari bajarilsa, kino ombor kanaldan nusxalanadi.
5. Majburiy qo'shimcha kanallar `channels` jadvalidan tekshiriladi; boshqaruv interfeysi keyingi bosqichda qo'shiladi.

## Zaxira va tiklash

PostgreSQL zaxira nusxasi Railway backup imkoniyatlari orqali boshqariladi. Kunlik Telegram zaxira yuborish keyingi bosqichda qo'shiladi.
