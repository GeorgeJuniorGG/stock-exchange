"""Domain enumerations."""

from enum import Enum


class Side(str, Enum):
    """The direction of an order.

    BID = buy order (the price is the *maximum* the buyer will pay).
    ASK = sell order (the price is the *minimum* the seller will accept).
    """

    BID = "BID"
    ASK = "ASK"


class OrderStatus(str, Enum):
    """Lifecycle of an order.

    OPEN             -> accepted, nothing filled yet.
    PARTIALLY_FILLED -> some quantity traded, remainder still resting.
    FILLED           -> fully traded, nothing remaining.
    EXPIRED          -> validity window passed before it could fully fill.
    """

    OPEN = "OPEN"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    EXPIRED = "EXPIRED"
