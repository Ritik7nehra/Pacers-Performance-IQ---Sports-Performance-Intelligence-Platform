# Optional public NBA data

The demo is deliberately built from synthetic, de-identified athlete monitoring data. This avoids implying access to any team's private health, biometric, practice or tracking records. No real data is
included in this repository, and nothing in the results depends on this optional step.

To add public team/game information:

1. Export a CSV manually from an official NBA Stats table.
2. Keep only public basketball-performance fields such as date, opponent, pace, offensive rating, defensive rating, shot profile, hustle, or lineup results.
3. Place the file in this directory.
4. Extend `src/import_public_game_data.py` and join by game date or game identifier.

Do not scrape private systems, bypass access controls, or represent public box-score data as medical or player-health evidence.
