<script setup lang="ts">
const features = [
  {
    title: 'Karar ve mevzuat arama',
    text: 'Yargıtay, Danıştay, bölge adliye mahkemeleri ve Anayasa Mahkemesi kararları ile mevzuat tek bir aramada. Uyuşmazlığı kendi cümlelerinizle yazabilir, esas ve karar numarasıyla doğrudan bulabilirsiniz.',
  },
  {
    title: 'Kaynak gösteren yapay zekâ',
    text: 'Sorularınız dizindeki karar ve mevzuata dayanarak yanıtlanır. Her cümlenin hangi kaynağın hangi bölümüne dayandığı gösterilir; kaynaklarda bulunamayan atıflar ayrıca işaretlenir.',
  },
  {
    title: 'Belgeleriniz ve dilekçeleriniz',
    text: 'Kendi belgenizi yükleyip özetini ve kronolojisini çıkarın, ona benzeyen emsal kararları bulun. Şablondan dilekçe taslağı hazırlayıp Word olarak indirin.',
  },
  {
    title: 'Dosya ve süre takibi',
    text: 'Dosyalarınızı aşamalarına göre izleyin, kararları dosyaya bağlayın, süreleri görev olarak takip edin ve hatırlatma alın.',
  },
]
</script>

<template>
  <div class="mx-auto max-w-5xl px-4 sm:px-6">
    <section class="py-14 sm:py-20">
      <h1 class="max-w-3xl text-3xl font-semibold leading-tight sm:text-4xl">
        Türk hukukunda araştırma, kaynağı gösterilen yanıtlarla
      </h1>
      <p class="mt-4 max-w-2xl text-base" style="color: var(--color-text-muted)">
        Hukuk Asistanı, mahkeme kararlarını ve mevzuatı arar, sorularınızı bu kaynaklara dayanarak yanıtlar ve
        dayandığı bölümü gösterir. Avukatlar için bir araştırma ve dosya takip aracıdır.
      </p>
      <div class="mt-7 flex flex-wrap gap-3">
        <router-link
          to="/register" class="rounded-lg px-5 py-2.5 text-sm font-medium"
          style="background: var(--color-primary); color: var(--color-primary-contrast)"
        >
          Ücretsiz hesap oluştur
        </router-link>
        <router-link
          to="/fiyatlar" class="rounded-lg border px-5 py-2.5 text-sm font-medium"
          style="border-color: var(--color-border); background: var(--color-surface)"
        >
          Planları gör
        </router-link>
      </div>
    </section>

    <section class="grid gap-4 pb-12 sm:grid-cols-2" aria-label="Özellikler">
      <article
        v-for="feature in features" :key="feature.title" class="rounded-xl border p-5"
        style="border-color: var(--color-border); background: var(--color-surface)"
      >
        <h2 class="mb-2 text-base font-semibold">{{ feature.title }}</h2>
        <p class="text-sm" style="color: var(--color-text-muted)">{{ feature.text }}</p>
      </article>
    </section>

    <section
      class="mb-14 rounded-xl border p-5 text-sm" style="border-color: var(--color-border); background: var(--color-surface)"
    >
      <h2 class="mb-2 text-base font-semibold">Neye güvenebilirsiniz, neye güvenmemelisiniz</h2>
      <ul class="list-disc space-y-1.5 pl-5" style="color: var(--color-text-muted)">
        <li>Yanıtlar yalnızca dizindeki kaynaklara dayanır; ilgili kaynak yoksa bunu söyler.</li>
        <li>Atıf denetimi, yanıttaki numaraların kaynaklarda geçtiğini gösterir; kaynağın doğru yorumlandığını göstermez.</li>
        <li>Dizin, resmî sitelerdeki kararların tamamını içermeyebilir. Bir kararın bulunmaması, öyle bir karar olmadığı anlamına gelmez.</li>
        <li>Hukuk Asistanı hukuki tavsiye vermez. Kullanmadan önce kaynağın kendisini okuyun.</li>
      </ul>
    </section>
  </div>
</template>
