"""AI-powered eligibility analysis and report generation."""

import json
import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models.tender import Tender
from app.models.user import User

logger = logging.getLogger(__name__)


@dataclass
class EligibilityResult:
    score: float  # 0-100
    is_eligible: bool
    report: str
    disqualification_reasons: list[str]
    matching_criteria: list[str]
    missing_criteria: list[str]


class EligibilityAnalyzer:
    """Analyzes user eligibility against tender requirements using rule-based AI."""

    WEIGHT_TURNOVER = 25
    WEIGHT_EXPERIENCE = 25
    WEIGHT_CERTIFICATIONS = 20
    WEIGHT_CATEGORY = 20
    WEIGHT_LOCATION = 10

    def __init__(self, db: Session):
        self.db = db

    def analyze(self, tender: Tender, user: User) -> EligibilityResult:
        """Generate eligibility score and report for a tender-user pair."""
        score = 0.0
        matching = []
        missing = []
        disqualified = []

        # 1. Turnover check
        turnover_score = self._check_turnover(tender, user, matching, missing, disqualified)
        score += turnover_score

        # 2. Experience check
        experience_score = self._check_experience(tender, user, matching, missing, disqualified)
        score += experience_score

        # 3. Certifications check
        cert_score = self._check_certifications(tender, user, matching, missing, disqualified)
        score += cert_score

        # 4. Category match
        category_score = self._check_category(tender, user, matching, missing)
        score += category_score

        # 5. Location preference
        location_score = self._check_location(tender, user, matching, missing)
        score += location_score

        is_eligible = len(disqualified) == 0 and score >= 40
        report = self._generate_report(tender, user, score, matching, missing, disqualified)

        return EligibilityResult(
            score=round(score, 1),
            is_eligible=is_eligible,
            report=report,
            disqualification_reasons=disqualified,
            matching_criteria=matching,
            missing_criteria=missing,
        )

    def analyze_and_save(self, tender: Tender, user: User) -> EligibilityResult:
        """Analyze eligibility and save results to tender."""
        result = self.analyze(tender, user)
        tender.ai_eligibility_score = result.score
        tender.ai_eligibility_report = result.report
        tender.ai_is_disqualified = not result.is_eligible
        if result.disqualification_reasons:
            tender.ai_disqualification_reason = "; ".join(result.disqualification_reasons)
        self.db.commit()
        return result

    def batch_analyze(self, user: User, tenders: list[Tender]) -> list[EligibilityResult]:
        """Analyze eligibility for multiple tenders."""
        results = []
        for tender in tenders:
            result = self.analyze_and_save(tender, user)
            results.append(result)
        return results

    def detect_auto_disqualified(self, user: User) -> list[Tender]:
        """Find tenders where user is automatically disqualified."""
        tenders = self.db.query(Tender).filter(
            Tender.ai_is_disqualified.is_(True)
        ).all()
        return tenders

    def _check_turnover(self, tender, user, matching, missing, disqualified) -> float:
        if not tender.minimum_turnover:
            matching.append("No minimum turnover requirement")
            return self.WEIGHT_TURNOVER
        if not user.annual_turnover:
            missing.append(f"Turnover info missing (required: {tender.minimum_turnover:,.0f})")
            return 0
        if user.annual_turnover >= tender.minimum_turnover:
            ratio = min(user.annual_turnover / tender.minimum_turnover, 2.0)
            matching.append(
                f"Turnover {user.annual_turnover:,.0f} meets requirement of {tender.minimum_turnover:,.0f}"
            )
            return self.WEIGHT_TURNOVER * (ratio / 2.0)
        else:
            disqualified.append(
                f"Turnover {user.annual_turnover:,.0f} below minimum {tender.minimum_turnover:,.0f}"
            )
            return 0

    def _check_experience(self, tender, user, matching, missing, disqualified) -> float:
        if not tender.minimum_experience_years:
            matching.append("No minimum experience requirement")
            return self.WEIGHT_EXPERIENCE
        if not user.years_of_experience:
            missing.append(f"Experience info missing (required: {tender.minimum_experience_years} years)")
            return 0
        if user.years_of_experience >= tender.minimum_experience_years:
            matching.append(
                f"{user.years_of_experience} years experience meets {tender.minimum_experience_years} year requirement"
            )
            return self.WEIGHT_EXPERIENCE
        else:
            shortfall = tender.minimum_experience_years - user.years_of_experience
            if shortfall <= 2:
                missing.append(f"Experience slightly below requirement ({shortfall} years short)")
                return self.WEIGHT_EXPERIENCE * 0.5
            disqualified.append(
                f"Experience {user.years_of_experience} years below minimum {tender.minimum_experience_years} years"
            )
            return 0

    def _check_certifications(self, tender, user, matching, missing, disqualified) -> float:
        if not tender.required_certifications:
            matching.append("No specific certifications required")
            return self.WEIGHT_CERTIFICATIONS
        try:
            required = json.loads(tender.required_certifications)
        except (json.JSONDecodeError, TypeError):
            required = [c.strip() for c in tender.required_certifications.split(",")]
        try:
            user_certs = json.loads(user.certifications) if user.certifications else []
        except (json.JSONDecodeError, TypeError):
            user_certs = [c.strip() for c in (user.certifications or "").split(",")]

        if not required:
            return self.WEIGHT_CERTIFICATIONS

        user_certs_lower = [c.lower() for c in user_certs]
        matched = 0
        for req in required:
            if any(req.lower() in uc for uc in user_certs_lower):
                matched += 1
                matching.append(f"Has required certification: {req}")
            else:
                missing.append(f"Missing certification: {req}")

        ratio = matched / len(required) if required else 1
        if ratio < 0.5:
            disqualified.append(f"Missing {len(required) - matched}/{len(required)} required certifications")
        return self.WEIGHT_CERTIFICATIONS * ratio

    def _check_category(self, tender, user, matching, missing) -> float:
        if not tender.category:
            return self.WEIGHT_CATEGORY * 0.5
        try:
            user_categories = json.loads(user.categories_of_interest) if user.categories_of_interest else []
        except (json.JSONDecodeError, TypeError):
            user_categories = [c.strip() for c in (user.categories_of_interest or "").split(",")]

        if not user_categories:
            missing.append("No categories of interest set in profile")
            return self.WEIGHT_CATEGORY * 0.3

        tender_cat_lower = tender.category.lower()
        for cat in user_categories:
            if cat.lower() in tender_cat_lower or tender_cat_lower in cat.lower():
                matching.append(f"Category match: {tender.category}")
                return self.WEIGHT_CATEGORY
        missing.append(f"Tender category '{tender.category}' not in your interests")
        return self.WEIGHT_CATEGORY * 0.2

    def _check_location(self, tender, user, matching, missing) -> float:
        if tender.is_international:
            if user.include_international:
                matching.append(f"International tender from {tender.country} - included in preferences")
                return self.WEIGHT_LOCATION
            missing.append("International tender - not in your preferences")
            return self.WEIGHT_LOCATION * 0.3

        try:
            preferred = json.loads(user.preferred_states) if user.preferred_states else []
        except (json.JSONDecodeError, TypeError):
            preferred = [s.strip() for s in (user.preferred_states or "").split(",")]

        if not preferred:
            return self.WEIGHT_LOCATION * 0.7

        if tender.state and tender.state.lower() in [s.lower() for s in preferred]:
            matching.append(f"Location match: {tender.state}")
            return self.WEIGHT_LOCATION
        if tender.state:
            missing.append(f"Tender in {tender.state} - not in preferred states")
        return self.WEIGHT_LOCATION * 0.4

    def _generate_report(self, tender, user, score, matching, missing, disqualified) -> str:
        """Generate a human-readable eligibility report."""
        lines = [
            f"ELIGIBILITY REPORT",
            f"{'=' * 50}",
            f"Tender: {tender.title}",
            f"Company: {user.company_name}",
            f"Overall Score: {score:.1f}/100",
            f"Status: {'ELIGIBLE' if not disqualified and score >= 40 else 'NOT ELIGIBLE'}",
            "",
        ]

        if disqualified:
            lines.append("DISQUALIFICATION REASONS:")
            for reason in disqualified:
                lines.append(f"  [X] {reason}")
            lines.append("")

        if matching:
            lines.append("MATCHING CRITERIA:")
            for match in matching:
                lines.append(f"  [+] {match}")
            lines.append("")

        if missing:
            lines.append("GAPS / MISSING:")
            for gap in missing:
                lines.append(f"  [-] {gap}")
            lines.append("")

        if score >= 70:
            lines.append("RECOMMENDATION: Strong candidate - proceed with application.")
        elif score >= 40:
            lines.append("RECOMMENDATION: Moderate fit - review gaps before applying.")
        else:
            lines.append("RECOMMENDATION: Low fit - consider skipping this tender.")

        return "\n".join(lines)
