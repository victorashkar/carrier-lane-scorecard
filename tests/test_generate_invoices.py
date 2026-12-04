import hashlib
import tempfile
import unittest
from pathlib import Path

from lanescore.generate import generate

# SHA-256 of the invoice files that generate(shipments=2000, seed=3) wrote before the
# invoice step was split out of generate.py. The split must not change a single byte.
DIGESTS = {
    "synthetic": {
        "invoices.csv": "fc31a2382652fc8bdf06041b580228defbf314105d3be42b6791d341529bcfca",
        "invoice_lines.csv": "0949c346be38f13ba623665dffc13f415537aef678b1b25d57cedd6b0206a77d",
        "truth_invoices.csv": "15a5e74481f2e87891b44bb8b6a4f4e3bf5eb21283f12942b10a800808e06197",
    },
    "eia": {
        "invoices.csv": "1faa5212643f7ae7d6211dbb6dc6fddbc40edecca904271decb3232fcd4ee5f7",
        "invoice_lines.csv": "d6fc4a63a72e86dcd44a39e1a8c5dd555e6accb0b406d4b9e8f04a229c47be31",
        "truth_invoices.csv": "ec6f370d940af44b02942f047f206ee5967d6e5d8b530ef0cc509334e30b018c",
    },
}


class InvoiceFilesTests(unittest.TestCase):
    def test_invoice_files_are_unchanged(self):
        for diesel, digests in DIGESTS.items():
            with tempfile.TemporaryDirectory() as folder:
                generate(folder, shipments=2000, seed=3, diesel=diesel)
                for name, digest in digests.items():
                    data = (Path(folder) / name).read_bytes()
                    self.assertEqual(hashlib.sha256(data).hexdigest(), digest, (diesel, name))


if __name__ == "__main__":
    unittest.main()
