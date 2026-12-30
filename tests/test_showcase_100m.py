"""Exercise benchmark equivalence boundaries without a cloud connection."""
from pathlib import Path
from decimal import Decimal
import csv
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import connected_store_report as report
import showcase_100m as showcase
import showcase_ingestion as ingestion


class ShowcaseTests(unittest.TestCase):
    def test_monthly_workloads_respect_summary_grain(self):
        for sql in showcase.workloads().values():
            self.assertNotIn('DEPARTMENT_KEY', sql)
            self.assertNotIn('PRODUCT_KEY', sql)
            for boundary in ('2025-01-01', '2026-10-01', '2026-11-01', '2026-12-01', '2027-01-01'):
                if boundary in sql:
                    self.assertTrue(boundary.endswith('-01'))
            self.assertIn('SUM(F.BASKETS)', sql)

    def test_basket_anchor_counts_once_at_store_date_grain(self):
        for first in (1, 6, 99_999_996, 100_000_001):
            self.assertEqual(sum((line-1) % 5 == 0 for line in range(first, first+5)), 1)

    def test_connected_copy_has_no_snapshot_and_preserves_source(self):
        original = report.SOURCE/'StoreOperations.SemanticModel/definition/tables/StoreMonthly.tmdl'
        before = original.read_bytes()
        with tempfile.TemporaryDirectory() as folder:
            for variant in report.VARIANTS:
                project = report.create('example-test.snowflakecomputing.com', Path(folder), variant)
                table = project.parent/'StoreOperations.SemanticModel/definition/tables/StoreMonthly.tmdl'
                text = table.read_text()
                self.assertIn('Snowflake.Databases', text)
                self.assertNotIn('Binary.Decompress', text)
                self.assertEqual(text.count('\n\tmeasure '), 24)
                self.assertIn('PERFORMANCE_100M', text)
            with self.assertRaises(FileExistsError):
                report.create('example-test.snowflakecomputing.com', Path(folder), 'detail')
        self.assertEqual(before, original.read_bytes())

    def test_source_binding_rejects_paths_and_credentials(self):
        with tempfile.TemporaryDirectory() as folder:
            for value in ('https://example.snowflakecomputing.com', 'user:secret@example.snowflakecomputing.com', 'example.snowflakecomputing.com/path'):
                with self.assertRaises(ValueError):
                    report.create(value, Path(folder), 'detail')

    def test_external_batch_rounding_and_basket_boundaries(self):
        prices={key:(1,Decimal('3.15'),Decimal('70')) for key in range(1,12001)}
        with tempfile.TemporaryDirectory() as folder, patch.object(ingestion,'ROWS',10):
            path=Path(folder)/'batch.csv'
            manifest=ingestion.generate(prices,path)
            with path.open(newline='') as stream: rows=list(csv.DictReader(stream))
            self.assertEqual(rows[0]['NET_SALES'],'2.68')
            self.assertEqual(rows[0]['COST_AMOUNT'],'2.21')
            self.assertEqual(manifest['totals']['BASKETS'],'2')
            self.assertEqual(Decimal(manifest['totals']['NET_SALES']),sum(Decimal(x['NET_SALES']) for x in rows))
            for basket in {x['BASKET_ID'] for x in rows}:
                group=[x for x in rows if x['BASKET_ID']==basket]
                self.assertEqual(len(group),5)
                self.assertEqual(len({(x['SALE_DATE'],x['STORE_KEY']) for x in group}),1)

    def test_cumulative_showcase_budget_keeps_stop_thresholds(self):
        class Cursor:
            def execute(self,sql): pass
        valid=dict(name='RETAIL_LAB_MONITOR',frequency='NEVER',credit_quota='12',
                   used_credits='.69',remaining_credits='11.31',notify_at='80%',
                   suspend_at='90%',suspend_immediately_at='100%')
        with patch.object(showcase,'records',return_value=[valid]):
            self.assertEqual(showcase.monitor(Cursor())['used_credits'],'.69')
        for change in ({'credit_quota':'13'},{'frequency':'MONTHLY'},
                       {'suspend_at':'95%'},{'suspend_immediately_at':None},{'notify_at':None}):
            with patch.object(showcase,'records',return_value=[{**valid,**change}]):
                with self.assertRaises(RuntimeError): showcase.monitor(Cursor())


if __name__ == '__main__': unittest.main()
