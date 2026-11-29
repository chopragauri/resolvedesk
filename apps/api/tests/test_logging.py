from resolvedesk.logging import mask_text, mask_value


def test_masks_email_and_phone() -> None:
    masked = mask_text("Mail aarav.shah@example.test or +91 98111 22334")
    assert "aarav.shah@example.test" not in masked
    assert "[email]" in masked
    assert "[phone]" in masked


def test_masks_address_fields() -> None:
    masked = mask_value({"shipping_address": {"line1": "12 MG Road"}, "order_id": "ord_1"})
    assert masked["shipping_address"] == "[address]"
    assert masked["order_id"] == "ord_1"
