"""L1 quote range prediction using historical bid trends and statistical analysis."""

import logging
from dataclasses import dataclass

import numpy as np
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.competitor import CompetitorBid
from app.models.tender import Tender

logger = logging.getLogger(__name__)


@dataclass
class L1Prediction:
    estimated_low: float
    estimated_high: float
    recommended_bid: float
    confidence: str  # "high", "medium", "low"
    data_points: int
    methodology: str
    analysis: str
    percentile_25: float
    percentile_75: float
    historical_l1_avg: float
    trend_direction: str


class L1Predictor:
    """Predicts optimal L1 (lowest) bid range using historical data and trend analysis."""

    def __init__(self, db: Session):
        self.db = db

    def predict(self, tender: Tender) -> L1Prediction:
        """Predict L1 quote range for a given tender."""
        # Gather historical bids for similar tenders
        historical = self._get_historical_bids(tender)

        if len(historical) < 3:
            return self._fallback_prediction(tender, len(historical))

        amounts = np.array([h["amount"] for h in historical])
        estimated_values = np.array([
            h["estimated_value"] for h in historical if h["estimated_value"]
        ])
        l1_amounts = np.array([h["amount"] for h in historical if h["is_winner"]])

        # Statistical analysis
        mean_bid = float(np.mean(amounts))
        std_bid = float(np.std(amounts))
        p25 = float(np.percentile(amounts, 25))
        p75 = float(np.percentile(amounts, 75))

        # L1 (winner) analysis
        if len(l1_amounts) >= 2:
            l1_avg = float(np.mean(l1_amounts))
            l1_std = float(np.std(l1_amounts))
        else:
            l1_avg = p25
            l1_std = std_bid * 0.3

        # Ratio analysis (bid / estimated value)
        ratios = []
        for h in historical:
            if h["estimated_value"] and h["estimated_value"] > 0:
                ratios.append(h["amount"] / h["estimated_value"])

        # Trend analysis
        trend = self._analyze_trend(historical)

        # Apply trend adjustment
        trend_factor = 1.0
        if trend == "decreasing":
            trend_factor = 0.95
        elif trend == "increasing":
            trend_factor = 1.05

        # Calculate prediction range
        if tender.estimated_value and ratios:
            avg_ratio = np.mean(ratios)
            l1_ratio = np.percentile(ratios, 25) if len(ratios) >= 3 else avg_ratio * 0.85
            base_low = tender.estimated_value * l1_ratio * trend_factor
            base_high = tender.estimated_value * avg_ratio * trend_factor
        elif len(l1_amounts) >= 2:
            base_low = (l1_avg - l1_std) * trend_factor
            base_high = (l1_avg + l1_std * 0.5) * trend_factor
        else:
            base_low = (mean_bid - std_bid) * trend_factor
            base_high = mean_bid * trend_factor

        # Ensure reasonable bounds
        estimated_low = max(base_low, mean_bid * 0.6)
        estimated_high = min(base_high, mean_bid * 1.1)
        if estimated_low > estimated_high:
            estimated_low, estimated_high = estimated_high, estimated_low

        recommended = (estimated_low + estimated_high) / 2

        # Confidence assessment
        confidence = self._assess_confidence(len(historical), len(l1_amounts), std_bid / mean_bid if mean_bid else 1)

        analysis = self._generate_analysis(
            tender, historical, amounts, l1_amounts, ratios,
            trend, confidence, estimated_low, estimated_high,
        )

        return L1Prediction(
            estimated_low=round(estimated_low, 2),
            estimated_high=round(estimated_high, 2),
            recommended_bid=round(recommended, 2),
            confidence=confidence,
            data_points=len(historical),
            methodology="Statistical analysis with trend adjustment",
            analysis=analysis,
            percentile_25=round(p25, 2),
            percentile_75=round(p75, 2),
            historical_l1_avg=round(float(np.mean(l1_amounts)), 2) if len(l1_amounts) > 0 else 0,
            trend_direction=trend,
        )

    def _get_historical_bids(self, tender: Tender) -> list[dict]:
        """Get historical bids for similar tenders."""
        query = self.db.query(CompetitorBid).join(Tender)

        # Filter by category if available
        if tender.category:
            query = query.filter(Tender.category == tender.category)

        # Also try organization match
        if tender.organization and not tender.category:
            query = query.filter(Tender.organization == tender.organization)

        bids = query.order_by(CompetitorBid.bid_date.desc()).limit(200).all()

        results = []
        for bid in bids:
            if bid.bid_amount and bid.bid_amount > 0:
                results.append({
                    "amount": bid.bid_amount,
                    "is_winner": bid.is_winner,
                    "rank": bid.rank,
                    "date": bid.bid_date or bid.created_at,
                    "estimated_value": bid.tender.estimated_value if bid.tender else None,
                    "tender_title": bid.tender.title if bid.tender else "",
                })

        return results

    def _analyze_trend(self, historical: list[dict]) -> str:
        """Analyze price trend direction."""
        if len(historical) < 4:
            return "stable"

        sorted_bids = sorted(historical, key=lambda x: x["date"] if x["date"] else 0)
        amounts = [h["amount"] for h in sorted_bids]

        mid = len(amounts) // 2
        first_half_avg = np.mean(amounts[:mid])
        second_half_avg = np.mean(amounts[mid:])

        if first_half_avg == 0:
            return "stable"

        change = (second_half_avg - first_half_avg) / first_half_avg

        if change < -0.05:
            return "decreasing"
        elif change > 0.05:
            return "increasing"
        return "stable"

    def _assess_confidence(self, total_bids: int, l1_bids: int, cv: float) -> str:
        """Assess prediction confidence."""
        score = 0
        if total_bids >= 20:
            score += 3
        elif total_bids >= 10:
            score += 2
        elif total_bids >= 5:
            score += 1

        if l1_bids >= 5:
            score += 2
        elif l1_bids >= 2:
            score += 1

        if cv < 0.15:
            score += 2
        elif cv < 0.3:
            score += 1

        if score >= 5:
            return "high"
        elif score >= 3:
            return "medium"
        return "low"

    def _fallback_prediction(self, tender: Tender, data_points: int) -> L1Prediction:
        """Provide estimate when insufficient data."""
        if tender.estimated_value:
            low = tender.estimated_value * 0.70
            high = tender.estimated_value * 0.95
            recommended = tender.estimated_value * 0.82
        else:
            low = 0
            high = 0
            recommended = 0

        return L1Prediction(
            estimated_low=round(low, 2),
            estimated_high=round(high, 2),
            recommended_bid=round(recommended, 2),
            confidence="low",
            data_points=data_points,
            methodology="Estimated value ratio (limited data)",
            analysis=(
                "Insufficient historical data for statistical prediction. "
                "Estimate based on typical L1 ratios (70-95% of estimated value). "
                "Recommend gathering more competitor bid data for accuracy."
            ),
            percentile_25=round(low, 2),
            percentile_75=round(high, 2),
            historical_l1_avg=0,
            trend_direction="unknown",
        )

    def _generate_analysis(
        self, tender, historical, amounts, l1_amounts, ratios,
        trend, confidence, est_low, est_high,
    ) -> str:
        """Generate human-readable analysis."""
        lines = [
            f"L1 QUOTE RANGE ANALYSIS",
            f"{'=' * 50}",
            f"Tender: {tender.title}",
            f"Category: {tender.category or 'N/A'}",
            f"Estimated Value: {tender.estimated_value:,.2f} {tender.currency}" if tender.estimated_value else "",
            "",
            f"DATA SUMMARY:",
            f"  Historical bids analyzed: {len(historical)}",
            f"  L1 (winning) bids found: {len(l1_amounts)}",
            f"  Bid range: {float(np.min(amounts)):,.2f} - {float(np.max(amounts)):,.2f}",
            f"  Mean bid: {float(np.mean(amounts)):,.2f}",
            f"  Std deviation: {float(np.std(amounts)):,.2f}",
            "",
        ]

        if ratios:
            lines.extend([
                f"BID-TO-ESTIMATE RATIOS:",
                f"  Average ratio: {np.mean(ratios):.2%}",
                f"  L1 ratio (25th percentile): {np.percentile(ratios, 25):.2%}",
                "",
            ])

        lines.extend([
            f"TREND: {trend.upper()}",
            f"  {'Prices trending downward - market is competitive' if trend == 'decreasing' else ''}",
            f"  {'Prices trending upward - less competitive pressure' if trend == 'increasing' else ''}",
            f"  {'Prices relatively stable' if trend == 'stable' else ''}",
            "",
            f"PREDICTION (Confidence: {confidence.upper()}):",
            f"  Recommended L1 range: {est_low:,.2f} - {est_high:,.2f}",
            f"  Sweet spot: {(est_low + est_high) / 2:,.2f}",
        ])

        return "\n".join(lines)
