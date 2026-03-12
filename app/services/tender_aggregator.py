"""
Tender aggregation service - fetches tenders from real Indian & overseas portals.

Portal-by-portal strategy:
  - GeM (bidplus.gem.gov.in): HTML scrape - JS-rendered, may need retries/fallback
  - CPPP (eprocure.gov.in): HTML table scrape of active tenders page
  - IREPS (ireps.gov.in): HTML table scrape
  - TED Europa: Official REST API (POST /v3/notices/search), anonymous access
  - UNGM: HTML scrape of public notices page
  - World Bank: Official REST API (GET /api/procnotices), no auth needed
  - data.gov.in: REST API with free API key
"""

import asyncio
import logging
import re
from datetime import datetime, timedelta

import httpx
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.models.tender import Tender, TenderSource, TenderStatus
from config.settings import settings

logger = logging.getLogger(__name__)

# Shared HTTP headers to avoid bot detection on scrape targets
_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


class TenderAggregator:
    """Aggregates tenders from multiple Indian and international portals.

    Each fetch_* method returns the count of new tenders saved.
    All methods are fault-tolerant: a failure in one portal does not block others.
    """

    def __init__(self, db: Session):
        self.db = db
        self.client = httpx.AsyncClient(
            timeout=30.0,
            follow_redirects=True,
            headers=_BROWSER_HEADERS,
        )

    async def aggregate_all(self) -> dict:
        """Run all aggregators concurrently and return per-portal counts."""
        tasks = {
            "gem": self.fetch_gem_tenders(),
            "cppp": self.fetch_cppp_tenders(),
            "ireps": self.fetch_ireps_tenders(),
            "ted": self.fetch_ted_europa_tenders(),
            "ungm": self.fetch_ungm_tenders(),
            "worldbank": self.fetch_worldbank_tenders(),
        }
        results = {}
        gathered = await asyncio.gather(
            *tasks.values(), return_exceptions=True,
        )
        for key, result in zip(tasks.keys(), gathered):
            if isinstance(result, Exception):
                logger.error(f"Portal {key} failed: {result}")
                results[key] = 0
            else:
                results[key] = result

        logger.info(f"Aggregation complete: {results}")
        return results

    # ────────────────────────────────────────────────────────────────
    #  GeM - Government e-Marketplace (India)
    #  No official API. The bids page at bidplus.gem.gov.in/all-bids
    #  renders a paginated table via server-side HTML.
    # ────────────────────────────────────────────────────────────────
    async def fetch_gem_tenders(self) -> int:
        """Scrape GeM bid listings.

        The page at /all-bids shows a table with columns:
        Bid No | Items | Quantity | Department | Start Date | End Date
        Pagination via ?page_no=N
        """
        count = 0
        for page_no in range(1, 4):  # first 3 pages
            try:
                url = f"{settings.GEM_PORTAL_URL}?page_no={page_no}"
                resp = await self.client.get(url)
                if resp.status_code != 200:
                    logger.warning(f"GeM page {page_no}: HTTP {resp.status_code}")
                    break

                soup = BeautifulSoup(resp.text, "lxml")

                # GeM uses a table or div-based card layout; try both patterns
                # Pattern 1: table rows
                rows = soup.select("table tbody tr")
                if not rows:
                    # Pattern 2: bid cards (div-based layout used on some pages)
                    rows = soup.select("[id^='bid'],.bid_no,.card")

                for row in rows:
                    data = self._parse_gem_row(row)
                    if data and self._save_tender(data):
                        count += 1

                # If we got no rows, the page is likely JS-rendered; stop
                if not rows:
                    logger.info(
                        f"GeM page {page_no}: no rows found (page may be JS-rendered). "
                        "Consider using Selenium/Playwright for full scraping."
                    )
                    break

            except httpx.HTTPError as e:
                logger.warning(f"GeM HTTP error on page {page_no}: {e}")
                break
        return count

    def _parse_gem_row(self, row) -> dict | None:
        """Parse a GeM table row or card element."""
        try:
            # Table row: cells are Bid No, Items, Qty, Department, Start, End
            cells = row.select("td")
            if len(cells) >= 5:
                bid_no = cells[0].get_text(strip=True)
                if not bid_no or bid_no.lower().startswith("bid"):
                    return None  # header row
                title = cells[1].get_text(strip=True)
                department = cells[3].get_text(strip=True) if len(cells) > 3 else ""
                end_date_str = cells[-1].get_text(strip=True)

                # Extract link if present
                link_el = cells[0].select_one("a[href]")
                source_url = link_el["href"] if link_el else settings.GEM_PORTAL_URL

                return {
                    "tender_id": bid_no,
                    "title": title[:500],
                    "organization": department,
                    "department": department,
                    "source": TenderSource.GEM,
                    "submission_deadline": self._parse_date(end_date_str),
                    "country": "India",
                    "source_url": source_url,
                }

            # Card / div layout fallback: look for text patterns
            text = row.get_text(" ", strip=True)
            bid_match = re.search(r"(GEM/\d{4}/B/\d+)", text)
            if bid_match:
                return {
                    "tender_id": bid_match.group(1),
                    "title": text[:300],
                    "source": TenderSource.GEM,
                    "submission_deadline": self._extract_date_from_text(text),
                    "country": "India",
                    "source_url": settings.GEM_PORTAL_URL,
                }

            return None
        except Exception as e:
            logger.debug(f"GeM parse error: {e}")
            return None

    # ────────────────────────────────────────────────────────────────
    #  CPPP - Central Public Procurement Portal (India)
    #  The URL /cppp/latestactivetendersnew/cpppdata returns an HTML
    #  page with a table of active tenders.
    # ────────────────────────────────────────────────────────────────
    async def fetch_cppp_tenders(self) -> int:
        """Scrape CPPP active tenders table.

        Table columns (typical):
        S.No | e-Published Date | Closing Date | Opening Date |
        Title/Ref No | Organisation Chain | Tender Value
        """
        count = 0
        try:
            resp = await self.client.get(settings.CPPP_PORTAL_URL)
            if resp.status_code != 200:
                logger.warning(f"CPPP: HTTP {resp.status_code}")
                return 0

            soup = BeautifulSoup(resp.text, "lxml")
            rows = soup.select("table tr")

            for row in rows[1:]:  # skip header
                cells = row.select("td")
                if len(cells) < 5:
                    continue

                # CPPP typical column order
                published = cells[1].get_text(strip=True) if len(cells) > 1 else ""
                closing = cells[2].get_text(strip=True) if len(cells) > 2 else ""
                opening = cells[3].get_text(strip=True) if len(cells) > 3 else ""

                # Title cell usually has a link
                title_cell = cells[4] if len(cells) > 4 else cells[1]
                title = title_cell.get_text(strip=True)
                link_el = title_cell.select_one("a[href]")
                source_url = link_el["href"] if link_el else settings.CPPP_PORTAL_URL

                org = cells[5].get_text(strip=True) if len(cells) > 5 else ""
                value_str = cells[6].get_text(strip=True) if len(cells) > 6 else ""

                # Build a unique ID from the title/ref
                ref_match = re.search(r"(\d{4}_\w+_\d+|\w+/\d+/\d+)", title)
                tender_id = f"CPPP-{ref_match.group(1)}" if ref_match else f"CPPP-{hash(title) % 10**8}"

                data = {
                    "tender_id": tender_id,
                    "title": title[:500],
                    "organization": org,
                    "source": TenderSource.CPPP,
                    "published_date": self._parse_date(published),
                    "submission_deadline": self._parse_date(closing),
                    "opening_date": self._parse_date(opening),
                    "estimated_value": self._parse_amount(value_str),
                    "country": "India",
                    "source_url": source_url,
                }

                if self._save_tender(data):
                    count += 1

        except httpx.HTTPError as e:
            logger.warning(f"CPPP HTTP error: {e}")
        except Exception as e:
            logger.error(f"CPPP parse error: {e}")
        return count

    # ────────────────────────────────────────────────────────────────
    #  IREPS - Indian Railways e-Procurement System
    #  HTML table at ireps.gov.in, structured similarly to CPPP.
    # ────────────────────────────────────────────────────────────────
    async def fetch_ireps_tenders(self) -> int:
        """Scrape IREPS tender listings."""
        count = 0
        try:
            resp = await self.client.get(settings.IREPS_PORTAL_URL)
            if resp.status_code != 200:
                logger.warning(f"IREPS: HTTP {resp.status_code}")
                return 0

            soup = BeautifulSoup(resp.text, "lxml")
            rows = soup.select("table tbody tr")

            for row in rows:
                cells = row.select("td")
                if len(cells) < 3:
                    continue

                tender_no = cells[0].get_text(strip=True)
                if not tender_no or tender_no.lower() in ("s.no", "sl.no", "#"):
                    continue

                title = cells[1].get_text(strip=True) if len(cells) > 1 else ""
                closing = cells[-1].get_text(strip=True)

                link_el = row.select_one("a[href]")
                source_url = link_el["href"] if link_el else settings.IREPS_PORTAL_URL

                # Extract railway zone from text
                zone_match = re.search(
                    r"(Central|Eastern|Northern|Southern|Western|South East|North East|"
                    r"South Central|South Western|North Western|East Central|East Coast|"
                    r"West Central|North Central)\s*(Railway)?",
                    title, re.IGNORECASE,
                )
                department = zone_match.group(0) if zone_match else "Indian Railways"

                data = {
                    "tender_id": f"IREPS-{tender_no}",
                    "title": title[:500],
                    "organization": "Indian Railways",
                    "department": department,
                    "source": TenderSource.IREPS,
                    "submission_deadline": self._parse_date(closing),
                    "country": "India",
                    "source_url": source_url,
                }

                if self._save_tender(data):
                    count += 1

        except httpx.HTTPError as e:
            logger.warning(f"IREPS HTTP error: {e}")
        except Exception as e:
            logger.error(f"IREPS parse error: {e}")
        return count

    # ────────────────────────────────────────────────────────────────
    #  TED Europa - Official REST API
    #  POST https://api.ted.europa.eu/v3/notices/search
    #  Anonymous access for published notices. Returns JSON.
    #  Docs: https://docs.ted.europa.eu/api/latest/search.html
    # ────────────────────────────────────────────────────────────────
    async def fetch_ted_europa_tenders(self) -> int:
        """Fetch tenders from TED Europa using the official REST API.

        The search API accepts a POST with query parameters.
        Response contains notices with publication data.
        """
        count = 0
        try:
            # TED API uses POST with JSON body for search
            search_body = {
                "query": "TD=[Contract notice] AND PC=[services OR supplies OR works]",
                "fields": [
                    "BT-21-Procedure",  # Title
                    "BT-09-Procedure",  # Cross-border law
                    "BT-131-Lot",       # Deadline
                    "BT-27-Procedure",  # Estimated value
                    "BT-01-notice",     # Legal basis
                ],
                "page": 1,
                "limit": 50,
                "scope": "ALL",
            }

            resp = await self.client.post(
                settings.TED_API_URL,
                json=search_body,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
            )

            if resp.status_code != 200:
                # Fallback: try the alternate endpoint
                alt_url = "https://tedweb.api.ted.europa.eu/v3/notices/search"
                resp = await self.client.post(
                    alt_url, json=search_body,
                    headers={"Content-Type": "application/json", "Accept": "application/json"},
                )

            if resp.status_code != 200:
                logger.warning(f"TED API: HTTP {resp.status_code}")
                return 0

            data = resp.json()
            notices = data.get("notices", data.get("results", []))

            for notice in notices:
                parsed = self._parse_ted_notice(notice)
                if parsed and self._save_tender(parsed):
                    count += 1

        except httpx.HTTPError as e:
            logger.warning(f"TED HTTP error: {e}")
        except Exception as e:
            logger.error(f"TED parse error: {e}")
        return count

    def _parse_ted_notice(self, notice: dict) -> dict | None:
        """Parse a TED API notice response into tender data.

        TED API returns notices with fields like:
        - publication-number, title, buyer info, deadline, estimated value
        """
        try:
            pub_num = notice.get("publication-number", notice.get("id", ""))
            if not pub_num:
                return None

            # Title can be nested under different keys depending on API version
            title = (
                notice.get("title", "")
                or notice.get("BT-21-Procedure", "")
                or notice.get("object", {}).get("title", "")
            )
            if isinstance(title, dict):
                # Multi-language: prefer English
                title = title.get("eng", title.get("en", next(iter(title.values()), "")))

            # Buyer info
            buyer = notice.get("buyer", notice.get("organisation", {}))
            if isinstance(buyer, list):
                buyer = buyer[0] if buyer else {}
            org_name = buyer.get("name", buyer.get("officialName", ""))
            country = buyer.get("country", buyer.get("countryCode", "EU"))

            # Deadline
            deadline_str = (
                notice.get("deadline", "")
                or notice.get("BT-131-Lot", "")
                or notice.get("submission-deadline", "")
            )
            deadline = self._parse_date(str(deadline_str)) if deadline_str else None

            # Value
            value = notice.get("estimatedValue", notice.get("BT-27-Procedure"))
            if isinstance(value, dict):
                value = value.get("amount", value.get("value"))
            value = float(value) if value else None

            currency = notice.get("currency", "EUR")
            if isinstance(currency, dict):
                currency = currency.get("id", "EUR")

            return {
                "tender_id": f"TED-{pub_num}",
                "title": str(title)[:500],
                "organization": str(org_name) if org_name else "EU Contracting Authority",
                "country": str(country),
                "estimated_value": value,
                "currency": str(currency),
                "submission_deadline": deadline,
                "source": TenderSource.TED_EUROPA,
                "is_international": True,
                "source_url": f"https://ted.europa.eu/en/notice/-/{pub_num}",
            }
        except Exception as e:
            logger.debug(f"TED notice parse error: {e}")
            return None

    # ────────────────────────────────────────────────────────────────
    #  UNGM - United Nations Global Marketplace
    #  No public REST API. Scrape the public notices page.
    #  Page at /Public/Notice lists tenders in a table.
    # ────────────────────────────────────────────────────────────────
    async def fetch_ungm_tenders(self) -> int:
        """Scrape UNGM public notice listings."""
        count = 0
        try:
            resp = await self.client.get(settings.UNGM_URL)
            if resp.status_code != 200:
                logger.warning(f"UNGM: HTTP {resp.status_code}")
                return 0

            soup = BeautifulSoup(resp.text, "lxml")

            # UNGM uses a table with class "table" or div-based cards
            rows = soup.select("table.table tbody tr, .tableRow, .notice-row")

            for row in rows:
                cells = row.select("td")
                if len(cells) < 3:
                    # Try div-based layout
                    parsed = self._parse_ungm_div(row)
                else:
                    parsed = self._parse_ungm_table_row(cells)

                if parsed and self._save_tender(parsed):
                    count += 1

        except httpx.HTTPError as e:
            logger.warning(f"UNGM HTTP error: {e}")
        except Exception as e:
            logger.error(f"UNGM parse error: {e}")
        return count

    def _parse_ungm_table_row(self, cells) -> dict | None:
        """Parse UNGM table row. Typical columns:
        Reference | Title | UN Organization | Deadline | Published
        """
        try:
            ref = cells[0].get_text(strip=True)
            title = cells[1].get_text(strip=True)
            org = cells[2].get_text(strip=True) if len(cells) > 2 else "United Nations"
            deadline_str = cells[3].get_text(strip=True) if len(cells) > 3 else ""

            link_el = cells[1].select_one("a[href]") or cells[0].select_one("a[href]")
            source_url = f"https://www.ungm.org{link_el['href']}" if link_el else settings.UNGM_URL

            if not ref or not title:
                return None

            return {
                "tender_id": f"UNGM-{ref}",
                "title": title[:500],
                "organization": org,
                "submission_deadline": self._parse_date(deadline_str),
                "source": TenderSource.UNGM,
                "is_international": True,
                "country": "International",
                "source_url": source_url,
            }
        except Exception:
            return None

    def _parse_ungm_div(self, div) -> dict | None:
        """Parse UNGM div-based notice card."""
        try:
            title_el = div.select_one(".title, h4, h5, a")
            if not title_el:
                return None

            ref_el = div.select_one(".reference, .ref-no, span.ref")
            date_el = div.select_one(".deadline, .date, time")
            org_el = div.select_one(".organization, .agency, .org")

            title = title_el.get_text(strip=True)
            ref = ref_el.get_text(strip=True) if ref_el else str(hash(title) % 10**8)

            link_el = div.select_one("a[href]")
            source_url = f"https://www.ungm.org{link_el['href']}" if link_el else settings.UNGM_URL

            return {
                "tender_id": f"UNGM-{ref}",
                "title": title[:500],
                "organization": org_el.get_text(strip=True) if org_el else "United Nations",
                "submission_deadline": self._parse_date(
                    date_el.get_text(strip=True) if date_el else ""
                ),
                "source": TenderSource.UNGM,
                "is_international": True,
                "country": "International",
                "source_url": source_url,
            }
        except Exception:
            return None

    # ────────────────────────────────────────────────────────────────
    #  World Bank - Official Procurement Notices API
    #  GET https://search.worldbank.org/api/procnotices
    #  No authentication required. Returns JSON.
    # ────────────────────────────────────────────────────────────────
    async def fetch_worldbank_tenders(self) -> int:
        """Fetch tenders from World Bank procurement API.

        API: https://search.worldbank.org/api/procnotices
        Params: format=json, rows=N, os=offset
        Returns JSON with {total, rows, procnotices: [{id, ...}]}
        """
        count = 0
        try:
            resp = await self.client.get(
                settings.WORLDBANK_API_URL,
                params={
                    "format": "json",
                    "rows": 50,
                    "os": 0,
                    # Only active/open procurement notices
                    "proctype_exact": "Goods,Works,Non Consulting Services,Consulting Services",
                },
            )

            if resp.status_code != 200:
                logger.warning(f"World Bank API: HTTP {resp.status_code}")
                return 0

            data = resp.json()
            notices = data.get("procnotices", {})

            # World Bank API returns procnotices as a dict keyed by ID
            if isinstance(notices, dict):
                items = notices.values()
            elif isinstance(notices, list):
                items = notices
            else:
                logger.warning(f"World Bank: unexpected response format")
                return 0

            for notice in items:
                parsed = self._parse_worldbank_notice(notice)
                if parsed and self._save_tender(parsed):
                    count += 1

        except httpx.HTTPError as e:
            logger.warning(f"World Bank HTTP error: {e}")
        except Exception as e:
            logger.error(f"World Bank parse error: {e}")
        return count

    def _parse_worldbank_notice(self, notice: dict) -> dict | None:
        """Parse a World Bank procurement notice.

        Fields in the API response:
        - id, project_name/title, notice_type, bid_description
        - submission_deadline_dt, notice_posted_dt
        - borrower_country, procurement_group, notice_lang_name
        - project_id, notice_status
        """
        try:
            notice_id = notice.get("id", "")
            if not notice_id:
                return None

            title = (
                notice.get("project_name", "")
                or notice.get("title", "")
                or notice.get("bid_description", "")
            )

            description = notice.get("bid_description", notice.get("notice_text", ""))
            country = notice.get("borrower_country", notice.get("countryshortname", ""))
            category = notice.get("procurement_group", notice.get("sector", ""))

            # Dates
            deadline_str = notice.get("submission_deadline_dt", notice.get("deadline_date", ""))
            published_str = notice.get("notice_posted_dt", notice.get("lndr_cont_sgn_dt", ""))

            # Project link
            project_id = notice.get("project_id", notice_id)

            return {
                "tender_id": f"WB-{notice_id}",
                "title": str(title)[:500],
                "description": str(description)[:2000] if description else None,
                "organization": "World Bank",
                "department": notice.get("procurement_method", ""),
                "category": str(category) if category else None,
                "country": str(country) if country else "International",
                "estimated_value": None,  # WB API doesn't expose value in search
                "currency": "USD",
                "submission_deadline": self._parse_date(str(deadline_str)) if deadline_str else None,
                "published_date": self._parse_date(str(published_str)) if published_str else None,
                "source": TenderSource.WORLD_BANK,
                "is_international": True,
                "source_url": f"https://projects.worldbank.org/en/projects-operations/project-procurement/{project_id}",
            }
        except Exception as e:
            logger.debug(f"World Bank notice parse error: {e}")
            return None

    # ────────────────────────────────────────────────────────────────
    #  Shared utilities
    # ────────────────────────────────────────────────────────────────
    def _save_tender(self, data: dict) -> bool:
        """Save tender to database if it doesn't already exist (dedup by tender_id)."""
        if not data or not data.get("tender_id"):
            return False

        existing = self.db.query(Tender).filter(
            Tender.tender_id == data["tender_id"]
        ).first()
        if existing:
            return False

        deadline = data.get("submission_deadline")
        if not deadline:
            deadline = datetime.utcnow() + timedelta(days=14)

        tender = Tender(
            tender_id=data["tender_id"],
            title=data.get("title", "Untitled"),
            description=data.get("description"),
            organization=data.get("organization"),
            department=data.get("department"),
            category=data.get("category"),
            country=data.get("country", "India"),
            estimated_value=data.get("estimated_value"),
            currency=data.get("currency", "INR"),
            emd_amount=data.get("emd_amount"),
            submission_deadline=deadline,
            published_date=data.get("published_date") or datetime.utcnow(),
            opening_date=data.get("opening_date"),
            source=data.get("source", TenderSource.MANUAL),
            source_url=data.get("source_url"),
            is_international=data.get("is_international", False),
            status=TenderStatus.OPEN,
        )
        self.db.add(tender)
        try:
            self.db.commit()
            return True
        except Exception as e:
            self.db.rollback()
            logger.warning(f"DB save failed for {data['tender_id']}: {e}")
            return False

    def _parse_date(self, date_str: str) -> datetime | None:
        """Try multiple date formats commonly used by tender portals."""
        if not date_str:
            return None
        date_str = date_str.strip()

        # Remove timezone suffixes that strptime can't handle
        date_str = re.sub(r"\s*(IST|UTC|GMT|EST|PST|Z)$", "", date_str)
        # Remove 'T' separator for ISO variants
        date_str = date_str.replace("T", " ").replace("Z", "")

        formats = [
            # Indian formats (DD-MM-YYYY)
            "%d-%m-%Y %H:%M:%S",
            "%d-%m-%Y %H:%M",
            "%d/%m/%Y %H:%M:%S",
            "%d/%m/%Y %H:%M",
            "%d-%m-%Y",
            "%d/%m/%Y",
            # ISO formats
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d",
            # English formats
            "%d %b %Y %H:%M",
            "%d %b %Y",
            "%d %B %Y",
            "%B %d, %Y",
            "%b %d, %Y",
            # US format (used by World Bank)
            "%m/%d/%Y",
            "%m-%d-%Y",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt)
            except ValueError:
                continue

        # Last resort: try dateutil if available
        try:
            from dateutil.parser import parse as dateutil_parse
            return dateutil_parse(date_str, dayfirst=True)
        except Exception:
            logger.debug(f"Could not parse date: '{date_str}'")
            return None

    def _parse_amount(self, amount_str: str) -> float | None:
        """Parse tender value strings like '45,00,000', '4.5 Lakh', '2.5 Cr'."""
        if not amount_str:
            return None
        text = amount_str.strip().upper()

        # Handle Indian shorthands
        multiplier = 1
        if "CR" in text or "CRORE" in text:
            multiplier = 10_000_000
        elif "LAKH" in text or "LAC" in text or "L" == text[-1]:
            multiplier = 100_000
        elif "K" == text[-1]:
            multiplier = 1_000

        # Extract numeric part
        cleaned = re.sub(r"[^\d.]", "", text)
        try:
            return float(cleaned) * multiplier
        except ValueError:
            return None

    def _extract_date_from_text(self, text: str) -> datetime | None:
        """Extract a date from unstructured text using regex."""
        patterns = [
            r"(\d{2}[-/]\d{2}[-/]\d{4}\s+\d{2}:\d{2})",
            r"(\d{2}[-/]\d{2}[-/]\d{4})",
            r"(\d{4}[-/]\d{2}[-/]\d{2})",
            r"(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s+\d{4})",
        ]
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                return self._parse_date(m.group(1))
        return None

    async def close(self):
        await self.client.aclose()
