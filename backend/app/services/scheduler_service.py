"""
Scheduled Jobs & Async Background Task Service (Phase C5/C7).

Shared by both the Arq worker (app/worker.py) and the CRON_SECRET-protected
HTTP cron endpoint (app/api/v1/endpoints/cron.py) for serverless compatibility.
"""
from datetime import date, datetime, timedelta, timezone
import logging
import uuid

from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.idempotency_record import IdempotencyRecord
from app.models.notification import Notification
from app.models.recurring_bill import RecurringBill
from app.models.statement_upload import StatementUpload
from app.models.transaction import Transaction
from app.schemas.recurring_bill import RecurringBillPostPaymentRequest
from app.services.bank_statement_duplicate_service import BankStatementDuplicateService
from app.services.bank_statement_parser_service import BankStatementParserService
from app.services.data_management_service import DataManagementService
from app.services.journal_service import JournalService
from app.services.recurring_bill_service import RecurringBillService

logger = logging.getLogger(__name__)


class SchedulerService:
    @staticmethod
    def process_statement_upload(db: Session, upload_id: uuid.UUID) -> StatementUpload:
        upload = db.query(StatementUpload).filter(StatementUpload.id == upload_id).with_for_update().first()
        if not upload:
            raise ValueError(f"StatementUpload {upload_id} not found")
        if upload.status in ("completed", "failed"):
            return upload

        upload.status = "processing"
        db.commit()

        try:
            account = db.query(Account).filter(Account.id == upload.account_id, Account.user_id == upload.user_id).first()
            if not account:
                raise ValueError("Target account no longer exists.")

            parse_result = BankStatementParserService().parse_csv(content=upload.raw_content or b"", max_rows=10000)
            dup_result = BankStatementDuplicateService.analyze_duplicates(
                db=db,
                user_id=upload.user_id,
                account_id=upload.account_id,
                rows=parse_result.normalized_rows,
            )

            txs = []
            for row, fp in dup_result.unique_rows_to_insert:
                tx_type_str = row.type.value if hasattr(row.type, "value") else str(row.type)
                txs.append(
                    Transaction(
                        id=uuid.uuid4(),
                        user_id=upload.user_id,
                        organization_id=upload.organization_id,
                        account_id=upload.account_id,
                        destination_account_id=None,
                        amount=row.amount,
                        transaction_type=tx_type_str,
                        category=row.category,
                        merchant=row.merchant,
                        description=row.description,
                        reference=row.reference,
                        source="bank_statement_csv",
                        import_fingerprint=fp,
                        transaction_date=row.transaction_date,
                    )
                )

            if txs:
                db.add_all(txs)
                db.flush()
                for tx in txs:
                    JournalService.post_for_transaction(db, tx, currency=account.currency)

            upload.status = "completed"
            upload.total_rows = parse_result.total_rows
            upload.imported_rows = len(txs)
            upload.duplicate_rows = dup_result.duplicate_count
            upload.raw_content = None
            upload.completed_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(upload)
            return upload
        except Exception as exc:
            db.rollback()
            upload = db.query(StatementUpload).filter(StatementUpload.id == upload_id).first()
            if upload:
                upload.status = "failed"
                upload.error_message = str(exc)[:1000]
                upload.raw_content = None
                upload.completed_at = datetime.now(timezone.utc)
                db.commit()
                db.refresh(upload)
            return upload

    @staticmethod
    def process_due_recurring_bills(db: Session, *, today: date | None = None) -> dict[str, int]:
        """
        Sweep active recurring bills:
        - Auto-post payments for bills with auto_post=True and next_due_date <= today.
        - Emit idempotent bill_upcoming / bill_overdue notifications.
        """
        ref_today = today or date.today()
        bills = db.query(RecurringBill).filter(RecurringBill.status == "active").all()
        auto_posted = 0
        notifications_created = 0

        for bill in bills:
            if bill.auto_post and bill.next_due_date <= ref_today:
                try:
                    RecurringBillService.post_bill_payment(
                        db,
                        user_id=bill.user_id,
                        bill_id=bill.id,
                        payload=RecurringBillPostPaymentRequest(payment_date=bill.next_due_date),
                    )
                    auto_posted += 1
                    continue
                except Exception as exc:
                    db.rollback()
                    logger.warning("Auto-post failed for bill %s: %s", bill.id, exc)

            days_until = (bill.next_due_date - ref_today).days
            notif_type = None
            title = None
            msg = None
            if days_until < 0:
                notif_type = "bill_overdue"
                title = f"Overdue Bill: {bill.name}"
                msg = f"'{bill.name}' (${bill.amount:,.2f}) was due on {bill.next_due_date.isoformat()}."
            elif 0 <= days_until <= bill.reminder_days_before:
                notif_type = "bill_upcoming"
                title = f"Upcoming Bill: {bill.name}"
                msg = f"'{bill.name}' (${bill.amount:,.2f}) is due on {bill.next_due_date.isoformat()}."

            if notif_type:
                ref_id = f"bill:{bill.id}:{notif_type}:{bill.next_due_date.isoformat()}"
                exists = (
                    db.query(Notification.id)
                    .filter(Notification.user_id == bill.user_id, Notification.reference_id == ref_id)
                    .first()
                )
                if not exists:
                    db.add(
                        Notification(
                            id=uuid.uuid4(),
                            user_id=bill.user_id,
                            organization_id=bill.organization_id,
                            title=title,
                            message=msg,
                            type=notif_type,
                            reference_id=ref_id,
                            is_read=False,
                        )
                    )
                    db.commit()
                    notifications_created += 1

        return {"auto_posted": auto_posted, "notifications_created": notifications_created}

    @staticmethod
    def cleanup_expired_idempotency(db: Session) -> int:
        now = datetime.now(timezone.utc)
        deleted = (
            db.query(IdempotencyRecord)
            .filter(IdempotencyRecord.expires_at < now)
            .delete(synchronize_session=False)
        )
        db.commit()
        return int(deleted)

    @staticmethod
    def run_all_scheduled(db: Session) -> dict[str, int]:
        bill_res = SchedulerService.process_due_recurring_bills(db)
        reconciled_deletions = DataManagementService.reconcile_pending_deletions(db)
        cleaned_idempotency = SchedulerService.cleanup_expired_idempotency(db)
        return {
            **bill_res,
            "reconciled_deletions": reconciled_deletions,
            "cleaned_idempotency": cleaned_idempotency,
        }
