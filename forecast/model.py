"""Turn the riders' answers into a forecast."""

# Trips are grouped by how long they take on an e-bike, because the fee follows the minutes.
GROUPS = ((0.0, 7.0), (7.0, 13.519), (13.519, 20.0), (20.0, 30.0), (30.0, 45.0))
