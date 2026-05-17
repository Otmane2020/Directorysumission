#!/usr/bin/env python3
"""
Auto Directory Submitter
Soumet automatiquement un site web aux répertoires de liens listés dans directories.txt
"""

import asyncio
import csv
import json
import logging
import os
import random
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout

try:
    from playwright_stealth import Stealth
    _STEALTH = Stealth()
    _HAS_STEALTH = True
except ImportError:
    _STEALTH = None
    _HAS_STEALTH = False


# ─── Configuration du logging ───────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("submission.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)


# ─── Sélecteurs CSS pour la détection des champs de formulaire ──────────────
FIELD_PATTERNS = {
    "url": [
        'input[name="URL"]',
        'input[name="url"]',
        'input[name="SITE_URL"]',
        'input[name*="url" i]',
        'input[name*="site" i]',
        'input[name*="link" i]',
        'input[name*="website" i]',
        'input[name*="web" i]',
        'input[placeholder*="url" i]',
        'input[placeholder*="http" i]',
        'input[placeholder*="site" i]',
        'input[type="url"]',
        'input[id*="url" i]',
        'input[id="URL"]',
    ],
    "title": [
        'input[name="TITLE"]',
        'input[name="title"]',
        'input[name*="title" i]',
        'input[id="TITLE"]',
        'input[id*="title" i]',
        'input[placeholder*="title" i]',
        'input[name*="anchor" i]',
    ],
    "description": [
        'input[name="DESCRIPTION"]',
        'textarea[name="DESCRIPTION"]',
        'textarea[name*="desc" i]',
        'textarea[name*="description" i]',
        'textarea[id*="desc" i]',
        'textarea[id="DESCRIPTION"]',
        'textarea[placeholder*="desc" i]',
        'textarea[name*="comment" i]',
        'input[name*="desc" i]',
        'input[id*="desc" i]',
    ],
    "keywords": [
        'input[name="META_KEYWORDS"]',
        'input[name*="keyword" i]',
        'input[name*="meta_key" i]',
        'input[name*="tag" i]',
        'input[id*="keyword" i]',
        'input[placeholder*="keyword" i]',
    ],
    "email": [
        'input[name="OWNER_EMAIL"]',
        'input[type="email"]',
        'input[name*="email" i]',
        'input[id*="email" i]',
        'input[id="OWNER_EMAIL"]',
    ],
    "name": [
        'input[name="OWNER_NAME"]',
        'input[name*="owner" i]',
        'input[name*="contact" i]',
        'input[id="OWNER_NAME"]',
        'input[id*="owner" i]',
    ],
    "category": [
        'select[name="CATEGORY_ID"]',
        'select[name="CATEGORY"]',
        'select[name*="cat" i]',
        'select[name*="category" i]',
        'select[id*="cat" i]',
        'select[id*="category" i]',
        'select[id="CATEGORY"]',
    ],
}

SUBMIT_BUTTON_PATTERNS = [
    'input[type="submit"]',
    'button[type="submit"]',
    'button:has-text("Submit")',
    'button:has-text("Add")',
    'button:has-text("Add URL")',
    'button:has-text("Add Site")',
    'button:has-text("Add Link")',
    'input[value*="Submit" i]',
    'input[value*="Add" i]',
    'input[value*="Send" i]',
]


class DirectorySubmitter:
    def __init__(self, config: dict):
        self.config = config
        self.results = []
        self.submitted_urls = set()
        self._load_previous_results()

    def _load_previous_results(self):
        """Charge les résultats précédents pour éviter les doublons."""
        results_file = self.config.get("results_file", "results.csv")
        if not os.path.exists(results_file) or not self.config.get("skip_already_submitted", True):
            return
        try:
            with open(results_file, "r", encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    status = row.get("status", "").lower()
                    if status in ("success", "submitted", "already_submitted"):
                        self.submitted_urls.add(row.get("directory_url", "").strip())
            logger.info(f"{len(self.submitted_urls)} soumissions précédentes chargées.")
        except Exception as e:
            logger.warning(f"Impossible de charger les résultats précédents : {e}")

    def _save_result(self, directory_url: str, status: str, message: str = ""):
        """Enregistre le résultat d'une soumission dans le CSV."""
        row = {
            "timestamp": datetime.now().isoformat(),
            "directory_url": directory_url,
            "status": status,
            "message": message,
        }
        self.results.append(row)

        results_file = self.config.get("results_file", "results.csv")
        file_exists = os.path.exists(results_file)
        with open(results_file, "a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["timestamp", "directory_url", "status", "message"])
            if not file_exists:
                writer.writeheader()
            writer.writerow(row)

    async def _fill_field(self, page, patterns: list, value: str) -> bool:
        """Remplit le premier champ trouvé correspondant aux patterns."""
        for pattern in patterns:
            try:
                elements = await page.query_selector_all(pattern)
                for el in elements:
                    if await el.is_visible() and await el.is_enabled():
                        await el.fill("")
                        await el.type(value, delay=random.randint(30, 80))
                        return True
            except Exception:
                continue
        return False

    async def _select_category(self, page, patterns: list, keywords: list) -> bool:
        """Sélectionne une catégorie dans une liste déroulante."""
        for pattern in patterns:
            try:
                select_el = await page.query_selector(pattern)
                if select_el and await select_el.is_visible():
                    options = await select_el.query_selector_all("option")
                    for opt in options:
                        text = (await opt.inner_text()).lower()
                        for kw in keywords:
                            if kw.lower() in text:
                                value = await opt.get_attribute("value")
                                if value:
                                    await select_el.select_option(value=value)
                                    return True
                    # Sélectionner la première option non-vide si aucun mot-clé trouvé
                    for opt in options:
                        value = await opt.get_attribute("value")
                        if value and value.strip() and value not in ("0", "-1", ""):
                            await select_el.select_option(value=value)
                            return True
            except Exception:
                continue
        return False

    async def _find_submission_page(self, page, base_url: str) -> bool:
        """Tente de trouver la page de soumission de liens."""
        add_link_paths = [
            "/add-url", "/add-site", "/add-link", "/submit-url",
            "/submit-site", "/submit-link", "/submit", "/add",
            "/suggest-url", "/suggest", "/free-submission",
            "/addurl", "/addsite", "/addlink", "/submiturl",
            "/addurl.php", "/add-url.php", "/submit.php",
            "/add_url", "/add_site", "/add_link",
            "/index.php?p=addurl", "/index.php?page=add",
        ]
        link_text_patterns = [
            "add url", "add site", "add link", "submit url",
            "submit site", "submit link", "submit", "add",
            "suggest url", "suggest a site", "free submission",
            "submit your", "add your",
        ]
        href_keyword_patterns = [
            "add-url", "add_url", "addurl", "submit", "add-link",
            "add-site", "addsite", "suggest",
        ]

        base_host = urlparse(base_url).netloc

        # Chercher les liens sur la page courante et les scorer
        links = await page.query_selector_all("a[href]")
        click_candidates = []
        goto_candidates = []

        for link in links:
            try:
                href = (await link.get_attribute("href") or "").strip()
                text = (await link.inner_text()).lower().strip()
                if not href or href.startswith("#") or href.startswith("javascript"):
                    continue
                target = urljoin(base_url, href)
                target_host = urlparse(target).netloc
                if target_host != base_host:
                    continue
                score = 0
                for pat in link_text_patterns:
                    if pat in text:
                        score += 2
                        break
                for kw in href_keyword_patterns:
                    if kw in href.lower():
                        score += 1
                        break
                if score > 0:
                    click_candidates.append((score, link, target))
            except Exception:
                continue

        click_candidates.sort(key=lambda x: -x[0])

        # Essayer via click (préserve le referer)
        for _, link_el, target in click_candidates[:5]:
            try:
                async with page.expect_navigation(wait_until="domcontentloaded", timeout=15000):
                    await link_el.click()
                for pat in FIELD_PATTERNS["url"][:4]:
                    el = await page.query_selector(pat)
                    if el:
                        return True
                form = await page.query_selector("form")
                if form:
                    inputs = await page.query_selector_all("input[type='text'], input[type='url']")
                    if len(inputs) >= 2:
                        return True
                # Revenir en arrière si ce n'était pas le bon lien
                await page.go_back(wait_until="domcontentloaded", timeout=10000)
            except Exception:
                try:
                    await page.go_back(wait_until="domcontentloaded", timeout=5000)
                except Exception:
                    pass
                continue

        # Essayer les chemins standards via goto (avec referer simulé)
        for suffix in add_link_paths:
            try:
                target = base_url.rstrip("/") + suffix
                resp = await page.goto(
                    target,
                    wait_until="domcontentloaded",
                    timeout=10000,
                    referer=base_url,
                )
                if resp and resp.status < 400:
                    for pat in FIELD_PATTERNS["url"][:4]:
                        el = await page.query_selector(pat)
                        if el:
                            return True
                    form = await page.query_selector("form")
                    if form:
                        inputs = await page.query_selector_all("input[type='text'], input[type='url']")
                        if len(inputs) >= 1:
                            return True
            except Exception:
                continue

        return False

    async def submit_to_directory(self, browser, directory_url: str) -> tuple[str, str]:
        """
        Tente de soumettre le site à un répertoire.
        Retourne (status, message).
        """
        if directory_url in self.submitted_urls:
            return "skipped", "Déjà soumis précédemment"

        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 800},
            locale="en-US",
            extra_http_headers={
                "Accept-Language": "en-US,en;q=0.9",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            },
        )
        page = await context.new_page()
        if _HAS_STEALTH:
            await _STEALTH.apply_stealth_async(page)
        timeout_ms = self.config.get("timeout", 30) * 1000

        try:
            # Navigation vers le répertoire
            resp = await page.goto(directory_url, wait_until="domcontentloaded", timeout=timeout_ms)
            if not resp or resp.status >= 400:
                return "error", f"HTTP {resp.status if resp else 'no response'}"

            await page.wait_for_timeout(500)

            # Vérifier si la page actuelle a un formulaire de soumission pertinent
            has_url_field = False
            for pattern in FIELD_PATTERNS["url"][:6]:
                el = await page.query_selector(pattern)
                if el:
                    has_url_field = True
                    break

            # Si pas de champ URL visible, chercher la page de soumission dédiée
            if not has_url_field:
                found = await self._find_submission_page(page, directory_url)
                if not found:
                    # Vérifier une dernière fois après navigation
                    form = await page.query_selector("form")
                    if not form:
                        return "no_form", "Formulaire de soumission introuvable"

            await page.wait_for_timeout(800)

            # Remplissage des champs
            cfg = self.config
            filled_url = await self._fill_field(page, FIELD_PATTERNS["url"], cfg["site_url"])
            filled_title = await self._fill_field(page, FIELD_PATTERNS["title"], cfg["site_title"])
            filled_desc = await self._fill_field(page, FIELD_PATTERNS["description"], cfg["site_description"])
            filled_kw = await self._fill_field(page, FIELD_PATTERNS["keywords"], cfg["site_keywords"])
            filled_email = await self._fill_field(page, FIELD_PATTERNS["email"], cfg["email"])
            filled_name = await self._fill_field(page, FIELD_PATTERNS["name"], cfg["owner_name"])

            cat_keywords = ["business", "general", "computers", "internet", "web", "misc"]
            await self._select_category(page, FIELD_PATTERNS["category"], cat_keywords)

            if not filled_url and not filled_title:
                return "no_fields", "Aucun champ URL ou titre trouvé"

            # Cocher les checkboxes d'accord (CGU)
            checkboxes = await page.query_selector_all('input[type="checkbox"]')
            for cb in checkboxes:
                try:
                    if not await cb.is_checked():
                        await cb.check()
                except Exception:
                    pass

            # Soumission du formulaire
            submitted = False
            for pattern in SUBMIT_BUTTON_PATTERNS:
                try:
                    btn = await page.query_selector(pattern)
                    if btn and await btn.is_visible() and await btn.is_enabled():
                        await btn.click()
                        submitted = True
                        break
                except Exception:
                    continue

            if not submitted:
                # Tentative de soumission via Enter sur le champ URL
                try:
                    url_el = await page.query_selector(FIELD_PATTERNS["url"][0])
                    if url_el:
                        await url_el.press("Enter")
                        submitted = True
                except Exception:
                    pass

            if not submitted:
                return "no_button", "Bouton de soumission introuvable"

            # Attendre la réponse
            await page.wait_for_timeout(3000)

            # Vérifier le résultat (succès probable si pas d'erreur visible)
            page_text = (await page.content()).lower()
            success_keywords = ["thank", "success", "submitted", "received", "added", "merci", "soumis"]
            error_keywords = ["error", "invalid", "failed", "captcha", "spam", "duplicate"]

            if any(kw in page_text for kw in success_keywords):
                return "success", "Soumission réussie"
            elif any(kw in page_text for kw in error_keywords):
                return "rejected", "Rejeté par le répertoire"
            else:
                return "submitted", "Formulaire soumis (résultat incertain)"

        except PlaywrightTimeout:
            return "timeout", f"Délai dépassé ({self.config.get('timeout', 30)}s)"
        except Exception as e:
            return "error", str(e)[:200]
        finally:
            await context.close()

    async def run(self, directories: list[str]):
        """Lance la soumission automatique sur tous les répertoires."""
        total = len(directories)
        success = 0
        skipped = 0
        failed = 0

        logger.info(f"=== Début de la soumission automatique ({total} répertoires) ===")
        logger.info(f"Site cible : {self.config['site_url']}")

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=self.config.get("headless", True),
                args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-blink-features=AutomationControlled"],
            )

            for idx, directory_url in enumerate(directories, 1):
                directory_url = directory_url.strip()
                if not directory_url or not directory_url.startswith("http"):
                    continue

                logger.info(f"[{idx}/{total}] Traitement : {directory_url}")

                status, message = await self.submit_to_directory(browser, directory_url)
                self._save_result(directory_url, status, message)

                if status == "success":
                    success += 1
                    logger.info(f"  ✓ Succès")
                elif status in ("skipped", "already_submitted"):
                    skipped += 1
                    logger.info(f"  ↷ Ignoré : {message}")
                elif status == "submitted":
                    success += 1
                    logger.info(f"  ~ Probablement soumis")
                else:
                    failed += 1
                    logger.warning(f"  ✗ Échec ({status}) : {message}")

                # Délai aléatoire entre les soumissions
                if idx < total:
                    delay = random.uniform(
                        self.config.get("submission_delay_min", 3),
                        self.config.get("submission_delay_max", 8),
                    )
                    await asyncio.sleep(delay)

            await browser.close()

        logger.info("=== Résumé ===")
        logger.info(f"Total traités  : {total}")
        logger.info(f"Succès         : {success}")
        logger.info(f"Ignorés        : {skipped}")
        logger.info(f"Échecs         : {failed}")
        logger.info(f"Résultats sauvegardés dans : {self.config.get('results_file', 'results.csv')}")

        return {"total": total, "success": success, "skipped": skipped, "failed": failed}


def load_directories(filepath: str) -> list[str]:
    """Charge la liste des répertoires depuis un fichier texte."""
    path = Path(filepath)
    if not path.exists():
        logger.error(f"Fichier introuvable : {filepath}")
        sys.exit(1)
    with open(path, "r", encoding="utf-8") as f:
        lines = [l.strip() for l in f.readlines() if l.strip() and l.strip().startswith("http")]
    # Dédoublonnage tout en préservant l'ordre
    seen = set()
    unique = []
    for url in lines:
        if url not in seen:
            seen.add(url)
            unique.append(url)
    logger.info(f"{len(unique)} répertoires uniques chargés depuis {filepath}")
    return unique


def load_config(filepath: str = "config.json") -> dict:
    """Charge la configuration depuis config.json."""
    path = Path(filepath)
    if not path.exists():
        logger.error(f"Fichier de configuration introuvable : {filepath}")
        sys.exit(1)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def validate_config(config: dict):
    """Vérifie que les champs obligatoires sont renseignés."""
    required = ["site_url", "site_title", "site_description", "email"]
    missing = [k for k in required if not config.get(k) or config[k].startswith("votre")]
    if missing:
        logger.error(f"Veuillez renseigner ces champs dans config.json : {', '.join(missing)}")
        sys.exit(1)
    if not config["site_url"].startswith("http"):
        logger.error("site_url doit commencer par http:// ou https://")
        sys.exit(1)


def print_banner():
    banner = """
╔══════════════════════════════════════════════════════════╗
║          AUTO DIRECTORY SUBMITTER                        ║
║  Soumission automatique aux répertoires de liens         ║
╚══════════════════════════════════════════════════════════╝
"""
    print(banner)


async def main():
    print_banner()
    config = load_config("config.json")
    validate_config(config)

    directories_file = config.get("directories_file", "directories.txt")
    directories = load_directories(directories_file)

    # Option : soumettre à un sous-ensemble (ex: --limit 50)
    if len(sys.argv) > 1:
        for arg in sys.argv[1:]:
            if arg.startswith("--limit="):
                try:
                    limit = int(arg.split("=")[1])
                    directories = directories[:limit]
                    logger.info(f"Limité à {limit} répertoires.")
                except ValueError:
                    pass
            elif arg.startswith("--start="):
                try:
                    start = int(arg.split("=")[1])
                    directories = directories[start:]
                    logger.info(f"Démarrage depuis l'index {start}.")
                except ValueError:
                    pass

    submitter = DirectorySubmitter(config)
    result = await submitter.run(directories)

    print(f"\n{'═'*50}")
    print(f"  Soumissions réussies : {result['success']}/{result['total']}")
    print(f"  Échecs               : {result['failed']}/{result['total']}")
    print(f"  Ignorés              : {result['skipped']}/{result['total']}")
    print(f"  Rapport complet      : {config.get('results_file', 'results.csv')}")
    print(f"{'═'*50}\n")


if __name__ == "__main__":
    asyncio.run(main())
