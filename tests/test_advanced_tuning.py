from datetime import date
from decimal import Decimal
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import advanced_tuning as tuning


def row(day=date(2026,12,1),store=1,net='20',quantity=2):
    return dict(SALE_DATE=day,STORE_KEY=store,DEPARTMENT_KEY=3,
                QUANTITY=quantity,LINE_COUNT=1,GROSS_SALES=net,DISCOUNT_AMOUNT=0,
                NET_SALES=net,COST_AMOUNT=Decimal(net)*Decimal('.6'),PROMO_NET_SALES=0)


class IncrementalRollupTests(unittest.TestCase):
    def test_zero_count_correction_still_changes_money(self):
        old=row();new=row(net='35',quantity=3)
        baseline=tuning.signed_rollup([('INSERT',old)])
        changes=tuning.signed_rollup([('DELETE',old),('INSERT',new)])
        delta=next(iter(changes.values()))
        self.assertEqual(delta['LINE_COUNT'],0)
        self.assertEqual(delta['NET_SALES'],15)
        result=tuning.apply_delta(baseline,changes)
        self.assertEqual(next(iter(result.values()))['NET_SALES'],35)

    def test_group_movement_cancellation_and_new_sale(self):
        old=row();canceled=row(store=2,net='10')
        moved=row(day=date(2026,12,2),store=3)
        added=row(day=date(2026,12,3),store=4,net='50')
        baseline=tuning.signed_rollup([('INSERT',old),('INSERT',canceled)])
        delta=tuning.signed_rollup([('DELETE',old),('INSERT',moved),('DELETE',canceled),('INSERT',added)])
        actual=tuning.apply_delta(baseline,delta)
        expected=tuning.signed_rollup([('INSERT',moved),('INSERT',added)])
        self.assertEqual(actual,expected)
        self.assertEqual(sum(v['NET_SALES'] for v in actual.values()),70)

    def test_empty_retry_is_noop_but_double_apply_is_invalid(self):
        sale=row();baseline=tuning.signed_rollup([('INSERT',sale)])
        delta=tuning.signed_rollup([('DELETE',sale)])
        empty=tuning.apply_delta(baseline,delta)
        self.assertEqual(empty,{})
        self.assertEqual(tuning.apply_delta(empty,{}),{})
        with self.assertRaises(ValueError):tuning.apply_delta(empty,delta)

    def test_native_date_predicate_rejects_untyped_text(self):
        self.assertEqual(tuning.date_predicate([]),'FALSE')
        self.assertEqual(tuning.date_predicate([date(2026,12,2),date(2026,12,1),date(2026,12,2)]),"T.SALE_DATE IN ('2026-12-01'::DATE,'2026-12-02'::DATE)")
        with self.assertRaises(ValueError):tuning.date_predicate(["2026-12-01' OR TRUE --"])


if __name__=='__main__':unittest.main()
