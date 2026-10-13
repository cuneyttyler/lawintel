"""Seeds one illustrative CaseFile (+ hearings + synced 'evrak') and a linked
Matter for a given user, so the UYAP-sync-dependent features (matter
workspace, deadline calendar, matter-scoped chat) are demoable end-to-end
without a real browser-extension bridge, which this environment can't
exercise against a live UYAP account. Content is clearly demo-labeled, same
posture as apps/documents' seed_sample_data.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.practice.models import Matter
from apps.uyap.models import CaseDocumentSync, CaseFile, CaseHearing

User = get_user_model()

DEMO_NOTICE = (
    'Bu, geliştirme ortamı için oluşturulmuş örnek/demo içeriktir; gerçek bir UYAP dosyası değildir.\n\n'
)


class Command(BaseCommand):
    help = 'Seed one demo UYAP CaseFile + Matter for a user (for local development/demo only).'

    def add_arguments(self, parser):
        parser.add_argument('--email', type=str, help='User email to seed for (defaults to first user).')

    def handle(self, *args, **options):
        email = options.get('email')
        user = User.objects.filter(email=email).first() if email else User.objects.first()
        if user is None:
            raise CommandError('No matching user found. Pass --email or create a user first.')

        case_file, _ = CaseFile.objects.update_or_create(
            owner=user, uyap_dosya_no='2026/DEMO-001',
            defaults=dict(
                mahkeme='İstanbul 4. Asliye Hukuk Mahkemesi', dosya_turu='Alacak Davası',
                taraflar=[{'rol': 'Davacı', 'ad': 'Demo Davacı A.Ş.'}, {'rol': 'Davalı', 'ad': 'Demo Davalı Ltd. Şti.'}],
                raw_payload={'demo': True},
            ),
        )

        CaseHearing.objects.filter(case_file=case_file, source='uyap').delete()
        CaseHearing.objects.create(
            case_file=case_file, hearing_date=timezone.now() + timedelta(days=21), note='Ön inceleme duruşması', source='uyap',
        )

        CaseDocumentSync.objects.update_or_create(
            case_file=case_file, uyap_evrak_id='demo-evrak-1',
            defaults=dict(
                title='Dava Dilekçesi',
                full_text=DEMO_NOTICE + (
                    'Davacı vekili, müvekkilinin davalı ile aralarındaki cari hesap ilişkisinden doğan '
                    '150.000 TL alacağının tahsili amacıyla icra takibi başlattığını, davalının itirazı '
                    'üzerine takibin durduğunu belirterek itirazın iptali ile takibin devamına, '
                    'ayrıca %20 icra inkar tazminatına hükmedilmesini talep etmiştir.'
                ),
            ),
        )
        CaseDocumentSync.objects.update_or_create(
            case_file=case_file, uyap_evrak_id='demo-evrak-2',
            defaults=dict(
                title='Cevap Dilekçesi',
                full_text=DEMO_NOTICE + (
                    'Davalı vekili, taraflar arasındaki cari hesabın davacı tarafından hatalı '
                    'hesaplandığını, mahsup edilmesi gereken 40.000 TL tutarında karşı alacak '
                    'bulunduğunu ileri sürerek davanın reddini talep etmiştir.'
                ),
            ),
        )

        matter, _ = Matter.objects.update_or_create(
            owner=user, title='[DEMO] Demo Davalı Ltd. Şti. - Alacak Davası',
            defaults=dict(stage=Matter.Stage.DURUSMA_BEKLENIYOR, case_file=case_file, client_name='Demo Davacı A.Ş.'),
        )

        self.stdout.write(self.style.SUCCESS(f'Seeded demo CaseFile + Matter for {user.email}.'))
