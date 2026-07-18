<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { login } from '../api'

const router = useRouter()
const phone = ref('')
const password = ref('')
const submitting = ref(false)
const error = ref('')

async function submit() {
  submitting.value = true
  error.value = ''
  try {
    await login(phone.value, password.value)
    await router.push({ name: 'frontdesk' })
  } catch {
    error.value = '账号或密码错误'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <main class="min-h-screen bg-[#f7f4ee] text-[#1e2722]">
    <section class="mx-auto flex min-h-screen w-full max-w-[440px] flex-col px-5 py-8">
      <header class="pt-12">
        <p class="text-sm font-semibold text-[#1f6f50]">commentMate</p>
        <h1 class="mt-3 text-3xl font-semibold">前台登录</h1>
        <p class="mt-3 text-base leading-7 text-[#5d665f]">登录后为离店顾客生成评价二维码。</p>
      </header>

      <form class="mt-10 space-y-5" @submit.prevent="submit">
        <label class="block">
          <span class="text-sm font-medium">账号</span>
          <input v-model="phone" type="tel" autocomplete="username" required class="mt-2 h-14 w-full rounded-lg border border-[#cbc3b6] bg-white px-4 text-base outline-none focus:border-[#1f6f50]" />
        </label>
        <label class="block">
          <span class="text-sm font-medium">密码</span>
          <input v-model="password" type="password" autocomplete="current-password" required class="mt-2 h-14 w-full rounded-lg border border-[#cbc3b6] bg-white px-4 text-base outline-none focus:border-[#1f6f50]" />
        </label>
        <p v-if="error" role="alert" class="rounded-lg bg-[#fff0ed] px-4 py-3 text-sm text-[#9a3412]">{{ error }}</p>
        <button type="submit" class="h-14 w-full rounded-lg bg-[#1f6f50] text-lg font-semibold text-white disabled:bg-[#b7c5bd]" :disabled="submitting || !phone.trim() || !password">
          {{ submitting ? '正在登录...' : '登录' }}
        </button>
      </form>
      <p class="mt-auto pt-8 text-center text-xs text-[#788078]">commentMate</p>
    </section>
  </main>
</template>
