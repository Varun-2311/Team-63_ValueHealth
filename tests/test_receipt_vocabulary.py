"""The regex reader should find fields under common receipt wording, not only the dev layouts' labels."""

import unittest
from datetime import date, time
from decimal import Decimal

from src.extract import item_rows, regex_extract


class ReceiptVocabularyTests(unittest.TestCase):
    def test_common_labels_and_separators(self):
        bill = regex_extract(
            "Store: Hill View Kitchen\n"
            "GST No. 29ABCDE1234F1Z5\n"
            "Receipt No: HV-7781\n"
            "Invoice Date - 12-Dec-2026\n"
            "Expense Head - Meal\n"
            "Veg thali x1   300.00\n"
            "Taxable Value: 300.00\n"
            "IGST: 15.00\n"
            "Amount Payable: Rs. 315.00\n"
        )
        self.assertEqual(bill.vendor, "Hill View Kitchen")
        self.assertEqual(bill.gst_number, "29ABCDE1234F1Z5")
        self.assertEqual(bill.bill_number, "HV-7781")
        self.assertEqual(bill.bill_date, date(2026, 12, 12))
        self.assertEqual(bill.category, "meal")
        self.assertEqual(bill.amount, Decimal("315.00"))
        self.assertEqual(bill.subtotal, Decimal("300.00"))
        self.assertEqual(bill.taxes, [Decimal("15.00")])

    def test_trip_fields_under_other_wording(self):
        bill = regex_extract("Pick up - 22:10\nRoom Nights - 2\nTravel Class: 3A\nTotal 900.00")
        self.assertEqual((bill.pickup, bill.nights, bill.train_class), (time(22, 10), 2, "3A"))
        self.assertEqual(bill.amount, Decimal("900.00"))

    def test_unlabelled_item_rows_feed_the_prohibited_check(self):
        text = "Paneer tikka x1   220.00\nBeer .... Rs. 180.00\nWhisky | 250.00\nSub Total: 650.00\nTotal: 650.00"
        self.assertEqual(item_rows(text), ["Paneer tikka", "Beer", "Whisky"])
        self.assertTrue(regex_extract(text).prohibited_item)

    def test_sentences_are_not_fields(self):
        bill = regex_extract("Date of travel was agreed with the manager\nTotal items purchased were few\nTotal: 400.00")
        self.assertIsNone(bill.bill_date)
        self.assertEqual(bill.amount, Decimal("400.00"))
        self.assertFalse(bill.ambiguous_total)


if __name__ == "__main__":
    unittest.main()
