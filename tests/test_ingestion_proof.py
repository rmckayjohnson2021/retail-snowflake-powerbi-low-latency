import sys
import unittest
import tempfile
import json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ingestion_proof as proof
import connected_proof_report as report


class IncrementalSourceTests(unittest.TestCase):
    def test_expected_delivery_changes_and_totals(self):
        self.assertEqual(proof.expected('baseline')['net_sales'],'6050.00')
        self.assertEqual(proof.expected('delta')['net_sales'],'6313.00')
        self.assertEqual(proof.expected('delta')['cost_amount'],'3787.80')
        self.assertEqual(proof.expected('delta')['active_rows'],101)
        self.assertEqual(proof.expected('delta')['physical_rows'],102)
        self.assertEqual(proof.expected('delta')['history_rows'],50)

    def test_duplicate_and_stale_delivery_cannot_resurrect_cancellation(self):
        batches=proof.deliveries()
        state=proof.apply_events(proof.apply_events({},batches['baseline']),batches['delta'])
        self.assertEqual(proof.apply_events(state,batches['delta']),state)
        self.assertEqual(proof.apply_events(state,batches['baseline']),state)
        self.assertEqual(state[52]['OP'],'D')

    def test_conflicting_payload_at_same_version_is_rejected(self):
        state=proof.apply_events({},[proof.event(1)])
        with self.assertRaises(ValueError):proof.apply_events(state,[proof.event(1,net=999)])

    def test_generated_report_has_theme_and_connected_date_windows(self):
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)
            report.create('fixture.snowflakecomputing.com',target)
            definition=json.loads((target/'RetailIngestionProof.Report/definition/report.json').read_text())
            theme=definition['themeCollection']['customTheme']['name']
            self.assertTrue((target/'RetailIngestionProof.Report/StaticResources/RegisteredResources'/theme).is_file())
            model=json.loads((target/'RetailIngestionProof.SemanticModel/model.bim').read_text())['model']
            history,recent=[t['partitions'][0]['source']['expression'] for t in model['tables']]
            self.assertIn('[SALE_DATE] < #date(2026,12,30)',history)
            self.assertIn('[SALE_DATE] >= #date(2026,12,30) and [SALE_DATE] < #date(2026,12,31)',recent)
            for expression in (history,recent):
                self.assertIn('Snowflake.Databases',expression)
                self.assertIn('INGESTION_PROOF',expression)
                self.assertNotIn('Binary.Decompress',expression)
            with self.assertRaises(FileExistsError):report.create('fixture.snowflakecomputing.com',target)


if __name__=='__main__':unittest.main()
