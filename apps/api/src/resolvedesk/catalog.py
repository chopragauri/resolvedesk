"""Deterministic simulated store. Dates are offsets from the business clock."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CustomerSeed:
    id: str
    email: str
    full_name: str
    locale: str
    role: str


@dataclass(frozen=True)
class OrderSeed:
    id: str
    customer_id: str
    status: str
    total_cents: int
    product: str
    address: str
    placed_days_ago: int
    delivered_days_ago: int | None
    shipment_status: str
    shipped_days_ago: int | None
    eta_days_from_now: int | None
    payment_status: str
    payment_cents: int


@dataclass(frozen=True)
class RefundSeed:
    id: str
    order_id: str
    amount_cents: int
    reason: str


CUSTOMERS: tuple[CustomerSeed, ...] = (
    CustomerSeed("cust_aarav", "aarav.shah@example.test", "Aarav Shah", "en", "customer"),
    CustomerSeed("cust_priya", "priya.nair@example.test", "Priya Nair", "hi", "customer"),
    CustomerSeed("cust_rohan", "rohan.mehta@example.test", "Rohan Mehta", "hinglish", "customer"),
    CustomerSeed("cust_meera", "meera.iyer@example.test", "Meera Iyer", "en", "customer"),
    CustomerSeed("cust_kabir", "kabir.singh@example.test", "Kabir Singh", "hi", "customer"),
    CustomerSeed("cust_ananya", "ananya.das@example.test", "Ananya Das", "hinglish", "customer"),
    CustomerSeed("cust_vikram", "vikram.rao@example.test", "Vikram Rao", "en", "customer"),
    CustomerSeed("cust_sara", "sara.khan@example.test", "Sara Khan", "en", "customer"),
    CustomerSeed("staff_agent", "agent@example.test", "Agent Iyer", "en", "agent"),
    CustomerSeed("staff_supervisor", "supervisor@example.test", "Supervisor Khan", "en", "supervisor"),
)

ORDERS: tuple[OrderSeed, ...] = (
    OrderSeed(
        "ord_aarav_hoodie",
        "cust_aarav",
        "delivered",
        249900,
        "hoodie",
        "12 MG Road, Bengaluru 560001",
        20,
        10,
        "delivered",
        12,
        None,
        "captured",
        249900,
    ),
    OrderSeed(
        "ord_aarav_cable",
        "cust_aarav",
        "delivered",
        49900,
        "cable",
        "12 MG Road, Bengaluru 560001",
        60,
        50,
        "delivered",
        55,
        None,
        "captured",
        49900,
    ),
    OrderSeed(
        "ord_aarav_lamp",
        "cust_aarav",
        "paid",
        189900,
        "lamp",
        "12 MG Road, Bengaluru 560001",
        1,
        None,
        "pending",
        None,
        5,
        "captured",
        189900,
    ),
    OrderSeed(
        "ord_priya_saree",
        "cust_priya",
        "delivered",
        320000,
        "saree",
        "8 Residency Road, Pune 411001",
        12,
        5,
        "delivered",
        7,
        None,
        "captured",
        320000,
    ),
    OrderSeed(
        "ord_priya_kurta",
        "cust_priya",
        "shipped",
        159900,
        "kurta",
        "8 Residency Road, Pune 411001",
        14,
        None,
        "shipped",
        8,
        -4,
        "captured",
        159900,
    ),
    OrderSeed(
        "ord_priya_dupatta",
        "cust_priya",
        "refunded",
        89000,
        "dupatta",
        "8 Residency Road, Pune 411001",
        10,
        3,
        "delivered",
        5,
        None,
        "refunded",
        89000,
    ),
    OrderSeed(
        "ord_rohan_headphones",
        "cust_rohan",
        "delivered",
        499900,
        "headphones",
        "19 Linking Road, Mumbai 400050",
        15,
        8,
        "delivered",
        10,
        None,
        "captured",
        499900,
    ),
    OrderSeed(
        "ord_rohan_speaker",
        "cust_rohan",
        "paid",
        299900,
        "speaker",
        "19 Linking Road, Mumbai 400050",
        2,
        None,
        "pending",
        None,
        4,
        "captured",
        299900,
    ),
    OrderSeed(
        "ord_rohan_watch",
        "cust_rohan",
        "delivered",
        219900,
        "watch",
        "19 Linking Road, Mumbai 400050",
        18,
        12,
        "delivered",
        14,
        None,
        "captured",
        219900,
    ),
    OrderSeed(
        "ord_meera_book",
        "cust_meera",
        "delivered",
        79900,
        "book",
        "4 Church Street, Bengaluru 560001",
        6,
        2,
        "delivered",
        3,
        None,
        "captured",
        79900,
    ),
    OrderSeed(
        "ord_meera_mug",
        "cust_meera",
        "cancelled",
        34900,
        "mug",
        "4 Church Street, Bengaluru 560001",
        9,
        None,
        "pending",
        None,
        None,
        "refunded",
        34900,
    ),
    OrderSeed(
        "ord_kabir_shoes",
        "cust_kabir",
        "delivered",
        279900,
        "shoes",
        "77 Civil Lines, Jaipur 302006",
        25,
        20,
        "delivered",
        22,
        None,
        "captured",
        279900,
    ),
    OrderSeed(
        "ord_kabir_socks",
        "cust_kabir",
        "delivered",
        19900,
        "socks",
        "77 Civil Lines, Jaipur 302006",
        48,
        40,
        "delivered",
        42,
        None,
        "captured",
        19900,
    ),
    OrderSeed(
        "ord_ananya_phone",
        "cust_ananya",
        "paid",
        1599900,
        "phone",
        "3 Salt Lake, Kolkata 700091",
        1,
        None,
        "pending",
        None,
        6,
        "captured",
        1599900,
    ),
    OrderSeed(
        "ord_ananya_case",
        "cust_ananya",
        "delivered",
        89900,
        "case",
        "3 Salt Lake, Kolkata 700091",
        11,
        6,
        "delivered",
        8,
        None,
        "captured",
        89900,
    ),
    OrderSeed(
        "ord_vikram_mixer",
        "cust_vikram",
        "shipped",
        349900,
        "mixer",
        "90 Boat Club Road, Chennai 600028",
        4,
        None,
        "shipped",
        1,
        3,
        "captured",
        349900,
    ),
    OrderSeed(
        "ord_vikram_pan",
        "cust_vikram",
        "delivered",
        149900,
        "pan",
        "90 Boat Club Road, Chennai 600028",
        5,
        1,
        "delivered",
        2,
        None,
        "partially_refunded",
        149900,
    ),
    OrderSeed(
        "ord_sara_quilt",
        "cust_sara",
        "delivered",
        459900,
        "quilt",
        "44 Park Street, Kolkata 700016",
        20,
        15,
        "delivered",
        17,
        None,
        "captured",
        459900,
    ),
    OrderSeed(
        "ord_sara_pillow",
        "cust_sara",
        "paid",
        99900,
        "pillow",
        "44 Park Street, Kolkata 700016",
        1,
        None,
        "pending",
        None,
        5,
        "captured",
        99900,
    ),
)

REFUNDS: tuple[RefundSeed, ...] = (
    RefundSeed("rfd_priya_dupatta", "ord_priya_dupatta", 89000, "seed full refund"),
    RefundSeed("rfd_vikram_pan", "ord_vikram_pan", 20000, "seed partial refund"),
    RefundSeed("rfd_meera_mug", "ord_meera_mug", 34900, "seed cancellation refund"),
)

ORDERS_BY_ID = {order.id: order for order in ORDERS}
CUSTOMERS_BY_ID = {customer.id: customer for customer in CUSTOMERS}
CUSTOMERS_BY_EMAIL = {customer.email: customer for customer in CUSTOMERS}


def product_aliases(product: str) -> tuple[str, ...]:
    extra = {
        "saree": ("saree", "sari", "साड़ी", "साडी"),
        "kurta": ("kurta", "कुर्ता"),
        "dupatta": ("dupatta", "दुपट्टा"),
        "shoes": ("shoes", "जूते"),
        "watch": ("watch", "घड़ी"),
    }
    return extra.get(product, (product,))
