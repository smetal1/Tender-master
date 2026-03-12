"""Competitor analysis and insights service."""

import logging
from dataclasses import dataclass

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.competitor import Competitor, CompetitorBid
from app.models.tender import Tender

logger = logging.getLogger(__name__)


@dataclass
class CompetitorInsight:
    competitor_name: str
    total_bids: int
    wins: int
    win_rate: float
    avg_bid_amount: float
    min_bid: float
    max_bid: float
    categories: list[str]
    recent_trend: str  # "aggressive", "conservative", "stable"


@dataclass
class MarketInsight:
    total_competitors: int
    avg_bids_per_tender: float
    top_competitors: list[CompetitorInsight]
    category_competition: dict[str, int]
    price_trend: str


class CompetitorAnalyzer:
    """Analyzes competitor behavior, bid patterns, and market dynamics."""

    def __init__(self, db: Session):
        self.db = db

    def get_competitor_insight(self, competitor_id: int) -> CompetitorInsight | None:
        """Get detailed insight for a specific competitor."""
        competitor = self.db.query(Competitor).get(competitor_id)
        if not competitor:
            return None

        bids = self.db.query(CompetitorBid).filter(
            CompetitorBid.competitor_id == competitor_id
        ).all()

        if not bids:
            return CompetitorInsight(
                competitor_name=competitor.name,
                total_bids=0, wins=0, win_rate=0, avg_bid_amount=0,
                min_bid=0, max_bid=0, categories=[], recent_trend="unknown",
            )

        amounts = [b.bid_amount for b in bids if b.bid_amount]
        wins = sum(1 for b in bids if b.is_winner)
        categories = list({
            b.tender.category for b in bids
            if b.tender and b.tender.category
        })

        recent_bids = sorted(bids, key=lambda b: b.bid_date or b.created_at, reverse=True)[:5]
        trend = self._detect_trend(recent_bids)

        return CompetitorInsight(
            competitor_name=competitor.name,
            total_bids=len(bids),
            wins=wins,
            win_rate=round(wins / len(bids) * 100, 1) if bids else 0,
            avg_bid_amount=round(sum(amounts) / len(amounts), 2) if amounts else 0,
            min_bid=min(amounts) if amounts else 0,
            max_bid=max(amounts) if amounts else 0,
            categories=categories,
            recent_trend=trend,
        )

    def get_tender_competitors(self, tender_id: int) -> list[CompetitorInsight]:
        """Get all competitors who bid on a specific tender."""
        bids = self.db.query(CompetitorBid).filter(
            CompetitorBid.tender_id == tender_id
        ).all()

        insights = []
        seen = set()
        for bid in bids:
            if bid.competitor_id not in seen:
                seen.add(bid.competitor_id)
                insight = self.get_competitor_insight(bid.competitor_id)
                if insight:
                    insights.append(insight)

        return sorted(insights, key=lambda x: x.win_rate, reverse=True)

    def get_market_insight(self, category: str | None = None) -> MarketInsight:
        """Get overall market insights, optionally filtered by category."""
        query = self.db.query(CompetitorBid)
        if category:
            query = query.join(Tender).filter(Tender.category == category)

        all_bids = query.all()
        competitors = {}
        for bid in all_bids:
            if bid.competitor_id not in competitors:
                competitors[bid.competitor_id] = []
            competitors[bid.competitor_id].append(bid)

        # Category competition
        cat_counts = {}
        for bid in all_bids:
            if bid.tender and bid.tender.category:
                cat = bid.tender.category
                cat_counts[cat] = cat_counts.get(cat, 0) + 1

        # Top competitors
        top = []
        for comp_id in competitors:
            insight = self.get_competitor_insight(comp_id)
            if insight:
                top.append(insight)
        top = sorted(top, key=lambda x: x.win_rate, reverse=True)[:10]

        # Tender count for avg bids
        tender_ids = {b.tender_id for b in all_bids}
        avg_bids = len(all_bids) / len(tender_ids) if tender_ids else 0

        # Overall price trend
        amounts = sorted(
            [(b.bid_date or b.created_at, b.bid_amount) for b in all_bids if b.bid_amount],
            key=lambda x: x[0] if x[0] else 0,
        )
        price_trend = "stable"
        if len(amounts) >= 4:
            first_half = [a[1] for a in amounts[: len(amounts) // 2]]
            second_half = [a[1] for a in amounts[len(amounts) // 2:]]
            avg_first = sum(first_half) / len(first_half)
            avg_second = sum(second_half) / len(second_half)
            if avg_second < avg_first * 0.95:
                price_trend = "decreasing"
            elif avg_second > avg_first * 1.05:
                price_trend = "increasing"

        return MarketInsight(
            total_competitors=len(competitors),
            avg_bids_per_tender=round(avg_bids, 1),
            top_competitors=top,
            category_competition=cat_counts,
            price_trend=price_trend,
        )

    def find_likely_competitors(self, tender: Tender) -> list[CompetitorInsight]:
        """Predict which competitors are likely to bid on a tender."""
        if not tender.category:
            return []

        # Find competitors who have bid on similar tenders
        similar_bids = (
            self.db.query(CompetitorBid)
            .join(Tender)
            .filter(Tender.category == tender.category)
            .all()
        )

        competitor_ids = list({b.competitor_id for b in similar_bids})
        insights = []
        for cid in competitor_ids:
            insight = self.get_competitor_insight(cid)
            if insight and insight.total_bids >= 2:
                insights.append(insight)

        return sorted(insights, key=lambda x: x.total_bids, reverse=True)[:10]

    def _detect_trend(self, recent_bids: list) -> str:
        """Detect bidding trend from recent bids."""
        amounts = [b.bid_amount for b in recent_bids if b.bid_amount]
        if len(amounts) < 2:
            return "insufficient_data"

        # Check if bids are trending lower (aggressive) or higher (conservative)
        changes = []
        for i in range(1, len(amounts)):
            if amounts[i - 1] != 0:
                changes.append((amounts[i] - amounts[i - 1]) / amounts[i - 1])

        if not changes:
            return "stable"

        avg_change = sum(changes) / len(changes)
        if avg_change < -0.05:
            return "aggressive"
        elif avg_change > 0.05:
            return "conservative"
        return "stable"
