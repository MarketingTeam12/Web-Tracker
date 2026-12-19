import logging
import threading
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone
from .models import EmailDeliveryLog, Lead

logger = logging.getLogger(__name__)


def send_lead_email_async(lead_id: int):
    thread = threading.Thread(target=_deliver_lead_email, args=(lead_id,), daemon=True)
    thread.start()


def _deliver_lead_email(lead_id: int):
    try:
        lead = Lead.objects.select_related('website').get(pk=lead_id)
    except Lead.DoesNotExist:
        return

    recipient = getattr(settings, 'LEAD_NOTIFICATION_EMAIL', 'sales@honeytranslations.com')
    if not recipient:
        return

    # Prevent duplicate email for the same lead
    if EmailDeliveryLog.objects.filter(lead=lead, status='Sent').exists():
        return

    subject = f'New Website Lead – {lead.website.domain}'
    body = (
        f'Website Name: {lead.website.name}\n'
        f'Domain: {lead.website.domain}\n'
        f'Lead ID: #{lead.id}\n'
        f'Form Type: {lead.form_type}\n'
        f'Visitor Name: {lead.name or "Not provided"}\n'
        f'Visitor Email: {lead.email or "Not provided"}\n'
        f'Visitor Phone: {lead.phone or "Not provided"}\n'
        f'Landing Page: {lead.landing_page}\n'
        f'Source / Medium: {lead.source} / {lead.medium}\n'
        f'Submitted At: {lead.created_at.strftime("%Y-%m-%d %H:%M:%S %Z")}\n'
    )

    log, _ = EmailDeliveryLog.objects.get_or_create(
        lead=lead,
        recipient=recipient,
        defaults={'subject': subject, 'status': 'Pending'},
    )
    log.attempts += 1

    try:
        from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@websitetraker.local')
        send_mail(subject, body, from_email, [recipient], fail_silently=False)
        log.status = 'Sent'
        log.sent_at = timezone.now()
        log.error_message = ''
    except Exception as exc:
        logger.exception('Failed sending lead email for Lead #%s', lead.id)
        log.status = 'Failed'
        log.error_message = str(exc)

    log.save()
