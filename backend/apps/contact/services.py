import logging
from django.core.mail import send_mail
from django.conf import settings
from .models import ContactMessage

logger = logging.getLogger(__name__)


class ContactRepository:
    @staticmethod
    def create_message(name, email, subject, message, sender=None):
        """`sender` is the signed-in visitor (interactions.identity.Actor) or None for a guest."""
        return ContactMessage.objects.create(
            name=name,
            email=email,
            subject=subject,
            message=message,
            telegram=sender.telegram if sender else None,
            account=sender.account if sender else None,
        )


class ContactService:
    def __init__(self, repository: ContactRepository):
        self.repository = repository

    def send_contact_message(self, name, email, subject, message, sender=None):
        """
        1. Save message to DB (linked to `sender`, the signed-in visitor, when there is one)
        2. Send notification to site owner

        Nothing is mailed to the address the visitor typed (owner, 2026-12-07): the old "Thanks for reaching out,
        {name}" reply let bots put a link in the name and a stranger's address in the e-mail field, so this server
        mailed their spam to 13 strangers (2026-12-03/06) from the IP that also sends UzExam's sign-up codes.
        """
        msg = self.repository.create_message(name, email, subject, message, sender=sender)
        self._send_notification_email(name, email, subject, message)
        return msg

    @staticmethod
    def _send_notification_email(name, email, subject, message):
        """Notify the site owner about the new contact message."""
        try:
            from core.services import SiteSettingsService
            site = SiteSettingsService.get()
            owner_email = site.email

            if not owner_email:
                return

            send_mail(
                # A header cannot hold a line break; a multi-line subject used to fail the whole notification.
                subject=f"[Contact Form] {' '.join(subject.split())[:150]}",
                message=(
                    f"New contact form submission:\n\n"
                    f"Name: {name}\n"
                    f"Email: {email}\n"
                    f"Subject: {subject}\n\n"
                    f"Message:\n{message}"
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[owner_email],
                fail_silently=True,
            )
        except Exception as exc:
            logger.warning("Failed to send notification email: %s", exc)
