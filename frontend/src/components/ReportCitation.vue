<script setup lang="ts">
import { ref } from 'vue'

import { reportAnswer } from '@/api/chat'
import { errorDetail } from '@/api/client'

const props = defineProps<{ messageId: string }>()

const open = ref(false)
const note = ref('')
const sending = ref(false)
const sent = ref(false)
const error = ref('')

async function submit() {
  sending.value = true
  error.value = ''
  try {
    await reportAnswer(props.messageId, note.value.trim())
    sent.value = true
    open.value = false
  } catch (err) {
    error.value = errorDetail(err, 'Bildirim gönderilemedi.')
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <div class="mt-2 text-xs">
    <p v-if="sent" style="color: var(--color-accent)" role="status">✓ Bildiriminiz alındı; incelenecek. Teşekkürler.</p>
    <button
      v-else-if="!open" type="button" class="underline" style="color: var(--color-text-muted)" @click="open = true"
    >
      Hatalı atıf bildir
    </button>
    <form v-else class="rounded-lg border p-2" style="border-color: var(--color-border)" @submit.prevent="submit">
      <label :for="`report-${messageId}`" class="mb-1 block font-medium">Neresi yanlış?</label>
      <textarea
        :id="`report-${messageId}`" v-model="note" rows="2" maxlength="2000"
        placeholder="Örn. 2.1 numaralı atıf kaynakta böyle geçmiyor."
        class="w-full rounded border px-2 py-1"
        style="border-color: var(--color-border); background: var(--color-bg)"
      />
      <p class="my-1" style="color: var(--color-text-muted)">
        Bu yanıt, sorunuz ve kaynakları incelenmek üzere bize iletilir.
      </p>
      <p v-if="error" style="color: var(--color-danger)" role="alert">{{ error }}</p>
      <button
        type="submit" :disabled="sending" class="rounded border px-2 py-1 disabled:opacity-50"
        style="border-color: var(--color-border)"
      >
        {{ sending ? 'Gönderiliyor…' : 'Gönder' }}
      </button>
      <button type="button" class="ml-2" style="color: var(--color-text-muted)" @click="open = false">Vazgeç</button>
    </form>
  </div>
</template>
