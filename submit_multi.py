#!/usr/bin/env python3
"""
Multi-site Auto Directory Submitter
Lance la soumission automatique pour plusieurs sites configurés dans sites/*.json
"""

import asyncio
import json
import logging
import os
import sys
from pathlib import Path

# Ajouter le répertoire courant au path pour importer submitter
sys.path.insert(0, str(Path(__file__).parent))
from submitter import DirectorySubmitter, load_directories, validate_config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("submission_multi.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)

SITES_DIR = Path(__file__).parent / "sites"

AVAILABLE_SITES = {
    "ranki": "ranki.json",
    "autopilot": "autopilotgeo.json",
    "clipmotion": "clipmotion.json",
    "trust-avis": "trust-avis.json",
    "vends-le": "vends-le.json",
}


def print_banner():
    print("""
╔══════════════════════════════════════════════════════════════╗
║         MULTI-SITE AUTO DIRECTORY SUBMITTER                  ║
║  Soumission automatique — plusieurs sites en parallèle       ║
╚══════════════════════════════════════════════════════════════╝
""")


def list_available_sites():
    sites = []
    for key, filename in AVAILABLE_SITES.items():
        path = SITES_DIR / filename
        if path.exists():
            config = json.loads(path.read_text())
            sites.append((key, config.get("site_url", ""), filename))
    return sites


def print_available_sites():
    print("\nSites disponibles :")
    print("─" * 50)
    for key, url, _ in list_available_sites():
        print(f"  {key:<15} → {url}")
    print("─" * 50)
    print("\nUsage :")
    print("  python3 submit_multi.py all                    # Tous les sites")
    print("  python3 submit_multi.py ranki clipmotion       # Sites spécifiques")
    print("  python3 submit_multi.py all --limit=50         # 50 répertoires par site")
    print("  python3 submit_multi.py ranki --start=100      # Reprendre depuis index 100")
    print()


async def run_site(site_key: str, config: dict, limit: int = None, start: int = 0):
    """Lance la soumission pour un site donné."""
    logger.info(f"\n{'═'*60}")
    logger.info(f"  SITE : {config['site_url']}")
    logger.info(f"{'═'*60}")

    directories_file = config.get("directories_file", "directories.txt")
    dirs_path = Path(__file__).parent / directories_file

    if not dirs_path.exists():
        logger.error(f"Fichier répertoires introuvable : {dirs_path}")
        return {"total": 0, "success": 0, "skipped": 0, "failed": 0}

    directories = load_directories(str(dirs_path))

    # Appliquer les options --start et --limit
    if start > 0:
        directories = directories[start:]
        logger.info(f"  Démarrage depuis l'index {start}")
    if limit is not None:
        directories = directories[:limit]
        logger.info(f"  Limité à {limit} répertoires")

    submitter = DirectorySubmitter(config)
    return await submitter.run(directories)


async def main():
    print_banner()

    # Analyser les arguments
    args = sys.argv[1:]
    limit = None
    start = 0
    site_keys = []

    for arg in args:
        if arg.startswith("--limit="):
            try:
                limit = int(arg.split("=")[1])
            except ValueError:
                pass
        elif arg.startswith("--start="):
            try:
                start = int(arg.split("=")[1])
            except ValueError:
                pass
        elif not arg.startswith("--"):
            site_keys.append(arg)

    if not site_keys or site_keys == ["help"]:
        print_available_sites()
        return

    # Résoudre la liste des sites
    sites_to_run = []
    if "all" in site_keys:
        site_keys = list(AVAILABLE_SITES.keys())

    for key in site_keys:
        filename = AVAILABLE_SITES.get(key)
        if not filename:
            logger.warning(f"Site inconnu : '{key}'. Sites disponibles : {list(AVAILABLE_SITES.keys())}")
            continue
        config_path = SITES_DIR / filename
        if not config_path.exists():
            logger.warning(f"Config introuvable : {config_path}")
            continue
        config = json.loads(config_path.read_text())
        try:
            validate_config(config)
        except SystemExit:
            logger.error(f"Config invalide pour '{key}'. Modifiez sites/{filename}")
            continue
        sites_to_run.append((key, config))

    if not sites_to_run:
        logger.error("Aucun site valide à traiter. Vérifiez les configs dans sites/")
        return

    logger.info(f"Sites à traiter : {[k for k, _ in sites_to_run]}")
    logger.info(f"Limite : {limit or 'aucune'} | Départ : index {start}")

    # Exécuter les soumissions séquentiellement (un site à la fois)
    global_results = {}
    for site_key, config in sites_to_run:
        result = await run_site(site_key, config, limit=limit, start=start)
        global_results[site_key] = result

    # Récapitulatif global
    print(f"\n{'═'*60}")
    print("  RÉCAPITULATIF GLOBAL")
    print(f"{'═'*60}")
    total_success = 0
    total_failed = 0
    total_all = 0
    for site_key, res in global_results.items():
        url = next((c["site_url"] for k, c in sites_to_run if k == site_key), site_key)
        print(f"  {site_key:<15} {url:<35} ✓{res['success']} ✗{res['failed']} →{res['skipped']}")
        total_success += res["success"]
        total_failed += res["failed"]
        total_all += res["total"]
    print(f"{'─'*60}")
    print(f"  TOTAL          {total_all} traités | {total_success} succès | {total_failed} échecs")
    print(f"{'═'*60}\n")


if __name__ == "__main__":
    asyncio.run(main())
