# Battle Shorts

Kino botdan alohida xizmat. 1080x1920, 30 fps YouTube Shorts jang simulyatsiyalarini chizadi va Telegramga yuboradi.

## Ishga tushirish

```bash
cd battle_shorts
pip install -r requirements.txt
python -m battle_shorts.render --pack cars --mode rays --seed 1 --out /tmp/cars.mp4
python -m battle_shorts.render --pack footballers --mode duel --seed 2 --out /tmp/duel.mp4
python -m battle_shorts.prewarm
```

Railway'da root directory: `battle_shorts`. Start command: `python -m battle_shorts`.

## Env

- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
- `BATTLE_INTERVAL_HOURS` (standart 8)
- `BATTLE_RUN_ON_START` (standart true)
- `BATTLE_MODES` masalan `rays,duel`
- `BATTLE_PACKS` masalan `cars,footballers`
- `BATTLE_CACHE_DIR`, `BATTLE_OUTPUT_DIR`, `BATTLE_HISTORY_PATH`
