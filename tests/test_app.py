import unittest
import uuid

from app import app


class AcademicInsightsTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_health_and_dashboard(self):
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json["status"], "ok")
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_starter_dataset_has_twelve_students(self):
        summary = self.client.get("/api/summary").json
        self.assertEqual(summary["total_students"], 12)
        self.assertEqual(len(self.client.get("/api/students").json), 12)

    def test_student_crud_create_read_update_delete(self):
        student_id = "T" + uuid.uuid4().hex[:9].upper()
        payload = {"student_id": student_id, "student_name": "Test Student", "cohort": "FY",
                   "program": "BCA", "enrollment_status": "Active"}
        created = self.client.post("/api/students", json=payload)
        self.assertEqual(created.status_code, 201)
        found = self.client.get("/api/students", query_string={"q": student_id})
        self.assertEqual(len(found.json), 1)
        self.assertEqual(found.json[0]["student_name"], "Test Student")
        updated = self.client.put(f"/api/students/{student_id}", json={**payload, "student_name": "Updated Name", "cohort": "SY"})
        self.assertEqual(updated.status_code, 200)
        found_again = self.client.get("/api/students", query_string={"q": student_id})
        self.assertEqual(found_again.json[0]["student_name"], "Updated Name")
        self.assertEqual(found_again.json[0]["cohort"], "SY")
        deleted = self.client.delete(f"/api/students/{student_id}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get(f"/api/students?q={student_id}").json, [])

    def test_delete_is_blocked_when_academic_history_exists(self):
        students = self.client.get("/api/students").json
        self.assertTrue(students)
        student_id = students[0]["student_id"]
        response = self.client.delete(f"/api/students/{student_id}")
        self.assertEqual(response.status_code, 409)

    def test_analytics_endpoints(self):
        for endpoint in ("/api/subjects", "/api/review", "/api/attendance-trend",
                         "/api/score-distribution", "/api/activity-summary", "/api/cohort-summary"):
            response = self.client.get(endpoint)
            self.assertEqual(response.status_code, 200, endpoint)



if __name__ == "__main__":
    unittest.main()
