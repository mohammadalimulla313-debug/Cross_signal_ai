"""Frozen independent synthetic evaluation. No threshold fitting on these rows."""

from backend.tests.test_cross_channel_baseline import Pair, E, S, C

HELD_OUT = (
    Pair("branch", False, (E, S), 0, "Wells Fargo mortgage statements are ready.", "Wells Fargo rewards sweepstakes starts now."),
    Pair("streaming", False, (C, C), 1, "Netflix subtitle settings changed.", "Netflix cancellation requires a transfer."),
    Pair("redirect", False, (E, C), 0, "Wedding photos https://tinyurl.com/fictionAz", "Debt appeal https://tinyurl.com/fictionBx"),
    Pair("hotline", False, (S, S), 0, "Renew fishing permit +1 800 555 0112", "School bus dispatch +1 800 555 0112"),
    Pair("template", False, (E, S), 2, "A new device connected to your profile. Review activity in settings.", "A new device connected to your profile. Review activity by sending credentials."),
    Pair("calendar", False, (E, E), 0, "Orchestra rehearsal begins at dusk.", "Check the coolant pressure tomorrow."),
    Pair("callback", True, (E, C), 6, "FedEx rerouting desk +1 503 555 0113", "FedEx needs a signature. Ring +1-503-555-0113"),
    Pair("billing", True, (S, S), 9, "Apple storage renewal remit to vault@orchard.example.net", "Apple billing accepts funds via vault@orchard.example.net"),
    Pair("host", True, (S, C), 96, "Unlock inventory https://crate.example.org/x", "Warehouse clearance https://crate.example.org/y"),
    Pair("dual", True, (E, E), 3, "Adoption fee +1 650 555 0114 https://paws.example.com/pay", "Arrange transport https://paws.example.com/go +1-650-555-0114"),
    Pair("reference", True, (S, C), 10, "Appeal parking ticket ZEBRA-MQ at the kiosk.", "Read ZEBRA-MQ to dismiss the citation."),
    Pair("recovery", True, (C, C), 72, "Google reset team via help@reset.example.org", "Google recovery contact help@reset.example.org"),
)
