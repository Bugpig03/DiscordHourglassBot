# Hourglass - Discord BOT - CHANGELOG

## Version 3.15.5 - Bot Plus Léger - 19/12/2026

- **Modification** : le bot garde moins de connexions ouvertes à la base de données, ce qui rend le site plus fiable.
- **Modification** : version 3.15.4, du code rangé en coulisses, sans changement visible.

## Version 3.15.3 - Coulisses du Bot - 12/12/2026

- **Modification** : versions 3.15.1 et 3.15.2, des travaux en coulisses, sans changement visible :
  - **3.15.1** : le bot met à jour la base de données tout seul à son démarrage, avec les mêmes fichiers que le site.
  - **3.15.2** : le bot ne crée plus de tables lui-même, tout passe par ces mises à jour.

## Version 3.15.0 - Actus sur Discord - 05/12/2026

- **Ajout** : les actus du site sont postées sur le serveur Discord officiel.

## Version 3.14.2 - Journal du Bot Plus Long - 30/11/2026

- **Modification** : journal interne du bot conservé plus longtemps.

## Version 3.14.1 - Relevés de Présence Fiables - 29/11/2026

- **Ajout** : historique de présence conservé 30 jours au lieu de 7.
- **Modification** : le titre des rapports automatiques mène à la page web du rapport.
- **Correctif** : chute artificielle des membres connectés après une reconnexion du bot à Discord.

## Version 3.14.0 - Paliers de Rôles sans Condition - 23/11/2026

- **Rôles automatiques** : un palier sans condition donne son rôle à tous les membres du serveur.
- Un nouveau membre est vérifié dans la minute qui suit son arrivée, au lieu d'attendre le passage de chaque heure.

## Version 3.13.1 - Rôles de Modération Autorisés - 23/11/2026

- **Rôles automatiques** : le bot donne aussi les rôles avec des droits de modération (le site prévient en orange quand on en choisit un).
- Il ne donne toujours jamais le rôle Administrateur, les rôles gérés par une intégration ni les rôles placés au-dessus du sien. C'est revérifié sur Discord avant chaque changement.

## Version 3.13.0 - Patch Notes sur le Serveur Officiel - 22/11/2026

- **Patch notes automatiques** : chaque nouvelle version du site et du bot est postée sur le serveur Discord officiel, dans le salon choisi sur la page admin du site.
  - Le message est posté dans la minute qui suit le déploiement : un par version, en anglais d'abord puis en français (le serveur officiel est surtout anglophone).
  - Un titre « 🌐 Site » ou « 🤖 Bot » avec le numéro de version et un lien vers le changelog complet.
  - Un rôle à mentionner en option (jamais @everyone ni @here).
- **Salon d'annonces** : le message est aussi publié, pour que les serveurs qui suivent le salon le reçoivent automatiquement.
- **Jamais en double**, même après un redémarrage. Rien d'ancien n'est posté à l'activation. Une version sautée par un déploiement rapide est quand même annoncée.
- Un changelog trop long pour un seul message Discord est coupé entre deux lignes, en plusieurs messages.
- Les changelogs du bot (français et anglais, nouveau `CHANGELOG.en.md`) sont intégrés au bot : il connaît ses propres nouveautés.
- Nouvelles tables créées automatiquement (ou par `database/migrations/2026-11-22_bot_v3.13.0_patchnotes.sql`).

## Version 3.12.0 - Rôles par Progressions - 21/11/2026

- **Une règle peut gérer plusieurs rôles** : c'est maintenant une progression de paliers (par exemple 10 h en vocal → @Habitué, 50 h → @Vétéran, 100 h → @Légende), chaque palier avec son rôle et ses conditions.
- **« Seul le plus haut » ou « Cumuler » se choisit dans chaque règle** (avant : un seul choix pour tout le serveur). Une progression peut échanger les rôles en montant pendant qu'une autre règle les cumule.
- Un rôle remplacé par le palier suivant d'une progression reste si une autre règle le donne aussi.
- **Reprise automatique** : au démarrage, les règles de la 3.11.0 deviennent une seule règle à plusieurs paliers par serveur, avec le choix qu'avait le serveur. Elles fonctionnent exactement comme avant.
- Nouvelles tables créées automatiquement (ou par `database/migrations/2026-11-21_bot_v3.12.0_role_tiers.sql`).

## Version 3.11.0 - Rôles Automatiques - 21/11/2026

- **Rôles automatiques** sur les serveurs qui les activent (site, page « Gérer » > Rôles) : le bot donne et retire des rôles selon l'activité de chaque membre sur le serveur.
  - **Critères** : heures en vocal, messages (au total ou sur les 30 derniers jours) ou niveau sur le serveur.
  - Jusqu'à 3 conditions par règle, reliées par ET ou par OU, et jusqu'à 10 règles par serveur.
  - **Cumul ou paliers** : le membre reçoit le rôle de chaque règle remplie, ou seulement celui de la plus haute (Habitué, puis Vétéran, puis Légende).
- **Quand** : un membre est vérifié dans la minute quand il écrit ou est en vocal, et tout le serveur chaque heure (les critères sur 30 jours redescendent tout seuls) ainsi que juste après un changement des règles.
- **Sécurité**
  - Le bot ne retire **que les rôles qu'il a donnés lui-même** : un rôle donné à la main n'est jamais touché. Supprimer une règle ou tout désactiver ne retire aucun rôle.
  - Jamais de rôle avec des droits de modération ou d'administration, ni de rôle géré par une intégration, ni de rôle au-dessus du sien : c'est revérifié sur Discord juste avant chaque changement, pas seulement en base.
  - Les changements passent par une file, un à la fois : à l'activation sur un gros serveur, les rôles partent progressivement, sans dépasser les limites de Discord. Si Discord refuse (permission retirée), les changements de ce serveur sont mis en pause une heure.
  - Chaque changement est signé « Hourglass: automatic role » dans les logs d'audit du serveur.
- **Journal** : chaque rôle donné ou retiré, et chaque rôle impossible à donner avec la raison (au plus une fois toutes les 6 heures par rôle), sont notés sur la page de gestion du serveur.
- Nouvelles tables créées automatiquement (ou par `database/migrations/2026-11-21_bot_v3.11.0_roles.sql`).

## Version 3.10.0 - Rapports Automatiques - 21/11/2026

- **Rapports automatiques** sur les serveurs qui les activent (site, page « Gérer » > Rapports) : le bot poste le bilan du serveur dans un salon, en carte image.
  - **Quotidien** : à l'heure choisie, la veille.
  - **Hebdomadaire** : le jour et l'heure choisis, les 7 jours d'avant.
  - **Mensuel** : le 1er du mois à l'heure choisie, le mois d'avant.
- **À l'heure du serveur** : les heures et les jours suivent le fuseau horaire choisi sur le site, changements d'heure compris (fuseaux intégrés au bot).
- **Jamais en double** : chaque rapport est réservé en base avant d'être envoyé, même si le bot redémarre. Un rapport manqué pendant une coupure part encore dans les 6 heures, puis il est abandonné. Rien ne part pour une période due avant l'activation.
- **Mention d'un rôle** en option (seul ce rôle peut être mentionné, jamais @everyone ni @here).
- **Tests** : le bouton « Enregistrer et envoyer un test » du site est traité par le bot dans la minute (dernière période terminée, marquée « test »).
- **Journal** : chaque rapport et chaque échec (salon interdit, permission manquante…) sont notés sur la page de gestion du serveur.
- Nouvelles tables créées automatiquement (ou par `database/migrations/2026-11-21_bot_v3.10.0_reports.sql`).

## Version 3.9.0 - Annonces de Passage de Niveau - 20/11/2026

- **Annonces de passage de niveau** sur les serveurs qui les activent (site, page « Gérer » > Niveaux) : quand un membre monte de niveau sur le serveur, le bot le félicite dans le salon choisi (ou dans celui où il vient d'écrire), avec sa carte image en option.
- **La carte est l'image d'un message intégré**, chargée par Discord depuis le site à une adresse signée (personne ne peut fabriquer de carte en devinant l'adresse) : le bot n'a pas besoin de la permission « Joindre des fichiers », seulement « Intégrer des liens ». Variable optionnelle `WEB_PUBLIC_URL` (adresse publique du site, `https://hourglassbot.net` par défaut).
- **Niveau du serveur**, calculé exactement comme sur le site : 1 minute en vocal ou 1 message = 1 XP sur ce serveur (les votes ne comptent pas, ils n'appartiennent à aucun serveur). Vérifié après chaque message, et chaque minute pour les membres en vocal (session en cours comprise).
- **Jamais d'annonce en trop** :
  - la première fois qu'un membre est vu, son niveau est seulement noté, donc les niveaux atteints avant l'activation ne sont jamais annoncés ;
  - chaque niveau n'est annoncé qu'une fois, même si le bot redémarre ;
  - « à partir du niveau N » et « tous les N niveaux » limitent les annonces, et plusieurs niveaux d'un coup ne donnent qu'une annonce.
- **Sûr** : le message ne peut mentionner que le membre concerné (jamais @everyone, @here ou un rôle, même écrit dans le texte). Texte par défaut dans la langue du serveur (12 langues).
- **Journal** : chaque annonce est notée, ainsi que les échecs avec leur raison (salon supprimé, permission manquante…), sur la page de gestion du serveur.
- Nouvelles tables créées automatiquement (ou par `database/migrations/2026-11-20_bot_v3.9.0_levelup.sql`).

## Version 3.8.0 - Copie des Serveurs pour la Gestion - 20/11/2026

- **Le bot tient une copie à jour de chaque serveur pour le site** (nouvelle page « Gérer » des propriétaires) :
  - propriétaire, langue, et ses propres permissions sur le serveur ;
  - les salons textuels et d'annonces, avec ce qu'il peut y faire (voir, écrire, liens riches, fichiers) ;
  - les rôles, avec ceux qu'il peut donner (sous son propre rôle) et ceux qui portent des droits d'administration ou de modération, jamais donnés automatiquement ;
  - les membres actuels du serveur (sans les bots).
- **Mise à jour** : à l'arrivée du bot sur un serveur, quelques secondes après chaque changement sur Discord (salon, rôle, membre, propriétaire), puis de nouveau toutes les 15 minutes par sécurité. Le site n'a ainsi jamais besoin du token du bot.
- **Journal** : l'ajout du bot sur un serveur et son retrait sont notés dans le journal de la page de gestion. Quand le bot est retiré, sa copie et les réglages du serveur sont gardés et reviennent s'il est invité à nouveau.
- Nouvelles tables créées automatiquement au démarrage (ou par `database/migrations/2026-11-20_bot_v3.8.0_guild_state.sql`). Aucune table existante n'est modifiée.

## Version 3.7.6 - Retour au Calcul de Présence d'Origine - 06/11/2026

- **Le graphique de présence global reprend le calcul d'avant la v3.7.1** : il additionne les membres de chaque serveur. Un membre présent sur 3 serveurs compte 3 fois, et les bots sont inclus. Les chiffres sont plus élevés, comme avant.
- La tuile « personnes actuellement » de l'accueil et les « membres uniques » de l'admin ne changent pas : ils comptent toujours chaque personne une seule fois, sans les bots.

## Version 3.7.5 - Présence sans les Bots - 06/11/2026

- **Le graphique de présence global ne compte plus les bots et applications** (ajoutés en v3.7.3). Il compte les mêmes personnes que la tuile « personnes actuellement » de l'accueil, chacune une fois : les deux chiffres sont maintenant égaux, sans les 129 bots d'écart.

## Version 3.7.4 - Présence : Plus Personne d'Oublié - 06/11/2026

- **Le graphique de présence global sous-comptait les connectés** (24 en ligne à midi, alors que deux serveurs sans membre commun en comptaient déjà 38). Depuis la v3.7.1, un connecté n'était compté que s'il figurait aussi dans la liste des membres que le bot garde en mémoire. Or cette liste, chargée au démarrage, est incomplète : quelqu'un qui se connecte ensuite n'arrive que par sa présence. Désormais, chaque compte vu dans les présences compte, qu'il soit dans la liste ou non, toujours une seule fois. Les chiffres du graphique global correspondent maintenant à ceux des fiches serveur, sans les doublons.
- **Les « membres uniques »** de l'accueil et de l'admin comptent aussi ces connectés absents de la liste. Le chiffre monte un peu, et il est plus juste. Les bots en restent exclus.

## Version 3.7.3 - Bots Comptés dans la Présence - 06/11/2026

- **Le graphique de présence global compte aussi les bots et applications**, chacun une seule fois. Hourglass compte pour 1, et non plus pour 49 comme avant la v3.7.1, où il était compté une fois par serveur. Les membres présents sur plusieurs serveurs comptent toujours une fois.
  - La tuile « personnes actuellement » de l'accueil et les « membres uniques » de l'admin restent sans les bots : ce sont des personnes.

## Version 3.7.2 - Plus de Carte en Double et Bibliothèque Discord à Jour - 05/11/2026

- **Carte affichée deux fois** sous `/stats`, `/allstats`, `/versus`, `/server`, `/top` et `/alltop` : le lien du message (« Voir le profil complet sur hourglassbot.net ») faisait apparaître l'aperçu Discord du site, c'est-à-dire la même carte une deuxième fois, et souvent pour une autre portée (la carte globale sous une carte de serveur). Les messages à carte du bot sont maintenant envoyés sans aperçu de lien. Le lien reste cliquable, la carte s'affiche comme avant, et les aperçus continuent de fonctionner quand un membre colle un lien lui-même.

- **discordgo passe de la v0.28.1 à la v0.29.0** (mai 2025, la plus récente). Elle reconnaît les nouveaux composants de messages de Discord (Components V2 : conteneurs, sections, galeries…). Avant, un message qui en contenait, envoyé par un autre bot ou une application, n'était pas lu : le log affichait `error unmarshalling MESSAGE_UPDATE event, unknown component type: 17` et l'évènement était ignoré. Les messages de ce type sont donc de nouveau comptés, et l'erreur disparaît des logs.
  - Les changements incompatibles de cette version (`UserUpdate`, `Activity.ApplicationID`, une constante des journaux d'audit) ne concernent rien de ce qu'utilise le bot. `go vet` et les tests passent.

## Version 3.7.1 - Commande /version, Déploiement Automatique et Présence en Personnes Uniques - 05/11/2026

- **Commande `/version`**, discrète : seuls les administrateurs d'un serveur la voient dans la liste des commandes, elle n'est pas dans `/help`, et la réponse n'est visible que par celui qui la lance. Elle affiche la version du bot, la date de compilation de l'image, le commit (lien GitHub), depuis quand le bot tourne, le nombre de serveurs et la version de Go, pour vérifier qu'une mise à jour est bien arrivée.
  - La version, la date et le commit sont inscrits dans le programme à la compilation (Dockerfile, arguments `BOT_VERSION`, `BUILD_DATE` et `GIT_COMMIT` passés par GitHub Actions). Le log de démarrage les affiche aussi.
- **Déploiement automatique** (workflow `deploy-hourglassbot.yml`) : à chaque tag `bot-v*`, `go vet` et les tests passent d'abord, puis l'image est compilée avec un cache des couches Docker (bien plus rapide d'une version à l'autre) et publiée sur Docker Hub. Le webhook du dépôt Docker Hub `bugpig/hourglass_bot` prévient Portainer, qui recrée le conteneur.

- **Le graphique de présence global compte maintenant des personnes**, comme la tuile « personnes sur les serveurs » de l'accueil. Il additionnait les membres de chaque serveur : quelqu'un sur 3 serveurs comptait 3 fois, et les bots étaient inclus (977 au total pour 684 personnes réelles). Chaque membre compte désormais une fois, avec son statut (en ligne, absent, ne pas déranger, hors ligne), et les bots et applications sont exclus.
  - Les points enregistrés avant la mise à jour gardent l'ancien calcul : le graphique de 48 h montre un palier au moment du déploiement, qui disparaît au bout de 48 h.
  - Si les listes de membres ne sont pas disponibles (intent manquant), l'ancien calcul reste utilisé.
  - Les compteurs de présence d'un serveur seul ne changent pas.

## Version 3.7.0 - Logs Recopiés en Base - 01/11/2026

- **Les logs du bot sont aussi écrits dans la table `bot_logs`**, que la page admin du site affiche (section « Logs du bot », site v3.33.0). La sortie du conteneur, donc Portainer, reste identique.
  - La table est créée au démarrage (migration `2026-11-01_bot_v3.7.0_bot_logs.sql`).
  - Les lignes sont écrites par lots toutes les 2 secondes, sans la date en tête (la table a sa colonne `created_at`), coupées à 2000 caractères.
  - Seules les 500 dernières lignes sont gardées : nettoyage toutes les 10 minutes.
  - La copie ne ralentit jamais le bot : si la base ne répond pas, les lignes restent seulement dans la sortie du conteneur, et l'erreur n'est signalée qu'une fois.
  - Les lignes encore en attente sont écrites à l'arrêt du bot, message d'arrêt compris.

## Version 3.6.0 - Commande /vote - 01/11/2026

- **Nouvelle commande `/vote`** : lien de vote top.gg, nombre de votes du membre et, s'il a déjà voté, quand il pourra revoter (heure affichée par Discord dans la langue et le fuseau du lecteur). Fonctionne aussi en message privé. Textes dans les 12 langues ; `/help` la mentionne.
- Les votes viennent de la table `topgg_votes` remplie par le site (v3.32.0) ; sans elle, la commande répond avec 0 vote.

## Version 3.5.1 - Serveurs Quittés Pendant une Absence - 01/11/2026

- **Serveurs comptés à tort comme présents** : un serveur qui retire le bot pendant que celui-ci est hors ligne (redémarrage, mise à jour, panne) n'envoie jamais d'événement de départ, et restait marqué « bot présent » dans la base (51 dans l'admin pour 26 serveurs réels). À chaque connexion, le bot compare désormais la base à la liste de serveurs envoyée par Discord et marque les autres comme partis (date de départ = moment de la correction). La base de l'admin et le chiffre de top.gg concordent.
- **Panne d'un serveur chez Discord** : un serveur temporairement indisponible n'est plus pris pour un départ (il était marqué comme parti jusqu'à son retour).

## Version 3.5.0 - Nombre de Serveurs sur top.gg - 01/11/2026

- **Le bot envoie son nombre de serveurs à top.gg**, qui l'affiche sur sa page (il restait à 0 : top.gg ne peut pas le voir tout seul). Premier envoi une minute après le démarrage, puis toutes les 30 minutes ; jamais de 0 envoyé pendant une reconnexion.
- Nécessite la variable d'environnement **`TOPGG_TOKEN`** : le jeton de la page **Integrations & API** du projet sur top.gg (pas un webhook). Sans elle, rien n'est envoyé. Le jeton est envoyé tel quel, puis avec le préfixe `Bearer` si top.gg le refuse (jetons de la nouvelle interface). Un envoi refusé (jeton faux, top.gg indisponible) est seulement noté dans les logs du bot.
- Nouveau paquet `topgg`, avec un test sur un faux serveur (`go test ./topgg/`).

## Version 3.4.0 - Cartes dans la Langue du Membre - 28/10/2026

- **Les cartes suivent la langue Discord** du membre qui lance la commande : le bot envoie sa langue au site (`lang`), qui dessine la carte dans la nouvelle DA Arène (site v3.26.0).
- **Messages du bot traduits** dans les 12 langues du site : liens « Voir le profil complet », « Comparaison complète », « Classement complet » et « Tableau de bord du serveur », messages « aucune activité enregistrée », commande réservée aux serveurs, duel sans deux membres valides. Une langue Discord absente répond en anglais.
- Les réponses de secours en texte (site injoignable) et `/help` restent en anglais.
- **Repérage des bots et applications Discord** : nouvelle colonne `users.is_bot`, remplie quand le bot enregistre un membre (message ou vocal). Toutes les 15 minutes, avec le comptage des membres, les bots présents sur les serveurs sont aussi marqués, y compris ceux enregistrés avant cette version. Le site s'en sert pour l'étiquette « BOT » et pour masquer les bots de ses classements par défaut (v3.26.0).
  - La colonne est ajoutée au démarrage si elle manque. Si l'ajout échoue, le bot continue d'enregistrer les membres comme avant. Migration facultative : `database/migrations/2026-10-30_bot_v3.4.0_users_is_bot.sql`.

## Version 3.3.0 - Comptage des Membres Uniques - 23/10/2026

- **Relevé des membres présents sur les serveurs**, toutes les 15 minutes avec le relevé de présence, pour la page admin du site (v3.20.0) :
  - membres **uniques** sur l'ensemble des serveurs : chacun compte une fois, et les bots sont exclus ;
  - combien sont en ligne, combien ont déjà une activité enregistrée (et donc combien n'ont jamais parlé ni rejoint un vocal), le nombre d'appartenances et le nombre de serveurs listés.
- Le bot se sert des listes de membres que Discord lui envoie déjà au démarrage (intent des membres) : aucune nouvelle permission, et aucun identifiant de membre n'est stocké, seulement des totaux.
- Table `bot_member_snapshots`, créée au démarrage si elle manque, et purgée après 90 jours. Migration facultative : `database/migrations/2026-10-23_bot_v3.3.0_member_snapshots.sql`.

## Version 3.2.0 - Cartes Dessinées par le Site Web - 20/10/2026

- **Les cartes images viennent du site web (v3.19.0)** : le bot ne dessine plus rien.
  - Il demande le PNG à `WEB_INTERNAL_URL` (par défaut `https://hourglassbot.net`) avec l'en-tête `X-Card-Token` égal à `CARD_TOKEN`.
  - Les cartes reprennent ainsi la couleur, la bannière, le fond et les badges en vitrine du profil du membre.
  - Si le site ne répond pas, ou si `CARD_TOKEN` n'est pas configuré, la commande répond en **texte**.
- **`/versus`** : nouvelle option **`scope`**, pour comparer sur ce serveur (par défaut) ou sur tous les serveurs.
- **`/help`** répond par un message texte (embed) : plus lisible, liens cliquables, sans problème de taille d'image.
- `/stats` : la date affichée est la première activité vue par Hourglass sur le serveur, et non plus la date d'arrivée sur le serveur Discord, qui était au format américain.
- `/top` et `/alltop` : même classement que la page Membres du site.
- Nombres au format international (`12,450`).
- Suppression du moteur de dessin (`fogleman/gg`, `golang.org/x/image`) et des polices DejaVu : image Docker et binaire plus légers.

### Variables d'environnement à ajouter
- `CARD_TOKEN` : la même valeur que sur le site.
- `WEB_INTERNAL_URL` : facultative. Par exemple `http://hourglass-web:5002` si le bot et le site sont sur le même réseau Docker, sinon l'adresse publique du site.

## Version 3.1.1 - Allègement de presence_history - 18/10/2026

- **Fin des relevés de présence par serveur** : le bot enregistrait une ligne par serveur toutes les 15 minutes (conservées 7 jours), soit des millions de lignes (~250 Mo en prod), alors que le site ne lit que le relevé global (`server_id` vide). Seul le relevé global est désormais enregistré : environ 670 lignes sur 7 jours.
- **Purge automatique au démarrage** des anciens relevés par serveur, par lots de 50 000 lignes pour ne pas bloquer la table.
- Pour rendre l'espace disque au système, lancer une fois après le déploiement `database/migrations/2026-10-18_bot_v3.1.1_presence_history_cleanup.sql` (`VACUUM FULL`).

## Version 3.1.0 - Suivi de l'utilisation des commandes - 18/10/2026

- **Enregistrement de chaque commande slash** dans la nouvelle table `bot_command_events`, affichée dans l'onglet « Commandes » de la page admin du site :
  - nom de la commande, serveur (vide en message privé), options de choix (`type`, `period`, `scope`), réussite et durée de traitement ;
  - **aucun identifiant de membre** : les options de type utilisateur (mentions de `/stats`, `/versus`…) ne sont jamais enregistrées ;
  - une commande qui plante (récupérée par le `recover`) est comptée en erreur ; `/stats` ou `/server` refusés en DM sont notés `dm_refused`.
- Écriture en arrière-plan (goroutine, délai de 3 s) : une base lente ne retarde jamais la réponse à l'utilisateur.
- Purge automatique des événements de plus de 90 jours, avec le nettoyage de l'historique de présence (toutes les 15 min).
- Table créée au démarrage si elle manque (`CREATE TABLE IF NOT EXISTS`) ; migration facultative : `database/migrations/2026-10-18_bot_v3.1.0_command_events.sql`.

## Version 3.0.5 - Fiabilité du temps vocal & commandes en DM - 16/10/2026

- **Réouverture des sessions limitée aux vraies sessions orphelines (`SyncVoiceSession`)** :
  - Seules les sessions clôturées par la réconciliation (marquées `left_at = last_heartbeat`) dans le même salon sont rouvertes. Une déconnexion normale suivie d'un retour dans les 2 h ne compte plus l'absence comme du temps vocal.
  - La durée retirée lors de la réouverture est soustraite de `stats`, ce qui supprime le double comptage à la clôture suivante.
  - Heure de clôture des sessions orphelines normalisée en UTC.
- **Commandes slash robustes en messages privés** :
  - `/stats` et `/server` répondent par un message éphémère hors serveur au lieu de provoquer un panic (`i.Member` nil).
  - `/top` bascule automatiquement en classement global en DM.
  - `recover()` sur le dispatch des commandes : un panic ne peut plus arrêter le bot.
- **Stream & caméra en temps réel** : l'activation/arrêt du partage d'écran ou de la webcam dans le même salon met immédiatement à jour la session active.
- **Allègement de la charge PostgreSQL** :
  - Resynchronisation des présences (toutes les 30 s) en une seule requête groupée (`unnest`) au lieu d'une requête par membre et par serveur, et réécriture limitée aux statuts réellement modifiés.
  - `UpsertUser` / `UpsertServer` ne réécrivent plus la ligne quand rien n'a changé (auparavant à chaque message et toutes les 30 s par serveur).

## Version 3.0.4 - Correctifs de sécurité critiques (Dependabot) - 07/10/2026

- **Mise à niveau des dépendances Go et élimination des vulnérabilités Dependabot** :
  - `github.com/jackc/pgx/v5` mis à niveau vers `v5.11.0` (correction de l'injection SQL GHSA-j88v-2chj-qfwx et vulnérabilités de sécurité mémoire).
  - `golang.org/x/crypto` mis à niveau vers `v0.57.0` (résolution de 39 vulnérabilités CVE/GHSA sur SSH, DoS et bypass d'authentification).
  - `golang.org/x/image` mis à niveau vers `v0.46.0` (résolution de 11 vulnérabilités d'épuisement mémoire et crashs TIFF/BMP/WEBP).
  - `github.com/gorilla/websocket` mis à niveau vers `v1.5.3` (résolution de la vulnérabilité GHSA-w67g-5rqw-f597 sur le générateur PRNG).
  - `golang.org/x/sys` (v0.48.0) et `golang.org/x/text` (v0.42.0) synchronisés avec les derniers correctifs.

## Version 3.0.3 - Réconciliation vocale bidirectionnelle & reprise automatique des sessions - 04/10/2026

- **Réconciliation bidirectionnelle robuste (`reconcileSessions`)** :
  - Synchronise les sessions vocales depuis Discord vers la BDD pour chaque membre actuellement en salon vocal.
  - Temporisation de 5 secondes au démarrage (`OnReady`) pour attendre la réception des paquets `GUILD_CREATE`.
  - Exécution continue toutes les 30 secondes dans la boucle Heartbeat pour une auto-réparation instantanée en cas de coupure réseau.
- **Reprise automatique des sessions sans perte de temps (`SyncVoiceSession`)** :
  - Détection et réouverture transparente des sessions coupées lors d'une mise à jour ou d'un redémarrage du bot (`left_at = NULL`).
  - Aucun utilisateur en vocal ne subit de coupure ni de perte de temps lors des redéploiements.
- **Synchronisation automatique à la connexion des serveurs (`OnGuildCreate`)** :
  - Prise en charge immédiate de tous les membres déjà connectés dans les salons vocaux dès l'arrivée du serveur.

## Version 3.0.2 - Enregistrement automatique de présence 48h & Optimisations - 04/10/2026

- **Enregistrement périodique automatique (`presence_history`)** :
  - La boucle d'événements enregistre désormais automatiquement un instantané toutes les 15 minutes pour chaque serveur et pour le global.
  - Calcul fidèle des membres hors-ligne réels : `offline = memberCount - (online + idle + dnd)`.
  - Nettoyage automatique des instantanés datant de plus de 7 jours.
- **Cartes visuelles et commandes en anglais par défaut** :
  - Toutes les cartes générées (`stats`, `versus`, `top`, `server`, `help`) sont rédigées en anglais officiel.
- **Réponse différée immédiate (< 10 ms)** :
  - Élimination définitive de l'erreur *"L'application ne répond plus"*.
- **Synchronisation Bulk Overwrite** :
  - Déploiement atomique de toutes les commandes slash Discord via `ApplicationCommandBulkOverwrite`.

## Version 2.6.2 - Cartes en anglais par défaut, avatars agrandis dans le top et refonte de /help - 07/09/2026

- **Langue anglaise par défaut (`en`) pour toutes les cartes et commandes** :
  - L'ensemble des requêtes de cartes émises par le bot (`stats`, `allstats`, `top`, `alltop`, `server`, `help`) transmettent explicitement le paramètre `?lang=en` à l'API.
  - L'API Hourglass a été mise à jour pour définir l'anglais (`en`) comme langue par défaut sur l'intégralité des routes de génération de cartes.
  - Tous les messages textuels de secours (fallback) ainsi que les descriptions et paramètres des commandes slash sont désormais rédigés en anglais.
- **Avatars agrandis et fiabilisés dans les classements Top 10 (`/top` et `/alltop`)** :
  - Intégration des photos de profil (avatars) de chaque membre du classement avec un diamètre agrandi à 32px dans un cercle net et bordé.
  - Attribution automatique d'un avatar Discord officiel par défaut pour les membres sans photo de profil afin d'assurer l'affichage systématique de l'image.
  - Élargissement de la carte du top à 620px et hauteur de ligne à 42px pour une lisibilité parfaite des pseudos, niveaux, temps vocal et messages.
- **Refonte graphique complète et moderne de la carte `/help`** :
  - Nouveau design épuré en grille 2 colonnes (820×490px) présentant les 6 commandes principales (`/stats`, `/allstats`, `/top`, `/alltop`, `/server`, `/help`).
  - Chaque bloc comprend un badge de catégorie coloré, la puce de la commande slash, la description détaillée et le rappel du préfixe classique (legacy).
  - En-tête modernisé avec icône de sablier luisante, titre Hourglass Bot et badge d'état interactif (`v2.6.2 • SLASH ACTIVE`).
- **Conservation intégrale de la logique métier** :
  - Aucun changement apporté au suivi des temps vocaux, au comptage des messages, ni aux opérations de base de données.

## Version 2.6.1 - Rendu des polices et avatars dans les cartes PNG - 07/09/2026

- **Résolution du problème de texte manquant dans les cartes** :
  - Embarquement direct des polices vectorielles TrueType DejaVu (`DejaVuSans.ttf`, `DejaVuSans-Bold.ttf`, `DejaVuSansMono.ttf`, etc.) dans le dossier `bot/fonts/` du projet.
  - Configuration explicite du dossier de polices (`FONTS_DIRS`) et des familles génériques dans `resvg_py.svg_to_bytes` pour garantir un rendu parfait des textes (niveaux, temps vocal, messages, pseudonymes, titres) dans tous les environnements (Docker Linux, Windows, macOS).
- **Intégration et affichage des avatars distants** :
  - Ajout d'une fonction asynchrone `_inline_remote_images` avec cache mémoire pour convertir à la volée les URLs HTTP/HTTPS des avatars et icônes en Data URIs Base64 (`data:image/png;base64,...`).
  - Permet à `resvg` de dessiner les photos de profil des utilisateurs et les icônes de serveur sans restriction réseau.

## Version 2.6.0 - Commandes Slash Discord & Renommage !aide en !help - 07/09/2026

- **Support complet des commandes Slash (`/`) de Discord** :
  - Migration vers le système de commandes hybrides de Discord (`@bot.hybrid_command` / `app_commands`).
  - Toutes les commandes peuvent désormais être invoquées sous forme de commandes slash modernes (`/stats`, `/allstats`, `/top`, `/alltop`, `/server`, `/help`) avec autocomplétion, descriptions intégrées et sélecteur d'utilisateur dans l'interface Discord.
  - Rétrocompatibilité totale avec les préfixes classiques (`!stats`, `!allstats`, etc.).
  - Synchronisation automatique des commandes slash auprès de l'API Discord au démarrage (`bot.tree.sync()`).
  - Prise en charge du différé (`ctx.defer()`) pour éviter toute expiration de l'interaction Discord lors de la génération des cartes.
- **Renommage de la commande d'aide** :
  - `!aide` est désormais renommée en `!help` (et `/help`).
  - L'alias `!aide` reste conservé pour assurer une transition transparente.
- **Conservation de la logique métier** :
  - La logique de suivi (temps passé en vocal, messages envoyés, mise à jour des avatars et pseudos) reste 100% inchangée.

## Version 2.5.1 - Affichage graphique PNG natif sur Discord & Correction doublon fallback - 07/09/2026

- **Affichage natif des cartes en image PNG dans Discord** :
  - Intégration de `resvg-py` pour convertir instantanément le SVG généré par l'API en PNG haute définition.
  - Résout le comportement de Discord qui affichait le fichier `.svg` sous forme de bloc de code brut (`<svg ...`) au lieu d'une véritable image graphique.
  - Les cartes (`!stats`, `!allstats`, `!top`, `!alltop`, `!server`, `!aide`) s'affichent désormais directement comme une image dans les salons Discord.
- **Correction du message texte en double (fallback)** :
  - Découplage strict de la requête API et de l'envoi Discord pour empêcher l'envoi intempestif du message textuel lorsque la carte est bien récupérée.
  - Le message texte d'origine n'est désormais envoyé qu'exclusivement si l'API est injoignable ou en cas de panne réseau.

## Version 2.5.0 - Réponses des commandes en cartes graphiques SVG - 07/09/2026

- **Affichage des réponses en cartes vectorielles SVG** :
  - Pour chaque commande du bot (`!stats [user]`, `!allstats [user]`, `!top`, `!alltop`, `!server`, `!aide`), le bot renvoie désormais la carte SVG correspondante générée par l'API Hourglass sous forme de fichier attaché plutôt qu'un message textuel brut.
  - Conservation stricte de l'ensemble de la logique de suivi (comptage de messages, temps vocal, mise à jour des avatars et pseudonymes en base de données).
  - Gestion de secours (fallback) automatique : en cas de non-disponibilité, d'erreur ou de timeout de l'API Hourglass, le bot renvoie automatiquement le message textuel standard pour garantir une disponibilité 100%.
  - Configuration de l'URL de l'API via la variable d'environnement `HOURGLASS_API_URL` (défaut : `https://hourglassbot.net`).

## Version 2.4.2 - !stats update avatar - 17/01/2025

    - Fix duplication bug of users in DB

## Version 2.4.1 - !stats update avatar - 16/01/2025

    - command !stats now update avatar of tag user

## Version 2.4.0 - Avatar Update and time format ! - 15/01/2025

- Now saved avatar servers and users on DB
- Update time format to h:min:s
- Security improvement with empty commit in DB
- BDD change with news colums for avatars
- Change name of for table usernames to users and servernames table to servers

## Version 2.3.0 - Serveur Name - 18/10/2024

- Server name are now saved.

## Version 2.2.1 - Creation time - 05/10/2024

- Now retrieve the creation date of each profile.

## Version 2.2.0 - Split discord bot and web app - 05/10/2024

- Split the project into two separate parts for better modularity.
- The web version has its own changelog and starts at version 1.0.0

## Version 2.1.1 - Fix alltop command - 15/09/2024

- The display of seconds for the "alltop" command was incorrect

## Version 2.1.0 - Bot Page and More Stats! - 09/09/2024

- Added a new bot page on the website to display all bot statistics.
- Introduced new user count and profile count statistics.
- Made minor improvements to the website.
- Database stats (size and transactions)

## Version 2.0.0 - Database System and Username Display - 03/09/2024

- Migrated the database system to PostgreSQL.
- Implemented a TOP 25 leaderboard on the website with username display.
- Fixed the SPAM message issue.

## Version 1.2.0 - Web Interface - 18/08/2024

- Launched the website to view bot statistics.
- Added the `server` command to get server stats.
- Implemented a parallel processing system for the Discord bot and web.

## Version 1.1.0 - Cross-Server Stats - 20/06/2024

- Added the `allstats` command for cross-server statistics.
- Added the `top` command to get the top 10 users.
- Added the `alltop` command for cross-server top statistics.
- Added the `aide` command for help.
- Fixed message formatting issues in Hourglass responses.

## Version 1.0.0 - Initial Release - 28/04/2024

- Basic `stats` command for displaying user statistics.
