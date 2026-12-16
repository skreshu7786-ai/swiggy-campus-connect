"""Locust load testing script for Swiggy Campus Connect.

Run with:
    locust -f locustfile.py --host=http://127.0.0.1:8000
"""

from locust import HttpUser, between, task


class CampusStudentUser(HttpUser):
    wait_time = between(0.5, 2.0)

    def on_start(self):
        res = self.client.post(
            "/api/auth/login",
            json={"email": "aarav@smail.iitm.ac.in", "password": "Campus@123"},
        )
        if res.status_code == 200:
            self.token = res.json()["access_token"]
            self.headers = {"Authorization": f"Bearer {self.token}"}
        else:
            self.headers = {}

    @task(4)
    def discover_budget_meals(self):
        self.client.get("/api/catalog/meals?college_id=1&max_price=99")

    @task(2)
    def ai_recommendations(self):
        self.client.get("/api/ai/recommendations?college_id=1&limit=4", headers=self.headers)

    @task(2)
    def budget_meal_plan(self):
        self.client.post(
            "/api/ai/budget-plan",
            json={"budget": 150, "mode": "daily", "dietary_preference": "all"},
        )

    @task(1)
    def group_orders_browse(self):
        self.client.get("/api/group-orders?college_id=1")
