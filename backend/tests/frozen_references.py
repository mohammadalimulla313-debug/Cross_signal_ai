"""Pre-labelled independent 3B.2C scenarios. Keep separate from development."""
from backend.tests.test_cross_channel_baseline import Pair, E, S, C

FROZEN = (
    Pair("ferry", True, (E,S), 12, "Booking reference: RIV-7KD. Cabin upgrade pending.", "Quote riv–7kd at boarding."),
    Pair("patent", True, (S,C), 8, "Application ID TP89K46 for prototype", "Mention tp89k46 when requesting documents."),
    Pair("deposit", True, (C,E), 3, "Use HAZEL-WQ for deposit", "Payment ref #hazel-wq. Await release."),
    Pair("auction", True, (E,E), 1, "Lot identifier MK-8LP4 secured", "Quote MK-8LP4 to obtain artwork"),
    Pair("repair", True, (C,C), 4, "Service file BRK-98D6", "Reference BRK-98D6. Technician assigned."),
    Pair("residency", True, (S,S), 5, "Application number NP63DZ9", "Ref: np63dz9 approved"),
    Pair("library", False, (E,C), 1, "Branch code BX-094", "Library branch code BX-094"),
    Pair("postal", False, (S,E), 0, "Postcode M5V 3L9", "Ship to M5V 3L9"),
    Pair("auth", False, (E,S), 1, "Login OTP YQ49DL2", "Verification code YQ49DL2"),
    Pair("similar", False, (C,C), 3, "Quote LP-8J56", "Application ref LP-8J65"),
    Pair("policy", False, (E,E), 2, "Reference ISO-27001 for audit", "File ISO-27001 for compliance"),
    Pair("room", False, (S,S), 2, "Use CEDAR-HALL entrance", "Use CEDAR-HALL parking"),
)
