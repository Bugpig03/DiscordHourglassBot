# Hourglass - Discord BOT - CHANGELOG (English)

English version of the changelog, posted with the French one in the patch notes of the official Discord server.
Older versions only exist in French (CHANGELOG.md).

## Version 3.15.5 - Lighter Bot - 19/12/2026

- **Changed**: the bot keeps fewer database connections open, which makes the site more reliable.
- **Changed**: version 3.15.4, code tidied up behind the scenes, with no visible change.

## Version 3.15.3 - Behind the Scenes - 12/12/2026

- **Changed**: versions 3.15.1 and 3.15.2, work behind the scenes, with no visible change:
  - **3.15.1**: the bot updates the database by itself when it starts, from the same files as the website.
  - **3.15.2**: the bot no longer creates tables itself, everything goes through these updates.

## Version 3.15.0 - News on Discord - 05/12/2026

- **Added**: the website news are posted on the official Discord server.

## Version 3.14.2 - Longer Bot Log - 30/11/2026

- **Changed**: the bot's internal log is kept longer.

## Version 3.14.1 - Reliable Presence Snapshots - 29/11/2026

- **Added**: presence history kept for 30 days instead of 7.
- **Changed**: the title of automatic reports links to the report's web page.
- **Fixed**: false drop of online members after the bot reconnected to Discord.

## Version 3.14.0 - Role Tiers Without Condition - 23/11/2026

- **Automatic roles**: a tier without condition gives its role to every member of the server.
- A new member is checked within a minute of joining, instead of waiting for the hourly pass.

## Version 3.13.1 - Moderation Roles Allowed - 23/11/2026

- **Automatic roles**: the bot also gives roles with moderation rights (the website warns in orange when one is chosen).
- It still never gives the Administrator role, roles managed by an integration or roles placed above its own. This is checked again on Discord before each change.

## Version 3.13.0 - Patch Notes on the Official Server - 22/11/2026

- **Automatic patch notes**: every new version of the website and of the bot is posted on the official Discord server, in the channel chosen on the website's admin page.
  - Posted within a minute of the deploy: one message per version, English first, then French.
  - A "🌐 Website" or "🤖 Bot" title with the version number and a link to the full changelog.
  - An optional role to mention (never @everyone or @here).
- **Announcement channel**: the message is also published, so the servers following the channel receive it automatically.
- **Never twice**, even after a restart. Nothing old is posted when they are turned on. A version skipped by a quick deploy is still announced.
- A changelog too long for one Discord message is split between two lines, over several messages.
- The bot's changelogs (English and French) are built into the bot: it knows its own news.
- New tables created automatically (or by `database/migrations/2026-11-22_bot_v3.13.0_patchnotes.sql`).
