import os

# Tests never hit the network: force mock flight data before app modules load.
os.environ["MOCK_FLIGHTS"] = "1"
