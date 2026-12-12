#!/usr/bin/env python3
"""
Notifie les abonnés Buttondown des nouveaux billets du site.

À lancer après `hugo` et le déploiement : lit le flux RSS généré (public/index.xml),
le compare aux billets déjà notifiés (fichier d'état) et crée un email Buttondown
pour chaque nouveau billet (image d'en-tête + premier paragraphe + lien).

Réglages propres au site, lus dans scripts/publish.env (ou dans l'environnement) :
  NEWSLETTER_SUBJECT_PREFIX     début de l'objet du mail      (défaut : « Nouveau billet : »)
  BUTTONDOWN_KEYCHAIN_SERVICE   nom de la clé dans le trousseau macOS (défaut : buttondown-api)
Clé API : variable BUTTONDOWN_API_KEY, sinon lue dans le trousseau macOS.

Usage :
  scripts/notify-buttondown.py --init      # 1re fois : marque les billets existants comme notifiés, sans rien envoyer
  scripts/notify-buttondown.py --dry-run   # affiche ce qui serait envoyé
  scripts/notify-buttondown.py             # crée des BROUILLONS dans Buttondown (à valider dans l'interface)
  scripts/notify-buttondown.py --send      # envoie directement aux abonnés

Options : --feed CHEMIN (défaut public/index.xml), --state CHEMIN (défaut .newsletter-notified.json)
Aucune dépendance hors bibliothèque standard Python 3.
"""
import argparse
import json
import os
import shlex
import subprocess
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

API_URL = "https://api.buttondown.com/v1/emails"
CONTENT_NS = "{http://purl.org/rss/1.0/modules/content/}encoded"
ROOT = Path(__file__).resolve().parent.parent


def load_site_env():
    """Lit les réglages KEY="valeur" de scripts/publish.env sans écraser l'environnement."""
    env_file = ROOT / "scripts" / "publish.env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        try:
            parts = shlex.split(value, comments=True)
        except ValueError:
            continue
        os.environ.setdefault(key.strip(), parts[0] if parts else "")


def get_api_key():
    key = os.environ.get("BUTTONDOWN_API_KEY")
    if key:
        return key
    service = os.environ.get("BUTTONDOWN_KEYCHAIN_SERVICE") or "buttondown-api"
    try:
        out = subprocess.run(
            ["security", "find-generic-password", "-a", os.environ.get("USER", ""), "-s", service, "-w"],
            capture_output=True, text=True, check=True)
        return out.stdout.strip() or None
    except (OSError, subprocess.CalledProcessError):
        return None


def read_feed(path):
    channel = ET.parse(path).getroot().find("channel")
    items = []
    for item in channel.findall("item"):
        items.append({
            "guid": (item.findtext("guid") or item.findtext("link")).strip(),
            "title": item.findtext("title").strip(),
            "link": item.findtext("link").strip(),
            "html": item.findtext(CONTENT_NS) or item.findtext("description") or "",
        })
    return items


def load_state(path):
    if path.exists():
        return set(json.loads(path.read_text(encoding="utf-8")))
    return None


def save_state(path, guids):
    path.write_text(json.dumps(sorted(guids), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def create_email(api_key, item, send):
    payload = {
        "subject": f"{os.environ.get('NEWSLETTER_SUBJECT_PREFIX') or 'Nouveau billet : '}{item['title']}",
        "body": "<!-- buttondown-editor-mode: fancy -->" + item["html"],
        "status": "about_to_send" if send else "draft",
    }
    headers = {
        "Authorization": f"Token {api_key}",
        "Content-Type": "application/json",
    }
    if send:
        # Confirmation exigée par Buttondown pour un envoi direct via l'API
        headers["X-Buttondown-Live-Dangerously"] = "true"
    req = urllib.request.Request(API_URL, data=json.dumps(payload).encode("utf-8"),
                                 headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    p = argparse.ArgumentParser(
        prog="scripts/notify-buttondown.py",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        add_help=False,
        description=(
            "Crée dans Buttondown le mail de notification de chaque NOUVEAU billet\n"
            "(image d'en-tête + premier paragraphe + lien « Lire la suite »).\n\n"
            "Lit le flux RSS généré par Hugo et le compare à la liste des billets déjà\n"
            "notifiés : chaque billet n'est notifié qu'une seule fois.\n"
            "Sans option, le mail est créé en BROUILLON, à valider sur buttondown.com.\n"
            "Lancé automatiquement par scripts/publish.sh."
        ),
        epilog=(
            "Exemples :\n"
            "  scripts/notify-buttondown.py --init      # 1re fois : marque les billets existants\n"
            "  scripts/notify-buttondown.py --dry-run   # liste les billets à notifier\n"
            "  scripts/notify-buttondown.py             # crée les brouillons\n\n"
            "Réglages du site (scripts/publish.env) : NEWSLETTER_SUBJECT_PREFIX, BUTTONDOWN_KEYCHAIN_SERVICE.\n"
            "Clé API (https://buttondown.com/keys) : variable BUTTONDOWN_API_KEY,\n"
            "sinon trousseau macOS (service BUTTONDOWN_KEYCHAIN_SERVICE, défaut « buttondown-api »)."
        ),
    )
    p.add_argument("-h", "--help", action="help", help="affiche cette aide")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--init", action="store_true",
                      help="marque les billets actuels comme déjà notifiés, sans rien envoyer (à faire une fois)")
    mode.add_argument("--dry-run", action="store_true",
                      help="affiche les billets qui seraient notifiés, sans rien créer")
    mode.add_argument("--send", action="store_true",
                      help="envoie directement le mail aux abonnés (sinon : brouillon)")
    p.add_argument("--feed", default=ROOT / "public" / "index.xml", type=Path, metavar="CHEMIN",
                   help="flux RSS à lire (défaut : public/index.xml)")
    p.add_argument("--state", default=ROOT / ".newsletter-notified.json", type=Path, metavar="CHEMIN",
                   help="liste des billets déjà notifiés (défaut : .newsletter-notified.json)")
    args = p.parse_args()
    load_site_env()

    items = read_feed(args.feed)
    notified = load_state(args.state)

    if args.init:
        save_state(args.state, {i["guid"] for i in items} | (notified or set()))
        print(f"{len(items)} billet(s) marqué(s) comme déjà notifiés dans {args.state}")
        return 0

    if notified is None:
        print(f"Fichier d'état {args.state} absent : lancez d'abord --init "
              "pour ne pas notifier les anciens billets.", file=sys.stderr)
        return 1

    new_items = [i for i in items if i["guid"] not in notified]
    if not new_items:
        print("Aucun nouveau billet.")
        return 0

    if args.dry_run:
        for i in new_items:
            prefix = os.environ.get('NEWSLETTER_SUBJECT_PREFIX') or 'Nouveau billet : '
            print(f"[dry-run] {prefix}{i['title']}  ({i['link']})")
        return 0

    api_key = get_api_key()
    if not api_key:
        print("Clé API Buttondown introuvable (variable BUTTONDOWN_API_KEY ou trousseau macOS, service "
              f"« {os.environ.get('BUTTONDOWN_KEYCHAIN_SERVICE') or 'buttondown-api'} »).", file=sys.stderr)
        return 1

    status = 0
    for i in reversed(new_items):  # du plus ancien au plus récent
        try:
            email = create_email(api_key, i, args.send)
        except urllib.error.HTTPError as e:
            print(f"ÉCHEC pour « {i['title']} » : HTTP {e.code} {e.read().decode('utf-8', 'replace')}",
                  file=sys.stderr)
            status = 1
            continue
        notified.add(i["guid"])
        save_state(args.state, notified)  # sauvegarde après chaque succès
        what = "envoyé" if args.send else "brouillon créé"
        print(f"{what} : {i['title']} -> {email.get('id')}")
    return status


if __name__ == "__main__":
    sys.exit(main())
