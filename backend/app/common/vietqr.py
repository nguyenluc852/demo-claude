"""Local VietQR account-transfer payload and PNG rendering."""

from binascii import crc_hqx
from io import BytesIO

from PIL import Image, ImageDraw
from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel

from app.core.constants import VietQr
from app.schemas.building import BuildingPayment

_QUIET_ZONE = 4
_CRC_INITIAL = 0xFFFF


def _tlv(tag: str, value: str) -> str:
    return f"{tag}{len(value):02d}{value}"


def account_transfer_payload(payment: BuildingPayment) -> str:
    account = _tlv("00", payment.bank_bin) + _tlv("01", payment.account_number)
    acquirer = _tlv("00", VietQr.GUID) + _tlv("01", account) + _tlv("02", VietQr.ACCOUNT_TRANSFER)
    static_transfer = (
        _tlv("00", "01")
        + _tlv("01", "11")
        + _tlv("38", acquirer)
        + _tlv("53", VietQr.CURRENCY)
        + _tlv("58", VietQr.COUNTRY)
        + "6304"
    )
    return f"{static_transfer}{crc_hqx(static_transfer.encode('ascii'), _CRC_INITIAL):04X}"


def qr_png(payload: str) -> bytes:
    code = QRCode(None, QRErrorCorrectLevel.M)
    code.addData(payload)
    code.make()
    count = code.getModuleCount()
    pixel = VietQr.QR_SIZE // (count + 2 * _QUIET_ZONE)
    side = (count + 2 * _QUIET_ZONE) * pixel
    image = Image.new("1", (side, side), 1)
    draw = ImageDraw.Draw(image)
    for row in range(count):
        for col in range(count):
            if code.isDark(row, col):
                x = (col + _QUIET_ZONE) * pixel
                y = (row + _QUIET_ZONE) * pixel
                draw.rectangle((x, y, x + pixel - 1, y + pixel - 1), fill=0)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
