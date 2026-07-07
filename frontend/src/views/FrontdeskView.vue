<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { createQrCode, getCurrentStore, getStats, type SellingPoint, type StatsPayload } from '../api'

const router = useRouter()
const storeName = ref('加载中')
const sellingPoints = ref<SellingPoint[]>([])
const selectedIds = ref<string[]>([])
const stats = ref<StatsPayload | null>(null)
const loading = ref(true)
const generating = ref(false)
const error = ref('')

const canGenerate = computed(() => selectedIds.value.length > 0 && !generating.value)

function togglePoint(pointId: string) {
  if (selectedIds.value.includes(pointId)) {
    selectedIds.value = selectedIds.value.filter((id) => id !== pointId)
    return
  }
  selectedIds.value = [...selectedIds.value, pointId]
}

async function generateQrCode() {
  if (!canGenerate.value) return
  generating.value = true
  error.value = ''
  try {
    const qr = await createQrCode(selectedIds.value)
    await router.push({ name: 'qrcode', params: { qrId: qr.id } })
  } catch {
    error.value = '生成失败，请稍后重试。'
  } finally {
    generating.value = false
  }
}

onMounted(async () => {
  try {
    const [store, summary] = await Promise.all([getCurrentStore(), getStats()])
    storeName.value = store.name
    sellingPoints.value = store.sellingPoints
    selectedIds.value = store.defaultSellingPointIds
    stats.value = summary
  } catch {
    error.value = '无法连接服务，请确认 API 已启动。'
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <main class="min-h-screen bg-[#f7f4ee] text-[#1e2722]">
    <section class="mx-auto flex min-h-screen w-full max-w-[440px] flex-col px-5 py-6">
      <header class="rounded-lg border border-[#dfd7ca] bg-white px-4 py-4 shadow-sm">
        <p class="text-sm text-[#6c756f]">当前门店</p>
        <h1 class="mt-1 text-2xl font-semibold tracking-normal">{{ storeName }}</h1>
        <div class="mt-4 flex items-center justify-between text-sm">
          <span class="rounded-full bg-[#e6f1eb] px-3 py-1 text-[#28664a]">今日离店高峰</span>
          <span class="text-[#6c756f]">前台快速生成</span>
        </div>
      </header>

      <section class="mt-5">
        <div class="flex items-end justify-between">
          <div>
            <h2 class="text-lg font-semibold">选择本次评价卖点</h2>
            <p class="mt-1 text-sm text-[#6c756f]">建议选择 2-3 项，顾客会看到完整好评。</p>
          </div>
          <span class="text-sm text-[#6c756f]">{{ selectedIds.length }} 项</span>
        </div>

        <div class="mt-4 grid grid-cols-2 gap-3">
          <button
            v-for="point in sellingPoints"
            :key="point.id"
            type="button"
            class="h-14 rounded-lg border px-4 text-left text-base font-medium transition"
            :class="
              selectedIds.includes(point.id)
                ? 'border-[#227c57] bg-[#227c57] text-white shadow-sm'
                : 'border-[#dfd7ca] bg-white text-[#1e2722]'
            "
            @click="togglePoint(point.id)"
          >
            {{ point.name }}
          </button>
        </div>
      </section>

      <section v-if="stats" class="mt-5 grid grid-cols-3 gap-2 text-center">
        <div class="rounded-lg border border-[#dfd7ca] bg-white py-3">
          <p class="text-xl font-semibold">{{ stats.qrcodeCount }}</p>
          <p class="text-xs text-[#6c756f]">生成</p>
        </div>
        <div class="rounded-lg border border-[#dfd7ca] bg-white py-3">
          <p class="text-xl font-semibold">{{ stats.scanCount }}</p>
          <p class="text-xs text-[#6c756f]">扫码</p>
        </div>
        <div class="rounded-lg border border-[#dfd7ca] bg-white py-3">
          <p class="text-xl font-semibold">{{ stats.copyCount }}</p>
          <p class="text-xs text-[#6c756f]">复制</p>
        </div>
      </section>

      <p v-if="error" class="mt-4 rounded-lg bg-[#fff0ed] px-4 py-3 text-sm text-[#9a3412]">
        {{ error }}
      </p>

      <div class="mt-auto pt-6">
        <button
          type="button"
          class="h-14 w-full rounded-lg bg-[#1f6f50] text-lg font-semibold text-white shadow-sm disabled:bg-[#b7c5bd]"
          :disabled="loading || !canGenerate"
          @click="generateQrCode"
        >
          {{ generating ? '正在生成...' : '生成顾客扫码二维码' }}
        </button>
      </div>
    </section>
  </main>
</template>
