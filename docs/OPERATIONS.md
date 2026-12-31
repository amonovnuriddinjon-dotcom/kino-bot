# Ishga tushirish va xatolarni tekshirish qo'llanmasi

Bu qo'llanma botni ishga tushirish, loglarni ko'rish, Redis va fon vazifalarini nazorat qilish, zaxirani tiklashni mashq qilish hamda nosozlikdan keyingi tekshiruv uchun.

## 1. GitHub Actions tekshiruvi

Har bir push yoki Pull Request'da quyidagilar bajariladi:

1. Python unit testlari.
2. PostgreSQL 18 sinov bazasiga Alembic migratsiyalari.
3. Nazorat qatori `settings` jadvaliga yoziladi.
4. `pg_dump` bilan custom-format zaxira olinadi.
5. Zaxira alohida `kino_restore_test` bazasiga `pg_restore` bilan tiklanadi.
6. Jadvallar soni, Alembic versiyasi va nazorat qatori solishtiriladi.

GitHub'da **Actions → Python tests** bo'limida har bir bosqich natijasini ko'ring. Qizil belgi bo'lsa, aynan yiqilgan qadam logini oching. CI tiklash sinovi ishlab turgan test bazasida bajariladi; u production bazani tekshirmaydi.

## 2. Zaxiradan tiklashni qo'lda mashq qilish

Faqat alohida sinov bazasidan foydalaning. Maqsad bazaning nomi majburiy ravishda `kino_restore_` bilan boshlanishi kerak. Skript shu bazadagi mavjud obyektlarni `pg_restore --clean --if-exists` orqali almashtiradi.

1. Production bazaga tegmaydigan alohida sinov PostgreSQL bazasini yarating, masalan `kino_restore_drill`.
2. Ishonchli manba zaxirasidan yoki sinov bazasidan foydalaning.
3. Muhit o'zgaruvchilarini belgilang:

```bash
export SOURCE_DATABASE_URL='postgresql://USER:PASSWORD@HOST:5432/SOURCE_DB'
export RESTORE_DATABASE_URL='postgresql://USER:PASSWORD@HOST:5432/kino_restore_drill'
python scripts/backup_restore_drill.py
```

Skript manba bazani o'zgartirmaydi, zaxirani vaqtinchalik katalogda yaratadi, arxivni tekshiradi va faqat ajratilgan maqsad bazaga tiklaydi. U parolni buyruq argumentlariga qo'ymaydi. Muvaffaqiyatda `result: SUCCESS`, jadvallar soni, Alembic versiyasi va tiklangan nazorat qiymatini chiqaradi.

**DIQQAT:** `RESTORE_DATABASE_URL` ni production `DATABASE_URL` bilan bir xil qilib qo'ymang. Skript maqsad bazadagi mavjud jadvallarni o'chirib qayta yaratishi mumkin. Sinovdan so'ng vaqtinchalik bazani o'chirish mumkin.

## 3. Loglarni ko'rish

### Railway'dagi bot

1. Railway loyihasini oching.
2. Bot service'ni tanlang.
3. **Deployments → eng so'nggi deployment → View Logs** ni bosing.
4. Ishga tushishda PostgreSQL ulanishi va bot ishga tushgani haqidagi INFO yozuvlarini tekshiring.
5. `ERROR` yoki `Traceback` qatoridan boshlab xato tafsilotini o'qing.

### VPS'dagi Reels worker

Agar worker systemd orqali ishlasa:

```bash
sudo systemctl status kino-reels-worker
sudo journalctl -u kino-reels-worker -n 200 --no-pager
sudo journalctl -u kino-reels-worker -f
```

Docker ishlatilsa:

```bash
docker ps
docker logs --tail 200 -f CONTAINER_NAME
```

Loglarni ommaga yubormang: ularda ichki chat ID, fayl yo'llari yoki xizmat tafsilotlari bo'lishi mumkin. Token, API kalit va DATABASE_URL hech qachon log yoki GitHub'ga yozilmasin.

## 4. Ko'p uchraydigan xatolar

| Belgisi | Ehtimoliy sabab | Tekshirish |
|---|---|---|
| Bot DB'ga ulana olmaydi | DATABASE_URL noto'g'ri, DB uxlagan yoki tarmoq yopiq | Railway PostgreSQL holati va Variables'ni tekshiring |
| Bot Redis sabab ishga tushmaydi | REDIS_URL noto'g'ri yoki Redis service ishlamayapti | Railway Redis service holati va bot Variables'dagi REDIS_URL reference'ni tekshiring |
| FSM bosqichi saqlanmaydi | Redis ulanishi uzilgan | Redis loglari va botdagi Redis ulanish xabarlarini tekshiring |
| To'lov cheki adminga kelmadi | Admin botni bloklagan yoki Telegram vaqtincha xato qaytargan | `admin_payment_notifications` navbatini va `payment_notification_loop` loglarini tekshiring; 10 urinishdan keyin `failed` holatini ko'rib chiqing |
| Ommaviy yuborish boshlanmayapti | Boshqa bot nusxasi advisory lockni ushlab turibdi | Ikkinchi nusxa faol emasligini tekshiring; DB ulanishi uzilganda lock avtomatik bo'shaydi |\n| Bot Redis sabab ishga tushmaydi | REDIS_URL noto'g'ri yoki Redis service ishlamayapti | Railway Redis service holati va bot Variables'dagi REDIS_URL reference'ni tekshiring |\n| FSM bosqichi saqlanmaydi | Redis ulanishi uzilgan | Redis loglari va botdagi Redis ulanish xabarlarini tekshiring |\n| To'lov cheki adminga kelmadi | Admin botni bloklagan yoki Telegram vaqtincha xato qaytargan | `admin_payment_notifications` navbatini va `payment_notification_loop` loglarini tekshiring; 10 urinishdan keyin `failed` holati qo'lda ko'rib chiqiladi |\n| Ommaviy yuborish boshlanmayapti | Boshqa bot nusxasi advisory lockni ushlab turibdi | Ikkinchi nusxa faol emasligini tekshiring; DB ulanishi uzilganda lock avtomatik bo'shaydi |
| Migratsiya xatosi | Alembic versiyalari mos emas yoki DB ruxsati yetarli emas | Deployment logidagi Alembic xatosini tekshiring; production'da qo'lda jadval o'chirmang |
| Bot kanalda post qila olmaydi | Bot admin emas yoki huquq yetarli emas | POST_CHANNEL_ID va botning kanal huquqlarini tekshiring |
| Worker advisory lock ololmaydi | Boshqa worker ishlayapti | Ikkinchi worker'ni ishga tushirmang; avval mavjud worker holatini tekshiring |
| Reels vazifasi qayta-qayta xato | FFmpeg, disk, Telegram, Groq yoki DeepSeek muammosi | Worker logi, disk bo'sh joyi va API limitlarini tekshiring |
| Vazifa `processing` holatida qolgan | Worker to'xtagan yoki lease yangilanmagan | Worker qayta ishga tushgach lease muddati tugashini kuting; queue avtomatik qayta urinadi |
| Zaxira yuborilmadi | pg_dump ishlamadi yoki Telegram fayl yuborishi xato | Bot logidagi `Kunlik baza zaxirasi` xabarini tekshiring; adminlarga yuborilgan oxirgi dump sanasini tekshiring |
| Zaxira fayli tiklanmaydi | Fayl buzilgan, noto'g'ri PostgreSQL client versiyasi yoki ulanish muammosi | CI restore drill'ni ishga tushiring; production bazaga sinov restore qilmang |

## 5. Nosozlikdan keyingi nazorat ro'yxati

- [ ] Railway bot service ishlayapti.
- [ ] VPS worker ishlayapti va faqat bitta worker faol.
- [ ] Bot PostgreSQL'ga ulana oladi.
- [ ] Redis service ishlayapti va bot `REDIS_URL` bilan unga ulana oladi.
- [ ] `admin_payment_notifications` jadvalida uzoq qolib ketgan `pending`/`failed` yozuvlar yo'q.
- [ ] Post va ombor kanallarida bot admin huquqiga ega.
- [ ] Oxirgi kunlik backup fayli mavjud va hajmi 0 baytdan katta.
- [ ] GitHub Actions'dagi backup/restore drill yashil.
- [ ] `/reels` da uzoq vaqt o'zgarmay qolgan `processing` vazifalar yo'q.
- [ ] Sinov uchun ruxsatli kichik video bilan yuklash → tarjima → tasdiq → lavha/sharh oqimi tekshirilgan.
- [ ] Sinov videosi va vaqtinchalik fayllar serverdan o'chirilgan.

## 6. Haqiqiy production tiklash

Agar production bazani tiklash zarur bo'lsa, avval bot va worker'ni to'xtating, joriy bazaning alohida zaxirasini oling, so'ng backup faylni alohida tekshiring. Tiklash amali mavjud ma'lumotlarni almashtirishi mumkin. Buni faqat tajribali operator production maqsad manzilini ikki marta tekshirgandan keyin bajarsin. Oddiy restore mashqi uchun yuqoridagi `kino_restore_*` sinov bazasidan foydalaning.

## 7. 11-bosqich: ishonchlilik tekshiruvlari

- `REDIS_URL` Railway bot service Variables'da sozlangan; bot logida Redis ulanishi muvaffaqiyatli ekanligi ko'rinadi.
- Bot qayta ishga tushirilganda sinov FSM bosqichi (masalan, chek kutish) Redis'dan tiklanishini alohida sinang.
- Ikkinchi bot nusxasini sinov muhitida ishga tushirib, ommaviy yuborish locki faqat bitta nusxada olinganini tekshiring.
- `POST_CHANNEL_ID` va `STORAGE_CHANNEL_ID` botga admin huquqi berilgan haqiqiy kanallar ekanini tekshiring.
- Sinov to'lov cheki yuborib, barcha adminlarga xabar kelishini tekshiring; vaqtincha bloklangan test admin bilan retry holatini ham sinang.
- `admin_payment_notifications` jadvalidagi `failed` yozuvlarni sababini aniqlamasdan o'chirmang.
