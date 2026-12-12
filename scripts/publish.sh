#!/usr/bin/env bash
#
# Publication du site : build Hugo -> synchronisation rsync (seuls les fichiers nouveaux ou
# modifiés sont envoyés) -> vérification en ligne -> notification Buttondown des nouveaux billets.
#
# Usage :
#   scripts/publish.sh              # publie, puis crée les BROUILLONS Buttondown des nouveaux billets
#   scripts/publish.sh --send       # publie, puis ENVOIE directement les notifications
#   scripts/publish.sh --no-notify  # publie seulement
#   scripts/publish.sh --preview    # montre ce qui serait envoyé au VPS, sans rien envoyer ni notifier
#
# Configuration : scripts/publish.env (voir publish.env.example).
# Clé API Buttondown : variable BUTTONDOWN_API_KEY, ou à défaut le trousseau macOS :
#   security add-generic-password -a "$USER" -s <BUTTONDOWN_KEYCHAIN_SERVICE> -w 'VOTRE_CLE'
#
set -euo pipefail

usage() {
  cat <<'EOF'
Usage : scripts/publish.sh [option]

Publie le site sur le VPS puis notifie les abonnés des nouveaux billets :
  1. génère le site avec Hugo ;
  2. envoie au VPS, avec rsync, uniquement les fichiers nouveaux ou modifiés ;
  3. vérifie que le site répond en ligne ;
  4. crée dans Buttondown le mail des nouveaux billets (image d'en-tête + premier paragraphe).

Options :
  (aucune)       publie, puis crée un BROUILLON de mail à valider sur buttondown.com
  --send         publie, puis ENVOIE directement le mail aux abonnés
  --no-notify    publie seulement, sans créer de mail
  --preview      montre ce qui serait envoyé au VPS, sans rien envoyer ni notifier
  -h, --help     affiche cette aide

Configuration : scripts/publish.env (hôte, utilisateur, dossier du VPS, objet du mail,
nom de la clé API dans le trousseau macOS).
Clé API Buttondown : variable BUTTONDOWN_API_KEY, sinon trousseau macOS
(service BUTTONDOWN_KEYCHAIN_SERVICE de publish.env, par défaut « buttondown-api »).
Procédure complète : PUBLICATION.md
EOF
}

case "${1:-}" in
  -h|--help) usage; exit 0 ;;
esac

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# shellcheck source=/dev/null
source "$ROOT/scripts/publish.env"
: "${DEPLOY_HOST:?DEPLOY_HOST manquant dans publish.env}"
: "${DEPLOY_USER:?DEPLOY_USER manquant dans publish.env}"
: "${DEPLOY_DIR:?DEPLOY_DIR manquant dans publish.env}"
DEPLOY_PORT="${DEPLOY_PORT:-22}"
SITE_URL="${SITE_URL:-https://periples.moquillon.fr}"

NOTIFY_MODE=""
NOTIFY=1
PREVIEW=0
case "${1:-}" in
  --send) NOTIFY_MODE="--send" ;;
  --no-notify) NOTIFY=0 ;;
  --preview) PREVIEW=1; NOTIFY=0 ;;
  "") ;;
  *) echo "Option inconnue : $1" >&2; usage >&2; exit 2 ;;
esac

REMOTE="$DEPLOY_USER@$DEPLOY_HOST"

# macOS fournit les noms accentués en Unicode décomposé (NFD : « e » + accent) alors que Linux,
# Apache et les URL utilisent la forme composée (NFC). Sans conversion, rsync créerait sur le VPS
# des doublons (ex. un 2e dossier « périple ») et renverrait toutes les photos.
# Le rsync de Homebrew (version 3) convertit les noms avec --iconv ; celui de macOS (openrsync) ne le sait pas.
RSYNC_BIN="/opt/homebrew/bin/rsync"
if [[ ! -x "$RSYNC_BIN" ]]; then
  echo "rsync de Homebrew introuvable : installez-le avec « brew install rsync »." >&2
  exit 1
fi

echo "==> Génération du site"
hugo --quiet

# Hugo réécrit tous les fichiers à chaque génération (dates de modification changées) :
# --checksum compare donc le CONTENU, pour n'envoyer que ce qui a réellement changé.
# Droits fixés à 755 (dossiers) / 644 (fichiers) : lisibles par Apache (www-data).
RSYNC_OPTS=(
  --recursive --links --perms --times --checksum --compress
  --chmod=Du=rwx,Dgo=rx,Fu=rw,Fgo=r
  --itemize-changes --stats
  --iconv=utf-8-mac,utf-8
  --exclude=.DS_Store --exclude=@eaDir   # fichiers propres à macOS et au NAS
  -e "ssh -p $DEPLOY_PORT"
)
# DEPLOY_RSYNC_PATH (optionnel, ex. "sudo -u www-data rsync") si le dossier appartient à www-data
# (nécessite un sudo sans mot de passe pour cette commande, cf. PUBLICATION.md).
[[ -n "${DEPLOY_RSYNC_PATH:-}" ]] && RSYNC_OPTS+=(--rsync-path="$DEPLOY_RSYNC_PATH")
[[ $PREVIEW -eq 1 ]] && RSYNC_OPTS+=(--dry-run)

echo "==> Synchronisation vers $REMOTE:$DEPLOY_DIR"
"$RSYNC_BIN" "${RSYNC_OPTS[@]}" public/ "$REMOTE:$DEPLOY_DIR/"

if [[ $PREVIEW -eq 1 ]]; then
  echo "==> Aperçu terminé (rien n'a été envoyé)"
  exit 0
fi

echo "==> Vérification du site en ligne"
curl -fsS -o /dev/null "$SITE_URL/index.xml" || { echo "Flux RSS inaccessible en ligne : notification annulée." >&2; exit 1; }

if [[ $NOTIFY -eq 1 ]]; then
  # La clé API est lue par notify-buttondown.py (variable BUTTONDOWN_API_KEY ou trousseau macOS,
  # service BUTTONDOWN_KEYCHAIN_SERVICE de publish.env).
  echo "==> Notification Buttondown"
  python3 "$ROOT/scripts/notify-buttondown.py" $NOTIFY_MODE
fi

echo "==> Publication terminée"
