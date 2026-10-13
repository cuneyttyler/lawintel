"""Seeds DeadlineRule and PetitionTemplate reference data.

DeadlineRule periods are commonly-cited standard statutory periods, not a
legal opinion — every one ships with a description ending in a verification
caveat, and product.md §12 already flags this table as needing review by a
Turkish civil-procedure specialist before the deadline engine is presented
as anything more than a helpful reminder. Do not add a rule here without
that same caveat.
"""

from django.core.management.base import BaseCommand

from apps.practice.models import DeadlineRule, PetitionTemplate

CAVEAT = ' (Yaygın süre — kesin süre için ilgili mevzuat maddesini ve istisnaları mutlaka doğrulayın.)'

DEADLINE_RULES = [
    dict(
        key='istinaf_suresi_hmk', name='İstinaf Başvuru Süresi',
        base_event='Kararın Tebliği', offset_days=14,
        description='HMK m.345 uyarınca istinaf yoluna başvuru süresi, kararın tebliğinden itibaren iki haftadır.' + CAVEAT,
    ),
    dict(
        key='temyiz_suresi_hmk', name='Temyiz Süresi',
        base_event='Kararın Tebliği', offset_days=14,
        description='HMK m.361 uyarınca temyiz süresi, kararın tebliğinden itibaren iki haftadır.' + CAVEAT,
    ),
    dict(
        key='cevap_dilekce_suresi_hmk', name='Cevap Dilekçesi Süresi',
        base_event='Dava Dilekçesinin Tebliği', offset_days=14,
        description='HMK m.127 uyarınca cevap dilekçesi süresi, dava dilekçesinin tebliğinden itibaren iki haftadır.' + CAVEAT,
    ),
    dict(
        key='itiraz_suresi_icra', name='Ödeme Emrine İtiraz Süresi',
        base_event='Ödeme Emrinin Tebliği', offset_days=7,
        description='İİK m.62 uyarınca ödeme emrine itiraz süresi, tebliğden itibaren yedi gündür.' + CAVEAT,
    ),
    dict(
        key='istinafa_cevap_suresi', name='İstinafa Cevap Süresi',
        base_event='İstinaf Dilekçesinin Tebliği', offset_days=14,
        description='HMK m.347 uyarınca istinafa cevap süresi, dilekçenin tebliğinden itibaren iki haftadır.' + CAVEAT,
    ),
]

PETITION_SKELETON = """{{mahkeme_adi}} SAYIN HÂKİMLİĞİ'NE

DAVACI            : {{davaci_adi}}
DAVALI             : {{davali_adi}}
KONU               : {{konu}}

AÇIKLAMALAR       :
{{aciklama}}

HUKUKİ SEBEPLER    : İlgili mevzuat ve içtihat.

DELİLLER           : {{deliller}}

SONUÇ VE İSTEM      : Yukarıda arz ve izah edilen nedenlerle {{talep_sonuc}}.

{{tarih}}
{{davaci_adi}}
(İmza)
"""

PETITION_TEMPLATES = [
    dict(
        key='dava_dilekcesi', title='Dava Dilekçesi (Genel)', category='Dava',
        merge_fields=['mahkeme_adi', 'davaci_adi', 'davali_adi', 'konu', 'aciklama', 'deliller', 'talep_sonuc', 'tarih'],
        body_template=PETITION_SKELETON,
    ),
    dict(
        key='cevap_dilekcesi', title='Cevap Dilekçesi', category='Cevap',
        merge_fields=['mahkeme_adi', 'davaci_adi', 'davali_adi', 'konu', 'aciklama', 'deliller', 'talep_sonuc', 'tarih'],
        body_template=PETITION_SKELETON.replace('DAVACI            :', 'DAVALI (CEVAP VEREN):').replace(
            'SONUÇ VE İSTEM      : Yukarıda arz ve izah edilen nedenlerle {{talep_sonuc}}.',
            'SONUÇ VE İSTEM      : Yukarıda arz ve izah edilen nedenlerle davanın reddine karar verilmesini, {{talep_sonuc}} saygıyla arz ve talep ederim.',
        ),
    ),
    dict(
        key='temyiz_dilekcesi', title='Temyiz Dilekçesi', category='Temyiz',
        merge_fields=['mahkeme_adi', 'davaci_adi', 'davali_adi', 'konu', 'aciklama', 'deliller', 'talep_sonuc', 'tarih'],
        body_template=PETITION_SKELETON.replace('KONU               :', 'TEMYİZ EDİLEN KARAR:'),
    ),
]


class Command(BaseCommand):
    help = 'Seed DeadlineRule and PetitionTemplate reference data.'

    def handle(self, *args, **options):
        created = 0
        for rule in DEADLINE_RULES:
            _, was_created = DeadlineRule.objects.update_or_create(key=rule['key'], defaults=rule)
            created += int(was_created)
        for tpl in PETITION_TEMPLATES:
            _, was_created = PetitionTemplate.objects.update_or_create(key=tpl['key'], defaults=tpl)
            created += int(was_created)
        self.stdout.write(self.style.SUCCESS(f'Seed complete. {created} new rows created.'))
