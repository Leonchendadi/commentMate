import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { getCurrentStore } from '../api'
import FrontdeskView from './FrontdeskView.vue'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('../api', () => ({
  getCurrentStore: vi.fn(),
  createQrCode: vi.fn(),
}))

const storePayload = {
  id: 'store',
  name: '内部验收酒店',
  status: 'enabled',
  sellingPoints: [
    { id: 'clean', name: '卫生干净', default_selected: true },
    { id: 'frontdesk', name: '前台热情', default_selected: true },
    { id: 'parking', name: '停车方便', default_selected: true },
    { id: 'breakfast', name: '早餐不错', default_selected: false },
  ],
  defaultSellingPointIds: ['clean', 'frontdesk', 'parking'],
}

describe('FrontdeskView', () => {
  beforeEach(() => {
    vi.mocked(getCurrentStore).mockResolvedValue(storePayload)
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('randomly preselects three selling points instead of using configured defaults', async () => {
    vi.spyOn(Math, 'random').mockReturnValue(0)
    const wrapper = mount(FrontdeskView)
    await flushPromises()

    const buttons = wrapper.findAll('section.mt-5 button')
    expect(buttons.map((button) => button.text())).toEqual([
      '卫生干净',
      '前台热情',
      '停车方便',
      '早餐不错',
    ])
    expect(buttons[0]!.attributes('disabled')).toBeDefined()
    expect(buttons.slice(1).every((button) => button.classes().includes('bg-[#227c57]'))).toBe(
      true,
    )
  })

  it('preselects every selling point when fewer than three are available', async () => {
    vi.mocked(getCurrentStore).mockResolvedValue({
      id: 'store',
      name: '内部验收酒店',
      status: 'enabled',
      sellingPoints: [
        { id: 'clean', name: '卫生干净', default_selected: true },
        { id: 'quiet', name: '房间安静', default_selected: false },
      ],
      defaultSellingPointIds: ['clean'],
    })
    const wrapper = mount(FrontdeskView)
    await flushPromises()

    expect(wrapper.text()).toContain('2 项')
    expect(
      wrapper
        .findAll('section.mt-5 button')
        .every((button) => button.classes().includes('bg-[#227c57]')),
    ).toBe(true)
  })

  it('does not allow more than three selling points', async () => {
    vi.spyOn(Math, 'random').mockReturnValue(0.99)
    const wrapper = mount(FrontdeskView)
    await flushPromises()

    const breakfast = wrapper.get('button:nth-child(4)')
    expect(breakfast.attributes('disabled')).toBeDefined()
    await breakfast.trigger('click')
    expect(wrapper.text()).toContain('3 项')
  })
})
