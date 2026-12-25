from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import Order, OrderStatusHistory


LIFECYCLE = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def advance_due_orders(db: Session) -> int:
    now = datetime.now(timezone.utc)
    advanced = 0
    orders = db.query(Order).filter(
        Order.status.in_(LIFECYCLE[:-1]),
        Order.next_transition_at.is_not(None),
        Order.next_transition_at <= now,
    ).all()
    for order in orders:
        if order.status not in LIFECYCLE:
            continue
        index = LIFECYCLE.index(order.status)
        if index >= len(LIFECYCLE) - 1:
            continue
        if db.query(OrderStatusHistory).filter(
            OrderStatusHistory.order_id == order.id,
            OrderStatusHistory.status == LIFECYCLE[index + 1],
        ).first():
            continue
        order.status = LIFECYCLE[index + 1]
        db.add(OrderStatusHistory(order_id=order.id, status=order.status))
        if order.status != "DELIVERED":
            order.next_transition_at = now + timedelta(seconds=settings.order_transition_seconds)
        else:
            order.next_transition_at = None
        advanced += 1
    if advanced:
        db.commit()
    return advanced
