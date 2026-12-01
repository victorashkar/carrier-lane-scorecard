"""Shared set-up for page tests: an app on a temporary workspace."""
import tempfile
import unittest

from lanescore.web import create_app


class WebCase(unittest.TestCase):
    """Each test class gets one workspace; `sample_shipments` fills it first."""

    sample_shipments = 0

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.app = create_app(folder.name + "/data")
        cls.workspace = cls.app.config["WORKSPACE"]
        if cls.sample_shipments:
            cls.workspace.load_sample(cls.sample_shipments, 7)
        cls.client = cls.app.test_client()

    def page(self, url, status=200, **query):
        response = self.client.get(url, query_string=query)
        self.addCleanup(response.close)
        self.assertEqual(response.status_code, status, response.get_data(as_text=True)[:2000])
        return response.get_data(as_text=True)
