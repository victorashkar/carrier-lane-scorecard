import io
import unittest

from tests.web_case import WebCase


class EmptyWorkspaceTests(WebCase):
    def test_home_leads_to_the_data_page(self):
        response = self.client.get("/", follow_redirects=True)
        self.assertEqual(response.request.path, "/data/")
        self.assertIn("Nothing is loaded yet", response.get_data(as_text=True))

    def test_every_page_says_the_data_is_synthetic(self):
        self.assertIn("synthetic", self.page("/data/"))
        self.assertIn("synthetic", self.page("/nothing-here", status=404))

    def test_optional_files_are_marked(self):
        text = self.page("/data/")
        for name in ("capacity.csv", "fuel_schedules.csv", "diesel_prices.csv"):
            self.assertIn(f"<td>{name} (optional)</td>", text)
        self.assertIn("<td>rates.csv</td>", text)

    def test_upload_without_files_gets_a_message(self):
        response = self.client.post("/data/upload")
        self.assertEqual(response.status_code, 400)
        self.assertIn("choose at least one CSV file", response.get_data(as_text=True))

    def test_wrong_sample_size_gets_a_message(self):
        for text, message in (("many", "not a whole number"), ("5", "from 100 to 50000")):
            response = self.client.post("/data/sample", data={"shipments": text})
            self.assertEqual(response.status_code, 400)
            self.assertIn(message, response.get_data(as_text=True))
        self.assertFalse(self.workspace.has_data())

    def test_request_from_another_site_is_refused(self):
        response = self.client.post("/data/sample", headers={"Origin": "http://elsewhere.test"})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.workspace.has_data())

    def test_download_before_loading(self):
        self.assertIn("load data first", self.page("/data/files/rates.csv", status=400))


class LoadedWorkspaceTests(WebCase):
    sample_shipments = 500

    def test_sample_button_loads_and_lists_rejects(self):
        response = self.client.post("/data/sample", data={"shipments": "600", "seed": "3"},
                                    headers={"Origin": "http://localhost"},
                                    follow_redirects=True)
        text = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('<td>shipments</td><td class="num">600</td>', text)
        self.assertIn("Rejected rows: 6", text)
        self.assertIn("unknown carrier C99", text)

    def test_sample_can_use_real_diesel_prices(self):
        def load(**form):
            return self.client.post("/data/sample", follow_redirects=True,
                                    data={"shipments": "500", **form}).get_data(as_text=True)

        real = load(real_diesel="on")
        self.assertIn("Diesel prices: real U.S. weekly averages", real)
        self.assertIn("2025-01-20,3.715", self.page("/data/files/diesel_prices.csv"))
        self.assertIn("Diesel prices: not the cached EIA figures", load())

    def test_upload_replaces_one_file(self):
        response = self.client.post("/data/upload", follow_redirects=True, data={
            "files": [(io.BytesIO(b"day\n2025-01-01\n"), "holidays.csv")]})
        self.assertIn('<td>holidays</td><td class="num">1</td>',
                      response.get_data(as_text=True))

    def test_upload_can_add_rows(self):
        def upload(body, **form):
            return self.client.post("/data/upload", follow_redirects=True, data={
                "files": [(io.BytesIO(body), "holidays.csv")], **form}).get_data(as_text=True)

        upload(b"day\n2025-01-01\n")
        self.assertIn('<td>holidays</td><td class="num">2</td>',
                      upload(b"day\n2025-07-04\n", add="on"))
        self.assertIn("the columns differ", upload(b"date\n2025-07-04\n", add="on"))

    def test_bad_upload_names_the_problem(self):
        response = self.client.post("/data/upload", data={
            "files": [(io.BytesIO(b"x\n1\n"), "holidays.csv")]})
        self.assertEqual(response.status_code, 400)
        self.assertIn("holidays.csv has no column day", response.get_data(as_text=True))

    def test_only_listed_files_can_be_downloaded(self):
        self.assertIn("file,line,reason", self.page("/data/files/rejects.csv"))
        self.page("/data/files/freight.db", status=400)


if __name__ == "__main__":
    unittest.main()
