"""Small hand-made databases for tests."""
from lanescore import db


def make_db(carriers=("C1", "C2")):
    connection = db.create()
    for carrier_id in carriers:
        connection.execute("INSERT INTO carriers VALUES (?, ?, 1000, 10)", (carrier_id, carrier_id))
    return connection


def add_rate(connection, carrier_id, cents_per_cwt, transit=2, min_weight=0, minimum=0,
             valid_from="2025-01-01", valid_to="2025-12-31", lane=("CHI", "DAL")):
    connection.execute(
        "INSERT INTO rates VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (carrier_id, *lane, valid_from, valid_to, min_weight, cents_per_cwt, minimum, transit))


def add_shipment(connection, shipment_id, carrier_id="C1", shipped="2025-03-03",
                 promised="2025-03-06", delivered="2025-03-06", weight=1000, volume=10,
                 ordered=4, received=4, accessorials="", reason="", lane=("CHI", "DAL")):
    connection.execute(
        "INSERT INTO shipments VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (shipment_id, carrier_id, *lane, shipped, promised, delivered, weight, volume,
         ordered, received if delivered else None, accessorials, reason))
