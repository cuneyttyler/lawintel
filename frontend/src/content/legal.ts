// The site's legal texts. These are DRAFTS written to match what the
// software actually does; they have not been reviewed by a lawyer and the
// operator's details are placeholders in [square brackets]. Both must be
// settled before launch (docs/development-plan-v2.md, Phase 7).
//
// When a text changes in substance, change TERMS_VERSION in the backend
// settings too: it is stored with each new account's acceptance.

export interface LegalSection {
  heading: string
  paragraphs: string[]
}

export interface LegalDocument {
  title: string
  updated: string
  sections: LegalSection[]
}

export const LEGAL_VERSION = '2026-10-taslak'

const OPERATOR = '[ŞİRKET UNVANI]'
const ADDRESS = '[ADRES]'
const CONTACT = '[İLETİŞİM E-POSTASI]'

export const LEGAL: Record<'kosullar' | 'gizlilik' | 'kvkk', LegalDocument> = {
  kosullar: {
    title: 'Kullanım Koşulları',
    updated: 'Ekim 2026',
    sections: [
      {
        heading: '1. Taraflar ve konu',
        paragraphs: [
          `Bu koşullar, ${OPERATOR} (${ADDRESS}) tarafından işletilen Hukuk Asistanı hizmetinin kullanımını düzenler. Hesap oluşturarak bu koşulları kabul etmiş olursunuz.`,
        ],
      },
      {
        heading: '2. Hizmetin niteliği',
        paragraphs: [
          'Hukuk Asistanı; mahkeme kararları ve mevzuat içinde arama yapan, bu kaynaklara dayanarak yapay zekâ ile yanıt, özet ve taslak üreten ve dosya ile süre takibine yardımcı olan bir araştırma aracıdır.',
          'Hizmet hukuki tavsiye, hukuki görüş veya avukatlık hizmeti değildir. Üretilen yanıtlar, özetler, dilekçe taslakları ve hesaplamalar hatalı veya eksik olabilir. Bunları kullanmadan önce kaynağın kendisinden ve güncel mevzuattan doğrulamak kullanıcının sorumluluğundadır.',
          'Dizin, resmî kaynaklardaki karar ve mevzuatın tamamını içermeyebilir ve güncel olmayabilir. Bir kararın hizmette bulunmaması, öyle bir karar olmadığı anlamına gelmez.',
          'Süre hesaplamaları ve hatırlatmalar yardımcı niteliktedir; hak düşürücü ve zamanaşımı sürelerinin takibi kullanıcıya aittir. Bir hatırlatmanın gönderilmemesi veya ulaşmaması işleticiye sorumluluk yüklemez.',
        ],
      },
      {
        heading: '3. Hesap',
        paragraphs: [
          'Hesabınızın ve şifrenizin güvenliğinden siz sorumlusunuz. Hesabınızı dilediğiniz zaman Ayarlar sayfasından silebilirsiniz; silme işlemi geri alınamaz.',
        ],
      },
      {
        heading: '4. Yüklediğiniz içerik',
        paragraphs: [
          'Yüklediğiniz belgeler ve yazdığınız metinler size aittir. Bunları yalnızca hizmeti size sunmak için işleriz. Yüklediğiniz belgelerde üçüncü kişilere ait kişisel veri bulunuyorsa, bu verileri hizmete yüklemeye yetkili olduğunuzu ve meslekî gizlilik yükümlülüklerinize uygun davrandığınızı kabul edersiniz.',
        ],
      },
      {
        heading: '5. UYAP bağlantısı',
        paragraphs: [
          'Tarayıcı eklentisi, yalnızca sizin UYAP Avukat Portal oturumunuzda zaten görüntüleyebildiğiniz bilgileri okur; e-imzanıza erişmez ve UYAP üzerinde işlem yapmaz. Eklentiyi kullanmak isteğe bağlıdır ve UYAP kullanım koşullarına uygun kullanım sizin sorumluluğunuzdadır.',
        ],
      },
      {
        heading: '6. Planlar ve kullanım hakları',
        paragraphs: [
          'Her planın aylık kullanım hakları Planlar sayfasında gösterilir ve her ayın ilk günü yenilenir. Kullanılmayan haklar sonraki aya devretmez. Ücretli planlar açıldığında ücret, ödeme ve iade koşulları bu metne eklenecektir.',
        ],
      },
      {
        heading: '7. Kabul edilemez kullanım',
        paragraphs: [
          'Hizmeti otomatik araçlarla toplu veri çekmek, güvenlik önlemlerini aşmak, başkasının hesabına erişmek veya hukuka aykırı amaçlarla kullanmak yasaktır. Bu durumlarda hesap askıya alınabilir veya kapatılabilir.',
        ],
      },
      {
        heading: '8. Sorumluluğun sınırı',
        paragraphs: [
          'Hizmet "olduğu gibi" sunulur. İşletici; hizmetin kesintisiz veya hatasız olacağını, üretilen içeriğin doğru, eksiksiz veya güncel olduğunu taahhüt etmez. Yürürlükteki hukukun izin verdiği ölçüde, hizmetin kullanımından doğan dolaylı zararlardan sorumlu değildir.',
        ],
      },
      {
        heading: '9. Değişiklikler ve uygulanacak hukuk',
        paragraphs: [
          'Bu koşullar değiştirilebilir; esaslı değişiklikler kayıtlı e-posta adresinize bildirilir. Bu koşullara Türk hukuku uygulanır. İletişim: ' + CONTACT,
        ],
      },
    ],
  },

  gizlilik: {
    title: 'Gizlilik Politikası',
    updated: 'Ekim 2026',
    sections: [
      {
        heading: 'Hangi verileri tutuyoruz',
        paragraphs: [
          'Hesap bilgileri: e-posta adresi, kullanıcı adı, şifrenizin geri döndürülemez özeti, planınız, e-posta doğrulama ve koşulları kabul tarihleri.',
          'Oluşturduğunuz içerik: dosyalarınız ve notlarınız, kütüphaneniz, görevleriniz, AI Sohbet sorularınız ve yanıtları, dilekçe taslaklarınız, yüklediğiniz belgeler ve bunlardan çıkarılan metin, hesaplama kayıtlarınız.',
          'UYAP eklentisini kullanıyorsanız: eklentinin gönderdiği dosya, taraf, duruşma, safahat ve evrak bilgileri.',
          'Kullanım kayıtları: aylık kullanım sayıları, sonuç bulunamayan arama sorguları (hesabınızla ilişkilendirilmeden) ve güvenlik amacıyla istek kayıtları.',
        ],
      },
      {
        heading: 'Yapay zekâ sağlayıcılarına ne gider',
        paragraphs: [
          'Bir soru sorduğunuzda, bir özet ya da dilekçe bölümü istediğinizde; sorunuz ve yanıtın dayanacağı metin bölümleri, hizmetin kullandığı yapay zekâ sağlayıcısına gönderilir. Bu sağlayıcı yurt dışında bulunabilir.',
          'Size ait belgelerden (yüklediğiniz belgeler ve UYAP evrakı) alınan metinlerde T.C. kimlik numaraları, IBAN, telefon numaraları ve e-posta adresleri gönderilmeden önce maskelenir. Kişi adları ve belgenin geri kalan içeriği maskelenmez. Kendi yazdığınız sorular olduğu gibi gönderilir.',
        ],
      },
      {
        heading: 'Çerezler ve yerel depolama',
        paragraphs: [
          'Hizmet reklam veya izleme çerezi kullanmaz. Oturumunuzu açık tutmak için tarayıcınızın yerel depolamasında oturum anahtarları saklanır; çıkış yaptığınızda silinir.',
        ],
      },
      {
        heading: 'Saklama ve silme',
        paragraphs: [
          'Verileriniz hesabınız açık olduğu sürece saklanır. Hesabınızı sildiğinizde dosyalarınız, kütüphaneniz, görevleriniz, sohbetleriniz, taslaklarınız, yüklediğiniz belgeler ve dosyaları ile UYAP verileriniz silinir. Yedeklerde kalan kopyalar [YEDEK SAKLAMA SÜRESİ] içinde silinir.',
          'Bir yanıtla ilgili "hatalı atıf" bildirimi yaptıysanız, bildirimin içerdiği soru ve yanıt kimliğinizden ayrılarak incelenmek üzere saklanır.',
        ],
      },
      {
        heading: 'Güvenlik',
        paragraphs: [
          'Bağlantılar şifrelenir. Belgeleriniz ve dosyalarınız yalnızca sizin hesabınızdan erişilebilir. Şifrenizi değiştirdiğinizde diğer cihazlardaki oturumlarınız kapanır.',
        ],
      },
      { heading: 'İletişim', paragraphs: [`${OPERATOR}, ${ADDRESS}. ${CONTACT}`] },
    ],
  },

  kvkk: {
    title: 'KVKK Aydınlatma Metni',
    updated: 'Ekim 2026',
    sections: [
      {
        heading: 'Veri sorumlusu',
        paragraphs: [
          `6698 sayılı Kişisel Verilerin Korunması Kanunu uyarınca veri sorumlusu ${OPERATOR} (${ADDRESS}) olup bu metin Kanun'un 10. maddesi kapsamında bilgilendirme amacıyla hazırlanmıştır.`,
        ],
      },
      {
        heading: 'İşlenen kişisel veriler ve amaçları',
        paragraphs: [
          'Kimlik ve iletişim verileriniz (e-posta adresi, kullanıcı adı) hesabınızın oluşturulması, kimliğinizin doğrulanması ve sizinle iletişim kurulması amacıyla; hizmete girdiğiniz içerik (sorular, notlar, taslaklar, yüklenen belgeler, UYAP verileri) hizmetin sunulması amacıyla; kullanım ve işlem güvenliği kayıtları hizmetin güvenliğinin sağlanması ve kullanım haklarının hesaplanması amacıyla işlenir.',
          'Yüklediğiniz belgeler ve UYAP verileri üçüncü kişilere (müvekkiller, karşı taraflar) ait kişisel veriler içerebilir. Bu veriler bakımından, verileri hizmete aktaran kullanıcı kendi faaliyeti yönünden veri sorumlusudur.',
        ],
      },
      {
        heading: 'Hukuki sebepler',
        paragraphs: [
          'Verileriniz; bir sözleşmenin kurulması veya ifasıyla doğrudan ilgili olması (Kanun m. 5/2-c), hukuki yükümlülüğün yerine getirilmesi (m. 5/2-ç) ve temel hak ve özgürlüklerinize zarar vermemek kaydıyla meşru menfaat (m. 5/2-f) hukuki sebeplerine dayanılarak işlenir.',
        ],
      },
      {
        heading: 'Aktarım',
        paragraphs: [
          'Verileriniz; barındırma hizmeti sağlayıcısına [BARINDIRMA SAĞLAYICISI VE ÜLKESİ] ve yapay zekâ özelliklerini kullandığınızda, yanıtın üretilmesi için gereken metinle sınırlı olarak yapay zekâ hizmeti sağlayıcısına [SAĞLAYICI VE ÜLKESİ] aktarılır. Yurt dışına aktarım, Kanun\'un 9. maddesindeki usullere uygun olarak yapılır: [AKTARIM DAYANAĞI].',
        ],
      },
      {
        heading: 'Haklarınız',
        paragraphs: [
          'Kanun\'un 11. maddesi uyarınca; kişisel verilerinizin işlenip işlenmediğini öğrenme, işlenmişse bilgi talep etme, amacına uygun kullanılıp kullanılmadığını öğrenme, aktarıldığı üçüncü kişileri bilme, eksik veya yanlış işlenmişse düzeltilmesini, silinmesini veya yok edilmesini isteme, otomatik sistemlerle analiz sonucu aleyhinize bir sonucun ortaya çıkmasına itiraz etme ve zarara uğramanız hâlinde zararın giderilmesini talep etme haklarına sahipsiniz.',
          `Başvurularınızı ${CONTACT} adresine iletebilirsiniz. Hesabınızı ve içeriğinizi Ayarlar sayfasından kendiniz de silebilirsiniz.`,
        ],
      },
    ],
  },
}
