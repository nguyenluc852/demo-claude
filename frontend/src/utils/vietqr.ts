import { BUILDING_SETTINGS_FIELD, STRINGS } from '../constants'

const INVALID_QR = STRINGS.buildingSettings.invalidPaymentQr
const MAX_IMAGE_BYTES = 10 * 1024 * 1024
const MAX_IMAGE_SIDE = 2048
const ACCOUNT_NUMBER = new RegExp(`^${BUILDING_SETTINGS_FIELD.accountNumber}$`)

function readFields(data: string): Map<string, string> {
  const fields = new Map<string, string>()
  for (let offset = 0; offset < data.length;) {
    const header = data.slice(offset, offset + 4)
    const tag = header.slice(0, 2)
    const end = offset + 4 + Number(header.slice(2))
    if (!/^\d{4}$/.test(header) || end > data.length || fields.has(tag)) {
      throw new Error(INVALID_QR)
    }
    fields.set(tag, data.slice(offset + 4, end))
    offset = end
  }
  return fields
}

function checksum(data: string): string {
  // EMV QR uses CRC-16/CCITT-FALSE over the payload through the CRC field header.
  let crc = 0xffff
  for (const byte of new TextEncoder().encode(data)) {
    crc ^= byte << 8
    for (let bit = 0; bit < 8; bit++) {
      crc = ((crc << 1) ^ ((crc & 0x8000) ? 0x1021 : 0)) & 0xffff
    }
  }
  return crc.toString(16).toUpperCase().padStart(4, '0')
}

export function parseVietQr(payload: string) {
  const fields = readFields(payload)
  const expectedCrc = fields.get('63')?.toUpperCase()
  if (fields.get('00') !== '01' || fields.get('53') !== '704' || fields.get('58') !== 'VN' ||
      !expectedCrc || payload.slice(-8, -4) !== '6304' ||
      checksum(payload.slice(0, -4)) !== expectedCrc) {
    throw new Error(INVALID_QR)
  }

  const transfer = readFields(fields.get('38') ?? '')
  const account = readFields(transfer.get('01') ?? '')
  const bank_bin = account.get('00') ?? ''
  const account_number = account.get('01') ?? ''
  if (transfer.get('00') !== 'A000000727' || transfer.get('02') !== 'QRIBFTTA' ||
      !/^\d{6}$/.test(bank_bin) || !ACCOUNT_NUMBER.test(account_number)) {
    throw new Error(INVALID_QR)
  }
  return { bank_bin, account_number }
}

export async function readVietQrImage(file: File) {
  if (file.size > MAX_IMAGE_BYTES) {
    throw new Error(STRINGS.buildingSettings.paymentQrTooLarge)
  }

  const url = URL.createObjectURL(file)
  try {
    const image = new Image()
    image.src = url
    await image.decode()

    const scale = Math.min(1, MAX_IMAGE_SIDE / Math.max(image.naturalWidth, image.naturalHeight))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(image.naturalWidth * scale))
    canvas.height = Math.max(1, Math.round(image.naturalHeight * scale))
    const context = canvas.getContext('2d')
    if (!context) throw new Error(INVALID_QR)

    context.drawImage(image, 0, 0, canvas.width, canvas.height)
    const pixels = context.getImageData(0, 0, canvas.width, canvas.height)
    const { default: jsQR } = await import('jsqr')
    const result = jsQR(pixels.data, pixels.width, pixels.height)
    if (!result) throw new Error(INVALID_QR)
    return parseVietQr(result.data)
  } catch {
    throw new Error(INVALID_QR)
  } finally {
    URL.revokeObjectURL(url)
  }
}
