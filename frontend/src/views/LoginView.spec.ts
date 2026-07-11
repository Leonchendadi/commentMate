import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import LoginView from './LoginView.vue'

const push = vi.fn()
const login = vi.fn()

vi.mock('vue-router', () => ({
  useRouter: () => ({ push }),
}))

vi.mock('../api', () => ({ login: (...args: unknown[]) => login(...args) }))

describe('LoginView', () => {
  beforeEach(() => {
    push.mockReset()
    login.mockReset()
  })

  it('logs the frontdesk account in and opens the workspace', async () => {
    login.mockResolvedValue(undefined)
    const wrapper = mount(LoginView)

    await wrapper.get('input[type="password"]').setValue('secret-value')
    await wrapper.get('form').trigger('submit')

    expect(login).toHaveBeenCalledWith('13800001111', 'secret-value')
    expect(push).toHaveBeenCalledWith({ name: 'frontdesk' })
  })

  it('shows one safe error for rejected credentials', async () => {
    login.mockRejectedValue(new Error('rejected'))
    const wrapper = mount(LoginView)

    await wrapper.get('input[type="password"]').setValue('bad-value')
    await wrapper.get('form').trigger('submit')
    await Promise.resolve()

    expect(wrapper.text()).toContain('账号或密码错误')
  })
})
