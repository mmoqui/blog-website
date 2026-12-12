# Publier un billet et notifier les abonnés

Les visiteurs s'abonnent depuis la popin de la page d'accueil (service **Buttondown**, compte dédié au blog).
À chaque nouveau billet, un mail leur est envoyé avec l'image d'en-tête et le premier paragraphe.

---

## Publier un nouveau billet (procédure courante)

1. **Écrire le billet** dans `content/post/<nom>.md` avec, dans l'en-tête :
   `title`, `date`, `tags`, `image` (image d'en-tête, ex. `/img/post/xxx.jpg` dans `assets/`), `description`.
   Le mail de notification reprend l'image d'en-tête (redimensionnée à 640 px) et **le premier
   paragraphe** du billet : soigner ce premier paragraphe.
2. Vérifier en local : `hugo server` puis http://localhost:1313
3. **Publier** :
   ```bash
   scripts/publish.sh
   ```
   → génère le site, envoie au VPS avec `rsync` **uniquement les fichiers nouveaux ou modifiés**,
   vérifie que le site répond, puis **crée un brouillon** de mail dans Buttondown.
4. **Valider le mail** sur https://buttondown.com (compte du blog) : ouvrir le brouillon
   « Nouveau billet : … », relire, puis l'envoyer.
5. **Commiter** `.newsletter-notified.json` (mis à jour à chaque notification).

Variantes :
| Commande | Effet |
|---|---|
| `scripts/publish.sh` | publie + crée le brouillon du mail (à valider dans Buttondown) |
| `scripts/publish.sh --send` | publie + **envoie directement** le mail aux abonnés |
| `scripts/publish.sh --no-notify` | publie seulement (correction d'un billet, etc.) |
| `scripts/publish.sh --preview` | liste les fichiers qui seraient envoyés, sans rien envoyer ni notifier |
| `scripts/notify-buttondown.py --dry-run` | montre quels billets seraient notifiés, sans rien faire |
| `scripts/publish.sh -h` | aide |

> Corriger un billet déjà publié ne renvoie **pas** de mail : seuls les billets jamais notifiés le sont
> (liste dans `.newsletter-notified.json`, versionné dans git, à ne pas supprimer).

---

## Fonctionnement

| Élément | Fichier |
|---|---|
| Bouton + popin d'abonnement (page d'accueil et liste des billets) | `layouts/partials/newsletter-popin.html`, inclus dans `layouts/index.html` et `layouts/post/list.html` (copies de modèles du thème) |
| Réglages (service, compte, textes de la popin) | `hugo.toml`, section `[Params.newsletter]` |
| Flux RSS enrichi (image + 1er paragraphe), base du mail | `layouts/home.rss.xml` → `public/index.xml` |
| Création des mails via l'API Buttondown | `scripts/notify-buttondown.py` |
| Billets déjà notifiés | `.newsletter-notified.json` |
| Publication complète | `scripts/publish.sh` + `scripts/publish.env` (non versionné : hôte, utilisateur, dossier du VPS, objet du mail, nom de la clé dans le trousseau) |

- Ces fichiers sont **communs** avec le site Périples (`../periples`) : une amélioration faite dans l'un
  peut être recopiée telle quelle dans l'autre.
- `layouts/index.html` et `layouts/post/list.html` sont des copies de modèles du thème `lightbi-hugo` :
  en cas de mise à jour du thème, reporter ses éventuelles modifications.
- Inscription : Buttondown envoie un email de **double confirmation** (activé par défaut).
- Offre gratuite Buttondown : jusqu'à **100 abonnés**, API comprise.

---

## Mise en place initiale

```bash
cp scripts/publish.env.example scripts/publish.env   # renseigner DEPLOY_DIR (dossier du blog sur le VPS)
security add-generic-password -a "$USER" -s buttondown-api-blog -w 'CLE_API'   # clé du compte Buttondown du blog
hugo && scripts/notify-buttondown.py --init          # marque les billets existants comme déjà notifiés (déjà fait)
```
Dans `hugo.toml`, renseigner `buttondown_username` (nom du compte Buttondown du blog).

Prérequis : `hugo`, `python3` et le **rsync de Homebrew** en local (`brew install rsync`) ;
`rsync` et un accès `ssh` sur le VPS. Avant la première publication, lancer `scripts/publish.sh --preview` :
il ne doit pas lister les images déjà en ligne (sinon vérifier `DEPLOY_DIR`).

**Droits sur le VPS** : Apache (`www-data`) n'a besoin que de *lire* les fichiers. Pour publier sans `sudo`,
le dossier du blog doit appartenir à `miguel`, groupe `www-data` (à faire une fois sur le VPS) :
```bash
sudo chown -R miguel:www-data <DEPLOY_DIR>
sudo find <DEPLOY_DIR> -type d -exec chmod 755 {} +
sudo find <DEPLOY_DIR> -type f -exec chmod 644 {} +
```

---

## En cas de problème

- **« Fichier d'état absent : lancez d'abord --init »** : `.newsletter-notified.json` a disparu
  (le restaurer avec `git checkout .newsletter-notified.json`, sinon `hugo && scripts/notify-buttondown.py --init`).
- **« Clé API Buttondown introuvable »** : refaire la commande `security add-generic-password …` ci-dessus
  (service `buttondown-api-blog`), ou `export BUTTONDOWN_API_KEY=...` avant de publier.
- **Mail non créé mais site publié** : relancer seulement `scripts/notify-buttondown.py`.
- **Erreur HTTP 403 de Buttondown** : la clé API n'a pas le droit d'envoi → en créer une avec ce droit.
- **Image absente du mail** : vérifier le paramètre `image` dans l'en-tête du billet.
