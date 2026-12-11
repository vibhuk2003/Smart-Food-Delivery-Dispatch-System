import unittest

from models.schemas import Location, Order, OrderStatus, Partner, PartnerStatus
from services.dispatch_service import DispatchService


class TestDispatchService(unittest.TestCase):
    def setUp(self):
        self.service = DispatchService()
        self.service.add_partner(Partner(id="P1", location=Location(x=50, y=50)))

    def place(self, order_id, x=50, y=50, priority=1):
        self.service.place_order(
            Order(id=order_id, location=Location(x=x, y=y), priority=priority)
        )

    def test_batches_only_up_to_configured_capacity(self):
        for index in range(5):
            self.place(f"O{index}", x=50 + index)

        partner = self.service.partners["P1"]
        self.assertEqual(partner.current_capacity, 4)
        assigned = [o for o in self.service.orders.values() if o.status == OrderStatus.ASSIGNED]
        pending = [o for o in self.service.orders.values() if o.status == OrderStatus.PENDING]
        self.assertEqual(len(assigned), 4)
        self.assertEqual(len(pending), 1)

    def test_orders_wait_in_queue_when_no_partner_exists(self):
        service = DispatchService()
        for index in range(100):
            service.place_order(
                Order(id=f"WAIT{index}", location=Location(x=10, y=10), priority=1)
            )

        self.assertEqual(len(service.priority_queue.heap), 100)
        self.assertTrue(all(o.status == OrderStatus.PENDING for o in service.orders.values()))

        service.add_partner(Partner(id="LATE", location=Location(x=10, y=10)))

        assigned = sum(o.status == OrderStatus.ASSIGNED for o in service.orders.values())
        pending = sum(o.status == OrderStatus.PENDING for o in service.orders.values())
        self.assertEqual(assigned, 4)
        self.assertEqual(pending, 96)
        self.assertEqual(len(service.priority_queue.heap), 96)

    def test_vip_preempts_low_priority_order_at_capacity(self):
        for index in range(4):
            self.place(f"O{index}", x=50 + index, priority=1)

        self.place("VIP", x=90, priority=10)

        batch = next(b for b in self.service.batches.values() if b.partner_id == "P1")
        self.assertEqual(len(batch.order_ids), 4)
        self.assertIn("VIP", batch.order_ids)
        self.assertEqual(self.service.orders["VIP"].status, OrderStatus.ASSIGNED)
        self.assertEqual(self.service.orders["VIP"].assigned_partner_id, "P1")
        pending = [o.id for o in self.service.orders.values() if o.status == OrderStatus.PENDING]
        self.assertEqual(len(pending), 1)
        self.assertIn(pending[0], {"O0", "O1", "O2", "O3"})

    def test_removing_partner_releases_its_active_batch(self):
        self.place("O1")
        self.place("O2", x=55)
        self.assertEqual(self.service.partners["P1"].status, PartnerStatus.BUSY)

        self.service.remove_partner("P1")

        self.assertNotIn("P1", self.service.partners)
        self.assertEqual(self.service.batches, {})
        for order_id in ("O1", "O2"):
            order = self.service.orders[order_id]
            self.assertEqual(order.status, OrderStatus.PENDING)
            self.assertIsNone(order.assigned_partner_id)


if __name__ == "__main__":
    unittest.main()
