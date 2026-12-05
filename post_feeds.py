"""Read every feed in feeds.json and post new articles to Discord.

Each channel in feeds.json has a webhook stored as a GitHub secret
(DISCORD_WEBHOOK_MAKER, DISCORD_WEBHOOK_GAMES, DISCORD_WEBHOOK_SCIENCE).

state.json remembers which articles were already posted. A feed that is new
to state.json gets "seeded": its current articles are marked as seen without
posting, so adding a feed never floods the channel with old posts.

Set DRY_RUN=1 to print what would be posted instead of posting.
"""

import html
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import feedparser
import requests

HERE = Path(__file__).parent
FEEDS_FILE = HERE / "feeds.json"
STATE_FILE = HERE / "state.json"
SEEN_LIMIT_PER_FEED = 300  # how many article ids to remember per feed
# Some sites refuse anything that doesn't look like a normal browser.
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
READER_AGENT = "feedly-to-discord/1.0 (personal RSS reader; +https://github.com/TheBlueMuzzy/feedly-to-discord)"
DRY_RUN = os.environ.get("DRY_RUN") == "1"
LAST_DAY_KEY = "_last_daily_post"  # in state.json: the date of the last daily post


def load_json(path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def fetch_feed(url):
    """Download one feed. Returns the parsed feed, or None if it failed.

    Tries a browser-like name first; if the site refuses, tries again as a
    plain feed reader (some sites, like Substack, block one but not the other).
    """
    response = None
    for agent in (USER_AGENT, READER_AGENT):
        try:
            response = requests.get(url, headers={"User-Agent": agent, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"}, timeout=30)
            response.raise_for_status()
            break
        except requests.RequestException as error:
            response = None
            last_error = error
    if response is None:
        print(f"  ! could not fetch {url}: {last_error}")
        return None
    parsed = feedparser.parse(response.content)
    if parsed.bozo and not parsed.entries:
        print(f"  ! not a readable feed: {url}")
        return None
    return parsed


def article_id(entry):
    return entry.get("id") or entry.get("link") or entry.get("title", "")


def plain_text(raw, limit):
    """Turn an article's HTML summary into short plain text."""
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(re.sub(r"\s+", " ", text)).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def find_image(entry):
    """Best guess at an article's picture, so Discord can show it."""
    for media in entry.get("media_content", []) + entry.get("media_thumbnail", []):
        if media.get("url"):
            return media["url"]
    for link in entry.get("links", []):
        if link.get("type", "").startswith("image/"):
            return link.get("href")
    match = re.search(r'<img[^>]+src="([^"]+)"', entry.get("summary", "") or "")
    return match.group(1) if match else None


def build_message(feed_name, entry, settings):
    embed = {
        "title": plain_text(entry.get("title", "(untitled)"), 250),
        "url": entry.get("link"),
        "description": plain_text(entry.get("summary", ""), settings["summary_characters"]),
        "author": {"name": feed_name},
    }
    image = find_image(entry)
    if image and image.startswith("http"):
        embed["image"] = {"url": image}
    # allowed_mentions with an empty list: a feed can never ping @everyone,
    # @here, a role or a person, whatever text it contains.
    return {"username": "Feedly", "embeds": [embed], "allowed_mentions": {"parse": []}}


def post(webhook, message):
    """Send one message, waiting and retrying if Discord says slow down.

    Never prints the webhook or an error that contains it: the run logs of a
    public repo are public, and the webhook link is what lets anyone post.
    """
    for _ in range(5):
        try:
            response = requests.post(webhook, json=message, timeout=30)
        except requests.RequestException as error:
            print(f"  ! could not reach Discord ({type(error).__name__})")
            return False
        if response.status_code == 429:
            try:
                wait = float(response.json().get("retry_after", 2))
            except ValueError:
                wait = 2
            time.sleep(wait + 0.5)
            continue
        if response.status_code >= 400:
            print(f"  ! Discord refused a post (status {response.status_code})")
        return response.status_code < 400
    return False


def test_post(config):
    """Post one 'connected' message per channel, to check each link is right."""
    for channel in config["channels"]:
        webhook = os.environ.get(f"DISCORD_WEBHOOK_{channel.upper()}")
        if not webhook:
            print(f"#{channel}: secret not set")
            continue
        ok = post(webhook, {"username": "Feedly", "allowed_mentions": {"parse": []},
                            "content": f"✅ Connected. This message should be in **#feedly-{channel}**."})
        print(f"#{channel}: test {'posted' if ok else 'FAILED'}")


def main():
    config = load_json(FEEDS_FILE, None)
    if os.environ.get("TEST_POST") == "1":
        return test_post(config)
    settings = config["settings"]
    state = load_json(STATE_FILE, {})
    keep = {}  # feed url -> how many article ids to remember
    failures = 0

    # Once a day: GitHub wakes this every hour, but it only posts on the first
    # wake-up at or after post_hour (local time), and only once per day.
    now = datetime.now(ZoneInfo(settings["timezone"]))
    today = now.date().isoformat()
    if not DRY_RUN and os.environ.get("POST_NOW") != "1":
        if now.hour < settings["post_hour"] or state.get(LAST_DAY_KEY) == today:
            print(f"Not posting now ({now:%H:%M} {settings['timezone']}; last posted {state.get(LAST_DAY_KEY)}).")
            return
    header = {"username": "Feedly", "allowed_mentions": {"parse": []},
              "content": f"━━━━━━━━━━━━━━━━━━\n📅 **{now:%A, %B} {now.day}, {now.year}**"}

    for channel, feeds in config["channels"].items():
        webhook = os.environ.get(f"DISCORD_WEBHOOK_{channel.upper()}")
        if not webhook and not DRY_RUN:
            print(f"Skipping #{channel}: secret DISCORD_WEBHOOK_{channel.upper()} is not set")
            continue

        to_post = []  # (feed url, feed name, entry)
        for feed in feeds:
            parsed = fetch_feed(feed["url"])
            if parsed is None:
                failures += 1
                continue
            seen = state.get(feed["url"])
            ids = [article_id(e) for e in parsed.entries]
            # Remember at least everything the feed shows right now, or long
            # feeds (podcasts with 300+ episodes) would repost their old items.
            keep[feed["url"]] = max(SEEN_LIMIT_PER_FEED, len(ids))
            if seen is None:  # new feed: remember what's there, post nothing
                state[feed["url"]] = ids
                print(f"  seeded {feed['name']} ({len(ids)} existing articles skipped)")
                continue
            for entry, entry_id in zip(parsed.entries, ids):
                if entry_id not in seen:
                    to_post.append((feed["url"], feed["name"], entry))

        # Oldest first, with a ceiling so one huge day can't flood the channel
        # (anything over the ceiling simply waits for tomorrow).
        to_post.sort(key=lambda item: item[2].get("published_parsed") or item[2].get("updated_parsed") or time.gmtime(0))
        to_post = to_post[: settings["max_posts_per_channel_per_day"]]
        print(f"#{channel}: {len(to_post)} new to post")
        if to_post and not DRY_RUN:  # the day's date header goes first
            post(webhook, header)
            time.sleep(settings["seconds_between_posts"])

        for feed_url, feed_name, entry in to_post:
            message = build_message(feed_name, entry, settings)
            if DRY_RUN:
                print(f"  would post: [{feed_name}] {message['embeds'][0]['title']}")
                ok = True
            else:
                ok = post(webhook, message)
                time.sleep(settings["seconds_between_posts"])
            if ok:  # only mark as seen once it really posted
                state[feed_url] = ([article_id(entry)] + state[feed_url])[: keep[feed_url]]

    if not DRY_RUN:
        state[LAST_DAY_KEY] = today
        STATE_FILE.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Done. {failures} feed(s) could not be read this run.")


if __name__ == "__main__":
    sys.exit(main())
