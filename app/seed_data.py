"""Seed database with sample tenders, competitors, and bids for demo purposes."""

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.competitor import Competitor, CompetitorBid
from app.models.tender import Tender, TenderSource, TenderStatus


def seed_database(db: Session):
    """Populate database with realistic sample data."""
    if db.query(Tender).count() > 0:
        return  # Already seeded

    now = datetime.utcnow()

    # ── Indian Tenders ──────────────────────────────────────────────────
    tenders = [
        Tender(
            tender_id="GEM/2026/B/4521890",
            title="Supply of IT Hardware and Networking Equipment",
            description="Supply, installation, and commissioning of desktops, laptops, switches, and networking equipment for government offices across Maharashtra.",
            organization="Ministry of Electronics and IT",
            department="NIC Maharashtra",
            category="IT Services",
            sub_category="Hardware Supply",
            country="India", state="Maharashtra", city="Mumbai",
            estimated_value=45000000, currency="INR",
            emd_amount=900000, tender_fee=5000, bg_percentage=5.0,
            published_date=now - timedelta(days=5),
            submission_deadline=now + timedelta(days=10),
            pre_bid_meeting_date=now + timedelta(days=3),
            status=TenderStatus.OPEN, source=TenderSource.GEM,
            eligibility_criteria="Minimum 3 years in IT hardware supply",
            minimum_turnover=20000000, minimum_experience_years=3,
            required_certifications='["ISO 9001", "OEM Authorization"]',
            required_documents="EMD, Company Registration, GST Certificate, PAN, ITR (3 years), Work Orders",
        ),
        Tender(
            tender_id="CPPP/2026/EOI/78432",
            title="Construction of Smart City Infrastructure - Phase II",
            description="Development of smart street lighting, IoT sensors, and command center for Pune Smart City project.",
            organization="Pune Municipal Corporation",
            department="Smart City Division",
            category="Construction",
            sub_category="Smart Infrastructure",
            country="India", state="Maharashtra", city="Pune",
            estimated_value=250000000, currency="INR",
            emd_amount=5000000, tender_fee=25000, bg_percentage=10.0,
            published_date=now - timedelta(days=10),
            submission_deadline=now + timedelta(days=25),
            pre_bid_meeting_date=now + timedelta(days=8),
            status=TenderStatus.OPEN, source=TenderSource.CPPP,
            minimum_turnover=100000000, minimum_experience_years=7,
            required_certifications='["ISO 9001", "ISO 14001", "OHSAS 18001"]',
        ),
        Tender(
            tender_id="IREPS/WR/2026/STORES/4521",
            title="Supply of Railway Signalling Components",
            description="Manufacturing and supply of electronic interlocking systems and axle counter components.",
            organization="Indian Railways",
            department="Western Railway - Signal & Telecom",
            category="Supply",
            sub_category="Railway Signalling",
            country="India", state="Gujarat", city="Ahmedabad",
            estimated_value=35000000, currency="INR",
            emd_amount=700000, tender_fee=10000, bg_percentage=5.0,
            published_date=now - timedelta(days=3),
            submission_deadline=now + timedelta(days=18),
            status=TenderStatus.OPEN, source=TenderSource.IREPS,
            minimum_turnover=15000000, minimum_experience_years=5,
            required_certifications='["RDSO Approval", "ISO 9001"]',
        ),
        Tender(
            tender_id="GEM/2026/S/6789012",
            title="Annual Maintenance Contract for Data Center",
            description="Comprehensive AMC for servers, storage, and network equipment at NIC Data Center Delhi.",
            organization="National Informatics Centre",
            department="Data Center Operations",
            category="IT Services",
            sub_category="AMC Services",
            country="India", state="Delhi", city="New Delhi",
            estimated_value=18000000, currency="INR",
            emd_amount=360000, tender_fee=2000,
            published_date=now - timedelta(days=8),
            submission_deadline=now + timedelta(days=5),
            status=TenderStatus.CLOSING_SOON, source=TenderSource.GEM,
            minimum_turnover=10000000, minimum_experience_years=3,
        ),
        Tender(
            tender_id="STATE/KA/2026/PWD/1234",
            title="Road Widening and Flyover Construction - Bangalore Outer Ring Road",
            description="Widening of 12km stretch and construction of 2 flyovers on Bangalore ORR.",
            organization="Karnataka PWD",
            department="National Highways Division",
            category="Construction",
            sub_category="Roads & Bridges",
            country="India", state="Karnataka", city="Bangalore",
            estimated_value=850000000, currency="INR",
            emd_amount=17000000, tender_fee=50000, bg_percentage=10.0,
            published_date=now - timedelta(days=15),
            submission_deadline=now + timedelta(days=30),
            status=TenderStatus.OPEN, source=TenderSource.STATE_PORTAL,
            minimum_turnover=400000000, minimum_experience_years=10,
            required_certifications='["ISO 9001", "ISO 14001"]',
        ),
        Tender(
            tender_id="GEM/2026/B/9988776",
            title="Cloud Hosting Services for e-Governance Portal",
            description="Provide cloud infrastructure (IaaS) for hosting state e-governance applications.",
            organization="Ministry of Electronics and IT",
            department="e-Governance Division",
            category="IT Services",
            sub_category="Cloud Services",
            country="India", state="Delhi", city="New Delhi",
            estimated_value=75000000, currency="INR",
            emd_amount=1500000, tender_fee=10000,
            published_date=now - timedelta(days=2),
            submission_deadline=now + timedelta(days=20),
            status=TenderStatus.OPEN, source=TenderSource.GEM,
            minimum_turnover=30000000, minimum_experience_years=4,
            required_certifications='["ISO 27001", "SOC 2"]',
        ),
        # Closed / past tenders for performance tracking
        Tender(
            tender_id="GEM/2025/B/1111111",
            title="Cybersecurity Audit Services",
            organization="RBI", category="IT Services",
            estimated_value=12000000, currency="INR",
            submission_deadline=now - timedelta(days=30),
            status=TenderStatus.AWARDED, source=TenderSource.GEM,
            country="India", state="Maharashtra",
        ),
        Tender(
            tender_id="CPPP/2025/EOI/22222",
            title="Solar Panel Installation - Government Buildings",
            organization="MNRE", category="Supply",
            estimated_value=65000000, currency="INR",
            submission_deadline=now - timedelta(days=45),
            status=TenderStatus.CLOSED, source=TenderSource.CPPP,
            country="India", state="Rajasthan",
        ),
    ]

    # ── International Tenders ───────────────────────────────────────────
    intl_tenders = [
        Tender(
            tender_id="TED/2026/S-089432",
            title="IT System Integration for EU Digital Identity Framework",
            description="Development and integration of digital identity verification systems across EU member states.",
            organization="European Commission",
            category="IT Services",
            country="Belgium", is_international=True,
            estimated_value=5000000, currency="EUR",
            submission_deadline=now + timedelta(days=35),
            status=TenderStatus.OPEN, source=TenderSource.TED_EUROPA,
        ),
        Tender(
            tender_id="UNGM/2026/RFP/45678",
            title="Medical Equipment Supply for WHO Field Offices",
            description="Procurement of diagnostic equipment and medical supplies for 15 WHO field offices in Africa.",
            organization="World Health Organization",
            category="Supply", sub_category="Medical Equipment",
            country="Switzerland", is_international=True,
            estimated_value=3200000, currency="USD",
            submission_deadline=now + timedelta(days=28),
            status=TenderStatus.OPEN, source=TenderSource.UNGM,
        ),
        Tender(
            tender_id="WB/2026/IDA/78901",
            title="Rural Electrification Project - Bangladesh",
            description="Grid extension and solar mini-grid installation in 500 villages.",
            organization="World Bank",
            category="Construction", sub_category="Power & Energy",
            country="Bangladesh", is_international=True,
            estimated_value=25000000, currency="USD",
            submission_deadline=now + timedelta(days=40),
            status=TenderStatus.OPEN, source=TenderSource.WORLD_BANK,
            minimum_experience_years=8,
        ),
        Tender(
            tender_id="ADB/2026/PROC/34567",
            title="Water Supply System Rehabilitation - Sri Lanka",
            description="Rehabilitation of water treatment plants and distribution networks in Colombo district.",
            organization="Asian Development Bank",
            category="Construction", sub_category="Water & Sanitation",
            country="Sri Lanka", is_international=True,
            estimated_value=18000000, currency="USD",
            submission_deadline=now + timedelta(days=32),
            status=TenderStatus.OPEN, source=TenderSource.ADB,
        ),
    ]

    all_tenders = tenders + intl_tenders
    db.add_all(all_tenders)
    db.commit()

    # ── Competitors ─────────────────────────────────────────────────────
    competitors = [
        Competitor(name="Infosys Ltd", category="IT Services", total_bids=45, total_wins=18, win_rate=40.0, avg_bid_amount=38000000),
        Competitor(name="TCS", category="IT Services", total_bids=52, total_wins=22, win_rate=42.3, avg_bid_amount=42000000),
        Competitor(name="HCL Technologies", category="IT Services", total_bids=38, total_wins=12, win_rate=31.6, avg_bid_amount=35000000),
        Competitor(name="L&T Construction", category="Construction", total_bids=30, total_wins=15, win_rate=50.0, avg_bid_amount=750000000),
        Competitor(name="Tata Projects", category="Construction", total_bids=28, total_wins=10, win_rate=35.7, avg_bid_amount=500000000),
        Competitor(name="Siemens India", category="Supply", total_bids=20, total_wins=9, win_rate=45.0, avg_bid_amount=30000000),
        Competitor(name="ABB India", category="Supply", total_bids=22, total_wins=8, win_rate=36.4, avg_bid_amount=28000000),
        Competitor(name="Wipro Ltd", category="IT Services", total_bids=40, total_wins=14, win_rate=35.0, avg_bid_amount=36000000),
    ]
    db.add_all(competitors)
    db.commit()

    # ── Competitor Bids (historical) ────────────────────────────────────
    bids_data = [
        (1, 1, 43000000, False, 3), (2, 1, 41500000, False, 2), (3, 1, 40000000, True, 1),
        (1, 4, 17500000, False, 2), (8, 4, 16800000, True, 1),
        (4, 2, 245000000, True, 1), (5, 2, 252000000, False, 2),
        (6, 3, 33000000, True, 1), (7, 3, 34500000, False, 2),
        (1, 6, 72000000, False, 2), (2, 6, 70000000, True, 1), (8, 6, 73000000, False, 3),
    ]
    for comp_id, tender_idx, amount, is_winner, rank in bids_data:
        bid = CompetitorBid(
            competitor_id=comp_id,
            tender_id=tender_idx,
            bid_amount=amount,
            is_winner=is_winner,
            rank=rank,
            bid_date=now - timedelta(days=rank * 2),
        )
        db.add(bid)

    db.commit()
    print(f"Seeded {len(all_tenders)} tenders, {len(competitors)} competitors, {len(bids_data)} bids")
