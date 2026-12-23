"""
Bid Wars Telegram Bot using aiogram 3.
Features: 6-item auctions, expert appraisals, +10/+50/+100 bidding,
15-second auto-sell timer with going once/twice warnings, timer reset on new bids,
single timer per chat, SQLite persistence, /top leaderboard ranked by net worth (coins + item true values),
single auction per chat enforcement, single-message updates, and robust validation.
"""

import os
import asyncio
import logging
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.storage.memory import MemoryStorage

from game_rules import GameManager

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN is not set in the environment or .env file!")

game_manager = GameManager(starting_coins=1000)
router = Router()

# Track active countdown timer tasks per chat_id to ensure only one timer runs per chat
active_timers: dict[int, asyncio.Task] = {}
# Track the active auction message metadata per chat_id (chat_id -> message_id)
active_messages: dict[int, int] = {}

def cancel_chat_timer(chat_id: int):
    if chat_id in active_timers:
        active_timers[chat_id].cancel()
        del active_timers[chat_id]

def get_lobby_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🟢 Join Lobby", callback_data=f"join_{chat_id}"),
            InlineKeyboardButton(text="🚀 Start Auction", callback_data=f"start_{chat_id}")
        ]
    ])

def get_auction_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="➕ +10", callback_data=f"bid_10_{chat_id}"),
            InlineKeyboardButton(text="➕ +50", callback_data=f"bid_50_{chat_id}"),
            InlineKeyboardButton(text="➕ +100", callback_data=f"bid_100_{chat_id}"),
        ],
        [
            InlineKeyboardButton(text="🔨 Sell Item & Next", callback_data=f"next_{chat_id}")
        ]
    ])

def format_auction_text(lobby: dict, item: dict, timer_status: str = "⏳ Timer: 15s remaining") -> str:
    item_num = lobby["current_item_index"] + 1
    total_items = len(lobby["items"])
    current_bid = lobby["current_bid"]
    highest_bidder = lobby["highest_bidder_name"] or "None"
    
    return (
        f"🏛️ **BID WARS AUCTION** (Item {item_num}/{total_items})\n\n"
        f"📦 **{item['name']}**\n"
        f"📝 *{item['desc']}*\n\n"
        f"🔍 Expert Guess: 🪙 **{item['expert']} BidCoins**\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"💵 Current Bid: 🪙 **{current_bid}**\n"
        f"👑 Highest Bidder: **{highest_bidder}**\n\n"
        f"{timer_status}"
    )

async def update_timer_status(chat_id: int, bot: Bot, status_text: str):
    lobby = game_manager.get_lobby(chat_id)
    if not lobby or lobby["status"] != "ACTIVE":
        return
    item = game_manager.get_current_item(chat_id)
    if not item:
        return
    message_id = active_messages.get(chat_id)
    if not message_id:
        return

    try:
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=format_auction_text(lobby, item, timer_status=status_text),
            reply_markup=get_auction_keyboard(chat_id),
            parse_mode="Markdown"
        )
    except Exception as e:
        logging.warning(f"Failed to update timer status message: {e}")

async def execute_auto_sell(chat_id: int, bot: Bot):
    cancel_chat_timer(chat_id)
    lobby = game_manager.get_lobby(chat_id)
    if not lobby or lobby["status"] != "ACTIVE":
        return

    message_id = active_messages.get(chat_id)
    if not message_id:
        return

    success, msg, summary = game_manager.sell_current_item(chat_id)
    if not success:
        return

    item = summary["item"]
    sold = summary["sold"]
    winner_name = summary["winner_name"]
    winning_bid = summary["winning_bid"]
    true_val = item["true_val"]

    if sold:
        profit = true_val - winning_bid
        profit_str = f"+{profit}" if profit >= 0 else f"{profit}"
        result_text = (
            f"🔨 **SOLD! (Time's Up)**\n"
            f"📦 Item: {item['name']}\n"
            f"👑 Winner: **{winner_name}** for 🪙 **{winning_bid}**\n"
            f"💎 True Value Revealed: 🪙 **{true_val}** (Profit: {profit_str} coins)"
        )
    else:
        result_text = (
            f"❌ **PASSED / UNSOLD! (Time's Up)**\n"
            f"📦 Item: {item['name']}\n"
            f"💎 True Value was: 🪙 **{true_val}**"
        )

    if lobby["status"] == "ENDED":
        # Final summary revealing all values and ranking players by net worth
        results = lobby["round_results"]
        summary_lines = [f"🏁 **AUCTION FINISHED! All 6 items revealed & sold.**\n"]
        for i, res in enumerate(results, 1):
            it = res["item"]
            w = res["winner_name"] or "Nobody"
            b = res["winning_bid"]
            tv = it["true_val"]
            summary_lines.append(f"{i}. {it['name']} — Won by **{w}** for 🪙 {b} (True Value: 🪙 {tv})")

        # Get leaderboard ranking by net worth
        leaderboard = game_manager.get_leaderboard(limit=10)
        summary_lines.append(f"\n👑 **FINAL NET WORTH RANKINGS (Coins + Items):**")
        for rank, p in enumerate(leaderboard, 1):
            medal = "🥇" if rank == 1 else "🥈" if rank == 2 else "🥉" if rank == 3 else f"{rank}."
            summary_lines.append(f"{medal} {p['username']} — 🪙 **{p['net_worth']} Net Worth** (Coins: {p['coins']}, Items: {p['items_count']})")

        active_messages.pop(chat_id, None)
        try:
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text="\n".join(summary_lines),
                parse_mode="Markdown"
            )
        except Exception as e:
            logging.warning(f"Failed to edit final summary: {e}")
    else:
        next_item = game_manager.get_current_item(chat_id)
        try:
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=result_text + "\n\n━━━━━━━━━━━━━━━━━━━\n\n" + format_auction_text(lobby, next_item, timer_status="⏳ Timer: 15s remaining"),
                reply_markup=get_auction_keyboard(chat_id),
                parse_mode="Markdown"
            )
            schedule_auction_timer(chat_id, bot)
        except Exception as e:
            logging.warning(f"Failed to edit next item message: {e}")

def schedule_auction_timer(chat_id: int, bot: Bot):
    cancel_chat_timer(chat_id)

    async def timer_worker():
        try:
            await asyncio.sleep(5)
            await update_timer_status(chat_id, bot, "⚠️ **Going once...** (10s left)")
            
            await asyncio.sleep(5)
            await update_timer_status(chat_id, bot, "🚨 **Going twice...** (5s left)")
            
            await asyncio.sleep(5)
            await execute_auto_sell(chat_id, bot)
        except asyncio.CancelledError:
            pass

    active_timers[chat_id] = asyncio.create_task(timer_worker())

@router.message(Command("start"))
async def cmd_start(message: Message):
    user = message.from_user
    game_manager.get_or_create_user(user.id, user.full_name or user.username)
    balance = game_manager.get_user_balance(user.id)
    await message.answer(
        f"👋 Welcome to **Bid Wars**, {user.full_name}!\n\n"
        f"You have been credited with 🪙 **{balance} BidCoins**.\n"
        f"Use /auction in a group chat to start an auction game!"
    )

@router.message(Command("balance"))
async def cmd_balance(message: Message):
    user = message.from_user
    game_manager.get_or_create_user(user.id, user.full_name or user.username)
    balance = game_manager.get_user_balance(user.id)
    net_worth = game_manager.get_user_net_worth(user.id)
    inventory = game_manager.get_user_inventory(user.id)
    
    inv_list = "\n".join([f"- {i['name']} (Bought: 🪙 {i['purchase_price']}, True: 🪙 {i['true_val']})" for i in inventory]) or "None"
    await message.answer(
        f"👤 **{user.full_name}'s Wallet & Inventory**\n\n"
        f"🪙 Coins: **{balance} BidCoins**\n"
        f"🏆 Net Worth: **{net_worth} BidCoins**\n\n"
        f"🎒 **Items Won ({len(inventory)}):**\n{inv_list}"
    )

@router.message(Command("top"))
async def cmd_top(message: Message):
    leaderboard = game_manager.get_leaderboard(limit=10)
    if not leaderboard:
        await message.answer("🏆 No players ranked yet! Play an auction with /auction.")
        return

    lines = ["👑 **BID WARS LEADERBOARD (Net Worth)**\n"]
    for rank, p in enumerate(leaderboard, 1):
        medal = "🥇" if rank == 1 else "🥈" if rank == 2 else "🥉" if rank == 3 else f"{rank}."
        lines.append(f"{medal} {p['username']} — 🪙 **{p['net_worth']} Net Worth** (Coins: {p['coins']}, Items: {p['items_count']})")

    await message.answer("\n".join(lines), parse_mode="Markdown")

@router.message(Command("auction"))
async def cmd_auction(message: Message):
    if message.chat.type not in ["group", "supergroup"]:
        await message.answer("⚠️ The /auction command can only be used inside group chats!")
        return

    chat_id = message.chat.id
    user = message.from_user
    
    success, msg, lobby = game_manager.create_lobby(chat_id, user.id, user.full_name or user.username)
    if not success:
        await message.answer(msg)
        return

    msg_obj = await message.answer(
        f"🏛️ **Auction Lobby Opened by {user.full_name}!**\n\n"
        f"Click **Join Lobby** to participate, or **Start Auction** when ready.",
        reply_markup=get_lobby_keyboard(chat_id)
    )
    active_messages[chat_id] = msg_obj.message_id

@router.callback_query(F.data.startswith("join_"))
async def callback_join(callback: CallbackQuery):
    try:
        chat_id = int(callback.data.split("_")[1])
    except (IndexError, ValueError):
        await callback.answer("Invalid action.", show_alert=True)
        return

    user = callback.from_user
    success, msg = game_manager.join_lobby(chat_id, user.id, user.full_name or user.username)
    
    if success:
        lobby = game_manager.get_lobby(chat_id)
        participants_count = len(lobby["participants"]) if lobby else 0
        await callback.answer(f"Joined! Total participants: {participants_count}")
        await callback.message.edit_text(
            f"🏛️ **Auction Lobby**\n\n"
            f"👥 Participants joined: **{participants_count}**\n"
            f"Click **Join Lobby** to join, or **Start Auction** when ready.",
            reply_markup=get_lobby_keyboard(chat_id)
        )
    else:
        await callback.answer(msg, show_alert=True)

@router.callback_query(F.data.startswith("start_"))
async def callback_start(callback: CallbackQuery):
    try:
        chat_id = int(callback.data.split("_")[1])
    except (IndexError, ValueError):
        await callback.answer("Invalid action.", show_alert=True)
        return

    user = callback.from_user
    success, msg = game_manager.start_lobby(chat_id, user.id)
    
    if success:
        lobby = game_manager.get_lobby(chat_id)
        item = game_manager.get_current_item(chat_id)
        active_messages[chat_id] = callback.message.message_id
        await callback.answer("Auction started!")
        await callback.message.edit_text(
            text=format_auction_text(lobby, item, timer_status="⏳ Timer: 15s remaining"),
            reply_markup=get_auction_keyboard(chat_id),
            parse_mode="Markdown"
        )
        schedule_auction_timer(chat_id, callback.bot)
    else:
        await callback.answer(msg, show_alert=True)

@router.callback_query(F.data.startswith("bid_"))
async def callback_bid(callback: CallbackQuery):
    parts = callback.data.split("_")
    if len(parts) != 3:
        await callback.answer("Invalid bid action.", show_alert=True)
        return

    try:
        increment = int(parts[1])
        chat_id = int(parts[2])
    except ValueError:
        await callback.answer("Invalid bid data.", show_alert=True)
        return

    lobby = game_manager.get_lobby(chat_id)
    if not lobby or lobby["status"] != "ACTIVE":
        await callback.answer("⚠️ This auction has ended or is no longer active!", show_alert=True)
        return

    user = callback.from_user
    success, msg = game_manager.place_bid(chat_id, user.id, user.full_name or user.username, increment)

    if success:
        schedule_auction_timer(chat_id, callback.bot)
        await callback.answer(msg)
        item = game_manager.get_current_item(chat_id)
        await callback.message.edit_text(
            text=format_auction_text(lobby, item, timer_status="⏳ Timer: 15s remaining (Restarted!)"),
            reply_markup=get_auction_keyboard(chat_id),
            parse_mode="Markdown"
        )
    else:
        await callback.answer(msg, show_alert=True)

@router.callback_query(F.data.startswith("next_"))
async def callback_next(callback: CallbackQuery):
    try:
        chat_id = int(callback.data.split("_")[1])
    except (IndexError, ValueError):
        await callback.answer("Invalid action.", show_alert=True)
        return

    lobby = game_manager.get_lobby(chat_id)
    if not lobby or lobby["status"] != "ACTIVE":
        await callback.answer("⚠️ This auction has already ended!", show_alert=True)
        return

    cancel_chat_timer(chat_id)

    success, msg, summary = game_manager.sell_current_item(chat_id)
    if not success:
        await callback.answer(msg, show_alert=True)
        return

    item = summary["item"]
    sold = summary["sold"]
    winner_name = summary["winner_name"]
    winning_bid = summary["winning_bid"]
    true_val = item["true_val"]

    if sold:
        profit = true_val - winning_bid
        profit_str = f"+{profit}" if profit >= 0 else f"{profit}"
        result_text = (
            f"🔨 **SOLD! (Manual)**\n"
            f"📦 Item: {item['name']}\n"
            f"👑 Winner: **{winner_name}** for 🪙 **{winning_bid}**\n"
            f"💎 True Value Revealed: 🪙 **{true_val}** (Profit: {profit_str} coins)"
        )
    else:
        result_text = (
            f"❌ **PASSED / UNSOLD!**\n"
            f"📦 Item: {item['name']}\n"
            f"💎 True Value was: 🪙 **{true_val}**"
        )

    if lobby["status"] == "ENDED":
        results = lobby["round_results"]
        summary_lines = [f"🏁 **AUCTION FINISHED! All 6 items revealed & sold.**\n"]
        for i, res in enumerate(results, 1):
            it = res["item"]
            w = res["winner_name"] or "Nobody"
            b = res["winning_bid"]
            tv = it["true_val"]
            summary_lines.append(f"{i}. {it['name']} — Won by **{w}** for 🪙 {b} (True Value: 🪙 {tv})")

        leaderboard = game_manager.get_leaderboard(limit=10)
        summary_lines.append(f"\n👑 **FINAL NET WORTH RANKINGS (Coins + Items):**")
        for rank, p in enumerate(leaderboard, 1):
            medal = "🥇" if rank == 1 else "🥈" if rank == 2 else "🥉" if rank == 3 else f"{rank}."
            summary_lines.append(f"{medal} {p['username']} — 🪙 **{p['net_worth']} Net Worth** (Coins: {p['coins']}, Items: {p['items_count']})")

        active_messages.pop(chat_id, None)
        await callback.answer("Auction finished!")
        await callback.message.edit_text(
            text="\n".join(summary_lines),
            parse_mode="Markdown"
        )
    else:
        next_item = game_manager.get_current_item(chat_id)
        await callback.answer("Item sold! Next item...")
        await callback.message.edit_text(
            text=result_text + "\n\n━━━━━━━━━━━━━━━━━━━\n\n" + format_auction_text(lobby, next_item, timer_status="⏳ Timer: 15s remaining"),
            reply_markup=get_auction_keyboard(chat_id),
            parse_mode="Markdown"
        )
        schedule_auction_timer(chat_id, callback.bot)

async def main():
    logging.basicConfig(level=logging.INFO)
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    print("Bot is starting...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
