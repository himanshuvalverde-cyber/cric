import os
import re
import asyncio
import logging
import nest_asyncio
from datetime import datetime, timedelta, timezone
from aiohttp import web
from pyrogram import Client, filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

nest_asyncio.apply()

# ============================================================
# CONFIGURATION
# ============================================================
API_ID = int(os.environ.get("API_ID", 0))
API_HASH = os.environ.get("API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMINS = [int(x) for x in os.environ.get("ADMINS", "").split(",") if x.strip()]

# ============================================================
# 🚨 SOURCE & DESTINATION MAPPING
# ============================================================
SOURCE_CHANNEL = -1003783357204

DESTINATIONS = {
    -1003920200694: "https://cric-volt.pages.dev/?id=",
    -1004388288963: "https://the-shana.pages.dev/?id=",
    -1002545661335: "https://matcheslinkz.pages.dev/play?id=",
    -1002697703697: "https://criccwik.pages.dev/play?id=",
    -1004340916937: "https://edgexclips-4bt.pages.dev/?id=",
    -1003974446747: "https://headingley135.pages.dev/?id=",
    -1003815847426: "https://cricxcore.pages.dev/?id=",
    -1004316429025: "https://stumup-cricket.pages.dev/?id=",
    -1002756697120: "https://cricstreamm.pages.dev/play?id=",
    # ✅ NEW CHANNELS ADDED
    -1004334577574: "https://matcheslinkz.pages.dev/play?id=",
    -1003739085606: "https://blaze-cricket.pages.dev/?id=",
    -1003955428660: "https://tslinks.pages.dev/?id=",
}

# ✅ FIXED PATTERN: Matches both /?id= and /play?id=
OLD_DOMAIN_PATTERN = r"https?://matcheslinkz\.pages\.dev(?:/play)?/?\?id=([A-Za-z0-9_-]+)"

# ============================================================
# LOGGING
# ============================================================
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

# ============================================================
# BOT CLIENT
# ============================================================
app = Client(
    "MainToMultiReplacer",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN
)

# ============================================================
# LOGIC & TIME HELPERS
# ============================================================
# Define IST Timezone (UTC + 5:30)
IST = timezone(timedelta(hours=5, minutes=30))

def get_ist_now():
    """Returns the current time in IST, making it timezone-naive for easy math."""
    return datetime.now(IST).replace(tzinfo=None)

def replace_domain(text, new_domain):
    if not text:
        return text
    def replacement(match):
        stream_id = match.group(1)
        return f"<b>{new_domain}{stream_id}</b>"
    return re.sub(OLD_DOMAIN_PATTERN, replacement, text)

# Helper function to extract media ID for scheduled tasks
def get_media_file_id(message):
    if message.photo:
        return message.photo.file_id
    elif message.video:
        return message.video.file_id
    elif message.document:
        return message.document.file_id
    return None

# ============================================================
# BROADCAST LOGIC (Reusable for manual & scheduled)
# ============================================================
async def process_broadcast(client: Client, original_text: str, media_file_id: str = None):
    success_count = 0
    skipped_count = 0
    error_count = 0
    error_details = []

    for dest_chat_id, target_domain in DESTINATIONS.items():
        new_text = replace_domain(original_text, target_domain)
        
        if new_text == original_text:
            skipped_count += 1
            continue
            
        bold_text = f"<b>{new_text}</b>"

        try:
            if media_file_id:
                await client.send_photo(
                    chat_id=dest_chat_id,
                    photo=media_file_id,
                    caption=bold_text,
                    parse_mode=ParseMode.HTML
                )
            else:
                await client.send_message(
                    chat_id=dest_chat_id,
                    text=bold_text,
                    parse_mode=ParseMode.HTML
                )
            logger.info(f"✅ Sent to {dest_chat_id}")
            success_count += 1
            await asyncio.sleep(2)
        except Exception as e:
            logger.error(f"❌ Failed to send to {dest_chat_id}: {e}")
            error_count += 1
            error_details.append(f"<code>{dest_chat_id}</code>: {e}")

    return success_count, skipped_count, error_count, error_details

# ============================================================
# HEALTH CHECK SERVER (for Render + UptimeRobot)
# ============================================================
async def health_check(request):
    return web.Response(text="OK", status=200)

async def start_web_server():
    web_app = web.Application()
    web_app.router.add_get('/', health_check)
    web_app.router.add_get('/health', health_check)
    runner = web.AppRunner(web_app)
    await runner.setup()
    port = int(os.environ.get("PORT", 10000))
    site = web.TCPSite(runner, '0.0.0.0', port)
    await site.start()
    logger.info(f"🌐 Health check server running on port {port}")

# ============================================================
# START COMMAND
# ============================================================
@app.on_message(filters.command("start") & filters.private)
async def start_cmd(client, message):
    await message.reply_text(
        "👋 <b>Main to Multi-Channel Replacer Bot is Active!</b>\n\n"
        "I will monitor your main channel and copy links to all destinations with the correct domains.\n\n"
        "<b>Available Commands (All times in IST):</b>\n"
        "• <code>/broadcast</code> - Reply to a message to send immediately.\n"
        "• <code>/schedule HH:MM</code> - Reply to a message to schedule it once.\n"
        "• <code>/schedule_daily HH:MM</code> - Reply to a message to send it every day.",
        parse_mode=ParseMode.HTML
    )

# ============================================================
# AUTO-COPY & REPLACE (LISTENS TO MAIN CHANNEL)
# ============================================================
@app.on_message(
    filters.channel
    & filters.chat(SOURCE_CHANNEL)
    & (filters.text | filters.photo | filters.video | filters.document)
)
async def auto_post_handler(client: Client, message: Message):
    logger.info(f"📥 New post in Main Channel: {message.chat.id}")

    original_text = message.caption if message.media else message.text
    if not original_text:
        return

    for dest_chat_id, target_domain in DESTINATIONS.items():
        new_text = replace_domain(original_text, target_domain)

        if new_text == original_text:
            logger.info(f"⏭️ No links to replace for {dest_chat_id}.")
            continue

        bold_text = f"<b>{new_text}</b>"

        try:
            if message.media:
                await client.send_photo(
                    chat_id=dest_chat_id,
                    photo=message.photo.file_id if message.photo
                    else message.video.file_id if message.video
                    else message.document.file_id,
                    caption=bold_text,
                    parse_mode=ParseMode.HTML
                )
            else:
                await client.send_message(
                    chat_id=dest_chat_id,
                    text=bold_text,
                    parse_mode=ParseMode.HTML
                )
            logger.info(f"✅ Sent to {dest_chat_id}")
            await asyncio.sleep(2)

        except Exception as e:
            logger.error(f"❌ Failed to send to {dest_chat_id}: {e}")

# ============================================================
# BROADCAST COMMAND
# ============================================================
@app.on_message(filters.command("broadcast") & filters.user(ADMINS))
async def broadcast_handler(client: Client, message: Message):
    if not message.reply_to_message:
        await message.reply_text("❌ Reply to a message to broadcast it.")
        return

    original_text = message.reply_to_message.caption or message.reply_to_message.text
    if not original_text:
        await message.reply_text("❌ The replied message has no text.")
        return

    media_id = get_media_file_id(message.reply_to_message)
    success, skipped, errors, error_details = await process_broadcast(client, original_text, media_id)

    report = (
        f"📊 <b>Broadcast Report</b>\n\n"
        f"✅ <b>Sent:</b> {success}\n"
        f"⏭️ <b>Skipped (No link found):</b> {skipped}\n"
        f"❌ <b>Errors:</b> {errors}"
    )
    
    if skipped == len(DESTINATIONS):
        report += "\n\n⚠️ <b>Why skipped?</b> The message you replied to did not contain the expected <code>matcheslinkz.pages.dev</code> link."
        
    if error_details:
        report += "\n\n<b>Error Details:</b>\n" + "\n".join(error_details)

    await message.reply_text(report, parse_mode=ParseMode.HTML)

# ============================================================
# SCHEDULE COMMANDS (NOW IN IST)
# ============================================================
async def delayed_broadcast(client, delay, original_text, media_id, status_msg_id, chat_id):
    await asyncio.sleep(delay)
    logger.info("⏰ Scheduled broadcast starting...")
    
    success, skipped, errors, error_details = await process_broadcast(client, original_text, media_id)
    
    report = (
        f"📊 <b>Scheduled Broadcast Report</b>\n\n"
        f"✅ <b>Sent:</b> {success}\n"
        f"⏭️ <b>Skipped:</b> {skipped}\n"
        f"❌ <b>Errors:</b> {errors}"
    )
    if error_details:
        report += "\n\n<b>Error Details:</b>\n" + "\n".join(error_details)

    try:
        await client.edit_message_text(chat_id, status_msg_id, report, parse_mode=ParseMode.HTML)
    except Exception:
        pass

@app.on_message(filters.command("schedule") & filters.user(ADMINS))
async def schedule_handler(client: Client, message: Message):
    if not message.reply_to_message:
        await message.reply_text("❌ Reply to a message to schedule it.")
        return

    try:
        time_str = message.text.split(" ", 1)[1].strip()
        target_time = datetime.strptime(time_str, "%H:%M").time()
    except IndexError:
        await message.reply_text("❌ Usage: <code>/schedule HH:MM</code> (Reply to a message)", parse_mode=ParseMode.HTML)
        return
    except ValueError:
        await message.reply_text("❌ Invalid time format. Use 24-hour format: <code>HH:MM</code>", parse_mode=ParseMode.HTML)
        return

    original_text = message.reply_to_message.caption or message.reply_to_message.text
    if not original_text:
        await message.reply_text("❌ The replied message has no text.")
        return

    # Calculate delay based on IST
    now = get_ist_now()
    target_datetime = datetime.combine(now.date(), target_time)
    if target_datetime < now:
        target_datetime += timedelta(days=1) # Schedule for tomorrow if time has passed

    delay = (target_datetime - now).total_seconds()

    media_id = get_media_file_id(message.reply_to_message)
    status_msg = await message.reply_text(f"⏳ Scheduled for <b>{target_datetime.strftime('%Y-%m-%d %I:%M %p')} IST</b>.", parse_mode=ParseMode.HTML)

    # Start background task
    asyncio.create_task(delayed_broadcast(client, delay, original_text, media_id, status_msg.id, message.chat.id))


@app.on_message(filters.command("schedule_daily") & filters.user(ADMINS))
async def schedule_daily_handler(client: Client, message: Message):
    if not message.reply_to_message:
        await message.reply_text("❌ Reply to a message to schedule it.")
        return

    try:
        time_str = message.text.split(" ", 1)[1].strip()
        target_time = datetime.strptime(time_str, "%H:%M").time()
    except IndexError:
        await message.reply_text("❌ Usage: <code>/schedule_daily HH:MM</code> (Reply to a message)", parse_mode=ParseMode.HTML)
        return
    except ValueError:
        await message.reply_text("❌ Invalid time format. Use 24-hour format: <code>HH:MM</code>", parse_mode=ParseMode.HTML)
        return

    original_text = message.reply_to_message.caption or message.reply_to_message.text
    if not original_text:
        await message.reply_text("❌ The replied message has no text.")
        return

    media_id = get_media_file_id(message.reply_to_message)
    await message.reply_text(f"🔁 Successfully scheduled to send <b>every day at {time_str} IST</b>.", parse_mode=ParseMode.HTML)

    async def daily_loop():
        while True:
            now = get_ist_now()
            target_datetime = datetime.combine(now.date(), target_time)
            if target_datetime < now:
                target_datetime += timedelta(days=1)
            
            delay = (target_datetime - now).total_seconds()
            await asyncio.sleep(delay)
            
            logger.info("⏰ Daily scheduled broadcast starting...")
            await process_broadcast(client, original_text, media_id)

    # Start the infinite daily loop in the background
    asyncio.create_task(daily_loop())


# ============================================================
# MAIN
# ============================================================
async def main():
    await start_web_server()
    await app.start()
    logger.info("🤖 Pyrogram bot started and listening.")
    await asyncio.Event().wait()

if __name__ == "__main__":
    print("🚀 Main to Multi-Channel Replacer Bot Started")
    asyncio.run(main())
