<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getQrCode, type QrPayload } from '../api'

const route = useRoute()
const router = useRouter()
const qr = ref<QrPayload | null>(null)
const error = ref('')

onMounted(async () => {
  try {
    qr.value = await getQrCode(String(route.params.qrId))
  } catch {
    error.value = '二维码不存在，请返回重新生成。'
  }
})
</script>

<template>
  <main class="min-h-screen bg-[#f7f4ee] text-[#1e2722]">
    <section class="mx-auto flex min-h-screen w-full max-w-[440px] flex-col px-5 py-6">
      <button class="self-start text-sm font-medium text-[#1f6f50]" type="button" @click="router.push('/')">
        返回修改卖点
      </button>

      <section v-if="qr" class="mt-5 rounded-lg border border-[#dfd7ca] bg-white px-5 py-5 text-center shadow-sm">
        <p class="text-sm text-[#6c756f]">{{ qr.storeName }}</p>
        <h1 class="mt-1 text-2xl font-semibold">请顾客扫码</h1>
        <img :src="qr.qrCodeDataUrl" alt="顾客评价二维码" class="mx-auto mt-5 h-64 w-64 rounded-lg border border-[#dfd7ca]" />
        <div class="mt-4 flex flex-wrap justify-center gap-2">
          <span v-for="name in qr.sellingPointNames" :key="name" class="rounded-full bg-[#e6f1eb] px-3 py-1 text-sm text-[#28664a]">
            {{ name }}
          </span>
        </div>
      </section>

      <section v-if="qr" class="mt-5 rounded-lg border border-[#dfd7ca] bg-white px-4 py-4">
        <p class="text-sm text-[#6c756f]">前台话术</p>
        <p class="mt-2 text-lg leading-7">{{ qr.frontdeskScript }}</p>
      </section>

      <a
        v-if="qr"
        :href="qr.customerUrl"
        class="mt-4 block rounded-lg border border-[#1f6f50] bg-white px-4 py-4 text-center font-semibold text-[#1f6f50]"
      >
        模拟顾客扫码入口
      </a>

      <p v-if="error" class="mt-5 rounded-lg bg-[#fff0ed] px-4 py-3 text-sm text-[#9a3412]">{{ error }}</p>
    </section>
  </main>
</template>
