# Base de données - migrations

Toutes les modifications de la structure de la base (tables, colonnes, index) passent par les fichiers de
`migrations/`, communs au bot et au site.

## Comment ça marche

- Les fichiers s'appellent `NNNN_nom.sql` (`0003_ajout_table_x.sql`) et sont appliqués dans l'ordre de leur numéro.
- La table `schema_migrations` de la base garde ceux qui ont déjà été appliqués, avec la date et qui l'a fait.
- **Le bot et le site les appliquent eux-mêmes à leur démarrage** (`bot/database/migrate.go`, `web/migrate.py`).
  Le premier qui démarre fait le travail, sous un verrou PostgreSQL ; le second attend, puis ne trouve rien à faire.
  L'ordre de démarrage des conteneurs n'a donc pas d'importance.
- Chaque fichier passe en une seule transaction : il est appliqué en entier ou pas du tout. Si une migration échoue,
  le bot ou le site s'arrête, avec la raison dans les logs du conteneur, au lieu de tourner sur une base à moitié prête.
- GitHub Actions copie ce dossier dans l'image du bot et dans celle du site : chacune connaît toutes les migrations.

`0001_baseline.sql` est la base telle qu'elle était en production le 09/12/2026, avant ce système. Sur une base qui a
déjà ses tables, elle est seulement notée comme faite, jamais exécutée. Sur une base vide (tests, nouveau serveur),
elle crée toutes les tables.

## Ajouter une migration

1. Créer le fichier suivant : `migrations/0003_ce_que_ca_fait.sql` (minuscules, chiffres et `_` seulement).
2. Écrire le SQL, de préférence avec `IF NOT EXISTS` / `IF EXISTS` pour qu'il soit sans risque.
3. Lancer les tests du site (`web/README.md`, section Tests) : ils construisent leur base avec toutes les migrations.
4. Le prochain tag du bot **ou** du site l'appliquera en production, au démarrage du conteneur.

**Ne jamais modifier un fichier déjà passé en production** : il ne serait pas rejoué. Pour corriger, ajouter une
nouvelle migration.

Pour une grosse table, `CREATE INDEX CONCURRENTLY` ne peut pas tourner dans une transaction : à faire à la main,
puis ajouter une migration avec `CREATE INDEX IF NOT EXISTS` du même index (elle ne fera rien en production).

## Appliquer à la main

Depuis `web/`, avec les réglages PostgreSQL du `.env` :

```bash
python migrate.py
```

## archive/

Les anciens fichiers SQL, lancés à la main avant ce système (déjà tous appliqués en production), gardés pour
l'historique. Ils ne sont plus utilisés.
