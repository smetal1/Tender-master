"""Deadline reminders, missed tender alerts, and pre-bid meeting notifications."""

import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.reminder import Reminder, ReminderType
from app.models.tender import Tender, TenderStatus

logger = logging.getLogger(__name__)


class ReminderService:
    """Manages smart deadline reminders and alerts."""

    def __init__(self, db: Session):
        self.db = db

    def generate_deadline_reminders(self) -> int:
        """Create 1-day-before-closing reminders for open tenders."""
        tomorrow = datetime.utcnow() + timedelta(days=1)
        today = datetime.utcnow()

        closing_soon = (
            self.db.query(Tender)
            .filter(
                Tender.status == TenderStatus.OPEN,
                Tender.submission_deadline >= today,
                Tender.submission_deadline <= tomorrow + timedelta(hours=12),
            )
            .all()
        )

        created = 0
        for tender in closing_soon:
            existing = (
                self.db.query(Reminder)
                .filter(
                    Reminder.tender_id == tender.id,
                    Reminder.reminder_type == ReminderType.DEADLINE_1DAY,
                )
                .first()
            )
            if not existing:
                reminder = Reminder(
                    tender_id=tender.id,
                    reminder_type=ReminderType.DEADLINE_1DAY,
                    message=(
                        f"URGENT: Tender '{tender.title}' (ID: {tender.tender_id}) "
                        f"closes on {tender.submission_deadline.strftime('%d-%m-%Y %H:%M')}. "
                        f"Less than 24 hours remaining!"
                    ),
                    remind_at=tender.submission_deadline - timedelta(days=1),
                )
                self.db.add(reminder)
                created += 1
                tender.status = TenderStatus.CLOSING_SOON

        self.db.commit()
        return created

    def generate_prebid_alerts(self) -> int:
        """Create alerts for upcoming pre-bid meetings."""
        upcoming = datetime.utcnow() + timedelta(days=2)
        now = datetime.utcnow()

        tenders_with_meetings = (
            self.db.query(Tender)
            .filter(
                Tender.pre_bid_meeting_date.isnot(None),
                Tender.pre_bid_meeting_date >= now,
                Tender.pre_bid_meeting_date <= upcoming,
            )
            .all()
        )

        created = 0
        for tender in tenders_with_meetings:
            existing = (
                self.db.query(Reminder)
                .filter(
                    Reminder.tender_id == tender.id,
                    Reminder.reminder_type == ReminderType.PRE_BID_MEETING,
                )
                .first()
            )
            if not existing:
                reminder = Reminder(
                    tender_id=tender.id,
                    reminder_type=ReminderType.PRE_BID_MEETING,
                    message=(
                        f"Pre-bid meeting for '{tender.title}' scheduled on "
                        f"{tender.pre_bid_meeting_date.strftime('%d-%m-%Y %H:%M')}. "
                        f"Prepare your queries and attend."
                    ),
                    remind_at=tender.pre_bid_meeting_date - timedelta(days=1),
                )
                self.db.add(reminder)
                created += 1

        self.db.commit()
        return created

    def detect_missed_tenders(self) -> int:
        """Alert admin about tenders that closed without submission."""
        now = datetime.utcnow()

        missed = (
            self.db.query(Tender)
            .filter(
                Tender.status == TenderStatus.OPEN,
                Tender.submission_deadline < now,
                Tender.is_bookmarked.is_(True),
            )
            .all()
        )

        created = 0
        for tender in missed:
            existing = (
                self.db.query(Reminder)
                .filter(
                    Reminder.tender_id == tender.id,
                    Reminder.reminder_type == ReminderType.MISSED_TENDER,
                )
                .first()
            )
            if not existing:
                reminder = Reminder(
                    tender_id=tender.id,
                    reminder_type=ReminderType.MISSED_TENDER,
                    message=(
                        f"MISSED: Bookmarked tender '{tender.title}' (ID: {tender.tender_id}) "
                        f"closed on {tender.submission_deadline.strftime('%d-%m-%Y %H:%M')} "
                        f"without a submission."
                    ),
                    remind_at=now,
                    is_sent=True,
                )
                self.db.add(reminder)
                tender.status = TenderStatus.CLOSED
                created += 1

        self.db.commit()
        return created

    def get_active_reminders(self) -> list[Reminder]:
        """Get all unsent, undismissed reminders that are due."""
        now = datetime.utcnow()
        return (
            self.db.query(Reminder)
            .filter(
                Reminder.is_sent.is_(False),
                Reminder.is_dismissed.is_(False),
                Reminder.remind_at <= now,
            )
            .order_by(Reminder.remind_at.desc())
            .all()
        )

    def get_all_alerts(self) -> list[Reminder]:
        """Get all recent reminders for display."""
        return (
            self.db.query(Reminder)
            .filter(Reminder.is_dismissed.is_(False))
            .order_by(Reminder.created_at.desc())
            .limit(50)
            .all()
        )

    def dismiss_reminder(self, reminder_id: int) -> bool:
        reminder = self.db.query(Reminder).get(reminder_id)
        if reminder:
            reminder.is_dismissed = True
            self.db.commit()
            return True
        return False

    def run_all_checks(self) -> dict:
        """Run all reminder/alert generation routines."""
        return {
            "deadline_reminders": self.generate_deadline_reminders(),
            "prebid_alerts": self.generate_prebid_alerts(),
            "missed_tenders": self.detect_missed_tenders(),
        }
