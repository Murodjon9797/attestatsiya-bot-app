"""Bir martalik e'lonlar: data/elon/<id>/ papkasida rasm.png va matn.txt bo'lsa, bot ishga tushganda
uni barcha foydalanuvchilarga yuboradi. Har e'lon bazada belgilanadi, shuning uchun qayta ishga
tushishda yoki deployda takror yuborilmaydi."""
from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import FSInputFile

log = logging.getLogger(__name__)
DIR = Path(__file__).resolve().parent.parent / "data" / "elon"


async def _send(bot: Bot, uid: int, rasm: Path, matn: str, file_id: list) -> str:
    for _ in range(3):
        try:
            m = await bot.send_photo(uid, file_id[0] or FSInputFile(rasm), caption=matn, parse_mode=None)
            if not file_id[0] and m.photo:
                file_id[0] = m.photo[-1].file_id  # keyingilarga faylni qayta yuklamaymiz
            return "ok"
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 1)
        except TelegramForbiddenError:
            return "blocked"
        except Exception as e:  # noqa: BLE001
            log.warning("e'lon %s ga yetmadi: %s", uid, e)
            return "failed"
    return "failed"


async def run(bot: Bot, db) -> None:
    await asyncio.sleep(20)  # bot to'liq ishga tushsin
    if not DIR.exists():
        return
    db._exec("CREATE TABLE IF NOT EXISTS elonlar (id TEXT PRIMARY KEY, sent TEXT)")
    for d in sorted(p for p in DIR.iterdir() if p.is_dir()):
        rasm, matn_f = d / "rasm.png", d / "matn.txt"
        if not (rasm.exists() and matn_f.exists()):
            continue
        # Avval egallaymiz: ikki nusxa bir vaqtda ishlasa ham e'lon bir marta ketadi
        cur = db._exec("INSERT INTO elonlar (id, sent) VALUES (?, ?) ON CONFLICT(id) DO NOTHING", (d.name, "boshlandi"))
        if not (cur.rowcount or 0):
            continue
        matn = matn_f.read_text().strip()
        ids = db.user_ids()
        log.info("E'lon %s: %d ta foydalanuvchiga yuborilmoqda", d.name, len(ids))
        cnt = {"ok": 0, "blocked": 0, "failed": 0}
        file_id: list = [None]
        for uid in ids:
            cnt[await _send(bot, uid, rasm, matn, file_id)] += 1
            await asyncio.sleep(0.05)
        db._exec("UPDATE elonlar SET sent = ? WHERE id = ?", (f"ok={cnt['ok']} blok={cnt['blocked']} xato={cnt['failed']}", d.name))
        hisobot = (f"✅ E'lon yuborildi ({d.name})\n\nJami: {len(ids)}\nYetkazildi: {cnt['ok']}\n"
                   f"Botni bloklagan: {cnt['blocked']}\nXato: {cnt['failed']}")
        log.info(hisobot.replace("\n", " "))
        admins = set(db.admin_ids())
        admins |= {int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x.lstrip("-").isdigit()}
        for a in admins:
            try:
                await bot.send_message(a, hisobot, parse_mode=None)
            except Exception:  # noqa: BLE001
                pass
