"""Seeds a small illustrative dataset so the search UI and AI chat have
something real to run against during development.

IMPORTANT: the "decision" documents here are clearly-labeled placeholder
content, NOT real scraped Yargıtay/Danıştay/AYM rulings — real ingestion
adapters are a separate follow-on task (technical.md §6/§13). The
"legislation" documents quote genuine, public Turkish statute text, since
that carries no fabrication risk.
"""

from datetime import date

from django.core.management.base import BaseCommand

from apps.documents.models import Document
from apps.jurisdictions.models import Country, Source, SourceType

DEMO_NOTICE = (
    'Bu, geliştirme ortamı için oluşturulmuş örnek/demo içeriktir; gerçek bir mahkeme '
    'kararı değildir ve hukuki bir kaynak olarak kullanılmamalıdır.\n\n'
)

DECISIONS = [
    dict(
        source_key='tr-yargitay', external_id='demo-yargitay-1',
        title='[DEMO] Kira Sözleşmesinin Feshi ve Tahliye Talebi',
        court_chamber='6. Hukuk Dairesi', decision_date=date(2023, 3, 14),
        esas_no='2022/1841', karar_no='2023/2210',
        full_text=DEMO_NOTICE + (
            'Davacı kiraya veren, kiracının kira bedelini iki haftalık süre içinde ödeme '
            'ihtarına rağmen ödememesi nedeniyle tahliye talep etmiştir. Mahkeme, Türk '
            'Borçlar Kanunu m. 315 uyarınca kiracıya yazılı olarak süre verilip verilmediğinin '
            've ihtarın usulüne uygun tebliğ edilip edilmediğinin araştırılması gerektiğine, '
            'bu hususun eksik incelenmesinin bozma nedeni olduğuna hükmetmiştir.'
        ),
    ),
    dict(
        source_key='tr-yargitay', external_id='demo-yargitay-2',
        title='[DEMO] İş Sözleşmesinin Haklı Nedenle Feshi',
        court_chamber='9. Hukuk Dairesi', decision_date=date(2022, 11, 2),
        esas_no='2021/9345', karar_no='2022/14872',
        full_text=DEMO_NOTICE + (
            'İşçinin devamsızlığı nedeniyle iş sözleşmesinin işveren tarafından haklı nedenle '
            'feshedildiği olayda, İş Kanunu m. 25/II uyarınca devamsızlığın tutanakla tespit '
            'edilmiş olması ve işçiden savunma alınmış olması gerektiği, savunma alınmadan '
            'yapılan feshin haksız fesih sayılacağı belirtilmiştir.'
        ),
    ),
    dict(
        source_key='tr-yargitay', external_id='demo-yargitay-3',
        title='[DEMO] Kira Bedelinin Tespiti ve Güncellenmesi Davası',
        court_chamber='3. Hukuk Dairesi', decision_date=date(2023, 9, 11),
        esas_no='2023/5502', karar_no='2023/7719',
        full_text=DEMO_NOTICE + (
            'Kiraya veren, beş yıldan uzun süredir devam eden kira sözleşmesinde kira bedelinin '
            'rayiç bedelin altında kaldığını ileri sürerek kira bedelinin tespiti ve güncellenmesi '
            'talebiyle dava açmıştır. Mahkeme, Türk Borçlar Kanunu m. 344 uyarınca beş yılı aşan '
            'kira ilişkilerinde hâkimin kira bedelini tüketici fiyat endeksindeki artış oranını, '
            'taşınmazın durumunu ve emsal kira bedellerini gözeterek hakkaniyete uygun şekilde '
            'belirleyebileceğine, bu yıl için sözleşmede kararlaştırılan artış oranının uygulanacağına '
            'hükmetmiştir.'
        ),
    ),
    dict(
        source_key='tr-danistay', external_id='demo-danistay-1',
        title='[DEMO] İdari İşlemin İptali - Yürütmenin Durdurulması',
        court_chamber='10. Daire', decision_date=date(2023, 6, 20),
        esas_no='2023/412', karar_no='2023/2890',
        full_text=DEMO_NOTICE + (
            'Davacının imar planı değişikliğine ilişkin işlemin iptali talebiyle açtığı davada, '
            'İdari Yargılama Usulü Kanunu m. 27 uyarınca telafisi güç veya imkânsız zararların '
            'doğması ve işlemin açıkça hukuka aykırı olması şartlarının birlikte gerçekleştiği '
            'gerekçesiyle yürütmenin durdurulmasına karar verilmiştir.'
        ),
    ),
    dict(
        source_key='tr-danistay', external_id='demo-danistay-2',
        title='[DEMO] Disiplin Cezasının İptali Davası',
        court_chamber='12. Daire', decision_date=date(2022, 9, 5),
        esas_no='2022/1187', karar_no='2022/6634',
        full_text=DEMO_NOTICE + (
            'Kamu görevlisine verilen kınama cezasının, disiplin soruşturmasında savunma hakkı '
            'tanınmadan tesis edildiği gerekçesiyle şekil yönünden hukuka aykırı olduğuna ve '
            'iptaline karar verilmiştir.'
        ),
    ),
    dict(
        source_key='tr-aym', external_id='demo-aym-1',
        title='[DEMO] Adil Yargılanma Hakkının İhlali - Bireysel Başvuru',
        court_chamber='Genel Kurul', decision_date=date(2023, 1, 18),
        esas_no='2021/45678', karar_no='2023/112',
        full_text=DEMO_NOTICE + (
            'Başvurucu, yargılamanın makul sürede sonuçlanmadığını ileri sürmüştür. Anayasa '
            'Mahkemesi, Anayasa m. 36 kapsamındaki adil yargılanma hakkının bir unsuru olan '
            'makul sürede yargılanma hakkının, yargılamanın karmaşıklığı ve başvurucunun '
            'tutumu gözetildiğinde ihlal edildiğine karar vermiştir.'
        ),
    ),
    dict(
        source_key='tr-aym', external_id='demo-aym-2',
        title='[DEMO] Mülkiyet Hakkının İhlali - Bireysel Başvuru',
        court_chamber='Birinci Bölüm', decision_date=date(2022, 4, 27),
        esas_no='2020/33219', karar_no='2022/499',
        full_text=DEMO_NOTICE + (
            'Kamulaştırmasız el atma nedeniyle mülkiyet hakkının ihlal edildiği iddiasıyla '
            'yapılan başvuruda, idarenin taşınmaza fiilen el atmasına rağmen uzun süre bedel '
            'ödemediğinin tespiti üzerine Anayasa m. 35 kapsamında ihlal kararı verilmiştir.'
        ),
    ),
]

LEGISLATION = [
    dict(
        source_key='tr-mevzuat', external_id='tmk-madde-2',
        title='Türk Medeni Kanunu - Madde 2 (Dürüst Davranma)',
        full_text=(
            'Herkes, haklarını kullanırken ve borçlarını yerine getirirken dürüstlük '
            'kurallarına uymak zorundadır. Bir hakkın açıkça kötüye kullanılmasını hukuk '
            'düzeni korumaz.'
        ),
    ),
    dict(
        source_key='tr-mevzuat', external_id='tbk-madde-315',
        title='Türk Borçlar Kanunu - Madde 315 (Kiracının Temerrüdü)',
        full_text=(
            'Kiracı, kiralananın tesliminden sonra muaccel olan kira bedelini veya yan gideri '
            'ödeme borcunu ifa etmezse, kiraya veren kiracıya yazılı olarak bir süre verip, bu '
            'sürede de ifa etmeme durumunda, sözleşmeyi feshedeceğini bildirebilir.'
        ),
    ),
    dict(
        source_key='tr-mevzuat', external_id='tbk-madde-344',
        title='Türk Borçlar Kanunu - Madde 344 (Kira Bedelinin Belirlenmesi)',
        full_text=(
            'Tarafların yenilenen kira dönemlerinde uygulanacak kira bedeline ilişkin anlaşmaları, '
            'bir önceki kira yılında tüketici fiyat endeksindeki oniki aylık ortalamalara göre '
            'değişim oranını geçmemek koşuluyla geçerlidir. Beş yıldan uzun süreli veya beş yıldan '
            'sonra yenilenen kira sözleşmelerinde, yeni kira yılında uygulanacak kira bedeli, hâkim '
            'tarafından tüketici fiyat endeksindeki artış oranı, kiralananın durumu ve emsal kira '
            'bedelleri göz önünde tutularak hakkaniyete uygun biçimde belirlenir.'
        ),
    ),
    dict(
        source_key='tr-mevzuat', external_id='is-kanunu-madde-25',
        title='İş Kanunu - Madde 25 (İşverenin Haklı Nedenle Derhal Fesih Hakkı)',
        full_text=(
            'İşçinin işini yapmaktan kaçınması, devamsızlığı veya ahlak ve iyiniyet kurallarına '
            'aykırı davranışları hâlinde işveren, iş sözleşmesini sürenin bitiminden önce veya '
            'bildirim süresini beklemeksizin feshedebilir.'
        ),
    ),
    dict(
        source_key='tr-mevzuat', external_id='anayasa-madde-36',
        title='Türkiye Cumhuriyeti Anayasası - Madde 36 (Hak Arama Hürriyeti)',
        full_text=(
            'Herkes, meşru vasıta ve yollardan faydalanmak suretiyle yargı mercileri önünde '
            'davacı veya davalı olarak iddia ve savunma ile adil yargılanma hakkına sahiptir.'
        ),
    ),
]


class Command(BaseCommand):
    help = 'Seed illustrative Country/Source/Document data for local development.'

    def handle(self, *args, **options):
        country, _ = Country.objects.get_or_create(code='TR', defaults={'name': 'Türkiye', 'locale': 'tr-TR'})

        court_type, _ = SourceType.objects.get_or_create(key='court_decision', defaults={'name': 'Mahkeme Kararı'})
        legislation_type, _ = SourceType.objects.get_or_create(key='legislation', defaults={'name': 'Mevzuat'})

        sources = {
            'tr-yargitay': Source.objects.get_or_create(
                key='tr-yargitay', defaults={
                    'country': country, 'source_type': court_type, 'name': 'Yargıtay',
                    'base_url': 'https://karararama.yargitay.gov.tr',
                })[0],
            'tr-danistay': Source.objects.get_or_create(
                key='tr-danistay', defaults={
                    'country': country, 'source_type': court_type, 'name': 'Danıştay',
                    'base_url': 'https://karararama.danistay.gov.tr',
                })[0],
            'tr-aym': Source.objects.get_or_create(
                key='tr-aym', defaults={
                    'country': country, 'source_type': court_type, 'name': 'Anayasa Mahkemesi',
                    'base_url': 'https://www.aym.gov.tr',
                })[0],
            'tr-mevzuat': Source.objects.get_or_create(
                key='tr-mevzuat', defaults={
                    'country': country, 'source_type': legislation_type, 'name': 'Mevzuat Bilgi Sistemi',
                    'base_url': 'https://www.mevzuat.gov.tr',
                })[0],
        }

        created = 0
        for item in DECISIONS:
            _, was_created = Document.objects.get_or_create(
                source=sources[item['source_key']], external_id=item['external_id'],
                defaults=dict(
                    title=item['title'], doc_type=Document.DocType.DECISION,
                    court_chamber=item['court_chamber'], decision_date=item['decision_date'],
                    esas_no=item['esas_no'], karar_no=item['karar_no'], full_text=item['full_text'],
                ),
            )
            created += int(was_created)

        for item in LEGISLATION:
            _, was_created = Document.objects.get_or_create(
                source=sources[item['source_key']], external_id=item['external_id'],
                defaults=dict(title=item['title'], doc_type=Document.DocType.LEGISLATION, full_text=item['full_text']),
            )
            created += int(was_created)

        self.stdout.write(self.style.SUCCESS(
            f'Seed complete. {created} new documents created (of {len(DECISIONS) + len(LEGISLATION)} total defined).'
        ))
