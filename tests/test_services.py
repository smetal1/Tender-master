"""Tests for core services: eligibility, L1 prediction, competitors, reminders."""

import json
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models.competitor import Competitor, CompetitorBid
from app.models.tender import Tender, TenderSource, TenderStatus
from app.models.user import User
from app.services.competitor_analyzer import CompetitorAnalyzer
from app.services.eligibility_analyzer import EligibilityAnalyzer
from app.services.l1_predictor import L1Predictor
from app.services.performance_tracker import PerformanceTracker
from app.services.reminder_service import ReminderService


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


@pytest.fixture
def user(db):
    u = User(
        email="test@example.com",
        hashed_password="fakehash",
        company_name="Test Corp",
        annual_turnover=50000000,
        years_of_experience=10,
        certifications='["ISO 9001", "ISO 14001"]',
        categories_of_interest='["IT Services", "Construction"]',
        preferred_states='["Maharashtra", "Delhi"]',
        include_international=True,
    )
    db.add(u)
    db.commit()
    return u


@pytest.fixture
def tender(db):
    t = Tender(
        tender_id="TEST-001",
        title="Test Tender for IT Services",
        category="IT Services",
        organization="Test Org",
        country="India",
        state="Maharashtra",
        estimated_value=20000000,
        currency="INR",
        submission_deadline=datetime.utcnow() + timedelta(days=10),
        status=TenderStatus.OPEN,
        source=TenderSource.GEM,
        minimum_turnover=25000000,
        minimum_experience_years=5,
        required_certifications='["ISO 9001"]',
    )
    db.add(t)
    db.commit()
    return t


@pytest.fixture
def competitors_with_bids(db, tender):
    comps = []
    for i, (name, amount, winner) in enumerate([
        ("Competitor A", 18000000, True),
        ("Competitor B", 19500000, False),
        ("Competitor C", 21000000, False),
        ("Competitor D", 17500000, False),
        ("Competitor E", 20000000, False),
    ]):
        comp = Competitor(name=name, category="IT Services", total_bids=10, total_wins=3)
        db.add(comp)
        db.flush()
        bid = CompetitorBid(
            competitor_id=comp.id,
            tender_id=tender.id,
            bid_amount=amount,
            is_winner=winner,
            rank=i + 1,
            bid_date=datetime.utcnow() - timedelta(days=i),
        )
        db.add(bid)
        comps.append(comp)
    db.commit()
    return comps


class TestEligibilityAnalyzer:
    def test_eligible_user(self, db, tender, user):
        analyzer = EligibilityAnalyzer(db)
        result = analyzer.analyze(tender, user)
        assert result.score > 0
        assert result.is_eligible is True
        assert "ELIGIBLE" in result.report

    def test_ineligible_turnover(self, db, user):
        tender = Tender(
            tender_id="TEST-HIGH",
            title="High Turnover Tender",
            category="IT Services",
            submission_deadline=datetime.utcnow() + timedelta(days=10),
            minimum_turnover=500000000,  # 50 crore - way above user's 5 crore
            minimum_experience_years=5,
            country="India",
        )
        db.add(tender)
        db.commit()
        analyzer = EligibilityAnalyzer(db)
        result = analyzer.analyze(tender, user)
        assert result.is_eligible is False
        assert len(result.disqualification_reasons) > 0

    def test_analyze_and_save(self, db, tender, user):
        analyzer = EligibilityAnalyzer(db)
        result = analyzer.analyze_and_save(tender, user)
        db.refresh(tender)
        assert tender.ai_eligibility_score == result.score
        assert tender.ai_eligibility_report is not None

    def test_missing_certifications(self, db, user):
        tender = Tender(
            tender_id="TEST-CERT",
            title="Special Cert Tender",
            submission_deadline=datetime.utcnow() + timedelta(days=10),
            required_certifications='["ISO 27001", "SOC 2", "CMMI Level 5"]',
            country="India",
        )
        db.add(tender)
        db.commit()
        analyzer = EligibilityAnalyzer(db)
        result = analyzer.analyze(tender, user)
        assert any("Missing certification" in m for m in result.missing_criteria)


class TestL1Predictor:
    def test_prediction_with_data(self, db, tender, competitors_with_bids):
        predictor = L1Predictor(db)
        result = predictor.predict(tender)
        assert result.estimated_low > 0
        assert result.estimated_high > 0
        assert result.estimated_low <= result.estimated_high
        assert result.recommended_bid > 0
        assert result.data_points > 0

    def test_prediction_no_data(self, db):
        tender = Tender(
            tender_id="TEST-NODATA",
            title="No Data Tender",
            category="Unknown Category",
            estimated_value=10000000,
            submission_deadline=datetime.utcnow() + timedelta(days=10),
            country="India",
        )
        db.add(tender)
        db.commit()
        predictor = L1Predictor(db)
        result = predictor.predict(tender)
        assert result.confidence == "low"
        assert result.estimated_low > 0  # Should use estimated_value fallback


class TestCompetitorAnalyzer:
    def test_competitor_insight(self, db, tender, competitors_with_bids):
        analyzer = CompetitorAnalyzer(db)
        insight = analyzer.get_competitor_insight(competitors_with_bids[0].id)
        assert insight is not None
        assert insight.total_bids >= 1
        assert insight.competitor_name == "Competitor A"

    def test_tender_competitors(self, db, tender, competitors_with_bids):
        analyzer = CompetitorAnalyzer(db)
        competitors = analyzer.get_tender_competitors(tender.id)
        assert len(competitors) == 5

    def test_market_insight(self, db, tender, competitors_with_bids):
        analyzer = CompetitorAnalyzer(db)
        market = analyzer.get_market_insight()
        assert market.total_competitors > 0

    def test_likely_competitors(self, db, tender, competitors_with_bids):
        new_tender = Tender(
            tender_id="TEST-NEW",
            title="New IT Tender",
            category="IT Services",
            submission_deadline=datetime.utcnow() + timedelta(days=10),
            country="India",
        )
        db.add(new_tender)
        db.commit()
        analyzer = CompetitorAnalyzer(db)
        likely = analyzer.find_likely_competitors(new_tender)
        assert len(likely) > 0


class TestReminderService:
    def test_deadline_reminders(self, db):
        tomorrow = datetime.utcnow() + timedelta(hours=20)
        tender = Tender(
            tender_id="TEST-DEADLINE",
            title="Closing Tomorrow",
            submission_deadline=tomorrow,
            status=TenderStatus.OPEN,
            country="India",
        )
        db.add(tender)
        db.commit()
        svc = ReminderService(db)
        count = svc.generate_deadline_reminders()
        assert count == 1

    def test_missed_tenders(self, db):
        past = datetime.utcnow() - timedelta(days=1)
        tender = Tender(
            tender_id="TEST-MISSED",
            title="Missed Tender",
            submission_deadline=past,
            status=TenderStatus.OPEN,
            is_bookmarked=True,
            country="India",
        )
        db.add(tender)
        db.commit()
        svc = ReminderService(db)
        count = svc.detect_missed_tenders()
        assert count == 1


class TestPerformanceTracker:
    def test_metrics(self, db, user):
        tracker = PerformanceTracker(db)
        metrics = tracker.get_metrics(user.id)
        assert metrics.total_submitted == 0
        assert metrics.win_rate == 0

    def test_dashboard_summary(self, db, user):
        tracker = PerformanceTracker(db)
        summary = tracker.get_dashboard_summary(user.id)
        assert "open_tenders" in summary
        assert "this_month" in summary
        assert "all_time" in summary
