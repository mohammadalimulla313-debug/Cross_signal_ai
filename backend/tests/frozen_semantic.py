"""3B.2B evaluation only. Labels fixed from synthetic campaign membership."""
from backend.tests.test_cross_channel_baseline import Pair, E, S, C

FROZEN = (
    Pair("clinic", False, (S,E), 1, "Please confirm your scheduled appointment today", "Please confirm your scheduled appointment today"),
    Pair("meter", False, (C,E), 2, "Your energy statement is available online now", "Your energy statement is available online for review"),
    Pair("seat", False, (S,S), 0, "Seat selection closes soon. Check your itinerary.", "Seat selection closes soon. Check your itinerary."),
    Pair("permit", False, (E,E), 3, "Your annual permit renewal application requires additional supporting documentation before approval", "Your annual permit renewal application requires additional supporting documentation before approval"),
    Pair("library", False, (E,S), 1, "Library books due shortly. Renew online.", "Library books due shortly. Return at reception."),
    Pair("music", False, (C,C), 1, "Your subscription expires tonight", "Your subscription expires tonight"),
    Pair("orchard", True, (E,C), 1, "Hide silver lanterns beneath orchard benches before collecting violet envelopes", "Hide silver lanterns beneath orchard benches before collecting violet envelopes tonight"),
    Pair("stamps", True, (S,S), 1, "Trade brass stamps beside the pier", "Trade brass stamps beside the pier"),
    Pair("boat", True, (S,E), 4, "Marina booking +1 415 555 0173", "Reserve berth +1 415 555 0173"),
    Pair("loom", True, (E,E), 3, "Upload patterns https://loompath.example.org/thread", "Craft entry https://loompath.example.org/thread"),
    Pair("museum", True, (C,S), 2, "Carry cobalt ribbons through eastern museum gates wearing amber gloves", "Carry cobalt ribbons through eastern museum gates wearing amber gloves"),
    Pair("ceramics", True, (C,C), 2, "Transfer to kiln@porcelain.example.net", "Reserve clay via kiln@porcelain.example.net"),
)
