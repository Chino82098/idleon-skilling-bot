"""Text recognition with the OCR engine built into Windows."""

from __future__ import annotations

import asyncio

from .xpread import Frame

_engine = None


def _get_engine():
    global _engine
    if _engine is None:
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine

        _engine = OcrEngine.try_create_from_user_profile_languages() or OcrEngine.try_create_from_language(
            Language("en-US")
        )
        if _engine is None:
            raise RuntimeError("Windows has no text recognition language installed.")
    return _engine


def recognize(image: Frame) -> str:
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap

    engine = _get_engine()
    bitmap = SoftwareBitmap.create_copy_from_buffer(image.data, BitmapPixelFormat.BGRA8, image.width, image.height)

    async def run():
        return await engine.recognize_async(bitmap)

    return asyncio.run(run()).text
