"""
Comprehensive unit tests for Bid Wars game rules (game_rules.py).
"""

import pytest
from game_rules import GameManager

@pytest.fixture
def temp_db():
    manager = GameManager(db_path=":memory:", starting_coins=1000)
    yield manager
    manager.close()

def test_starting_coins_and_user(temp_db):
    user = temp_db.get_or_create_user(101, "Alice")
    assert user["coins"] == 1000
    assert temp_db.get_user_balance(101) == 1000

def test_lobby_creation_and_single_auction(temp_db):
    chat_id = -100123
    success1, msg1, lobby1 = temp_db.create_lobby(chat_id, host_id=1, host_username="Alice")
    assert success1 is True

    # Duplicate auction creation in same chat should fail
    success2, msg2, lobby2 = temp_db.create_lobby(chat_id, host_id=2, host_username="Bob")
    assert success2 is False

def test_bidding_validations(temp_db):
    chat_id = -100456
    temp_db.create_lobby(chat_id, host_id=1, host_username="Alice")
    temp_db.join_lobby(chat_id, user_id=2, username="Bob")
    temp_db.start_lobby(chat_id, user_id=1)

    # Non-participant (user 3) tries to bid
    success, msg = temp_db.place_bid(chat_id, user_id=3, username="Charlie", increment=50)
    assert success is False
    assert "not a participant" in msg

    # Bob bids +50 (current bid = 50 + 50 = 100)
    success, msg = temp_db.place_bid(chat_id, user_id=2, username="Bob", increment=50)
    assert success is True

    # Bob tries to outbid himself (should fail)
    success, msg = temp_db.place_bid(chat_id, user_id=2, username="Bob", increment=50)
    assert success is False
    assert "already the highest bidder" in msg

    # Alice tries to bid more than her balance (e.g. increment 2000)
    # Alice has 1000 coins, current bid is 100, new bid would be 2100 -> exceeds balance
    success, msg = temp_db.place_bid(chat_id, user_id=1, username="Alice", increment=2000)
    assert success is False
    assert "don't have enough coins" in msg

def test_full_auction_progression(temp_db):
    chat_id = -100789
    temp_db.create_lobby(chat_id, host_id=1, host_username="Alice")
    temp_db.start_lobby(chat_id, user_id=1)

    lobby = temp_db.get_lobby(chat_id)
    assert len(lobby["items"]) == 6

    # Sell through all 6 items without bids (passed)
    for _ in range(6):
        success, msg, summary = temp_db.sell_current_item(chat_id)
        assert success is True

    assert lobby["status"] == "ENDED"
    assert len(lobby["round_results"]) == 6
