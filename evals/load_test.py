"""
evals/load_test.py — Locust load test for the API.
Run with: locust -f evals/load_test.py --headless -u 10 -r 2 --run-time 60s --host http://localhost:8000
"""
import random
from locust import HttpUser, task, between

COMPANIES = ["Notion", "Linear", "Figma", "Vercel", "Intercom", "Slack", "Airtable"]


class AnalysisUser(HttpUser):
    wait_time = between(5, 15)  # Realistic wait between requests

    @task(3)
    def submit_analysis(self):
        """Submit a new analysis job."""
        company = random.choice(COMPANIES)
        with self.client.post(
            "/api/v1/analyze",
            json={
                "target_company": company,
                "query": f"Analyze {company} pricing and competitive position",
                "depth": "quick",
            },
            catch_response=True,
        ) as response:
            if response.status_code == 202:
                self._last_job_id = response.json().get("job_id")
                response.success()
            else:
                response.failure(f"Status {response.status_code}")

    @task(5)
    def check_status(self):
        """Poll job status."""
        job_id = getattr(self, "_last_job_id", None)
        if not job_id:
            return
        with self.client.get(
            f"/api/v1/status/{job_id}",
            catch_response=True,
        ) as response:
            if response.status_code in (200, 404):
                response.success()
            else:
                response.failure(f"Status {response.status_code}")

    @task(1)
    def list_reports(self):
        """List recent reports."""
        self.client.get("/api/v1/reports?limit=10")

    @task(2)
    def health_check(self):
        self.client.get("/health")
