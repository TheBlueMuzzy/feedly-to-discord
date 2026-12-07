# feedly-to-discord

Posts new articles from Muzzy's feeds into three private Discord channels
(Feedly category in TheBlueMuzzy): `#feedly-maker`, `#feedly-games`, `#feedly-science`.

- **The feed list:** `feeds.json` — 69 of the 85 Feedly feeds, one list per channel. Add or remove feeds there.
- **When:** once a day, at 9 AM Eastern (`post_hour` and `timezone` in `feeds.json`). Each channel's batch starts with a date header. GitHub wakes it hourly and it posts on the first wake-up at or after that hour, so it can be a little late.
- **Buttons** (Actions tab → Run workflow): *test_post* posts a 'connected' message in each channel; *post_now* posts today's batch right away.
- **Feedly-only:** Substack newsletters, ArtStation and Shut Up & Sit Down refuse GitHub's servers, so they aren't in `feeds.json`.
- **Memory:** `state.json` remembers what was already posted. A newly added feed skips its old posts.
- **Webhooks:** the three Discord links are GitHub secrets (`DISCORD_WEBHOOK_MAKER`, `_GAMES`, `_SCIENCE`), never in the code.
- **Settings** in `feeds.json`: post hour, time zone, max posts per channel per day, summary length, pause between posts.
- **Try it without posting:** `DRY_RUN=1 python post_feeds.py`

Feedly and Discord don't sync: reading in one doesn't mark it read in the other, and a feed added in Feedly must also be added to `feeds.json`.

© 2026 MuzzyMade. All rights reserved — see [LICENSE](LICENSE).
