-- 0004 - News of the Christmas event « Le sablier enneigé » (21 to 31 December 2026), pinned.
--
-- Written once by this migration (an article deleted from the admin stays deleted). Only one article is pinned at a
-- time (app/announcements/news.py), so the others are unpinned first. Not posted on Discord (discord_requested_at
-- stays empty). It leaves the news three weeks after the end, with the event menu entry.

UPDATE news_articles SET pinned = FALSE WHERE pinned;

INSERT INTO news_articles (slug, tag, pinned, in_bar, status, publish_at, expire_at, title_fr, title_en, summary_fr, summary_en,
                           body_fr, body_en, button_fr, button_en, button_url)
VALUES (
    'sablier-enneige', 'event', TRUE, TRUE, 'published', NOW() AT TIME ZONE 'UTC', TIMESTAMP '2027-01-21 23:00:00',
    'Le sablier enneigé, l’événement de Noël',
    'The snowy hourglass, the Christmas event',
    'Du 21 au 31 décembre : clique sur le sablier, fais grandir ton village enneigé et décroche des badges exclusifs.',
    'From December 21 to 31: click the hourglass, grow your snowy village and earn exclusive badges.',
    'Du **21 décembre à minuit** au **31 décembre à 23 h 59** (heure de Paris), joue au **sablier enneigé**, le jeu de Noël d’Hourglass.'
    || E'\n\n'
    || E'- Clique sur le sablier pour faire tomber des flocons\n'
    || E'- Achète des améliorations (lutins, sapins, chalets, traîneaux…) jusqu’au niveau 100, avec 4 paliers qui changent leur look\n'
    || E'- Ton village continue de produire même quand la page est fermée\n'
    || E'- Attrape le **flocon doré** quand il tombe : tout ×2 pendant une minute\n\n'
    || 'Le classement se fait sur le total de flocons récoltés. À la fin, un badge **Participant** dès 100 flocons, et un badge unique '
    || 'pour chacun des **5 premiers**, dans la nouvelle catégorie « Événements » de ton profil.'
    || E'\n\n'
    || 'Il faut être connecté avec Discord pour jouer.',
    'From **December 21 at midnight** to **December 31 at 11:59 pm** (Paris time), play **the snowy hourglass**, the Christmas game of Hourglass.'
    || E'\n\n'
    || E'- Click the hourglass to make snowflakes fall\n'
    || E'- Buy upgrades (elves, fir trees, chalets, sleighs…) up to level 100, with 4 tiers that change their look\n'
    || E'- Your village keeps producing even with the page closed\n'
    || E'- Catch the **golden snowflake** when it falls: everything ×2 for a minute\n\n'
    || 'The ranking is on the total of snowflakes collected. At the end, a **Participant** badge from 100 snowflakes, and a unique badge '
    || 'for each of the **top 5**, in the new “Events” category of your profile.'
    || E'\n\n'
    || 'You need to be logged in with Discord to play.',
    'Jouer', 'Play', '/sablier-enneige'
)
ON CONFLICT (slug) DO NOTHING;
