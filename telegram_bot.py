import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes
from balatro_like import (
    RunState, Card, eval_poker_hand, score_hand, 
    sample_jokers, Joker, print_poker_table
)

# Setup logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# توکن ربات (از BotFather)
# می‌تونی توکن رو مستقیم اینجا بذاری یا از فایل config استفاده کنی
try:
    from config_example import TELEGRAM_BOT_TOKEN
    TOKEN = TELEGRAM_BOT_TOKEN
except ImportError:
    TOKEN = "8507212860:AAH_w5Di1sv8dcP0aYqU46Yfh_afy-iL2uw"

# ذخیره state بازی هر کاربر
user_games = {}

def get_game(user_id: int) -> RunState:
    """دریافت یا ساخت بازی جدید برای کاربر"""
    if user_id not in user_games:
        user_games[user_id] = RunState()
    return user_games[user_id]

def format_hand(hand: list[Card]) -> str:
    """فرمت کردن دست کاربر برای نمایش"""
    result = "🎴 کارت‌های شما:\n\n"
    for i, c in enumerate(hand):
        suit_emoji = {"Hearts": "♥️", "Diamonds": "♦️", "Clubs": "♣️", "Spades": "♠️"}
        result += f"{i}. {c.rank}{suit_emoji.get(c.suit, '')} ({c.base_chips} chips)\n"
    return result

def format_game_status(rs: RunState) -> str:
    """نمایش وضعیت بازی"""
    joker_names = [j.name for j in rs.player.jokers] if rs.player.jokers else ["هیچی"]
    return (
        f"🎯 Ante: {rs.ante}\n"
        f"🎲 {rs.current_blind}\n"
        f"💰 پول: ${rs.player.money}\n"
        f"🔄 Redraws: {rs.player.redraws_left}\n"
        f"🃏 Jokers: {', '.join(joker_names)}\n"
        f"🎮 دست‌های بازی شده: {rs.hands_played}/3"
    )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """شروع بازی جدید"""
    user_id = update.effective_user.id
    user_games[user_id] = RunState()
    rs = user_games[user_id]
    
    rs.deal_hand()
    
    keyboard = [
        [InlineKeyboardButton("🎮 بازی کن", callback_data="play")],
        [InlineKeyboardButton("🔄 Discard", callback_data="discard")],
        [InlineKeyboardButton("🛒 Shop", callback_data="shop")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    message = (
        "🎰 خوش اومدی به Balatro Poker! 🎰\n\n"
        f"{format_game_status(rs)}\n\n"
        f"{format_hand(rs.player.hand)}\n\n"
        "چیکار می‌خوای بکنی؟"
    )
    
    await update.message.reply_text(message, reply_markup=reply_markup)

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """مدیریت دکمه‌ها"""
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    rs = get_game(user_id)
    
    data = query.data
    
    if data == "play":
        # نمایش کارت‌ها برای انتخاب
        keyboard = []
        for i in range(len(rs.player.hand)):
            keyboard.append([InlineKeyboardButton(
                f"کارت {i}: {rs.player.hand[i]}", 
                callback_data=f"select_{i}"
            )])
        keyboard.append([InlineKeyboardButton("✅ تایید انتخاب", callback_data="confirm_play")])
        keyboard.append([InlineKeyboardButton("🔙 بازگشت", callback_data="back")])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if 'selected_cards' not in context.user_data:
            context.user_data['selected_cards'] = []
        
        await query.edit_message_text(
            f"{format_game_status(rs)}\n\n"
            f"{format_hand(rs.player.hand)}\n\n"
            f"✅ انتخاب شده: {context.user_data.get('selected_cards', [])}\n"
            "5 کارت انتخاب کن:",
            reply_markup=reply_markup
        )

    elif data.startswith("select_"):
        # انتخاب کارت
        card_idx = int(data.split("_")[1])
        if 'selected_cards' not in context.user_data:
            context.user_data['selected_cards'] = []
        
        if card_idx in context.user_data['selected_cards']:
            context.user_data['selected_cards'].remove(card_idx)
        else:
            if len(context.user_data['selected_cards']) < 5:
                context.user_data['selected_cards'].append(card_idx)
        
        # بروزرسانی دکمه‌ها
        keyboard = []
        for i in range(len(rs.player.hand)):
            selected = "✅ " if i in context.user_data['selected_cards'] else ""
            keyboard.append([InlineKeyboardButton(
                f"{selected}کارت {i}: {rs.player.hand[i]}", 
                callback_data=f"select_{i}"
            )])
        keyboard.append([InlineKeyboardButton("✅ تایید انتخاب", callback_data="confirm_play")])
        keyboard.append([InlineKeyboardButton("🔙 بازگشت", callback_data="back")])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(
            f"{format_game_status(rs)}\n\n"
            f"{format_hand(rs.player.hand)}\n\n"
            f"✅ انتخاب شده: {sorted(context.user_data['selected_cards'])}\n"
            "5 کارت انتخاب کن:",
            reply_markup=reply_markup
        )
    
    elif data == "confirm_play":
        selected = context.user_data.get('selected_cards', [])
        
        if len(selected) != 5:
            await query.edit_message_text(
                f"❌ باید دقیقا 5 کارت انتخاب کنی! (الان {len(selected)} تا انتخاب کردی)\n\n"
                "دوباره /start بزن."
            )
            return
        
        # بازی کردن دست
        selected_cards = [rs.player.hand[i] for i in selected]
        htype = eval_poker_hand(selected_cards)
        base, mult, total = score_hand(selected_cards, htype, rs.player.jokers)
        
        # نمایش کارت‌های بازی شده
        cards_str = "\n".join([f"  {c}" for c in selected_cards])
        
        result_msg = (
            f"🎴 کارت‌های بازی شده:\n{cards_str}\n\n"
            f"🎯 دست: {htype.value}\n"
            f"💎 Base chips: {base}\n"
            f"✖️ Multiplier: x{mult:.2f}\n"
            f"⭐ امتیاز نهایی: {total}\n"
            f"🎲 هدف: {rs.current_blind.target}\n\n"
        )
        
        # حذف کارت‌های بازی شده
        for i in sorted(selected, reverse=True):
            rs.player.hand.pop(i)
        
        rs.hands_played += 1
        context.user_data['selected_cards'] = []
        
        # چک کردن برد یا باخت
        if total >= rs.current_blind.target:
            rs.player.money += 8
            rs.next_blind()
            rs.deal_hand()
            
            result_msg += "🎉 برنده شدی!\n+$8 پول گرفتی\n\n"
            result_msg += format_game_status(rs)
            
            keyboard = [
                [InlineKeyboardButton("🎮 ادامه بازی", callback_data="play")],
                [InlineKeyboardButton("🛒 Shop", callback_data="shop")],
            ]
        else:
            if rs.hands_played >= 3:
                result_msg += "💀 باختی! دست‌هات تموم شد.\n\n"
                result_msg += f"📊 نتیجه نهایی:\n"
                result_msg += f"Ante: {rs.ante}\n"
                result_msg += f"پول: ${rs.player.money}\n"
                
                keyboard = [[InlineKeyboardButton("🔄 بازی جدید", callback_data="new_game")]]
            else:
                rs.deal_hand()
                result_msg += f"❌ کافی نبود! ({rs.hands_played}/3 دست بازی شده)\n\n"
                result_msg += format_game_status(rs) + "\n\n"
                result_msg += format_hand(rs.player.hand)
                
                keyboard = [
                    [InlineKeyboardButton("🎮 دوباره بازی کن", callback_data="play")],
                    [InlineKeyboardButton("🔄 Discard", callback_data="discard")],
                ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(result_msg, reply_markup=reply_markup)
    
    elif data == "discard":
        if rs.player.redraws_left <= 0:
            await query.edit_message_text(
                "❌ Redraw نداری!\n\nدوباره /start بزن."
            )
            return
        
        keyboard = []
        for i in range(len(rs.player.hand)):
            keyboard.append([InlineKeyboardButton(
                f"کارت {i}: {rs.player.hand[i]}", 
                callback_data=f"disc_{i}"
            )])
        keyboard.append([InlineKeyboardButton("✅ تایید Discard", callback_data="confirm_discard")])
        keyboard.append([InlineKeyboardButton("🔙 بازگشت", callback_data="back")])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if 'discard_cards' not in context.user_data:
            context.user_data['discard_cards'] = []
        
        await query.edit_message_text(
            f"{format_game_status(rs)}\n\n"
            f"{format_hand(rs.player.hand)}\n\n"
            f"🗑️ برای Discard: {context.user_data.get('discard_cards', [])}\n"
            "تا 5 کارت انتخاب کن:",
            reply_markup=reply_markup
        )
    
    elif data.startswith("disc_"):
        card_idx = int(data.split("_")[1])
        if 'discard_cards' not in context.user_data:
            context.user_data['discard_cards'] = []
        
        if card_idx in context.user_data['discard_cards']:
            context.user_data['discard_cards'].remove(card_idx)
        else:
            if len(context.user_data['discard_cards']) < 5:
                context.user_data['discard_cards'].append(card_idx)
        
        keyboard = []
        for i in range(len(rs.player.hand)):
            selected = "🗑️ " if i in context.user_data['discard_cards'] else ""
            keyboard.append([InlineKeyboardButton(
                f"{selected}کارت {i}: {rs.player.hand[i]}", 
                callback_data=f"disc_{i}"
            )])
        keyboard.append([InlineKeyboardButton("✅ تایید Discard", callback_data="confirm_discard")])
        keyboard.append([InlineKeyboardButton("🔙 بازگشت", callback_data="back")])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(
            f"{format_game_status(rs)}\n\n"
            f"{format_hand(rs.player.hand)}\n\n"
            f"🗑️ برای Discard: {sorted(context.user_data['discard_cards'])}\n"
            "تا 5 کارت انتخاب کن:",
            reply_markup=reply_markup
        )
    
    elif data == "confirm_discard":
        discard_indices = context.user_data.get('discard_cards', [])
        
        if not discard_indices:
            await query.edit_message_text(
                "❌ هیچ کارتی انتخاب نکردی!\n\nدوباره /start بزن."
            )
            return
        
        ok, msg = rs.discard_and_draw(discard_indices)
        context.user_data['discard_cards'] = []
        
        if ok:
            keyboard = [
                [InlineKeyboardButton("🎮 بازی کن", callback_data="play")],
                [InlineKeyboardButton("🔄 Discard دوباره", callback_data="discard")],
                [InlineKeyboardButton("🛒 Shop", callback_data="shop")],
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                f"✅ {msg}\n\n"
                f"{format_game_status(rs)}\n\n"
                f"{format_hand(rs.player.hand)}",
                reply_markup=reply_markup
            )
        else:
            await query.edit_message_text(f"❌ {msg}\n\nدوباره /start بزن.")

    elif data == "shop":
        shop_jokers = sample_jokers()
        
        keyboard = []
        for i, j in enumerate(shop_jokers):
            keyboard.append([InlineKeyboardButton(
                f"💰 ${10} - {j.name} (+{j.add_chips} chips, x{j.mult})",
                callback_data=f"buy_{i}"
            )])
        keyboard.append([InlineKeyboardButton("🔙 بازگشت", callback_data="back")])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        context.user_data['shop_jokers'] = shop_jokers
        
        await query.edit_message_text(
            f"🛒 فروشگاه Joker\n\n"
            f"💰 پول شما: ${rs.player.money}\n\n"
            "یکی رو انتخاب کن:",
            reply_markup=reply_markup
        )
    
    elif data.startswith("buy_"):
        idx = int(data.split("_")[1])
        shop_jokers = context.user_data.get('shop_jokers', [])
        
        if idx >= len(shop_jokers):
            await query.edit_message_text("❌ خطا! دوباره /start بزن.")
            return
        
        if rs.player.money < 10:
            await query.answer("❌ پول کافی نداری!", show_alert=True)
            return
        
        joker = shop_jokers[idx]
        rs.player.money -= 10
        rs.player.jokers.append(joker)
        
        keyboard = [
            [InlineKeyboardButton("🎮 بازی کن", callback_data="play")],
            [InlineKeyboardButton("🛒 Shop دوباره", callback_data="shop")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(
            f"✅ خریدی: {joker.name}\n\n"
            f"{format_game_status(rs)}\n\n"
            f"{format_hand(rs.player.hand)}",
            reply_markup=reply_markup
        )
    
    elif data == "back":
        rs.deal_hand()
        
        keyboard = [
            [InlineKeyboardButton("🎮 بازی کن", callback_data="play")],
            [InlineKeyboardButton("🔄 Discard", callback_data="discard")],
            [InlineKeyboardButton("🛒 Shop", callback_data="shop")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(
            f"{format_game_status(rs)}\n\n"
            f"{format_hand(rs.player.hand)}\n\n"
            "چیکار می‌خوای بکنی؟",
            reply_markup=reply_markup
        )
    
    elif data == "new_game":
        user_games[user_id] = RunState()
        rs = user_games[user_id]
        rs.deal_hand()
        
        keyboard = [
            [InlineKeyboardButton("🎮 بازی کن", callback_data="play")],
            [InlineKeyboardButton("🔄 Discard", callback_data="discard")],
            [InlineKeyboardButton("🛒 Shop", callback_data="shop")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(
            f"🎰 بازی جدید شروع شد!\n\n"
            f"{format_game_status(rs)}\n\n"
            f"{format_hand(rs.player.hand)}\n\n"
            "چیکار می‌خوای بکنی؟",
            reply_markup=reply_markup
        )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """راهنمای بازی"""
    help_text = (
        "🎰 راهنمای Balatro Poker 🎰\n\n"
        "🎯 هدف: با ساختن دست‌های پوکر، از Blind ها عبور کن!\n\n"
        "🎮 دست‌های پوکر:\n"
        "• High Card - پایین‌ترین\n"
        "• Pair - دو کارت یکسان\n"
        "• Two Pair - دو جفت\n"
        "• Three of a Kind - سه تا یکسان\n"
        "• Straight - 5 کارت پشت سر هم\n"
        "• Flush - 5 کارت هم‌خال\n"
        "• Full House - سه تا + دو تا\n"
        "• Four of a Kind - چهار تا یکسان\n"
        "• Straight Flush - Straight هم‌خال\n"
        "• Royal Flush - بالاترین!\n\n"
        "🃏 دست‌های ویژه:\n"
        "• All Red - همه قرمز\n"
        "• All Black - همه سیاه\n"
        "• Rainbow - هر کارت خال متفاوت\n\n"
        "💰 Joker ها امتیازت رو بیشتر می‌کنن!\n"
        "🔄 می‌تونی تا 2 بار کارت‌هات رو عوض کنی\n\n"
        "برای شروع /start بزن!"
    )
    await update.message.reply_text(help_text)

async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """نمایش آمار بازی"""
    user_id = update.effective_user.id
    if user_id not in user_games:
        await update.message.reply_text("هنوز بازی نکردی! /start بزن")
        return
    
    rs = user_games[user_id]
    await update.message.reply_text(
        f"📊 آمار بازی:\n\n{format_game_status(rs)}"
    )

def main():
    """راه‌اندازی ربات"""
    # ساخت Application
    application = Application.builder().token(TOKEN).build()
    
    # اضافه کردن handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("stats", stats_command))
    application.add_handler(CallbackQueryHandler(button_handler))
    
    # شروع ربات
    logger.info("🤖 ربات شروع شد!")
    print("🤖 ربات Balatro در حال اجرا...")
    print("برای توقف Ctrl+C بزن")
    
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
