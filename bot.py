import os
import json
import re
import asyncio
from datetime import datetime, timedelta

from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    Message,
    CallbackQuery,
    ChatPermissions,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

load_dotenv()

BOT_TOKEN = os.getenv("8856631292:AAExdOka3uiEiH0ATOQuc1Uy57qGUqi9zYU")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "dezaan")
MUTE_MINUTES = int(os.getenv("MUTE_MINUTES", "60"))

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN missing in .env")

bot = Bot(BOT_TOKEN)
dp = Dispatcher()

DATA_FILE = "data.json"

admin_login = set()
waiting_password = set()
waiting_word = set()
pending_word = {}

URL_REGEX = re.compile(
    r"(https?://|www\.|t\.me/|telegram\.me/|@\w+)",
    re.IGNORECASE
)


def load_data():
    if not os.path.exists(DATA_FILE):
        return {"warnings": {}, "words": {}}

    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {"warnings": {}, "words": {}}


def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def admin_panel():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Add Word", callback_data="set_word")],
        [InlineKeyboardButton(text="📋 Word List", callback_data="word_list")],
        [InlineKeyboardButton(text="🗑 Delete Word", callback_data="delete_word")]
    ])


async def is_owner(chat_id: int, user_id: int):
    member = await bot.get_chat_member(chat_id, user_id)
    return member.status == "creator"


async def is_admin_or_owner(chat_id: int, user_id: int):
    member = await bot.get_chat_member(chat_id, user_id)
    return member.status in ["creator", "administrator"]


async def add_warn(chat_id: int, user_id: int):
    data = load_data()
    cid = str(chat_id)
    uid = str(user_id)

    data["warnings"].setdefault(cid, {})
    data["warnings"][cid][uid] = data["warnings"][cid].get(uid, 0) + 1

    save_data(data)
    return data["warnings"][cid][uid]


async def remove_warn(chat_id: int, user_id: int):
    data = load_data()
    cid = str(chat_id)
    uid = str(user_id)

    data["warnings"].setdefault(cid, {})
    old = data["warnings"][cid].get(uid, 0)
    data["warnings"][cid][uid] = max(0, old - 1)

    save_data(data)
    return data["warnings"][cid][uid]


async def warn_or_mute(message: Message, reason: str):
    count = await add_warn(message.chat.id, message.from_user.id)

    try:
        await message.delete()
    except:
        pass

    if count >= 3:
        until = datetime.now() + timedelta(minutes=MUTE_MINUTES)

        await bot.restrict_chat_member(
            chat_id=message.chat.id,
            user_id=message.from_user.id,
            permissions=ChatPermissions(can_send_messages=False),
            until_date=until
        )

        await message.answer(
            f"🔇 {message.from_user.mention_html()} muted for {MUTE_MINUTES} minutes.\nReason: {reason}",
            parse_mode="HTML"
        )
    else:
        await message.answer(
            f"⚠️ {message.from_user.mention_html()} warned {count}/3\nReason: {reason}",
            parse_mode="HTML"
        )


@dp.message(Command("start"))
async def start_cmd(message: Message):
    await message.answer("✅ Bot working. Add me as admin in group.")


@dp.message(Command("admin"))
async def admin_cmd(message: Message):
    if message.chat.type not in ["group", "supergroup"]:
        await message.answer("Group me use karo.")
        return

    if not await is_admin_or_owner(message.chat.id, message.from_user.id):
        await message.answer("❌ Only admin/owner.")
        return

    waiting_password.add(message.from_user.id)
    await message.answer("🔐 Admin password send karo:")


@dp.callback_query(F.data == "set_word")
async def set_word(call: CallbackQuery):
    if call.from_user.id not in admin_login:
        await call.answer("Login first", show_alert=True)
        return

    waiting_word.add(call.from_user.id)
    await call.message.answer("Jo word block karna hai wo send karo:")
    await call.answer()


@dp.callback_query(F.data == "activate_word")
async def activate_word(call: CallbackQuery):
    user_id = call.from_user.id

    if user_id not in admin_login:
        await call.answer("Login first", show_alert=True)
        return

    if user_id not in pending_word:
        await call.answer("No pending word", show_alert=True)
        return

    data = load_data()
    chat_id = pending_word[user_id]["chat_id"]
    word = pending_word[user_id]["word"]

    data["words"].setdefault(chat_id, [])

    if word not in data["words"][chat_id]:
        data["words"][chat_id].append(word)

    save_data(data)
    pending_word.pop(user_id, None)

    await call.message.answer(f"✅ Word activated: `{word}`", parse_mode="Markdown")
    await call.answer()


@dp.callback_query(F.data == "cancel_word")
async def cancel_word(call: CallbackQuery):
    pending_word.pop(call.from_user.id, None)
    await call.message.answer("❌ Word cancelled")
    await call.answer()


@dp.callback_query(F.data == "word_list")
async def word_list(call: CallbackQuery):
    data = load_data()
    words = data["words"].get(str(call.message.chat.id), [])

    if not words:
        await call.message.answer("No blocked words.")
    else:
        await call.message.answer("📋 Blocked Words:\n" + "\n".join(f"- {w}" for w in words))

    await call.answer()


@dp.callback_query(F.data == "delete_word")
async def delete_word_btn(call: CallbackQuery):
    await call.message.answer("Delete ke liye use karo:\n`/delword wordname`", parse_mode="Markdown")
    await call.answer()


@dp.message(Command("delword"))
async def del_word(message: Message):
    if message.from_user.id not in admin_login:
        await message.answer("Pehle /admin se login karo.")
        return

    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Use: `/delword wordname`", parse_mode="Markdown")
        return

    word = parts[1].lower().strip()
    data = load_data()
    chat_id = str(message.chat.id)

    if word in data["words"].get(chat_id, []):
        data["words"][chat_id].remove(word)
        save_data(data)
        await message.answer(f"✅ Deleted: `{word}`", parse_mode="Markdown")
    else:
        await message.answer("Word list me nahi mila.")


@dp.message(Command("devesh"))
async def devesh_command(message: Message):
    if message.chat.type not in ["group", "supergroup"]:
        return

    if not await is_admin_or_owner(message.chat.id, message.from_user.id):
        await message.answer("❌ Only admin/owner.")
        return

    if not message.reply_to_message:
        await message.answer("User ke message par reply karke command do.")
        return

    target = message.reply_to_message.from_user
    if not target:
        await message.answer("Target user nahi mila.")
        return

    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Use: /devesh warn | unwarn | mute | unmute | ban | admin | adminremove")
        return

    action = parts[1].lower().strip()

    if action in ["admin", "adminremove"]:
        if not await is_owner(message.chat.id, message.from_user.id):
            await message.answer("❌ Ye command only group owner ke liye hai.")
            return

    if action == "warn":
        count = await add_warn(message.chat.id, target.id)

        if count >= 3:
            until = datetime.now() + timedelta(minutes=MUTE_MINUTES)
            await bot.restrict_chat_member(
                message.chat.id,
                target.id,
                permissions=ChatPermissions(can_send_messages=False),
                until_date=until
            )
            await message.answer(f"🔇 {target.mention_html()} muted. Warn: 3/3", parse_mode="HTML")
        else:
            await message.answer(f"⚠️ {target.mention_html()} warned. Warn: {count}/3", parse_mode="HTML")

    elif action == "unwarn":
        count = await remove_warn(message.chat.id, target.id)
        await message.answer(f"✅ {target.mention_html()} warn removed. Current: {count}/3", parse_mode="HTML")

    elif action == "mute":
        until = datetime.now() + timedelta(minutes=MUTE_MINUTES)
        await bot.restrict_chat_member(
            message.chat.id,
            target.id,
            permissions=ChatPermissions(can_send_messages=False),
            until_date=until
        )
        await message.answer(f"🔇 {target.mention_html()} muted for {MUTE_MINUTES} minutes.", parse_mode="HTML")

    elif action == "unmute":
        await bot.restrict_chat_member(
            message.chat.id,
            target.id,
            permissions=ChatPermissions(
                can_send_messages=True,
                can_send_audios=True,
                can_send_documents=True,
                can_send_photos=True,
                can_send_videos=True,
                can_send_video_notes=True,
                can_send_voice_notes=True,
                can_send_polls=True,
                can_send_other_messages=True,
                can_add_web_page_previews=True
            )
        )
        await message.answer(f"🔊 {target.mention_html()} unmuted.", parse_mode="HTML")

    elif action == "ban":
        await bot.ban_chat_member(message.chat.id, target.id)
        await message.answer(f"🚫 {target.mention_html()} banned.", parse_mode="HTML")

    elif action == "admin":
        await bot.promote_chat_member(
            chat_id=message.chat.id,
            user_id=target.id,
            can_manage_chat=True,
            can_delete_messages=True,
            can_restrict_members=True,
            can_invite_users=True,
            can_pin_messages=True
        )
        await message.answer(f"✅ {target.mention_html()} admin bana diya.", parse_mode="HTML")

    elif action == "adminremove":
        await bot.promote_chat_member(
            chat_id=message.chat.id,
            user_id=target.id,
            can_manage_chat=False,
            can_delete_messages=False,
            can_restrict_members=False,
            can_invite_users=False,
            can_pin_messages=False,
            can_promote_members=False
        )
        await message.answer(f"✅ {target.mention_html()} se admin hata diya.", parse_mode="HTML")

    else:
        await message.answer("❌ Wrong action.")


@dp.message(F.forward_origin)
async def forward_handler(message: Message):
    if message.from_user.is_bot:
        return

    if message.chat.type in ["group", "supergroup"]:
        if not await is_admin_or_owner(message.chat.id, message.from_user.id):
            await warn_or_mute(message, "Forward message not allowed")


@dp.message(F.text)
async def text_handler(message: Message):
    if message.from_user.is_bot:
        return

    user_id = message.from_user.id
    chat_id = str(message.chat.id)
    text = message.text.strip()

    if user_id in waiting_password:
        waiting_password.remove(user_id)

        if text == ADMIN_PASSWORD:
            admin_login.add(user_id)
            await message.answer("✅ Admin panel open", reply_markup=admin_panel())
        else:
            await message.answer("❌ Wrong password")
        return

    if user_id in waiting_word:
        waiting_word.remove(user_id)
        word = text.lower().strip()

        pending_word[user_id] = {
            "chat_id": chat_id,
            "word": word
        }

        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Continue / Activate", callback_data="activate_word")],
            [InlineKeyboardButton(text="❌ Cancel", callback_data="cancel_word")]
        ])

        await message.answer(
            f"Is word ko active karna hai?\n\n`{word}`",
            parse_mode="Markdown",
            reply_markup=kb
        )
        return

    data = load_data()
    words = data["words"].get(chat_id, [])

    for word in words:
        if word in text.lower():
            if not await is_admin_or_owner(message.chat.id, message.from_user.id):
                try:
                    await message.delete()
                except:
                    pass
            return

    if message.chat.type in ["group", "supergroup"]:
        if URL_REGEX.search(text):
            if not await is_admin_or_owner(message.chat.id, message.from_user.id):
                await warn_or_mute(message, "Link / username not allowed")
            return


async def main():
    print("Bot started...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
