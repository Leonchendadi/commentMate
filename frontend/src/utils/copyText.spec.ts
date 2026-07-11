import { expect, it, vi } from 'vitest'

import { copyText } from './copyText'

it('falls back when the Clipboard API rejects the write', async () => {
  Object.defineProperty(window, 'isSecureContext', { value: true, configurable: true })
  Object.defineProperty(navigator, 'clipboard', {
    value: { writeText: vi.fn().mockRejectedValue(new Error('denied')) },
    configurable: true,
  })
  const legacyCopy = vi.fn().mockReturnValue(true)
  Object.defineProperty(document, 'execCommand', {
    value: legacyCopy,
    configurable: true,
  })

  await expect(copyText('真实入住评价')).resolves.toBeUndefined()
  expect(legacyCopy).toHaveBeenCalledWith('copy')
  expect(document.querySelector('textarea')).toBeNull()
})
