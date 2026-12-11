import unittest

from fastapi.testclient import TestClient

import main


class TestDispatchAPI(unittest.TestCase):
    def setUp(self):
        main.dispatch_service.reset_simulation()
        self.client = TestClient(main.app)

    def tearDown(self):
        main.dispatch_service.reset_simulation()

    def test_config_reports_batch_capacity(self):
        response = self.client.get("/config")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["max_batch_capacity"], 4)

    def test_partner_and_order_endpoints_expose_dispatch_state(self):
        partner_response = self.client.post("/partners", json={"x": 20, "y": 30})
        self.assertEqual(partner_response.status_code, 200)
        partner_id = partner_response.json()["partner"]["id"]

        order_response = self.client.post(
            "/orders", json={"x": 21, "y": 31, "priority": 10}
        )
        self.assertEqual(order_response.status_code, 200)
        order = order_response.json()["order"]
        self.assertEqual(order["status"], "ASSIGNED")
        self.assertEqual(order["assigned_partner_id"], partner_id)
        self.assertEqual(self.client.get("/partners").json()[0]["status"], "BUSY")

    def test_generated_order_ids_remain_unique_at_scale(self):
        ids = set()
        for index in range(1000):
            response = self.client.post(
                "/orders", json={"x": index % 100, "y": (index * 37) % 100, "priority": 1}
            )
            self.assertEqual(response.status_code, 200)
            ids.add(response.json()["order"]["id"])

        self.assertEqual(len(ids), 1000)
        self.assertEqual(len(self.client.get("/orders").json()), 1000)


if __name__ == "__main__":
    unittest.main()
