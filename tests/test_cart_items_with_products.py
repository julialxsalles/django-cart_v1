"""Cart.items_with_products() batch-prefetch behaviour."""

from __future__ import annotations

from decimal import Decimal

import pytest

pytestmark = pytest.mark.django_db


def test_items_with_products_omits_deleted_product(cart, product):
    """A product that is removed from the catalog after being added to the
    cart must not be surfaced by items_with_products(); callers such as
    line-item templates expect each returned item to have a resolvable
    .product."""
    cart.add(product, Decimal("10.00"), quantity=1)
    product.delete()

    items = cart.items_with_products()

    assert len(items) == 0
    # Defensive: any item that *is* returned must be safe to access.
    for item in items:
        assert item.product is not None
