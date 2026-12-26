"""Permission-scoped summaries and links for the admin home page."""
from datetime import timedelta
from urllib.parse import urlencode

from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _


def _traffic(now):
    """First visits per local calendar day, including days with no visitors."""
    from core.models import PageView

    first = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=13)
    monthly = PageView.objects.filter(created_at__range=(now - timedelta(days=30), now))
    totals = monthly.aggregate(visitors=Count('pk'), known=Count('pk', filter=~Q(source='')))
    rows = (
        monthly.filter(created_at__gte=first).order_by()
        .annotate(day=TruncDate('created_at')).values('day').annotate(n=Count('pk'))
    )
    counts = {row['day']: row['n'] for row in rows}
    peak = max(counts.values(), default=1)
    days = []
    for offset in range(14):
        date = first.date() + timedelta(days=offset)
        count = counts.get(date, 0)
        days.append({'date': date, 'count': count, 'height': round(count * 100 / peak)})

    sources = list(
        monthly.exclude(source='').values('source').annotate(count=Count('pk'))
        .order_by('-count', 'source')[:5]
    )
    for row in sources:
        row['pct'] = round(row['count'] * 100 / (totals['known'] or 1))
    return {'visitors': totals['visitors'], 'days': days, 'sources': sources, 'total': sum(counts.values())}


def dashboard_callback(request, context):
    from apptelemetry.models import AppBugReport, AppFeedback
    from blog.models import Post
    from contact.models import ContactMessage
    from core.models import Asset
    from livebridge.models import Account, LedgerEntry, Package
    from portfolio.models import Project, TeamMember

    now = timezone.localtime()
    user = request.user
    tiles, services, content, activity = [], [], [], []
    traffic = _traffic(now) if user.is_superuser else None

    def tile(label, icon, count, period, route, **filters):
        url = reverse('admin:' + route) + '?' + urlencode(filters)
        tiles.append({'label': label, 'icon': icon, 'value': count, 'period': period, 'url': url})

    since = now - timedelta(days=30)
    if traffic:
        tile(_('New visitors'), 'group', traffic['visitors'], _('Last 30 days'),
             'core_pageview_changelist', created_at__gte=since.isoformat())
    if user.has_perm('livebridge.view_account'):
        tile(_('Active accounts'), 'person_check', Account.objects.filter(is_active=True).count(),
             _('Site accounts'), 'livebridge_account_changelist', is_active__exact=1)
    if user.has_perm('livebridge.view_ledgerentry'):
        purchases = LedgerEntry.objects.filter(
            kind=LedgerEntry.PURCHASE, created_at__range=(since, now),
        )
        tile(_('Purchases'), 'shopping_bag', purchases.count(), _('Last 30 days'),
             'livebridge_ledgerentry_changelist', kind__exact=LedgerEntry.PURCHASE, created_at__gte=since.isoformat())
    if user.has_perm('contact.view_contactmessage'):
        tile(_('Unread messages'), 'mark_email_unread', ContactMessage.objects.filter(is_read=False).count(),
             _('Inbox'), 'contact_contactmessage_changelist', is_read__exact=0)

    # Evaluate counts only for the models this member of staff can view.
    def link(group, permission, route, label, icon, queryset=None):
        if user.has_perm(permission):
            group.append({'label': label, 'icon': icon, 'url': reverse('admin:' + route),
                          'count': queryset.count() if queryset is not None else None})

    link(services, 'apptelemetry.view_telemetryrecord', 'apptelemetry_telemetryrecord_dashboard',
         _('Usage statistics'), 'monitoring')
    link(services, 'livebridge.view_package', 'livebridge_package_changelist',
         _('Active packages'), 'sell', Package.objects.filter(is_active=True))
    link(services, 'apptelemetry.view_appfeedback', 'apptelemetry_appfeedback_changelist',
         _('Feedback'), 'reviews', AppFeedback.objects.all())
    link(services, 'apptelemetry.view_appbugreport', 'apptelemetry_appbugreport_changelist',
         _('Bug reports'), 'bug_report', AppBugReport.objects.all())
    link(services, 'livebridge.view_ledgerentry', 'livebridge_ledgerentry_changelist',
         _('Balance history'), 'receipt_long')

    posts = Post.objects.filter(is_published=True)
    projects = Project.objects.filter(is_visible=True)
    link(content, 'blog.view_post', 'blog_post_changelist', _('Published posts'), 'article', posts)
    link(content, 'portfolio.view_project', 'portfolio_project_changelist',
         _('Visible projects'), 'work_outline', projects)
    link(content, 'portfolio.view_teammember', 'portfolio_teammember_changelist',
         _('Visible team members'), 'groups', TeamMember.objects.filter(is_visible=True))
    link(content, 'core.view_asset', 'core_asset_manager', _('Media library'), 'perm_media', Asset.objects.all())
    link(content, 'interactions.view_comment', 'interactions_comment_changelist', _('Comments'), 'chat')

    # Keep the recent activity feed useful without exposing contact details.
    for items, field, label in (
        (posts, 'title', _('Blog post')),
        (projects, 'title', _('Project')),
        (ContactMessage.objects.all(), 'subject', _('Message')),
    ):
        opts = items.model._meta
        if not user.has_perm(f'{opts.app_label}.view_{opts.model_name}'):
            continue
        for item in items.only(field, 'created_at').order_by('-created_at')[:3]:
            activity.append({
                'label': label, 'title': getattr(item, field) or label, 'date': item.created_at,
                'url': reverse(f'admin:{opts.app_label}_{opts.model_name}_change', args=[item.pk]),
            })
    activity.sort(key=lambda item: item['date'], reverse=True)

    context['title'] = _('Home')
    context['jk_dashboard'] = {
        'today': now.date(), 'tiles': tiles, 'traffic': traffic, 'activity': activity[:5],
        'groups': [group for group in (
            {'title': 'LiveBridge', 'links': services, 'art': 'images/services/livebridge.webp'},
            {'title': _('Site content'), 'links': content, 'art': 'images/agents/dina.webp'},
        ) if group['links']],
    }
    return context


def _humanize(td):
    """timedelta → '14m', '2h', '3d' style string."""
    sec = int(td.total_seconds())
    if sec < 60:
        return f"{sec}s"
    if sec < 3600:
        return f"{sec // 60}m"
    if sec < 86_400:
        return f"{sec // 3600}h"
    return f"{sec // 86_400}d"


# ── Sidebar badge counters ────────────────────────────────────────────────────
# Unfold stringifies lazy badge results. Return empty text for a hidden badge.

def unread_messages_badge(request):
    """Count of unread Contact Messages — shown on Aloqa → Xabarlar."""
    try:
        from contact.models import ContactMessage
        n = ContactMessage.objects.filter(is_read=False).count()
        return str(n) if n else ''
    except Exception:
        return ''


def pending_comments_badge(request):
    """Count of comments awaiting approval — shown on Aloqa → Komentariyalar."""
    try:
        from interactions.models import Comment
        n = Comment.objects.filter(is_approved=False).count()
        return str(n) if n else ''
    except Exception:
        return ''
