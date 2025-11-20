import random
import sys
from enum import Enum
from typing import List, Tuple

# =====================
# Constants
# =====================
SUITS = ["Clubs", "Diamonds", "Hearts", "Spades"]
RANKS = ["2","3","4","5","6","7","8","9","10","J","Q","K","A"]
RANK_VALUE = {r:i for i,r in enumerate(RANKS, start=2)}
BASE_CHIPS = {
    "2": 5, "3": 6, "4": 7, "5": 8, "6": 9, "7": 10, "8": 11, "9": 12,
    "10": 13, "J": 15, "Q": 17, "K": 19, "A": 22
}

HAND_MULT = {
    "High Card": 1.0,
    "Pair": 1.5,
    "Two Pair": 2.2,
    "Three of a Kind": 3.0,
    "Straight": 3.2,
    "Flush": 3.5,
    "Full House": 4.5,
    "Four of a Kind": 7.0,
    "Straight Flush": 9.0,
    "Royal Flush": 12.0,
    "Five of a Kind": 15.0,  # only possible with wild mechanics; kept for fun
    "All Red": 2.0,
    "All Black": 2.0,
    "Rainbow": 2.5,
}

# =====================
# Core data structures
# =====================
class Card:
    def __init__(self, rank: str, suit: str):
        self.rank = rank
        self.suit = suit
        self.value = RANK_VALUE[rank]
        self.base_chips = BASE_CHIPS[rank]
    def __repr__(self):
        return f"{self.rank} of {self.suit}"

class Deck:
    def __init__(self):
        self.cards = [Card(r, s) for s in SUITS for r in RANKS]
        random.shuffle(self.cards)
    def draw(self, n: int) -> List[Card]:
        take = self.cards[:n]
        self.cards = self.cards[n:]
        return take
    def put_back_and_shuffle(self, cards: List[Card]):
        self.cards.extend(cards)
        random.shuffle(self.cards)

class HandType(Enum):
    HIGH = "High Card"
    PAIR = "Pair"
    TWO_PAIR = "Two Pair"
    TRIPS = "Three of a Kind"
    STRAIGHT = "Straight"
    FLUSH = "Flush"
    FULL = "Full House"
    QUADS = "Four of a Kind"
    STRAIGHT_FLUSH = "Straight Flush"
    ROYAL = "Royal Flush"
    FIVE = "Five of a Kind"
    ALL_RED = "All Red"
    ALL_BLACK = "All Black"
    RAINBOW = "Rainbow"

# =====================
# Evaluation & scoring
# =====================
def eval_poker_hand(cards: List[Card]) -> HandType:
    ranks = sorted([c.value for c in cards])
    suits = [c.suit for c in cards]
    rank_counts = {}
    for c in cards:
        rank_counts[c.value] = rank_counts.get(c.value, 0) + 1

    is_flush = len(set(suits)) == 1

    def is_straight(values: List[int]) -> bool:
        values = sorted(values)
        # Wheel straight: A-2-3-4-5
        if values == [2, 3, 4, 5, 14]:
            return True
        return all(values[i] + 1 == values[i + 1] for i in range(len(values) - 1))

    straight = is_straight(ranks)
    counts_sorted = sorted(rank_counts.values(), reverse=True)

    # Balatro-style patterns first (they're orthogonal fun bonuses)
    red_suits = {"Hearts", "Diamonds"}
    black_suits = {"Clubs", "Spades"}
    if all(c.suit in red_suits for c in cards):
        return HandType.ALL_RED
    if all(c.suit in black_suits for c in cards):
        return HandType.ALL_BLACK
    if len(set(suits)) == 5:
        return HandType.RAINBOW

    # Traditional hands
    if straight and is_flush:
        if set(ranks) == {10, 11, 12, 13, 14}:
            return HandType.ROYAL
        return HandType.STRAIGHT_FLUSH
    if 5 in counts_sorted:
        return HandType.FIVE
    if 4 in counts_sorted:
        return HandType.QUADS
    if 3 in counts_sorted and 2 in counts_sorted:
        return HandType.FULL
    if 3 in counts_sorted:
        return HandType.TRIPS
    if counts_sorted.count(2) == 2:
        return HandType.TWO_PAIR
    if 2 in counts_sorted:
        return HandType.PAIR
    if is_flush:
        return HandType.FLUSH
    if straight:
        return HandType.STRAIGHT
    return HandType.HIGH

def print_poker_table(cards: List[Card]):
    labels = [f"{c.rank} of {c.suit}" for c in cards]
    widths = [len(l) + 2 for l in labels]
    top = "+" + "+".join("-" * w for w in widths) + "+"
    mid = "|" + "|".join(f" {l} " for l in labels) + "|"
    print(top)
    print(mid)
    print(top)

class Joker:
    def __init__(self, name: str, add_chips: int = 0, mult: float = 1.0):
        self.name = name
        self.add_chips = add_chips
        self.mult = mult
    def apply(self, base: int, total_mult: float) -> Tuple[int, float]:
        return base + self.add_chips, total_mult * self.mult

def score_hand(cards: List[Card], htype: HandType, jokers: List[Joker]) -> Tuple[int, float, int]:
    base = sum(c.base_chips for c in cards)
    mult = HAND_MULT[htype.value]
    # Apply jokers (simple additive + multiplicative stacking)
    for j in jokers:
        base, mult = j.apply(base, mult)
    total = int(round(base * mult))
    return base, mult, total

# =====================
# Shop & progression
# =====================
def sample_jokers() -> List[Joker]:
    pool = [
        Joker("Chip Booster", add_chips=20, mult=1.0),
        Joker("Multiplier Mask", add_chips=0, mult=1.2),
        Joker("Lucky Ace", add_chips=15, mult=1.0),
        Joker("Suit Finesse", add_chips=10, mult=1.1),
        Joker("Sharp Straight", add_chips=12, mult=1.08),
    ]
    random.shuffle(pool)
    return pool[:3]

class BlindType(Enum):
    SMALL = "Small"
    BIG = "Big"
    BOSS = "Boss"

class Blind:
    def __init__(self, ante: int, blind_type: BlindType):
        base = 150 + ante * 60
        if blind_type == BlindType.SMALL:
            self.target = base
        elif blind_type == BlindType.BIG:
            self.target = int(base * 1.5)
        else:
            self.target = int(base * 2.2)
        self.type = blind_type
    def __repr__(self):
        return f"{self.type.value} Blind (Target: {self.target})"

class PlayerState:
    def __init__(self):
        self.money = 20
        self.jokers: List[Joker] = []
        self.redraws_left = 2
        self.hand: List[Card] = []

class RunState:
    def __init__(self):
        self.ante = 1
        self.deck = Deck()
        self.player = PlayerState()
        self.current_blind = Blind(self.ante, BlindType.SMALL)
        self.hands_played = 0

    def next_blind(self):
        if self.current_blind.type == BlindType.SMALL:
            self.current_blind = Blind(self.ante, BlindType.BIG)
        else:
            self.ante += 1
            if self.ante % 3 == 0:
                self.current_blind = Blind(self.ante, BlindType.BOSS)
            else:
                self.current_blind = Blind(self.ante, BlindType.SMALL)
        self.player.redraws_left = 2
        self.hands_played = 0

    def deal_hand(self):
        need = 8 - len(self.player.hand)
        if need > 0:
            self.player.hand.extend(self.deck.draw(need))
        return self.player.hand

    def discard_and_draw(self, indices: List[int]) -> Tuple[bool, str]:
        if self.player.redraws_left <= 0:
            return False, "No redraws left."
        if len(indices) > 5:
            return False, "You may discard up to 5 cards."
        if not indices:
            return False, "No indices provided."

        if max(indices) >= len(self.player.hand) or min(indices) < 0:
            return False, "Index out of range."

        to_discard = [self.player.hand[i] for i in sorted(indices, reverse=True)]
        for i in sorted(indices, reverse=True):
            self.player.hand.pop(i)
        self.deck.put_back_and_shuffle(to_discard)
        self.player.hand.extend(self.deck.draw(len(to_discard)))
        self.player.redraws_left -= 1
        return True, f"Discarded {len(to_discard)}, drew {len(to_discard)}. Redraws left: {self.player.redraws_left}"

# =====================
# CLI helpers
# =====================
def print_hand(hand: List[Card]):
    for i, c in enumerate(hand):
        print(f"  {i}: {c} (chips {c.base_chips})")

def prompt_indices(msg: str, max_count: int) -> List[int]:
    s = input(msg).strip()
    if not s:
        return []
    parts = s.split()
    out = []
    for p in parts:
        try:
            out.append(int(p))
        except:
            pass
    return out[:max_count]

def prompt_choice() -> str:
    return input("\nPlay (p), Discard (d), Shop (s), Quit (q): ").strip().lower()

# =====================
# Main game loop
# =====================
def main():
    print("Balatro-like Roguelike Poker — Expanded Hands & Table")
    print("Form 5-card hands from 8 cards, score chips × multipliers, stack jokers, and beat escalating blinds.\n")

    rs = RunState()

    while True:
        print(f"\n=== Ante {rs.ante} — {rs.current_blind} ===")
        print(f"Money: {rs.player.money} | Redraws: {rs.player.redraws_left} | Jokers: {[j.name for j in rs.player.jokers]}")
        rs.deal_hand()
        print("\nYour 8-card hand:")
        print_hand(rs.player.hand)

        choice = prompt_choice()
        if choice == "q":
            print("Thanks for playing!")
            sys.exit(0)

        if choice == "s":
            shop = sample_jokers()
            print("\nShop (Jokers cost $10):")
            for i, j in enumerate(shop):
                print(f"  {i}: {j.name} (+{j.add_chips} chips, x{j.mult})")
            pick = input("Buy index or Enter to skip: ").strip()
            if pick.isdigit():
                idx = int(pick)
                if 0 <= idx < len(shop):
                    if rs.player.money >= 10:
                        rs.player.money -= 10
                        rs.player.jokers.append(shop[idx])
                        print(f"Purchased: {shop[idx].name}")
                    else:
                        print("Not enough money.")
                else:
                    print("Invalid index.")
            continue

        if choice == "d":
            inds = prompt_indices("Indices to discard (space-separated, up to 5): ", 5)
            ok, msg = rs.discard_and_draw(inds)
            print(msg)
            print("\nYour hand now:")
            print_hand(rs.player.hand)
            continue

        if choice == "p":
            play_inds = prompt_indices("Choose EXACTLY 5 indices to play: ", 5)
            if len(play_inds) != 5:
                print("You must pick exactly 5 cards.")
                continue
            if max(play_inds) >= len(rs.player.hand) or min(play_inds) < 0:
                print("Index out of range.")
                continue

            selected = [rs.player.hand[i] for i in play_inds]

            print("\nPoker table:")
            print_poker_table(selected)

            htype = eval_poker_hand(selected)
            base, mult, total = score_hand(selected, htype, rs.player.jokers)
            print(f"\nHand: {htype.value}")
            print(f"Base chips: {base} | Total multiplier: x{mult:.2f} | Score: {total}")

            rs.hands_played += 1

            # Remove played cards from hand
            for i in sorted(play_inds, reverse=True):
                rs.player.hand.pop(i)

            # Success check
            if total >= rs.current_blind.target:
                print(f"Success! Beat target {rs.current_blind.target}.")
                rs.player.money += 8  # reward for beating blind
                rs.next_blind()
                rs.deal_hand()
                continue
            else:
                if rs.hands_played >= 3:
                    print("You ran out of hands this blind. Run failed.")
                    print(f"Final Ante: {rs.ante}, Money: {rs.player.money}, Jokers: {[j.name for j in rs.player.jokers]}")
                    sys.exit(0)
                else:
                    print(f"Not enough (need {rs.current_blind.target}). You can try another hand (up to 3 per blind).")
                    rs.deal_hand()
                    continue

        # If no valid choice, just loop back
        print("Invalid choice. Try again.")

# Entry point
if __name__ == "__main__":
    main()
