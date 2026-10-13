<script setup lang="ts">
const topics = [
  {
    q: 'Arama nasıl çalışır?',
    a: 'Arama kutusuna anahtar kelime ya da uyuşmazlığı anlatan bir cümle yazabilirsiniz. Tam bir ifadeyi aramak için tırnak içine alın: "kira bedeli". Bir kararı esas ve karar numarasıyla bulmak için arama kutusunun altındaki "Esas/Karar No ile doğrudan bul" bölümünü kullanın. Arama önce kendi dizinimizde yapılır; orada sonuç yoksa resmî siteler de aranır.',
  },
  {
    q: 'Dizinde hangi kaynaklar var?',
    a: 'Yargıtay, Danıştay, bölge adliye ve ilk derece mahkemeleri (UYAP Emsal), Anayasa Mahkemesi kararları ve mevzuat. Her kaynağın en son ne zaman güncellendiği arama sayfasında yazar. Dizin, resmî sitelerdeki kararların tamamını içermeyebilir.',
  },
  {
    q: 'Yapay zekâ yanıtlarına ne kadar güvenebilirim?',
    a: 'Yanıtlar yalnızca size gösterilen kaynaklara dayanır ve her cümlenin sonunda hangi kaynağın hangi bölümüne dayandığı işaretlenir. Yanıtın altındaki denetim, yanıtta geçen karar, kanun ve madde numaralarının kaynaklarda bulunup bulunmadığını söyler; kaynağın doğru yorumlanıp yorumlanmadığını söylemez. Her zaman kaynağın kendisini okuyun. Yanlış olduğunu düşündüğünüz bir atfı yanıtın altındaki "Hatalı atıf bildir" bağlantısıyla bize iletebilirsiniz.',
  },
  {
    q: 'Yüklediğim belgeleri kim görür?',
    a: 'Yalnızca siz. Belgenizin özeti ya da onunla ilgili bir soru için metin yapay zekâ sağlayıcısına gönderilirken T.C. kimlik numaraları, IBAN, telefon ve e-posta adresleri maskelenir; adlar maskelenmez. Ayrıntılar Gizlilik Politikası ve KVKK Aydınlatma Metni\'nde.',
  },
  {
    q: 'Aylık hakkım doldu, ne olur?',
    a: 'Arama, kütüphane, dosyalar ve görevler çalışmaya devam eder. Hakkı dolan özellik (örneğin AI Sohbet) ayın ilk günü yeniden açılır. Kalan hakkınızı Ayarlar sayfasında görebilirsiniz.',
  },
  {
    q: 'UYAP bağlantısı nasıl kurulur?',
    a: 'Ayarlar sayfasında bir cihaz anahtarı oluşturup tarayıcı eklentisine yapıştırırsınız. Eklenti yalnızca UYAP Avukat Portal\'da zaten görüntülediğiniz bilgileri okur; e-imzanıza erişmez ve UYAP\'a hiçbir şey yazmaz.',
  },
  {
    q: 'Hesabımı nasıl silerim?',
    a: 'Ayarlar sayfasının en altındaki "Hesabı sil" bölümünden. Hesabınızla birlikte dosyalarınız, kütüphaneniz, sohbetleriniz, taslaklarınız ve yüklediğiniz belgeler kalıcı olarak silinir.',
  },
]
</script>

<template>
  <div class="mx-auto max-w-3xl px-4 py-10 sm:px-6">
    <h1 class="mb-6 text-2xl font-semibold">Yardım</h1>
    <div class="space-y-3">
      <details
        v-for="topic in topics" :key="topic.q" class="rounded-xl border p-4"
        style="border-color: var(--color-border); background: var(--color-surface)"
      >
        <summary class="cursor-pointer text-sm font-semibold">{{ topic.q }}</summary>
        <p class="mt-2 text-sm" style="color: var(--color-text-muted)">{{ topic.a }}</p>
      </details>
    </div>
  </div>
</template>
