<script setup lang="ts">
import {
  ArrowUpTrayIcon,
  BellAlertIcon,
  BookOpenIcon,
  CalculatorIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  CheckIcon,
  ClockIcon,
  DocumentTextIcon,
  FolderOpenIcon,
  MagnifyingGlassIcon,
  PencilSquareIcon,
  ShieldCheckIcon,
  SparklesIcon,
} from '@heroicons/vue/24/outline'
import { onMounted, ref } from 'vue'

import { fetchPlans } from '@/api/auth'
import type { PlanCatalogue } from '@/api/types'
import ScreenFrame from '@/landing/ScreenFrame.vue'
import chatImage from '@/landing/images/chat.jpg'
import decisionImage from '@/landing/images/decision.jpg'
import draftImage from '@/landing/images/draft.jpg'
import mattersImage from '@/landing/images/matters.jpg'
import searchImage from '@/landing/images/search.jpg'

// The public front page: what Hukuk Asistanı is, what it does today, the
// plans, and what is still to come.
//
// Everything said here is meant to be true of the product as it is. The
// "Bugün kullanılabilir" list is what is built; anything that is not
// (payments, the UYAP extension, OCR) is under "Sırada". Keep it that way
// when either changes.
//
// The screenshots are of the real application; scripts/landing-screenshots.cjs
// regenerates them and says exactly what in them is sample data.

const FACTS = [
  { value: '5', label: 'resmî kaynak tek aramada' },
  { value: '4', label: 'belge türü yüklenebilir: PDF, Word, UDF, metin' },
  { value: '3', label: 'hesaplama aracı, hesap açmadan' },
  { value: '0', label: 'reklam ve izleme çerezi' },
]

const FEATURES = [
  { icon: MagnifyingGlassIcon, title: 'Karar arama', body: 'Yargıtay, Danıştay, bölge adliye ve ilk derece mahkemeleri ile Anayasa Mahkemesi kararları. Anahtar kelimeyle, kendi cümlenizle ya da esas ve karar numarasıyla.' },
  { icon: BookOpenIcon, title: 'Mevzuat arama', body: 'Kanunlar ve yönetmelikler, madde madde. Türkçe karakter kullanmasanız da, kelimenin farklı bir çekimini yazsanız da bulur.' },
  { icon: ChatBubbleLeftRightIcon, title: 'AI Sohbet', body: 'Sorunuzu yazın; yanıt dizindeki karar ve mevzuata dayanır, her cümlenin dayandığı bölüm işaretlenir. Tek bir karar ya da kendi belgeniz hakkında da sorabilirsiniz.' },
  { icon: SparklesIcon, title: 'Karar özeti ve benzer kararlar', body: 'Bir kararın özetini, uyuşmazlık konusunu ve sonucunu tek tıkla çıkarın; ona anlamca en yakın kararları görün.' },
  { icon: ArrowUpTrayIcon, title: 'Belgeleriniz', body: 'Dilekçe, sözleşme ya da size gelen bir kararı yükleyin: özeti ve olayların kronolojisi çıkarılır, ilgili emsal kararlar bulunur.' },
  { icon: PencilSquareIcon, title: 'Dilekçe taslağı', body: 'Şablondan başlayın, dosya bilgileriyle doldurun, emsal kararların atfını tek tıkla ekleyin, Word olarak indirin.' },
  { icon: FolderOpenIcon, title: 'Dosyalar', body: 'Her dosya bir çalışma alanıdır: aşaması, notları, bağladığınız kararlar, görevleri ve o dosyaya özel sohbetler bir arada.' },
  { icon: BellAlertIcon, title: 'Süreler ve hatırlatmalar', body: 'Süreleri görev olarak takip edin; kural seçip başlangıç tarihini vererek hesaplatın. Yaklaşan süreler için hatırlatma alın.' },
  { icon: CalculatorIcon, title: 'Hesaplama araçları', body: 'Nispi vekâlet ücreti, yasal faiz ve icra harcı. Hesap açmadan da kullanılabilir.' },
]

const ASSISTANT_POINTS = [
  { title: 'Yalnızca kaynaklardan yanıtlar', body: 'Yanıt, size gösterilen karar ve mevzuat bölümlerine dayanır. İlgili kaynak yoksa uydurmaz; bulamadığını söyler.' },
  { title: 'Her iddianın yanında dayanağı', body: 'Cümlelerin sonundaki 1.4 gibi işaretler, kaynağın o bölümünü açar ve belgede vurgular.' },
  { title: 'Atıflar ayrıca denetlenir', body: 'Yanıtta geçen karar, kanun ve madde numaraları kaynaklarda aranır. Bulunamayanlar yanıtın altında tek tek listelenir.' },
]
const EXAMPLES = [
  'Kiracı kirayı ödemezse ne olur?',
  'Bu kararda mahkeme neye dayanmış?',
  'İşe iade davası hangi sürede açılır?',
  'Yüklediğim sözleşmede fesih şartları neler?',
]

const TRUST_STEPS = [
  { title: 'Kaynak bulunur', body: 'Soru önce kendi dizinimizde aranır. Orada bir şey yoksa mahkemelerin siteleri de taranır; gelen belge ancak sorunuzla eşleşiyorsa kullanılır.' },
  { title: 'Bölümler seçilir', body: 'Her belgeden sorunuzla en ilgili bölümler alınır. Yanıt yalnızca bu bölümlerden yazılır ve hepsi size gösterilir.' },
  { title: 'Atıflar denetlenir', body: 'Yanıt yazıldıktan sonra içindeki her numara kaynaklarla karşılaştırılır. Kaynakta olmayan bir atıf uyarıyla işaretlenir.' },
  { title: 'Son söz sizde', body: 'Denetim, atfın kaynakta geçtiğini gösterir; doğru yorumlandığını göstermez. Kaynağı okumak ve karar vermek avukatın işidir.' },
]

const TODAY = [
  'Karar ve mevzuat araması; kendi cümlenizle, numarayla, tam ifadeyle',
  'Kaynak gösteren ve atıfları denetlenen AI Sohbet',
  'Karar özetleri ve benzer kararlar',
  'Belge yükleme: özet, kronoloji, emsal karar ve belgeye özel sohbet',
  'Şablondan dilekçe taslağı ve Word çıktısı',
  'Dosya, kütüphane, görev takibi ve süre hatırlatmaları',
  'Vekâlet ücreti, yasal faiz ve icra harcı hesaplamaları',
  'Telefonda da kullanılabilen arayüz',
]
const NEXT = [
  'Ücretli planlar ve çevrimiçi ödeme',
  'UYAP dosyalarınızı aktaran tarayıcı eklentisi',
  'Taranmış (resim) belgeler için metin tanıma',
  'Resmî kaynakların tamamını kapsayan, her gün güncellenen dizin',
  'UYAP Doküman Editörü ile doğrulanmış UDF çıktısı',
]

const FAQ = [
  { q: 'Hukuk Asistanı hukuki tavsiye verir mi?', a: 'Hayır. Bir araştırma ve dosya takip aracıdır. Ürettiği yanıtlar, özetler ve taslaklar hatalı ya da eksik olabilir; kullanmadan önce kaynağın kendisinden doğrulamak gerekir.' },
  { q: 'Dizinde her karar var mı?', a: 'Hayır. Dizin büyümeye devam ediyor ve resmî sitelerdeki kararların tamamını içermiyor. Bir kararın burada bulunmaması, öyle bir karar olmadığı anlamına gelmez. Her kaynağın en son ne zaman güncellendiği arama sayfasında yazar.' },
  { q: 'Yüklediğim belgeleri kim görür?', a: 'Yalnızca siz. Belgenizle ilgili bir özet ya da soru için metin yapay zekâ sağlayıcısına gönderilirken T.C. kimlik numaraları, IBAN, telefon ve e-posta adresleri maskelenir; adlar maskelenmez.' },
  { q: 'Yapay zekâ yanlış bir atıf yaparsa?', a: 'Kaynaklarda bulunamayan numaralar yanıtın altında uyarıyla gösterilir. Yanlış olduğunu düşündüğünüz bir atfı da yanıtın altındaki bağlantıyla bize bildirebilirsiniz.' },
  { q: 'Ücretli mi?', a: 'Hesap açmak ücretsizdir; arama, kütüphane, dosyalar ve görevler sınırsızdır. Yapay zekâ özelliklerinin ve belge yüklemenin aylık bir hakkı vardır. Ücretli planlar henüz satışa açılmadı.' },
]

const PLAN_NAMES: Record<string, string> = { free: 'Ücretsiz', pro: 'Pro', enterprise: 'Kurumsal' }
const PLAN_AUDIENCE: Record<string, string> = {
  free: 'Denemek ve ara sıra kullanmak için',
  pro: 'Tek başına çalışan avukatlar ve küçük bürolar için',
  enterprise: 'Hukuk büroları ve hukuk departmanları için',
}
const HIGHLIGHTED_PLAN = 'pro'
const catalogue = ref<PlanCatalogue | null>(null)

onMounted(async () => {
  try {
    catalogue.value = await fetchPlans()
  } catch {
    catalogue.value = null   // the page stands without the plan cards
  }
})

const container = 'mx-auto w-full max-w-6xl px-5 sm:px-8'
// Side-by-side sections give the screenshot the wider column: it is a full
// application screen and needs the room to stay legible.
const textThenImage = 'lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]'
const imageThenText = 'lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]'
const eyebrow = 'text-sm font-semibold uppercase tracking-wide text-[var(--color-accent)]'
const heading = 'mt-2 text-3xl font-semibold tracking-tight sm:text-4xl'
const lead = 'mt-4 text-lg text-[var(--color-text-muted)]'
const card = 'rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)]'
const band = 'border-y border-[var(--color-border)] bg-[var(--color-surface)]'
const iconTile = 'flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[color-mix(in_srgb,var(--color-primary)_10%,transparent)] text-[var(--color-primary)]'
const primaryButton = 'inline-flex items-center justify-center rounded-lg bg-[var(--color-primary)] px-5 py-2.5 text-sm font-semibold text-[var(--color-primary-contrast)] shadow-sm hover:bg-[var(--color-primary-hover)]'
const secondaryButton = 'inline-flex items-center justify-center rounded-lg border border-[var(--color-border)] bg-[var(--color-surface)] px-5 py-2.5 text-sm font-semibold hover:bg-[var(--color-bg)]'
</script>

<template>
  <div>
    <!-- ============================================================= Hero -->
    <section
      class="relative overflow-hidden border-b border-[var(--color-border)]"
      style="background: linear-gradient(to bottom, color-mix(in srgb, var(--color-primary) 9%, var(--color-bg)), var(--color-bg) 60%)"
    >
      <div :class="[container, 'pb-16 pt-16 sm:pt-24']">
        <div class="mx-auto max-w-3xl text-center">
          <p :class="eyebrow">Avukatlar için araştırma ve dosya takibi</p>
          <h1 class="mt-3 text-4xl font-semibold tracking-tight sm:text-5xl sm:leading-[1.1]">
            Kararı bulun, sorunuzu sorun; dayanağı karşınızda.
          </h1>
          <p class="mt-5 text-lg text-[var(--color-text-muted)] sm:text-xl">
            Hukuk Asistanı mahkeme kararlarını ve mevzuatı arar, sorularınızı bu kaynaklara dayanarak yanıtlar ve her
            cümlenin hangi bölüme dayandığını gösterir.
          </p>
          <div class="mt-8 flex flex-wrap items-center justify-center gap-3">
            <router-link to="/register" :class="primaryButton">Ücretsiz hesap oluştur</router-link>
            <a href="#plans" :class="secondaryButton">Planları gör</a>
          </div>
        </div>
        <ScreenFrame
          class="mx-auto mt-14 max-w-5xl" :src="searchImage" eager
          alt="Karar Arama ekranı: “kira sözleşmesinin güncellenmesi” araması ve bulunan Yargıtay kararları"
        />
        <p class="mt-3 text-center text-xs text-[var(--color-text-muted)]">
          Uygulamanın kendi ekranı. Görünen kararlar dizindeki gerçek Yargıtay kararlarıdır; hesap sahibi örnektir.
        </p>
      </div>
    </section>

    <!-- ============================================================ Facts -->
    <section class="border-b border-[var(--color-border)]">
      <dl :class="[container, 'grid grid-cols-2 gap-y-8 py-10 lg:grid-cols-4']">
        <div v-for="fact in FACTS" :key="fact.label" class="px-2 text-center">
          <dt class="sr-only">{{ fact.label }}</dt>
          <dd class="text-3xl font-semibold tracking-tight">{{ fact.value }}</dd>
          <dd class="mt-1 text-sm text-[var(--color-text-muted)]">{{ fact.label }}</dd>
        </div>
      </dl>
    </section>

    <!-- ========================================================= Features -->
    <section id="features" class="scroll-mt-16 py-20">
      <div :class="container">
        <div class="max-w-3xl">
          <p :class="eyebrow">Özellikler</p>
          <h2 :class="heading">Araştırmadan dilekçeye, tek yerde</h2>
          <p :class="lead">
            Kararı aradığınız, okuduğunuz, dosyaya bağladığınız ve dilekçeye taşıdığınız yer aynı. Pencereler arasında
            kopyalayıp yapıştırmaya gerek kalmaz.
          </p>
        </div>
        <ul class="mt-12 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3" aria-label="Özellikler">
          <li v-for="feature in FEATURES" :key="feature.title" :class="[card, 'p-5']">
            <span :class="iconTile"><component :is="feature.icon" class="h-5 w-5" /></span>
            <h3 class="mt-4 text-base font-semibold">{{ feature.title }}</h3>
            <p class="mt-1.5 text-sm leading-relaxed text-[var(--color-text-muted)]">{{ feature.body }}</p>
          </li>
        </ul>
      </div>
    </section>

    <!-- ======================================================== Assistant -->
    <section id="assistant" :class="[band, 'scroll-mt-16 py-20']">
      <div :class="[container, 'grid grid-cols-1 items-center gap-12', textThenImage]">
        <div>
          <p :class="[eyebrow, 'flex items-center gap-1.5']"><SparklesIcon class="h-4 w-4" />AI Sohbet</p>
          <h2 :class="heading">Yanıtın yanında, dayandığı satır</h2>
          <p :class="lead">
            Bir yapay zekâ yanıtına güvenmenin tek yolu, neye dayandığını görebilmektir. Burada her yanıt kaynaklarıyla
            birlikte gelir.
          </p>
          <ul class="mt-8 space-y-6">
            <li v-for="point in ASSISTANT_POINTS" :key="point.title" class="flex gap-3">
              <CheckCircleIcon class="mt-0.5 h-6 w-6 shrink-0 text-[var(--color-accent)]" />
              <div>
                <h3 class="font-semibold">{{ point.title }}</h3>
                <p class="mt-1 text-sm leading-relaxed text-[var(--color-text-muted)]">{{ point.body }}</p>
              </div>
            </li>
          </ul>
          <p class="mt-8 text-sm font-medium text-[var(--color-text-muted)]">Sorabilecekleriniz:</p>
          <ul class="mt-3 flex flex-wrap gap-2">
            <li
              v-for="example in EXAMPLES" :key="example"
              class="rounded-full border border-[var(--color-border)] bg-[var(--color-bg)] px-3 py-1.5 text-sm"
            >
              {{ example }}
            </li>
          </ul>
        </div>
        <div>
          <ScreenFrame
            :src="chatImage"
            alt="AI Sohbet ekranı: bir Yargıtay kararı hakkında sorulan soru ve cümlelerinin sonunda kaynak işaretleri bulunan yanıt"
          />
          <p class="mt-3 text-center text-xs text-[var(--color-text-muted)]">
            Bir karar hakkında sorulan gerçek bir soru ve yapay zekânın o karardan yazdığı yanıt.
          </p>
        </div>
      </div>
    </section>

    <!-- ========================================================= Workflow -->
    <section id="workflow" class="scroll-mt-16 py-20">
      <div :class="container">
        <div class="max-w-3xl">
          <p :class="eyebrow">Günlük iş</p>
          <h2 :class="heading">Okuması uzun süren işler kısalır</h2>
        </div>

        <div class="mt-14 grid grid-cols-1 items-center gap-12" :class="imageThenText">
          <ScreenFrame :src="decisionImage" alt="Karar sayfası: yapay zekâ özeti, uyuşmazlık konusu, sonuç ve kararın tam metni" />
          <div class="space-y-10">
            <div class="flex gap-4">
              <span :class="iconTile"><DocumentTextIcon class="h-5 w-5" /></span>
              <div>
                <h3 class="text-lg font-semibold">Kararı açmadan ne dediğini görün</h3>
                <p class="mt-1.5 leading-relaxed text-[var(--color-text-muted)]">
                  Özet, uyuşmazlık konusu ve sonuç kararın üstünde durur; yapay zekâ tarafından yazıldığı belirtilir ve
                  tam metin hemen altındadır. Özette geçip kararda bulunmayan bir numara olursa ayrıca uyarılırsınız.
                </p>
              </div>
            </div>
            <div class="flex gap-4">
              <span :class="iconTile"><FolderOpenIcon class="h-5 w-5" /></span>
              <div>
                <h3 class="text-lg font-semibold">Bulduğunuzu kaybetmeyin</h3>
                <p class="mt-1.5 leading-relaxed text-[var(--color-text-muted)]">
                  Kararı not ve etiketle kütüphanenize kaydedin ya da doğrudan ilgili dosyaya bağlayın. O karar
                  hakkında soru sormak da tek tıktır.
                </p>
              </div>
            </div>
          </div>
        </div>

        <div class="mt-20 grid grid-cols-1 items-center gap-12" :class="textThenImage">
          <div class="flex gap-4 lg:order-1">
            <span :class="iconTile"><PencilSquareIcon class="h-5 w-5" /></span>
            <div>
              <h3 class="text-lg font-semibold">Dilekçeyi emsalleriyle birlikte yazın</h3>
              <p class="mt-1.5 leading-relaxed text-[var(--color-text-muted)]">
                Şablonu dosya bilgileriyle doldurun; uyuşmazlığın konusunu yazıp emsal kararları yanında görün ve
                atfını imlecin olduğu yere ekleyin. İsterseniz açıklamalar bölümü için yapay zekâdan öneri alın: öneri,
                siz ekleyene kadar taslağa girmez. Taslak kendiliğinden kaydedilir ve Word olarak iner.
              </p>
            </div>
          </div>
          <ScreenFrame
            class="lg:order-2" :src="draftImage"
            alt="Dilekçe düzenleyici: şablondan oluşturulmuş dava dilekçesi taslağı ve yanında önerilen emsal kararlar"
          />
        </div>

        <div class="mt-20 grid grid-cols-1 items-center gap-12" :class="imageThenText">
          <ScreenFrame :src="mattersImage" alt="Dosyalarım ekranı: aşamalarına göre sütunlara dizilmiş dosyalar" />
          <div class="flex gap-4">
            <span :class="iconTile"><ClockIcon class="h-5 w-5" /></span>
            <div>
              <h3 class="text-lg font-semibold">Dosyalar ve süreler gözünüzün önünde</h3>
              <p class="mt-1.5 leading-relaxed text-[var(--color-text-muted)]">
                Dosyalarınızı ön incelemeden kapanışa kadar aşamalarına göre izleyin. Süreleri göreve çevirin; son güne
                yedi gün ve bir gün kala, bir de o gün hatırlatılır. Hatırlatma bir kolaylıktır: sürelerin takibi yine
                sizdedir.
              </p>
            </div>
          </div>
        </div>
        <p class="mt-4 text-xs text-[var(--color-text-muted)]">Dosya panosundaki dosyalar ve kişiler örnektir.</p>
      </div>
    </section>

    <!-- ============================================================ Trust -->
    <section id="trust" :class="[band, 'scroll-mt-16 py-20']">
      <div :class="container">
        <p :class="[eyebrow, 'flex items-center gap-1.5']"><ShieldCheckIcon class="h-4 w-4" />Güven</p>
        <h2 :class="[heading, 'max-w-3xl']">Bir yanıt size gelmeden önce neler olur</h2>
        <ol class="mt-12 grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4">
          <li
            v-for="(step, index) in TRUST_STEPS" :key="step.title"
            class="rounded-xl border border-[var(--color-border)] bg-[var(--color-bg)] p-5"
          >
            <span
              class="flex h-8 w-8 items-center justify-center rounded-full bg-[var(--color-primary)] text-sm font-semibold text-[var(--color-primary-contrast)]"
            >
              {{ index + 1 }}
            </span>
            <h3 class="mt-4 font-semibold">{{ step.title }}</h3>
            <p class="mt-1.5 text-sm leading-relaxed text-[var(--color-text-muted)]">{{ step.body }}</p>
          </li>
        </ol>
      </div>
    </section>

    <!-- ============================================================ Plans -->
    <section id="plans" class="scroll-mt-16 py-20">
      <div :class="container">
        <div class="mx-auto max-w-3xl text-center">
          <p :class="eyebrow">Planlar</p>
          <h2 :class="heading">Arama herkese sınırsız</h2>
          <p :class="lead">
            Karar ve mevzuat araması, kütüphane, dosyalar, görevler ve hesaplama araçları her planda sınırsızdır.
            Planlar, aylık yapay zekâ kullanımı ve belge yükleme hakkıyla ayrılır.
          </p>
        </div>
        <ul v-if="catalogue" class="mx-auto mt-12 grid max-w-5xl grid-cols-1 gap-5 md:grid-cols-3">
          <li
            v-for="plan in catalogue.plans" :key="plan.key"
            class="relative flex flex-col rounded-xl border bg-[var(--color-surface)] p-6"
            :class="plan.key === HIGHLIGHTED_PLAN
              ? 'border-[var(--color-primary)] shadow-lg ring-1 ring-[var(--color-primary)]' : 'border-[var(--color-border)]'"
          >
            <h3 class="text-lg font-semibold">{{ PLAN_NAMES[plan.key] ?? plan.key }}</h3>
            <p class="mt-1 text-sm text-[var(--color-text-muted)]">{{ PLAN_AUDIENCE[plan.key] }}</p>
            <ul class="mt-6 space-y-3 border-t border-[var(--color-border)] pt-6 text-sm">
              <li class="flex gap-2.5">
                <CheckIcon class="mt-0.5 h-4 w-4 shrink-0 text-[var(--color-accent)]" />
                <span>Sınırsız arama, kütüphane, dosya ve görev</span>
              </li>
              <li v-for="kind in catalogue.kinds" :key="kind.kind" class="flex gap-2.5">
                <CheckIcon class="mt-0.5 h-4 w-4 shrink-0 text-[var(--color-accent)]" />
                <span>
                  {{ kind.label }}:
                  <strong>{{ plan.limits[kind.kind] === null ? 'sınırsız' : `ayda ${plan.limits[kind.kind]}` }}</strong>
                </span>
              </li>
            </ul>
            <router-link v-if="plan.key === 'free'" to="/register" :class="[primaryButton, 'mt-6']">Ücretsiz başla</router-link>
            <p v-else class="mt-6 text-xs text-[var(--color-text-muted)]">Fiyatı ve satın alma henüz açılmadı.</p>
          </li>
        </ul>
        <p class="mt-8 text-center text-sm text-[var(--color-text-muted)]">Haklar her ayın ilk günü yenilenir.</p>
      </div>
    </section>

    <!-- ========================================================== Roadmap -->
    <section id="roadmap" :class="[band, 'scroll-mt-16 py-20']">
      <div :class="container">
        <div class="max-w-3xl">
          <p :class="eyebrow">Yol haritası</p>
          <h2 :class="heading">Bugün olan ve sırada olan</h2>
          <p :class="lead">Hazır olmayanı hazır gibi göstermiyoruz. Soldakiler bugün çalışır; sağdakiler üzerinde çalışılıyor.</p>
        </div>
        <div class="mt-12 grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div class="rounded-xl border border-[var(--color-border)] bg-[var(--color-bg)] p-6">
            <h3 class="flex items-center gap-2 text-lg font-semibold">
              <CheckCircleIcon class="h-6 w-6 text-[var(--color-accent)]" />Bugün kullanılabilir
            </h3>
            <ul class="mt-5 space-y-3">
              <li v-for="item in TODAY" :key="item" class="flex gap-2.5">
                <CheckIcon class="mt-1 h-4 w-4 shrink-0 text-[var(--color-accent)]" />{{ item }}
              </li>
            </ul>
          </div>
          <div class="rounded-xl border border-dashed border-[var(--color-border)] bg-[var(--color-bg)] p-6">
            <h3 class="flex items-center gap-2 text-lg font-semibold">
              <ClockIcon class="h-6 w-6 text-[var(--color-text-muted)]" />Sırada
            </h3>
            <ul class="mt-5 space-y-3">
              <li v-for="item in NEXT" :key="item" class="flex gap-2.5">
                <span class="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--color-text-muted)]" />{{ item }}
              </li>
            </ul>
          </div>
        </div>
      </div>
    </section>

    <!-- ============================================================== FAQ -->
    <section id="faq" class="scroll-mt-16 py-20">
      <div :class="[container, 'max-w-3xl']">
        <h2 :class="[heading, 'mt-0']">Sık sorulanlar</h2>
        <div class="mt-8 divide-y divide-[var(--color-border)] border-y border-[var(--color-border)]">
          <details v-for="item in FAQ" :key="item.q" class="group py-4">
            <summary class="flex cursor-pointer list-none items-center justify-between gap-4 font-medium">
              {{ item.q }}
              <span class="text-xl leading-none text-[var(--color-text-muted)] transition-transform group-open:rotate-45" aria-hidden="true">+</span>
            </summary>
            <p class="mt-3 leading-relaxed text-[var(--color-text-muted)]">{{ item.a }}</p>
          </details>
        </div>
        <p class="mt-6 text-sm">
          <router-link to="/yardim" class="underline text-[var(--color-primary)]">Tüm yardım konuları</router-link>
        </p>
      </div>
    </section>

    <!-- ============================================================== CTA -->
    <section class="py-16" style="background: #1e3a5f">
      <div :class="[container, 'flex flex-col items-center gap-5 text-center']">
        <h2 class="text-3xl font-semibold tracking-tight text-white">Bir sonraki araştırmanızı burada yapın</h2>
        <p class="text-lg" style="color: #c9d6e6">Hesap açmak ücretsizdir; arama için bir sınır yoktur.</p>
        <router-link
          to="/register"
          class="inline-flex items-center justify-center rounded-lg bg-white px-6 py-3 text-sm font-semibold shadow-sm hover:bg-neutral-100"
          style="color: #1e3a5f"
        >
          Ücretsiz hesap oluştur
        </router-link>
      </div>
    </section>
  </div>
</template>
