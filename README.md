# feedly-to-discord

Posts new articles from Muzzy's feeds into three private Discord channels
(Feedly category in TheBlueMuzzy): `#feedly-maker`, `#feedly-games`, `#feedly-science`.

- **The feed list:** `feeds.json` — the same 85 feeds as Feedly, one list per channel. Add or remove feeds there.
- **How often:** GitHub runs it about every 15 minutes (`.github/workflows/post.yml`). GitHub sometimes runs it late.
- **Memory:** `state.json` remembers what was already posted. A newly added feed skips its old posts.
- **Webhooks:** the three Discord links are GitHub secrets (`DISCORD_WEBHOOK_MAKER`, `_GAMES`, `_SCIENCE`), never in the code.
- **Settings** in `feeds.json`: max posts per channel per run, summary length, pause between posts.
- **Try it without posting:** `DRY_RUN=1 python post_feeds.py`

Feedly and Discord don't sync: reading in one doesn't mark it read in the other, and a feed added in Feedly must also be added to `feeds.json`.
