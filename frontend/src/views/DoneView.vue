<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getVisit, type VisitPayload } from '../api'

const route = useRoute()
const router = useRouter()
const visit = ref<VisitPayload | null>(null)

const copiedBody = computed(() => {
  const reviewId = String(route.query.reviewId || visit.value?.copiedReviewId || '')
  return visit.value?.candidates.find((item) => item.id === reviewId)?.body || ''
})

onMounted(async () => {
  const visitId = String(route.query.visitId || '')
  if (!visitId) return
  visit.value = await getVisit(visitId)
})
</script>

<template>
  <main class="min-h-screen bg-[#f7f4ee] text-[#1e2722]">
    <section class="mx-auto flex min-h-screen w-full max-w-[440px] flex-col px-5 py-6">
      <header class="rounded-lg border border-[#dfd7ca] bg-white px-5 py-5 shadow-sm">
        <p class="text-sm font-semibold text-[#1f6f50]">评价已复制</p>
        <h1 class="mt-2 text-2xl font-semibold">下一步请回到订单评价页</h1>
        <p class="mt-3 text-base leading-7 text-[#5d665f]">把刚才复制的内容粘贴进去。</p>
      </header>

      <section class="mt-5 rounded-lg border border-[#dfd7ca] bg-white px-4 py-4">
        <p class="text-sm text-[#6c756f]">已复制内容</p>
        <p class="mt-3 text-base leading-7">{{ copiedBody || '已复制您选择的评价内容。' }}</p>
      </section>

      <div class="mt-auto pt-6">
        <button type="button" class="h-14 w-full rounded-lg bg-[#1f6f50] text-lg font-semibold text-white shadow-sm" @click="router.push('/')">
          我知道了
        </button>
      </div>
    </section>
  </main>
</template>
