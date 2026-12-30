import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import scale_studio as scale

class ScaleSafetyTests(unittest.TestCase):
    def monitor_row(self,**changes):
        return dict(name='RETAIL_LAB_MONITOR',frequency='NEVER',suspend_at='90%',suspend_immediately_at='100%',credit_quota='2',used_credits='.13',remaining_credits='1.87',**changes)

    def test_monitor_rejects_reset_schedule_missing_stop_or_unbounded_quota(self):
        for key,value in [('frequency','MONTHLY'),('suspend_at',''),('suspend_immediately_at',''),('credit_quota','3'),('credit_quota','0')]:
            row=self.monitor_row();row[key]=value
            with self.subTest(property=key),patch.object(scale,'records',return_value=[row]),self.assertRaises(RuntimeError):
                scale.monitor(Mock())

    def test_headroom_accounts_for_90_percent_suspend_threshold(self):
        with patch.object(scale,'monitor',return_value=dict(credit_quota='2',used_credits='1.60')):
            with self.assertRaisesRegex(RuntimeError,'0.25'):scale.headroom(Mock())
        with patch.object(scale,'monitor',return_value=dict(credit_quota='2',used_credits='.13')):
            self.assertEqual(scale.headroom(Mock())['used_credits'],'.13')

    def test_unexpected_scale_tables_are_preserved_and_stop_build(self):
        cur=Mock();conn=Mock();conn.cursor.return_value.__enter__=Mock(return_value=cur);conn.cursor.return_value.__exit__=Mock(return_value=False)
        def rows(cursor,sql):
            if sql.startswith('SHOW TABLES'):return [{'name':'USER_OWNED_TABLE'}]
            if sql.startswith('SHOW WAREHOUSES'):return [{'name':'RETAIL_LAB_WH','state':'SUSPENDED'}]
            raise AssertionError(sql)
        with tempfile.TemporaryDirectory() as out,patch.object(scale.lab,'require_lab_warehouse'),patch.object(scale,'headroom',return_value={}),patch.object(scale,'monitor',return_value={}),patch.object(scale,'fingerprint',return_value=(1_000_000,)),patch.object(scale,'records',side_effect=rows):
            with self.assertRaisesRegex(RuntimeError,'Unexpected tables'):scale.run(conn,Path(out))
        statements=[call.args[0] for call in cur.execute.call_args_list]
        self.assertFalse(any('CREATE TABLE' in sql or 'DROP ' in sql or 'TRUNCATE ' in sql for sql in statements))
        self.assertFalse(any('OR REPLACE' in sql for sql in statements))

if __name__=='__main__':unittest.main()
