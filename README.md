# 🏛️ Bid Wars — Telegram Auction Game Bot

Bid Wars is an interactive auction game bot for Telegram group chats, built with Python and `aiogram` 3. Players start with 1,000 virtual BidCoins, bid on mystery items, outsmart opponents using expert appraisals, and build their net worth to top the leaderboard.

---

## 🎮 Features

*   **Group Chat Lobbies**: Use `/auction` in any group chat to open an auction lobby with **[ Join Lobby ]** and **[ Start Auction ]** buttons. Only one auction can run per chat at a time.
*   **6-Item Auction Series**: Each auction session features 6 mystery items with hidden true resale values and expert appraisal guesses.
*   **Interactive Bidding**: Quick increment buttons (`+10`, `+50`, `+100`) to place bids.
*   **Timed Auto-Sell**: 15-second countdown timer per item featuring **"Going once..."** and **"Going twice..."** warnings. New bids automatically restart the timer.
*   **Robust Validations**: Prevents self-outbidding, bidding beyond coin balances, and handles stale buttons or wrong-user actions gracefully.
*   **SQLite Persistence**: Player coins, inventory wins, and game states persist across bot restarts.
*   **Net Worth Rankings**: `/top` leaderboard ranks players by total net worth (coins + inventory item true resale values).

---

## 📋 Commands

*   `/start` — Registers you with 1,000 BidCoins and welcomes you to the game.
*   `/auction` — Starts an auction lobby in a group chat.
*   `/balance` — Checks your current coin balance, net worth, and items won in your inventory.
*   `/top` — Displays the group leaderboard ranked by net worth.

---

## ⚙️ Setup & Installation Instructions

### 1. Prerequisites
*   Python 3.10 or higher installed on your system.
*   A Telegram Bot Token (obtained from [@BotFather](https://t.me/BotFather)).

### 2. Clone / Download & Install Dependencies
Open your terminal in the project directory and install the required packages:
```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and add your Telegram Bot Token:
```bash
cp .env.example .env
```
Open `.env` and fill in your token:
```env
BOT_TOKEN=your_actual_telegram_bot_token_here
```
*(Never share or commit your `.env` file!)*

### 4. Run Tests
Verify the game logic using pytest:
```bash
pytest
```

### 5. Run the Bot
Start the bot using:
```bash
python bot.py
```
