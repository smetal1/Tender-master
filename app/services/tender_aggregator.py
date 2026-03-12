"""Tender aggregation service - scrapes/fetches tenders from Indian & overseas portals."""

import logging
import re
from datetime import datetime, timedelta

import httpx
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.models.tender import Tender, TenderSource, TenderStatus
from config.settings import settings

logger = logging.getLogger(__name__)


class TenderAggregator:
    """Aggregates tenders from multiple Indian and international portals."""

    def __init__(self, db: Session):
        self.db = db
        self.client = httpx.AsyncClient(timeout=30.0, follow_redirects=True)

    async def aggregate_all(self) -> dict:
        """Run all aggregators and return summary."""
        results = {
            "gem": await self.fetch_gem_tenders(),
            "cppp": await self.fetch_cppp_tenders(),
            "ireps": await self.fetch_ireps_tenders(),
            "ted": await self.fetch_ted_europa_tenders(),
            "ungm": await self.fetch_ungm_tenders(),
            "worldbank": await self.fetch_worldbank_tenders(),
        }
        return results

    async def fetch_gem_tenders(self) -> int:
        """Fetch tenders from Government e-Marketplace (GeM)."""
        count = 0
        try:
            response = await self.client.get(
                settings.GEM_PORTAL_URL,
                headers={"User-Agent": "TenderManagement/1.0"},
            )
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, "lxml")
                bid_cards = soup.select(".bid-card, .card, tr[data-bid-id]")
                for card in bid_cards:
                    tender_data = self._parse_gem_card(card)
                    if tender_data and self._save_tender(tender_data):
                        count += 1
        except Exception as e:
            logger.warning(f"GeM fetch failed: {e}")
        return count

    async def fetch_cppp_tenders(self) -> int:
        """Fetch tenders from Central Public Procurement Portal."""
        count = 0
        try:
            response = await self.client.get(settings.CPPP_PORTAL_URL)
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, "lxml")
                rows = soup.select("table tr, .tender-item")
                for row in rows:
                    tender_data = self._parse_cppp_row(row)
                    if tender_data and self._save_tender(tender_data):
                        count += 1
        except Exception as e:
            logger.warning(f"CPPP fetch failed: {e}")
        return count

    async def fetch_ireps_tenders(self) -> int:
        """Fetch tenders from Indian Railways e-Procurement System."""
        count = 0
        try:
            response = await self.client.get(settings.IREPS_PORTAL_URL)
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, "lxml")
                items = soup.select(".tender-row, table tbody tr")
                for item in items:
                    tender_data = self._parse_ireps_item(item)
                    if tender_data and self._save_tender(tender_data):
                        count += 1
        except Exception as e:
            logger.warning(f"IREPS fetch failed: {e}")
        return count

    async def fetch_ted_europa_tenders(self) -> int:
        """Fetch tenders from TED (Tenders Electronic Daily) - EU."""
        count = 0
        try:
            response = await self.client.get(
                f"{settings.TED_EUROPA_URL}/notices/search",
                params={"limit": 50, "scope": "ALL"},
            )
            if response.status_code == 200:
                data = response.json()
                for notice in data.get("notices", []):
                    tender_data = self._parse_ted_notice(notice)
                    if tender_data and self._save_tender(tender_data):
                        count += 1
        except Exception as e:
            logger.warning(f"TED Europa fetch failed: {e}")
        return count

    async def fetch_ungm_tenders(self) -> int:
        """Fetch tenders from United Nations Global Marketplace."""
        count = 0
        try:
            response = await self.client.get(settings.UNGM_URL)
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, "lxml")
                notices = soup.select(".tableRow, .notice-item")
                for notice in notices:
                    tender_data = self._parse_ungm_notice(notice)
                    if tender_data and self._save_tender(tender_data):
                        count += 1
        except Exception as e:
            logger.warning(f"UNGM fetch failed: {e}")
        return count

    async def fetch_worldbank_tenders(self) -> int:
        """Fetch tenders from World Bank procurement."""
        count = 0
        try:
            response = await self.client.get(
                settings.WORLDBANK_URL,
                params={"format": "json", "rows": 50},
            )
            if response.status_code == 200:
                data = response.json()
                for project in data.get("projects", []):
                    tender_data = self._parse_worldbank_project(project)
                    if tender_data and self._save_tender(tender_data):
                        count += 1
        except Exception as e:
            logger.warning(f"World Bank fetch failed: {e}")
        return count

    def _parse_gem_card(self, card) -> dict | None:
        """Parse a GeM bid card into tender data."""
        try:
            title_el = card.select_one(".bid-title, h5, .title")
            bid_id_el = card.select_one(".bid-no, .bid-id, [data-bid-id]")
            if not title_el:
                return None
            title = title_el.get_text(strip=True)
            bid_id = bid_id_el.get_text(strip=True) if bid_id_el else f"GEM-{hash(title)}"
            deadline_el = card.select_one(".bid-end-date, .deadline")
            deadline = self._parse_date(deadline_el.get_text(strip=True)) if deadline_el else (
                datetime.utcnow() + timedelta(days=14)
            )
            value_el = card.select_one(".bid-value, .estimated-value")
            value = self._parse_amount(value_el.get_text(strip=True)) if value_el else None
            return {
                "tender_id": bid_id,
                "title": title,
                "source": TenderSource.GEM,
                "submission_deadline": deadline,
                "estimated_value": value,
                "country": "India",
                "source_url": settings.GEM_PORTAL_URL,
            }
        except Exception:
            return None

    def _parse_cppp_row(self, row) -> dict | None:
        """Parse a CPPP table row into tender data."""
        try:
            cols = row.select("td")
            if len(cols) < 4:
                return None
            return {
                "tender_id": f"CPPP-{cols[0].get_text(strip=True)}",
                "title": cols[1].get_text(strip=True),
                "organization": cols[2].get_text(strip=True) if len(cols) > 2 else None,
                "submission_deadline": self._parse_date(cols[3].get_text(strip=True)),
                "source": TenderSource.CPPP,
                "country": "India",
                "source_url": settings.CPPP_PORTAL_URL,
            }
        except Exception:
            return None

    def _parse_ireps_item(self, item) -> dict | None:
        """Parse an IREPS tender item."""
        try:
            cols = item.select("td")
            if len(cols) < 3:
                return None
            return {
                "tender_id": f"IREPS-{cols[0].get_text(strip=True)}",
                "title": cols[1].get_text(strip=True),
                "organization": "Indian Railways",
                "submission_deadline": self._parse_date(cols[-1].get_text(strip=True)),
                "source": TenderSource.IREPS,
                "country": "India",
                "source_url": settings.IREPS_PORTAL_URL,
            }
        except Exception:
            return None

    def _parse_ted_notice(self, notice: dict) -> dict | None:
        """Parse a TED Europa notice."""
        try:
            return {
                "tender_id": f"TED-{notice.get('id', '')}",
                "title": notice.get("title", ""),
                "description": notice.get("description", ""),
                "organization": notice.get("buyer", {}).get("name", ""),
                "country": notice.get("buyer", {}).get("country", "EU"),
                "estimated_value": notice.get("estimatedValue"),
                "currency": notice.get("currency", "EUR"),
                "submission_deadline": self._parse_date(notice.get("deadline", "")),
                "source": TenderSource.TED_EUROPA,
                "is_international": True,
                "source_url": f"https://ted.europa.eu/notice/{notice.get('id', '')}",
            }
        except Exception:
            return None

    def _parse_ungm_notice(self, notice) -> dict | None:
        """Parse a UNGM notice."""
        try:
            title_el = notice.select_one(".title, td:nth-of-type(2)")
            if not title_el:
                return None
            ref_el = notice.select_one(".reference, td:first-of-type")
            deadline_el = notice.select_one(".deadline, td:last-of-type")
            return {
                "tender_id": f"UNGM-{ref_el.get_text(strip=True) if ref_el else hash(title_el.get_text())}",
                "title": title_el.get_text(strip=True),
                "organization": "United Nations",
                "submission_deadline": self._parse_date(
                    deadline_el.get_text(strip=True) if deadline_el else ""
                ),
                "source": TenderSource.UNGM,
                "is_international": True,
                "source_url": settings.UNGM_URL,
            }
        except Exception:
            return None

    def _parse_worldbank_project(self, project: dict) -> dict | None:
        """Parse a World Bank project."""
        try:
            return {
                "tender_id": f"WB-{project.get('id', '')}",
                "title": project.get("project_name", ""),
                "description": project.get("projectdocs", ""),
                "organization": "World Bank",
                "country": project.get("countryshortname", ""),
                "estimated_value": project.get("totalamt"),
                "currency": "USD",
                "submission_deadline": self._parse_date(
                    project.get("closingdate", "")
                ),
                "source": TenderSource.WORLD_BANK,
                "is_international": True,
                "source_url": f"https://projects.worldbank.org/en/projects-operations/project-detail/{project.get('id', '')}",
            }
        except Exception:
            return None

    def _save_tender(self, data: dict) -> bool:
        """Save tender to database if not already exists."""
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
            country=data.get("country", "India"),
            estimated_value=data.get("estimated_value"),
            currency=data.get("currency", "INR"),
            submission_deadline=deadline,
            source=data.get("source", TenderSource.MANUAL),
            source_url=data.get("source_url"),
            is_international=data.get("is_international", False),
            published_date=datetime.utcnow(),
            status=TenderStatus.OPEN,
        )
        self.db.add(tender)
        self.db.commit()
        return True

    def _parse_date(self, date_str: str) -> datetime | None:
        """Try multiple date formats to parse a date string."""
        if not date_str:
            return None
        date_str = date_str.strip()
        formats = [
            "%d-%m-%Y %H:%M",
            "%d/%m/%Y %H:%M",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d",
            "%d-%m-%Y",
            "%d/%m/%Y",
            "%d %b %Y",
            "%d %B %Y",
            "%B %d, %Y",
            "%m/%d/%Y",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt)
            except ValueError:
                continue
        return None

    def _parse_amount(self, amount_str: str) -> float | None:
        """Parse amount string to float."""
        if not amount_str:
            return None
        cleaned = re.sub(r"[^\d.]", "", amount_str)
        try:
            return float(cleaned)
        except ValueError:
            return None

    async def close(self):
        await self.client.aclose()
