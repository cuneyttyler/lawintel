from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import Notification

from .models import Deadline, DeadlineReminder

# Used for a deadline that has no offsets of its own.
DEFAULT_REMINDER_OFFSETS = [7, 1]


def _phrase(days: int) -> str:
    if days == 0:
        return 'bugün'
    if days == 1:
        return 'yarın'
    return f'{days} gün sonra'


@shared_task
def send_deadline_reminders() -> int:
    """Scheduled every morning: for each pending deadline that is exactly
    one of its reminder offsets away (or due today), tell its owner — a
    notification in the app and an e-mail. Each (deadline, offset) is sent
    once: a row in DeadlineReminder is written first, so a re-run the same
    day, or two workers at once, cannot send it twice.

    This is a convenience, not a system of record (product.md §8.3). A day
    on which the job does not run is a reminder that is never sent."""
    today = timezone.localdate()
    sent = 0
    upcoming = Deadline.objects.filter(
        status=Deadline.Status.PENDING, due_date__gte=today,
    ).select_related('owner', 'matter')
    for deadline in upcoming:
        days = (deadline.due_date - today).days
        offsets = {int(o) for o in (deadline.reminder_offsets or DEFAULT_REMINDER_OFFSETS) if str(o).isdigit()} | {0}
        if days not in offsets:
            continue
        try:
            with transaction.atomic():
                DeadlineReminder.objects.create(deadline=deadline, offset_days=days)
        except IntegrityError:
            continue   # already sent

        when = _phrase(days)
        title = f'Süre hatırlatması: {deadline.title} — {when}'
        matter = f'\nDosya: {deadline.matter.title}' if deadline.matter else ''
        Notification.objects.create(
            owner=deadline.owner, kind=Notification.Kind.DEADLINE, title=title[:255],
            body=f'Son gün: {deadline.due_date:%d.%m.%Y}{matter}', link='/gorevler',
        )
        if deadline.owner.email:
            send_mail(
                subject=title,
                message=(
                    f'{deadline.title}\nSon gün: {deadline.due_date:%d.%m.%Y} ({when}){matter}\n\n'
                    f'{settings.FRONTEND_URL}/gorevler\n\n'
                    'Bu bir hatırlatmadır. Kural bazlı hesaplanan süreler yaygın varsayılanlara dayanır; kesin süre '
                    'için ilgili mevzuatı ve istisnaları doğrulayın.'
                ),
                from_email=settings.DEFAULT_FROM_EMAIL, recipient_list=[deadline.owner.email], fail_silently=True,
            )
        sent += 1
    return sent
