# AI Tender Management System

AI-powered Tender Management Software that aggregates Indian and overseas tenders, provides eligibility analysis, competitor insights, and L1 quote predictions.

## Features

### Core Features
- **Tender Aggregation** - Auto-fetches tenders from GeM, CPPP, IREPS (India) + TED Europa, UNGM, World Bank, ADB (International)
- **AI Eligibility Reports** - Analyzes your company profile against tender requirements with detailed scoring
- **Competitor Analysis** - Track competitor bid history, win rates, and behavioral trends
- **L1 Quote Prediction** - Statistical trend analysis to recommend optimal bid ranges
- **Auto Document Preparation** - Generate cover letters, technical responses; sign & stamp PDFs
- **Performance Tracking** - Dashboard analytics for submitted/rejected/awarded tenders

### Smart Alerts
- 1-day tender closing reminder
- Pre-bid meeting alerts
- Missed tender notification to admin
- Auto-disqualified tender detection

### Upcoming
- BOQ item extraction from tender documents
- Enhanced AI predictions with ML models

## Tech Stack

- **Backend**: Python 3.11+, FastAPI, SQLAlchemy, SQLite
- **Frontend**: Jinja2 Templates, Vanilla CSS/JS
- **AI/ML**: NumPy, scikit-learn (for trend analysis)
- **Documents**: ReportLab, PyPDF2 (PDF signing/stamping)

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Run the application
python main.py
# or
uvicorn main:app --reload

# Open http://localhost:8000
```

## Project Structure

```
app/
  api/routes.py          - API & page routes
  models/                - SQLAlchemy models (Tender, User, Competitor, etc.)
  services/
    tender_aggregator.py - Multi-portal tender fetching
    eligibility_analyzer.py - AI eligibility scoring
    competitor_analyzer.py  - Competitor insights
    l1_predictor.py      - L1 quote range prediction
    document_processor.py - Auto-sign, stamp, generate docs
    reminder_service.py  - Deadline & meeting alerts
    performance_tracker.py - Analytics dashboard
  templates/             - Jinja2 HTML templates
  static/                - CSS, JS assets
config/settings.py       - App configuration
tests/                   - Test suite
```

## API Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /` | Dashboard |
| `GET /tenders` | Browse all tenders with filters |
| `GET /tenders/{id}` | Tender detail with AI analysis |
| `POST /tenders/aggregate` | Fetch new tenders from all portals |
| `POST /tenders/{id}/analyze` | Run AI eligibility + L1 analysis |
| `POST /tenders/{id}/prepare-docs` | Auto-generate submission documents |
| `POST /tenders/{id}/submit` | Submit a bid |
| `GET /competitors` | Competitor overview & market insights |
| `GET /performance` | Performance analytics |
| `GET /alerts` | View all alerts & reminders |
| `GET /api/tenders` | JSON API for tenders |
| `GET /api/tenders/{id}/l1-prediction` | JSON L1 prediction |

## Running Tests

```bash
pip install pytest
pytest tests/ -v
```
