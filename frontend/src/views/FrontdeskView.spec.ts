import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

import FrontdeskView from './FrontdeskView.vue'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('../api', () => ({
  getCurrentStore: vi.fn().mockResolvedValue({
    id: 'store',
    name: '内部验收酒店',
    status: 'enabled',
    sellingPoints: [
      { id: 'clean', name: '卫生干净' },
      { id: 'frontdesk', name: '前台热情' },
      { id: 'parking', name: '停车方便' },
      { id: 'breakfast', name: '早餐不错' },
    ],
    defaultSellingPointIds: ['clean', 'frontdesk', 'parking'],
  }),
  createQrCode: vi.fn(),
}))

describe('FrontdeskView', () => {
  it('does not allow more than three selling points', async () => {
    const wrapper = mount(FrontdeskView)
    await flushPromises()

    const breakfast = wrapper.get('button:nth-child(4)')
    expect(breakfast.attributes('disabled')).toBeDefined()
    await breakfast.trigger('click')
    expect(wrapper.text()).toContain('3 项')
  })
})
