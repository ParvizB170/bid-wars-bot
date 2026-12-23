"""
Bid Wars Game Rules & State Management (Pure Python, NO aiogram imports).
Handles SQLite persistence for user accounts, coin balances, and item wins.
Enforces single-auction-per-chat, 6-item progression, expert appraisals,
net worth calculation (coins + item true values), and strict bidding validations.
"""

import sqlite3
import random
from typing import Dict, Set, Optional, List, Tuple

ITEM_POOL = [
    {"name": "📦 Mysterious Wooden Crate", "desc": "It rattles slightly.", "expert": 200, "true_val": 350},
    {"name": "🏺 Ancient Dusty Urn", "desc": "Smells like ancient dust.", "expert": 150, "true_val": 80},
    {"name": "⌚ Rusty Pocket Watch", "desc": "Stuck at 3:14.", "expert": 300, "true_val": 450},
    {"name": "🔮 Strange Glowing Orb", "desc": "Pulses with faint blue light.", "expert": 800, "true_val": 1100},
    {"name": "🖼️ Faded Oil Painting", "desc": "Portrait of an unknown noble.", "expert": 500, "true_val": 600},
    {"name": "🪙 Heavy Gold Pouch", "desc": "Heavier than it looks.", "expert": 1000, "true_val": 1400},
    {"name": "👽 Alien Artifact", "desc": "Unknown metallic alloy.", "expert": 2000, "true_val": 2500},
    {"name": "🥪 Moldy Sandwich", "desc": "Definitely expired.", "expert": 20, "true_val": 5},
    {"name": "👑 Gem-Studded Tiara", "desc": "Missing a few rubies.", "expert": 1200, "true_val": 900},
    {"name": "📻 Vintage Radio", "desc": "Only picks up static.", "expert": 250, "true_val": 300},
]

class GameManager:
    def __init__(self, db_path: str = "bid_wars.db", starting_coins: int = 1000):
        self.db_path = db_path
        self.starting_coins = starting_coins
        self.lobbies: Dict[int, Dict] = {}  # chat_id -> lobby state
        self._conn = None
        if db_path == ":memory:":
            self._conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
        self._init_db()

    def _get_conn(self):
        if self._conn is not None:
            return self._conn
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _init_db(self):
        conn = self._get_conn()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                coins INTEGER
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                item_name TEXT,
                purchase_price INTEGER,
                true_val INTEGER,
                FOREIGN KEY(user_id) REFERENCES users(user_id)
            )
        """)
        conn.commit()
        if self._conn is None:
            conn.close()

    def get_or_create_user(self, user_id: int, username: Optional[str] = None) -> Dict:
        """Gets user data from SQLite or initializes them with starting coins if new."""
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT user_id, username, coins FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        if not row:
            uname = username or f"User_{user_id}"
            conn.execute(
                "INSERT INTO users (user_id, username, coins) VALUES (?, ?, ?)",
                (user_id, uname, self.starting_coins)
            )
            conn.commit()
            res = {"user_id": user_id, "username": uname, "coins": self.starting_coins, "inventory": self.get_user_inventory(user_id)}
        else:
            uname = username or row["username"]
            if username and username != row["username"]:
                conn.execute("UPDATE users SET username = ? WHERE user_id = ?", (uname, user_id))
                conn.commit()
            res = {"user_id": user_id, "username": uname, "coins": row["coins"], "inventory": self.get_user_inventory(user_id)}
        if self._conn is None:
            conn.close()
        return res

    def get_user_balance(self, user_id: int) -> int:
        user = self.get_or_create_user(user_id)
        return user["coins"]

    def update_user_balance(self, user_id: int, new_coins: int):
        conn = self._get_conn()
        conn.execute("UPDATE users SET coins = ? WHERE user_id = ?", (new_coins, user_id))
        conn.commit()
        if self._conn is None:
            conn.close()

    def get_user_inventory(self, user_id: int) -> List[Dict]:
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT item_name, purchase_price, true_val FROM inventory WHERE user_id = ?", (user_id,))
        rows = cursor.fetchall()
        inv = [{"name": r["item_name"], "purchase_price": r["purchase_price"], "true_val": r["true_val"]} for r in rows]
        if self._conn is None:
            conn.close()
        return inv

    def add_item_to_inventory(self, user_id: int, item_name: str, purchase_price: int, true_val: int):
        conn = self._get_conn()
        conn.execute(
            "INSERT INTO inventory (user_id, item_name, purchase_price, true_val) VALUES (?, ?, ?, ?)",
            (user_id, item_name, purchase_price, true_val)
        )
        conn.commit()
        if self._conn is None:
            conn.close()

    def get_user_net_worth(self, user_id: int) -> int:
        user = self.get_or_create_user(user_id)
        coins = user["coins"]
        inventory = self.get_user_inventory(user_id)
        item_value_sum = sum(item["true_val"] for item in inventory)
        return coins + item_value_sum

    def get_leaderboard(self, limit: int = 10) -> List[Dict]:
        """Ranks players by Net Worth (Coins + Inventory True Values)."""
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT user_id, username, coins FROM users")
        users = cursor.fetchall()
        
        leaderboard = []
        for u in users:
            uid = u["user_id"]
            coins = u["coins"]
            inv = self.get_user_inventory(uid)
            net_worth = coins + sum(item["true_val"] for item in inv)
            leaderboard.append({
                "user_id": uid,
                "username": u["username"],
                "coins": coins,
                "net_worth": net_worth,
                "items_count": len(inv)
            })
        
        leaderboard.sort(key=lambda x: x["net_worth"], reverse=True)
        if self._conn is None:
            conn.close()
        return leaderboard[:limit]

    def create_lobby(self, chat_id: int, host_id: int, host_username: str) -> Tuple[bool, str, Optional[Dict]]:
        """Creates an auction lobby, enforcing only one active auction per chat."""
        existing = self.lobbies.get(chat_id)
        if existing and existing["status"] in ["LOBBY", "ACTIVE"]:
            return False, "⚠️ An auction is already active or in lobby in this chat!", existing

        self.get_or_create_user(host_id, host_username)
        
        lobby = {
            "chat_id": chat_id,
            "host_id": host_id,
            "status": "LOBBY",  # LOBBY, ACTIVE, ENDED
            "participants": {host_id},
            "items": [],
            "current_item_index": 0,
            "current_bid": 50,
            "highest_bidder_id": None,
            "highest_bidder_name": None,
            "round_results": []
        }
        self.lobbies[chat_id] = lobby
        return True, "Lobby created successfully.", lobby

    def get_lobby(self, chat_id: int) -> Optional[Dict]:
        return self.lobbies.get(chat_id)

    def join_lobby(self, chat_id: int, user_id: int, username: str) -> Tuple[bool, str]:
        lobby = self.get_lobby(chat_id)
        if not lobby:
            return False, "No active auction lobby in this chat. Use /auction to start one!"
        
        if lobby["status"] != "LOBBY":
            return False, "Auction has already started or ended!"

        self.get_or_create_user(user_id, username)
        
        if user_id in lobby["participants"]:
            return False, "You have already joined the lobby!"

        lobby["participants"].add(user_id)
        return True, "Successfully joined the auction lobby!"

    def start_lobby(self, chat_id: int, user_id: int) -> Tuple[bool, str]:
        lobby = self.get_lobby(chat_id)
        if not lobby:
            return False, "No active auction lobby in this chat."

        if lobby["status"] != "LOBBY":
            return False, "Auction lobby is not in waiting state."

        if user_id not in lobby["participants"]:
            return False, "You must join the lobby before starting the auction!"

        lobby["items"] = random.sample(ITEM_POOL, min(6, len(ITEM_POOL)))
        while len(lobby["items"]) < 6:
            lobby["items"].append(random.choice(ITEM_POOL))

        lobby["status"] = "ACTIVE"
        lobby["current_item_index"] = 0
        lobby["current_bid"] = 50
        lobby["highest_bidder_id"] = None
        lobby["highest_bidder_name"] = None
        lobby["round_results"] = []
        return True, "Auction started!"

    def get_current_item(self, chat_id: int) -> Optional[Dict]:
        lobby = self.get_lobby(chat_id)
        if not lobby or lobby["status"] != "ACTIVE":
            return None
        idx = lobby["current_item_index"]
        if idx < len(lobby["items"]):
            return lobby["items"][idx]
        return None

    def place_bid(self, chat_id: int, user_id: int, username: str, increment: int) -> Tuple[bool, str]:
        lobby = self.get_lobby(chat_id)
        if not lobby or lobby["status"] != "ACTIVE":
            return False, "There is no active auction running right now!"

        if user_id not in lobby["participants"]:
            return False, "You are not a participant in this auction!"

        if lobby["highest_bidder_id"] == user_id:
            return False, "You are already the highest bidder!"

        new_bid = lobby["current_bid"] + increment
        user_balance = self.get_user_balance(user_id)

        if user_balance < new_bid:
            return False, f"You don't have enough coins! Balance: 🪙 {user_balance}, Required: 🪙 {new_bid}"

        lobby["current_bid"] = new_bid
        lobby["highest_bidder_id"] = user_id
        lobby["highest_bidder_name"] = username
        return True, f"Bid placed: 🪙 {new_bid}"

    def sell_current_item(self, chat_id: int) -> Tuple[bool, str, Optional[Dict]]:
        lobby = self.get_lobby(chat_id)
        if not lobby or lobby["status"] != "ACTIVE":
            return False, "No active auction.", None

        item = self.get_current_item(chat_id)
        if not item:
            return False, "No current item found.", None

        winner_id = lobby["highest_bidder_id"]
        winner_name = lobby["highest_bidder_name"]
        winning_bid = lobby["current_bid"]

        summary = {
            "item": item,
            "winner_id": winner_id,
            "winner_name": winner_name,
            "winning_bid": winning_bid,
        }

        if winner_id:
            user = self.get_or_create_user(winner_id, winner_name)
            new_coins = user["coins"] - winning_bid
            self.update_user_balance(winner_id, new_coins)
            self.add_item_to_inventory(winner_id, item["name"], winning_bid, item["true_val"])
            summary["sold"] = True
        else:
            summary["sold"] = False

        lobby["round_results"].append(summary)

        lobby["current_item_index"] += 1
        if lobby["current_item_index"] >= len(lobby["items"]):
            lobby["status"] = "ENDED"
            return True, "Auction completed all 6 items!", summary
        else:
            lobby["current_bid"] = 50
            lobby["highest_bidder_id"] = None
            lobby["highest_bidder_name"] = None
            return True, "Item sold, next item incoming!", summary
