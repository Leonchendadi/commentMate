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

  it('starts with an empty editable phone field', () => {
    const wrapper = mount(LoginView)
    const phoneInput = wrapper.get('input[type="tel"]')

    expect(phoneInput.attributes('readonly')).toBeUndefined()
    expect((phoneInput.element as HTMLInputElement).value).toBe('')
  })

  it('requires both phone and password before enabling login', async () => {
    const wrapper = mount(LoginView)
    const phoneInput = wrapper.get('input[type="tel"]')
    const passwordInput = wrapper.get('input[type="password"]')
    const submitButton = wrapper.get('button[type="submit"]')

    expect(phoneInput.attributes('required')).toBeDefined()
    expect(submitButton.attributes('disabled')).toBeDefined()

    await passwordInput.setValue('secret-value')
    expect(submitButton.attributes('disabled')).toBeDefined()

    await phoneInput.setValue('13878874988')
    expect(submitButton.attributes('disabled')).toBeUndefined()
  })

  it('logs the entered frontdesk account in and opens the workspace', async () => {
    login.mockResolvedValue(undefined)
    const wrapper = mount(LoginView)

    await wrapper.get('input[type="tel"]').setValue('13878874988')
    await wrapper.get('input[type="password"]').setValue('secret-value')
    await wrapper.get('form').trigger('submit')

    expect(login).toHaveBeenCalledWith('13878874988', 'secret-value')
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
