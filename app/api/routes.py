"""API routes for the Tender Management System."""

import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.competitor import Competitor, CompetitorBid
from app.models.document import Document
from app.models.reminder import Reminder
from app.models.submission import Submission, SubmissionStatus
from app.models.tender import Tender, TenderSource, TenderStatus
from app.models.user import User
from app.services.auth import authenticate_user, create_user, hash_password
from app.services.competitor_analyzer import CompetitorAnalyzer
from app.services.document_processor import DocumentProcessor
from app.services.eligibility_analyzer import EligibilityAnalyzer
from app.services.l1_predictor import L1Predictor
from app.services.performance_tracker import PerformanceTracker
from app.services.reminder_service import ReminderService
from app.services.tender_aggregator import TenderAggregator

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


# ── Helper ──────────────────────────────────────────────────────────────
def _get_or_create_demo_user(db: Session) -> User:
    """Get or create a demo user for initial usage."""
    user = db.query(User).first()
    if not user:
        user = create_user(
            db,
            email="admin@tenderai.com",
            password="admin123",
            company_name="Demo Corp Pvt Ltd",
            contact_person="Admin User",
            annual_turnover=50000000,
            years_of_experience=10,
            certifications='["ISO 9001", "ISO 14001"]',
            categories_of_interest='["IT Services", "Construction", "Supply"]',
            preferred_states='["Maharashtra", "Delhi", "Karnataka"]',
            include_international=True,
            is_admin=True,
        )
    return user


# ── Dashboard ───────────────────────────────────────────────────────────
@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, db: Session = Depends(get_db)):
    user = _get_or_create_demo_user(db)
    tracker = PerformanceTracker(db)
    summary = tracker.get_dashboard_summary(user.id)

    reminder_svc = ReminderService(db)
    alerts = reminder_svc.get_all_alerts()

    open_tenders = (
        db.query(Tender)
        .filter(Tender.status.in_([TenderStatus.OPEN, TenderStatus.CLOSING_SOON]))
        .order_by(Tender.submission_deadline.asc())
        .limit(10)
        .all()
    )

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "user": user,
        "summary": summary,
        "alerts": alerts,
        "open_tenders": open_tenders,
    })


# ── Tenders ─────────────────────────────────────────────────────────────
@router.get("/tenders", response_class=HTMLResponse)
async def tenders_list(
    request: Request,
    db: Session = Depends(get_db),
    source: str | None = None,
    status: str | None = None,
    country: str | None = None,
    category: str | None = None,
    search: str | None = None,
    page: int = Query(1, ge=1),
):
    query = db.query(Tender)

    if source:
        query = query.filter(Tender.source == source)
    if status:
        query = query.filter(Tender.status == status)
    if country:
        if country == "international":
            query = query.filter(Tender.is_international.is_(True))
        else:
            query = query.filter(Tender.country == country)
    if category:
        query = query.filter(Tender.category.ilike(f"%{category}%"))
    if search:
        query = query.filter(
            Tender.title.ilike(f"%{search}%")
            | Tender.description.ilike(f"%{search}%")
            | Tender.organization.ilike(f"%{search}%")
        )

    per_page = 20
    total = query.count()
    tenders = (
        query.order_by(Tender.submission_deadline.asc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    sources = [s.value for s in TenderSource]
    statuses = [s.value for s in TenderStatus]

    return templates.TemplateResponse("tenders.html", {
        "request": request,
        "tenders": tenders,
        "sources": sources,
        "statuses": statuses,
        "total": total,
        "page": page,
        "pages": (total + per_page - 1) // per_page,
        "filters": {"source": source, "status": status, "country": country, "category": category, "search": search},
    })


@router.get("/tenders/{tender_id}", response_class=HTMLResponse)
async def tender_detail(tender_id: int, request: Request, db: Session = Depends(get_db)):
    tender = db.query(Tender).get(tender_id)
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")

    user = _get_or_create_demo_user(db)

    # AI analyses
    eligibility = EligibilityAnalyzer(db)
    result = eligibility.analyze(tender, user)

    predictor = L1Predictor(db)
    l1 = predictor.predict(tender)

    comp_analyzer = CompetitorAnalyzer(db)
    competitors = comp_analyzer.get_tender_competitors(tender.id)
    likely_competitors = comp_analyzer.find_likely_competitors(tender)

    submissions = db.query(Submission).filter(Submission.tender_id == tender.id).all()
    documents = db.query(Document).filter(Document.tender_id == tender.id).all()

    return templates.TemplateResponse("tender_detail.html", {
        "request": request,
        "tender": tender,
        "user": user,
        "eligibility": result,
        "l1_prediction": l1,
        "competitors": competitors,
        "likely_competitors": likely_competitors,
        "submissions": submissions,
        "documents": documents,
    })


@router.post("/tenders/{tender_id}/bookmark")
async def toggle_bookmark(tender_id: int, db: Session = Depends(get_db)):
    tender = db.query(Tender).get(tender_id)
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    tender.is_bookmarked = not tender.is_bookmarked
    db.commit()
    return RedirectResponse(url=f"/tenders/{tender_id}", status_code=303)


@router.post("/tenders/{tender_id}/analyze")
async def run_analysis(tender_id: int, db: Session = Depends(get_db)):
    tender = db.query(Tender).get(tender_id)
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    user = _get_or_create_demo_user(db)

    eligibility = EligibilityAnalyzer(db)
    eligibility.analyze_and_save(tender, user)

    predictor = L1Predictor(db)
    prediction = predictor.predict(tender)
    tender.ai_recommended_l1_low = prediction.estimated_low
    tender.ai_recommended_l1_high = prediction.estimated_high
    db.commit()

    return RedirectResponse(url=f"/tenders/{tender_id}", status_code=303)


@router.post("/tenders/{tender_id}/prepare-docs")
async def prepare_documents(tender_id: int, db: Session = Depends(get_db)):
    tender = db.query(Tender).get(tender_id)
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    user = _get_or_create_demo_user(db)

    processor = DocumentProcessor(db)
    processor.prepare_submission_package(tender, user)

    return RedirectResponse(url=f"/tenders/{tender_id}", status_code=303)


@router.post("/tenders/{tender_id}/submit")
async def submit_tender(tender_id: int, request: Request, db: Session = Depends(get_db)):
    tender = db.query(Tender).get(tender_id)
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    user = _get_or_create_demo_user(db)

    form = await request.form()
    bid_amount = float(form.get("bid_amount", 0))

    submission = Submission(
        tender_id=tender.id,
        user_id=user.id,
        status=SubmissionStatus.SUBMITTED,
        bid_amount=bid_amount,
        submission_date=datetime.utcnow(),
    )
    db.add(submission)
    db.commit()

    return RedirectResponse(url=f"/tenders/{tender_id}", status_code=303)


# ── Aggregation ─────────────────────────────────────────────────────────
@router.post("/tenders/aggregate")
async def aggregate_tenders(db: Session = Depends(get_db)):
    aggregator = TenderAggregator(db)
    results = await aggregator.aggregate_all()
    await aggregator.close()
    return RedirectResponse(url="/tenders", status_code=303)


# ── Competitors ─────────────────────────────────────────────────────────
@router.get("/competitors", response_class=HTMLResponse)
async def competitors_list(request: Request, db: Session = Depends(get_db)):
    competitors = db.query(Competitor).order_by(Competitor.name).all()
    analyzer = CompetitorAnalyzer(db)
    market = analyzer.get_market_insight()

    return templates.TemplateResponse("competitors.html", {
        "request": request,
        "competitors": competitors,
        "market": market,
    })


@router.get("/competitors/{competitor_id}", response_class=HTMLResponse)
async def competitor_detail(competitor_id: int, request: Request, db: Session = Depends(get_db)):
    analyzer = CompetitorAnalyzer(db)
    insight = analyzer.get_competitor_insight(competitor_id)
    if not insight:
        raise HTTPException(status_code=404, detail="Competitor not found")

    competitor = db.query(Competitor).get(competitor_id)
    bids = (
        db.query(CompetitorBid)
        .filter(CompetitorBid.competitor_id == competitor_id)
        .order_by(CompetitorBid.bid_date.desc())
        .all()
    )

    return templates.TemplateResponse("competitor_detail.html", {
        "request": request,
        "competitor": competitor,
        "insight": insight,
        "bids": bids,
    })


# ── Performance ─────────────────────────────────────────────────────────
@router.get("/performance", response_class=HTMLResponse)
async def performance(request: Request, db: Session = Depends(get_db)):
    user = _get_or_create_demo_user(db)
    tracker = PerformanceTracker(db)
    metrics = tracker.get_metrics(user.id)

    return templates.TemplateResponse("performance.html", {
        "request": request,
        "metrics": metrics,
    })


# ── Alerts ──────────────────────────────────────────────────────────────
@router.get("/alerts", response_class=HTMLResponse)
async def alerts(request: Request, db: Session = Depends(get_db)):
    svc = ReminderService(db)
    svc.run_all_checks()
    all_alerts = svc.get_all_alerts()

    return templates.TemplateResponse("alerts.html", {
        "request": request,
        "alerts": all_alerts,
    })


@router.post("/alerts/{reminder_id}/dismiss")
async def dismiss_alert(reminder_id: int, db: Session = Depends(get_db)):
    svc = ReminderService(db)
    svc.dismiss_reminder(reminder_id)
    return RedirectResponse(url="/alerts", status_code=303)


# ── API Endpoints (JSON) ───────────────────────────────────────────────
@router.get("/api/tenders")
async def api_tenders(
    db: Session = Depends(get_db),
    source: str | None = None,
    status: str | None = None,
    limit: int = Query(50, le=200),
):
    query = db.query(Tender)
    if source:
        query = query.filter(Tender.source == source)
    if status:
        query = query.filter(Tender.status == status)
    tenders = query.order_by(Tender.submission_deadline.asc()).limit(limit).all()
    return [{
        "id": t.id,
        "tender_id": t.tender_id,
        "title": t.title,
        "organization": t.organization,
        "category": t.category,
        "estimated_value": t.estimated_value,
        "currency": t.currency,
        "submission_deadline": t.submission_deadline.isoformat() if t.submission_deadline else None,
        "status": t.status.value if t.status else None,
        "source": t.source.value if t.source else None,
        "country": t.country,
        "ai_eligibility_score": t.ai_eligibility_score,
        "ai_recommended_l1_low": t.ai_recommended_l1_low,
        "ai_recommended_l1_high": t.ai_recommended_l1_high,
    } for t in tenders]


@router.get("/api/tenders/{tender_id}/l1-prediction")
async def api_l1_prediction(tender_id: int, db: Session = Depends(get_db)):
    tender = db.query(Tender).get(tender_id)
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    predictor = L1Predictor(db)
    prediction = predictor.predict(tender)
    return {
        "estimated_low": prediction.estimated_low,
        "estimated_high": prediction.estimated_high,
        "recommended_bid": prediction.recommended_bid,
        "confidence": prediction.confidence,
        "data_points": prediction.data_points,
        "trend_direction": prediction.trend_direction,
        "analysis": prediction.analysis,
    }


@router.get("/api/dashboard")
async def api_dashboard(db: Session = Depends(get_db)):
    user = _get_or_create_demo_user(db)
    tracker = PerformanceTracker(db)
    return tracker.get_dashboard_summary(user.id)
