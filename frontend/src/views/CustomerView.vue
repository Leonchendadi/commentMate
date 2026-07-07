<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { copyReview, createVisit, getVisit, type ReviewCandidate, type VisitPayload } from '../api'

const route = useRoute()
const router = useRouter()
const visit = ref<VisitPayload | null>(null)
const selectedReviewId = ref('')
const copying = ref(false)
const error = ref('')

const selectedReview = computed<ReviewCandidate | null>(() => {
  return visit.value?.candidates.find((item) => item.id === selectedReviewId.value) || null
})

async function copySelectedReview() {
  if (!visit.value || !selectedReview.value) return
  copying.value = true
  error.value = ''
  try {
    await copyText(selectedReview.value.body)
    const updated = await copyReview(visit.value.id, selectedReview.value.id)
    await router.push({
      name: 'done',
      query: { visitId: updated.id, reviewId: selectedReview.value.id },
    })
  } catch {
    error.value = '复制失败，请长按评价内容手动复制。'
  } finally {
    copying.value = false
  }
}

async function copyText(text: string) {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(text)
    return
  }

  const textarea = document.createElement('textarea')
  textarea.value = text
  textarea.setAttribute('readonly', 'true')
  textarea.style.position = 'fixed'
  textarea.style.opacity = '0'
  document.body.appendChild(textarea)
  textarea.select()
  const copied = document.execCommand('copy')
  document.body.removeChild(textarea)
  if (!copied) {
    throw new Error('copy failed')
  }
}

onMounted(async () => {
  try {
    const existingVisitId = sessionStorage.getItem(`commentmate:${route.params.qrId}`)
    const payload = existingVisitId
      ? await getVisit(existingVisitId)
      : await createVisit(String(route.params.qrId))
    sessionStorage.setItem(`commentmate:${route.params.qrId}`, payload.id)
    visit.value = payload
    selectedReviewId.value = payload.candidates[0]?.id || ''
  } catch {
    error.value = '这个评价二维码已过期，请联系前台重新生成。'
  }
})
</script>

<template>
  <main class="min-h-screen bg-[#f7f4ee] text-[#1e2722]">
    <section class="mx-auto flex min-h-screen w-full max-w-[440px] flex-col px-5 py-6">
      <header v-if="visit">
        <p class="text-sm text-[#6c756f]">{{ visit.storeName }}</p>
        <h1 class="mt-1 text-2xl font-semibold">选一条喜欢的评价</h1>
        <p class="mt-2 text-sm leading-6 text-[#6c756f]">复制后回到您的订单评价页粘贴即可。</p>
      </header>

      <section v-if="visit" class="mt-5 space-y-3">
        <button
          v-for="candidate in visit.candidates"
          :key="candidate.id"
          type="button"
          class="w-full rounded-lg border bg-white px-4 py-4 text-left transition"
          :class="selectedReviewId === candidate.id ? 'border-[#1f6f50] shadow-sm' : 'border-[#dfd7ca]'"
          @click="selectedReviewId = candidate.id"
        >
          <div class="flex items-center justify-between gap-3">
            <span class="rounded-full bg-[#e6f1eb] px-3 py-1 text-sm font-medium text-[#28664a]">
              {{ candidate.tone }}
            </span>
            <span v-if="selectedReviewId === candidate.id" class="text-sm font-semibold text-[#1f6f50]">已选</span>
          </div>
          <p class="mt-3 text-base leading-7">{{ candidate.body }}</p>
        </button>
      </section>

      <p v-if="error" class="mt-5 rounded-lg bg-[#fff0ed] px-4 py-3 text-sm text-[#9a3412]">{{ error }}</p>

      <div class="mt-auto pt-6">
        <button
          type="button"
          class="h-14 w-full rounded-lg bg-[#1f6f50] text-lg font-semibold text-white shadow-sm disabled:bg-[#b7c5bd]"
          :disabled="!selectedReview || copying"
          @click="copySelectedReview"
        >
          {{ copying ? '正在复制...' : '复制选中的评价' }}
        </button>
      </div>
    </section>
  </main>
</template>
