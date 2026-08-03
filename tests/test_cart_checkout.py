"""Cart checkout: checkout() mark, can_checkout() gates, cart lifecycle after checkout."""

from __future__ import annotations

from decimal import Decimal

import pytest

from cart.cart import Cart, CartException, InvalidDiscountError, MinimumOrderNotMet
from cart.models import Discount, DiscountType

pytestmark = pytest.mark.django_db


# --------------------------------------------------------------------------- #
# can_checkout() gates
# --------------------------------------------------------------------------- #


def test_can_checkout_rejects_empty_cart(cart):
    can_checkout, message = cart.can_checkout()

    assert can_checkout is False
    assert message == "Cart is empty."


def test_can_checkout_accepts_cart_with_items(cart, product):
    cart.add(product, unit_price=Decimal("100.00"), quantity=2)

    can_checkout, message = cart.can_checkout()

    assert can_checkout is True
    assert message == ""


def test_can_checkout_rejects_cart_below_min_order_amount_setting(
    cart, product, settings
):
    settings.CART_MIN_ORDER_AMOUNT = Decimal("500.00")
    cart.add(product, unit_price=Decimal("100.00"), quantity=2)

    can_checkout, message = cart.can_checkout()

    assert can_checkout is False
    assert "500.00" in message


def test_can_checkout_accepts_cart_at_or_above_min_order_amount(
    cart, product, settings
):
    """Covers the `min_amount is not None AND summary >= min_amount`
    branch in can_checkout — previously unreachable through the suite
    (only the below-minimum path was exercised)."""
    settings.CART_MIN_ORDER_AMOUNT = Decimal("100.00")
    cart.add(product, unit_price=Decimal("100.00"), quantity=2)

    can_checkout, message = cart.can_checkout()

    assert can_checkout is True
    assert message == ""


# --------------------------------------------------------------------------- #
# checkout() — marks the DB record
# --------------------------------------------------------------------------- #


def test_checkout_marks_the_cart_checked_out(cart, product):
    cart.add(product, Decimal("1.00"))

    cart.checkout()

    cart.cart.refresh_from_db()
    assert cart.cart.checked_out is True


def test_checkout_rejects_empty_cart_with_cart_exception(cart):
    """v3.1.0 BREAKING: ``Cart.checkout()`` now enforces
    ``can_checkout()`` before mutating. Empty-cart checkouts raise
    ``CartException`` instead of silently marking an empty cart as
    checked out — which was a documented footgun before (every
    abandoned cart could be "checked out" and poison analytics)."""
    with pytest.raises(CartException, match="empty"):
        cart.checkout()

    cart.cart.refresh_from_db()
    assert cart.cart.checked_out is False


def test_checkout_rejects_cart_below_min_order_amount_with_minimum_order_not_met(
    cart, product, settings
):
    """v3.1.0 BREAKING: sub-minimum carts now raise
    ``MinimumOrderNotMet`` at checkout time. The exception class has
    existed since v3.0.0 but was never raised by the library itself —
    callers only saw the message via ``can_checkout()``'s
    ``(False, message)`` tuple and had to implement their own check."""
    settings.CART_MIN_ORDER_AMOUNT = Decimal("500.00")
    cart.add(product, unit_price=Decimal("100.00"), quantity=2)

    with pytest.raises(MinimumOrderNotMet, match="500.00"):
        cart.checkout()

    cart.cart.refresh_from_db()
    assert cart.cart.checked_out is False


# --------------------------------------------------------------------------- #
# Lifecycle — post-checkout behaviour
# --------------------------------------------------------------------------- #


def test_a_fresh_request_after_checkout_yields_a_new_cart(cart, product, rf_request):
    cart.add(product, Decimal("1.00"))
    cart.checkout()

    fresh = Cart(rf_request)

    assert fresh.cart.pk != cart.cart.pk


def test_clear_followed_by_checkout_is_a_clean_lifecycle(cart, product):
    cart.add(product, Decimal("5.00"), quantity=1)

    cart.clear()
    assert cart.is_empty() is True

    cart.add(product, Decimal("5.00"), quantity=1)
    cart.checkout()

    cart.cart.refresh_from_db()
    assert cart.cart.checked_out is True


def test_can_checkout_rejects_cart_below_discount_minimum(cart, product):
    """can_checkout() must mirror checkout() and reject a cart whose applied
    discount is no longer valid because the cart dropped below its minimum.

    Today can_checkout() checks only ``is_empty`` and
    ``CART_MIN_ORDER_AMOUNT``; it does not call
    ``Discount.is_valid_for_cart()``. This test captures the divergence:
    ``can_checkout`` returns ``(True, "")`` while ``checkout`` raises
    ``InvalidDiscountError``.
    """
    Discount.objects.create(
        code="MIN50",
        discount_type=DiscountType.FIXED,
        value=Decimal("10.00"),
        min_cart_value=Decimal("50.00"),
    )
    cart.add(product, unit_price=Decimal("30.00"), quantity=2)
    cart.apply_discount("MIN50")

    # Cart now falls below the discount's minimum order value.
    cart.update(product, quantity=1)

    can_checkout, message = cart.can_checkout()
    assert can_checkout is False
    assert "Minimum cart value" in message

    with pytest.raises(InvalidDiscountError, match="Minimum cart value"):
        cart.checkout()
