"""Mutations on a checked-out cart must be rejected.

``checkout()`` finalizes a cart, but the mutation methods historically had
no ``checked_out`` guard: a stale facade (double-clicked submit, second
tab, retried request) could keep adding, removing, or re-pricing items on
the finalized order. These tests pin the guard: every mutation on a
checked-out cart raises :class:`AlreadyCheckedOut` and leaves the cart
untouched.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from cart.cart import AlreadyCheckedOut

pytestmark = pytest.mark.django_db


@pytest.fixture
def checked_out_cart(cart, product):
    cart.add(product, Decimal("10.00"), quantity=2)
    cart.checkout()
    return cart


def test_add_on_checked_out_cart_raises(checked_out_cart, product_factory):
    new_product = product_factory(name="PostCheckout")

    with pytest.raises(AlreadyCheckedOut):
        checked_out_cart.add(new_product, Decimal("5.00"), quantity=1)

    assert checked_out_cart.cart.items.count() == 1


def test_update_on_checked_out_cart_raises(checked_out_cart, product):
    with pytest.raises(AlreadyCheckedOut):
        checked_out_cart.update(product, quantity=10)

    assert checked_out_cart.cart.items.first().quantity == 2


def test_remove_on_checked_out_cart_raises(checked_out_cart, product):
    with pytest.raises(AlreadyCheckedOut):
        checked_out_cart.remove(product)

    assert checked_out_cart.cart.items.count() == 1


def test_clear_on_checked_out_cart_raises(checked_out_cart):
    with pytest.raises(AlreadyCheckedOut):
        checked_out_cart.clear()

    assert checked_out_cart.cart.items.count() == 1


def test_add_bulk_on_checked_out_cart_raises(checked_out_cart, product_factory):
    with pytest.raises(AlreadyCheckedOut):
        checked_out_cart.add_bulk(
            [
                {
                    "product": product_factory(name="BulkPostCheckout"),
                    "unit_price": Decimal("5.00"),
                    "quantity": 1,
                },
            ]
        )

    assert checked_out_cart.cart.items.count() == 1


def test_apply_discount_on_checked_out_cart_raises(
    checked_out_cart, discount_percent
):
    with pytest.raises(AlreadyCheckedOut):
        checked_out_cart.apply_discount("PERCENT20")

    checked_out_cart.cart.refresh_from_db()
    assert checked_out_cart.cart.discount is None


def test_remove_discount_on_checked_out_cart_raises(
    cart, product, discount_percent
):
    cart.add(product, Decimal("100.00"), quantity=2)
    cart.apply_discount("PERCENT20")
    cart.checkout()

    with pytest.raises(AlreadyCheckedOut):
        cart.remove_discount()

    cart.cart.refresh_from_db()
    assert cart.cart.discount == discount_percent


def test_merge_into_checked_out_cart_raises(checked_out_cart, other_cart, product_factory):
    other_cart.add(product_factory(name="MergeSource"), Decimal("5.00"), quantity=1)

    with pytest.raises(AlreadyCheckedOut):
        checked_out_cart.merge(other_cart)

    assert checked_out_cart.cart.items.count() == 1
    assert other_cart.cart.items.count() == 1


def test_merge_from_checked_out_cart_raises(cart, checked_out_cart):
    """Merging *from* a finalized cart would clear it — the completed
    order's items would vanish from the record."""
    with pytest.raises(AlreadyCheckedOut):
        cart.merge(checked_out_cart)

    assert checked_out_cart.cart.items.count() == 1


def test_already_checked_out_is_a_cart_exception(checked_out_cart, product):
    """Downstream code catching ``CartException`` keeps working."""
    from cart.cart import CartException

    with pytest.raises(CartException):
        checked_out_cart.add(product, Decimal("10.00"))
