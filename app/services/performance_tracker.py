"""Performance tracking - submitted/rejected/awarded tender analytics."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.submission import Submission, SubmissionStatus
from app.models.tender import Tender, TenderSource, TenderStatus


@dataclass
class PerformanceMetrics:
    total_tenders_tracked: int
    total_submitted: int
    total_accepted: int
    total_rejected: int
    total_awarded: int
    win_rate: float
    total_bid_value: float
    total_won_value: float
    avg_bid_amount: float
    submissions_by_month: dict[str, int]
    results_by_status: dict[str, int]
    source_breakdown: dict[str, int]
    category_performance: dict[str, dict]


class PerformanceTracker:
    """Track and analyze tender submission performance."""

    def __init__(self, db: Session):
        self.db = db

    def get_metrics(self, user_id: int | None = None, days: int = 365) -> PerformanceMetrics:
        """Get comprehensive performance metrics."""
        since = datetime.utcnow() - timedelta(days=days)

        # Base queries
        tender_query = self.db.query(Tender).filter(Tender.created_at >= since)
        sub_query = self.db.query(Submission).filter(Submission.created_at >= since)
        if user_id:
            sub_query = sub_query.filter(Submission.user_id == user_id)

        total_tenders = tender_query.count()
        submissions = sub_query.all()

        submitted = [s for s in submissions if s.status != SubmissionStatus.DRAFT]
        accepted = [s for s in submissions if s.status == SubmissionStatus.ACCEPTED]
        rejected = [s for s in submissions if s.status == SubmissionStatus.REJECTED]
        awarded = [s for s in submissions if s.status == SubmissionStatus.AWARDED]

        bid_amounts = [s.bid_amount for s in submitted if s.bid_amount]
        won_amounts = [s.bid_amount for s in awarded if s.bid_amount]

        # Monthly breakdown
        monthly = {}
        for s in submitted:
            month_key = s.submission_date.strftime("%Y-%m") if s.submission_date else s.created_at.strftime("%Y-%m")
            monthly[month_key] = monthly.get(month_key, 0) + 1

        # Status breakdown
        status_counts = {}
        for s in submissions:
            status_counts[s.status.value] = status_counts.get(s.status.value, 0) + 1

        # Source breakdown
        source_counts = {}
        for s in submitted:
            if s.tender and s.tender.source:
                src = s.tender.source.value
                source_counts[src] = source_counts.get(src, 0) + 1

        # Category performance
        cat_perf = {}
        for s in submitted:
            if s.tender and s.tender.category:
                cat = s.tender.category
                if cat not in cat_perf:
                    cat_perf[cat] = {"submitted": 0, "won": 0, "rejected": 0}
                cat_perf[cat]["submitted"] += 1
                if s.status == SubmissionStatus.AWARDED:
                    cat_perf[cat]["won"] += 1
                elif s.status == SubmissionStatus.REJECTED:
                    cat_perf[cat]["rejected"] += 1

        return PerformanceMetrics(
            total_tenders_tracked=total_tenders,
            total_submitted=len(submitted),
            total_accepted=len(accepted),
            total_rejected=len(rejected),
            total_awarded=len(awarded),
            win_rate=round(len(awarded) / len(submitted) * 100, 1) if submitted else 0,
            total_bid_value=sum(bid_amounts),
            total_won_value=sum(won_amounts),
            avg_bid_amount=round(sum(bid_amounts) / len(bid_amounts), 2) if bid_amounts else 0,
            submissions_by_month=dict(sorted(monthly.items())),
            results_by_status=status_counts,
            source_breakdown=source_counts,
            category_performance=cat_perf,
        )

    def get_dashboard_summary(self, user_id: int | None = None) -> dict:
        """Get quick dashboard summary stats."""
        metrics = self.get_metrics(user_id, days=30)
        all_time = self.get_metrics(user_id, days=3650)

        open_tenders = self.db.query(Tender).filter(
            Tender.status == TenderStatus.OPEN
        ).count()

        closing_soon = self.db.query(Tender).filter(
            Tender.status == TenderStatus.CLOSING_SOON
        ).count()

        return {
            "open_tenders": open_tenders,
            "closing_soon": closing_soon,
            "this_month": {
                "submitted": metrics.total_submitted,
                "awarded": metrics.total_awarded,
                "rejected": metrics.total_rejected,
            },
            "all_time": {
                "total_submitted": all_time.total_submitted,
                "total_awarded": all_time.total_awarded,
                "win_rate": all_time.win_rate,
                "total_won_value": all_time.total_won_value,
            },
        }
