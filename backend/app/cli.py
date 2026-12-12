"""Commandes de secours, à lancer dans le conteneur (le serveur peut tourner) :

  docker exec syncine python -m app.cli backups                 liste des sauvegardes
  docker exec syncine python -m app.cli restore --pre-update    revenir à la base d'avant la dernière mise à jour
  docker exec syncine python -m app.cli restore <nom>           revenir à une sauvegarde précise

La restauration a lieu au redémarrage suivant (docker restart syncine), avant toute connexion à la base ; la base
actuelle est d'abord sauvegardée (syncine-pre-restore-…). Pour revenir aussi à l'ancienne version de SynCiné, lancer
ensuite son image (ghcr.io/gauffrepierre/syncine:<version>).
"""

import argparse
import sys

from app.services import backup


def _size(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} Mo" if n >= 1024 * 1024 else f"{n / 1024:.0f} Ko"


def _list() -> int:
    items = backup.list_backups()
    if not items:
        print("Aucune sauvegarde.")
    for b in items:
        print(f"{b['created_at'][:16].replace('T', ' ')} UTC  {b['name']}  ({_size(b['size'])})")
    pending = backup.pending_restore()
    if pending:
        print(f"\nRestauration prévue au prochain démarrage : {pending}")
    return 0


def _restore(name: str | None, pre_update: bool) -> int:
    if pre_update:
        name = backup.latest_pre_update()
        if name is None:
            print("Aucune sauvegarde d'avant une mise à jour.", file=sys.stderr)
            return 1
    if not backup.request_restore(name or ""):
        print(f"Sauvegarde introuvable : {name} (liste : python -m app.cli backups)", file=sys.stderr)
        return 1
    print(f"Restauration de {name} prévue au prochain démarrage.")
    print("Redémarre le conteneur pour l'appliquer (docker restart syncine) ; la base actuelle sera d'abord sauvegardée.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Commandes de secours de SynCiné.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("backups", help="liste des sauvegardes")
    restore = sub.add_parser("restore", help="restaurer une sauvegarde au prochain démarrage")
    which = restore.add_mutually_exclusive_group(required=True)
    which.add_argument("name", nargs="?", help="nom de la sauvegarde (voir « backups »)")
    which.add_argument("--pre-update", action="store_true", help="la copie faite avant la dernière mise à jour")
    args = parser.parse_args(argv)
    if args.command == "backups":
        return _list()
    return _restore(args.name, args.pre_update)


if __name__ == "__main__":
    sys.exit(main())
