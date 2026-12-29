import { describe, expect, it } from 'vitest'

import { parseVietQr } from './vietqr'

const accountQr = '00020101021138530010A0000007270123000697043601090000012340208QRIBFTTA53037045802VN63041FDC'

describe('parseVietQr', () => {
  it('reads a VietQR account and keeps leading zeroes', () => {
    expect(parseVietQr(accountQr)).toEqual({
      bank_bin: '970436',
      account_number: '000001234',
    })
  })

  it.each([
    'https://example.com/qrcode',
    accountQr.slice(0, -1),
    accountQr.replace('000001234', '000001235'),
  ])('rejects unrelated or corrupted payloads', (value) => {
    expect(() => parseVietQr(value)).toThrow()
  })
})
