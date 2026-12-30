import sys
import unittest
import io
import os
from contextlib import redirect_stdout
from unittest.mock import Mock, patch
from pathlib import Path
from decimal import Decimal

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import lab


class LabTests(unittest.TestCase):
    def test_query_history_uses_supported_information_schema_columns(self):
        cur=Mock();cur.fetchall.return_value=[('synthetic-query-id',100,60,30,4096)]
        history=lab.fetch_history(cur,['synthetic-query-id'])
        self.assertEqual(history['synthetic-query-id']['BYTES_SCANNED'],4096)
        sql=cur.execute.call_args.args[0]
        for name in ('PARTITIONS_SCANNED','PARTITIONS_TOTAL','PERCENTAGE_SCANNED_FROM_CACHE'):
            self.assertNotIn(name,sql)
            self.assertNotIn(name,history['synthetic-query-id'])

    def test_baseline_generation_rejects_missing_cost_controls(self):
        keys = ("name", "size", "generation", "auto_suspend", "auto_resume",
                "enable_query_acceleration", "max_cluster_count", "resource_monitor")
        values = ["RETAIL_LAB_WH", "X-Small", "1", 60, "true", "false", 1, "RETAIL_LAB_MONITOR"]
        cur = Mock()
        cur.description = [(key,) for key in keys]
        cur.fetchall.return_value = [values]
        lab.require_lab_warehouse(cur)
        for index, bad_value in ((1,"Large"),(2,"2"),(3,0),(5,"true"),(6,2),(7,None)):
            unsafe = values.copy()
            unsafe[index] = bad_value
            cur.fetchall.return_value = [unsafe]
            with self.subTest(property=keys[index]), self.assertRaises(RuntimeError):
                lab.require_lab_warehouse(cur)

    def test_validation_stops_on_nonzero_or_missing_results(self):
        for count in (1, None):
            cur = Mock()
            cur.fetchall.return_value = [("financial calculations", count)]
            with self.subTest(violations=count), redirect_stdout(io.StringIO()), self.assertRaises(RuntimeError):
                lab.execute_file(cur, "03_validate_baseline.sql", 100_000, validate=True)

    def test_named_profile_does_not_mix_environment_credentials(self):
        with patch.dict(os.environ, {"SNOWFLAKE_PASSWORD": "unrelated-secret",
                                     "SNOWFLAKE_ROLE": "unrelated-role"}, clear=True):
            options = lab.connection_options("retail_lab")
        self.assertEqual(options["connection_name"], "retail_lab")
        self.assertNotIn("password", options)
        self.assertNotIn("role", options)

    def test_environment_authentication_is_explicit(self):
        with patch.dict(os.environ, {"SNOWFLAKE_ACCOUNT": "example", "SNOWFLAKE_USER": "example"}, clear=True):
            with self.assertRaisesRegex(SystemExit, "SNOWFLAKE_AUTHENTICATOR"):
                lab.connection_options()
        with patch.dict(os.environ, {"SNOWFLAKE_ACCOUNT": "example", "SNOWFLAKE_USER": "example",
                                     "SNOWFLAKE_AUTHENTICATOR": "username_password_mfa"}, clear=True):
            options = lab.connection_options()
        self.assertEqual(options["authenticator"], "username_password_mfa")
        self.assertNotIn("role", options)

    def test_error_message_omits_connector_details(self):
        error = RuntimeError("private endpoint; password=secret")
        error.errno = 250001
        message = lab.safe_error(error)
        self.assertIn("250001", message)
        self.assertNotIn("secret", message)
        self.assertNotIn("private endpoint", message)

    def test_connection_check_only_reads_metadata_and_redacts_identifiers(self):
        cur = Mock()
        def execute(sql):
            if sql.startswith("SELECT"):
                cur.fetchone.return_value = ("test-version", "AZURE_TEST_REGION", False)
            elif sql.startswith("SHOW WAREHOUSES"):
                keys = ("name", "size", "state", "auto_suspend", "auto_resume", "resource_monitor", "owner")
                cur.description = [(key,) for key in keys]
                cur.fetchall.return_value = [("RETAIL_LAB_WH", "X-Small", "SUSPENDED", 60, "true",
                                             "private-monitor-name", "private-owner")]
            else:
                cur.description = [("name",)]
                cur.fetchall.return_value = [("RETAIL_ANALYTICS_LAB",)]
        cur.execute.side_effect = execute
        output = io.StringIO()
        with redirect_stdout(output):
            report = lab.check_connection(cur)
        self.assertTrue(report["connected"])
        self.assertTrue(report["lab_database_visible"])
        self.assertEqual(report["warehouse_settings"]["auto_suspend"], 60)
        self.assertTrue(report["resource_monitor_assigned"])
        self.assertNotIn("private-", output.getvalue())
        statements = [call.args[0] for call in cur.execute.call_args_list]
        self.assertEqual(len(statements), 3)
        self.assertTrue(all(sql.startswith(("SELECT", "SHOW")) for sql in statements))

    def test_absent_lab_objects_do_not_fail_connection_check(self):
        cur = Mock()
        cur.fetchone.return_value = ("test-version", "AZURE_TEST_REGION", False)
        cur.description = [("name",)]
        cur.fetchall.return_value = []
        with redirect_stdout(io.StringIO()):
            report = lab.check_connection(cur)
        self.assertTrue(report["connected"])
        self.assertFalse(report["lab_warehouse_visible"])
        self.assertFalse(report["lab_database_visible"])

    def test_scale_replacement(self):
        for n in lab.SCALES:
            sql = lab.read_statements("03_detail.sql", n)[0]
            self.assertIn(f"ROWCOUNT => {n}", sql)
            self.assertNotIn("{{", sql)
        with self.assertRaises(ValueError):
            lab.read_statements("03_detail.sql", -1)

    def test_bootstrap_scope(self):
        statements = lab.read_statements("01_bootstrap.sql", 100_000)
        self.assertEqual(len(statements), 5)
        self.assertIn("AUTO_SUSPEND = 60", statements[0])
        self.assertIn("RETAIL_ANALYTICS_LAB", statements[-1])

    def test_variants_are_same_queries(self):
        for query in lab.QUERIES:
            normalized = [lab.query_sql(query, v).replace(table, "__TABLE__") for v, table in lab.TABLES.items()]
            self.assertEqual(len(set(normalized)), 1)

    def test_result_digest_numeric_normalization(self):
        self.assertEqual(lab.digest([(Decimal("12.00"), 2)]), lab.digest([(Decimal("12"), Decimal("2.000"))]))
        self.assertNotEqual(lab.digest([(12, 2)]), lab.digest([(12, 3)]))

    def test_percentile_and_missing_history(self):
        self.assertEqual(lab.p95([1, 4, 2, 3]), 4)
        x = lab.summarize([dict(workload="week_store", variant="baseline", client_ms=1),
                           dict(workload="week_store", variant="baseline", client_ms=3)])
        self.assertEqual(x[0]["client_p50_ms"], 2)
        self.assertIsNone(x[0]["server_p50_ms"])

    def test_rollup_contains_all_additive_columns(self):
        sql = lab.read_statements("04_optimize.sql", 100_000)[1]
        for col in ("QUANTITY", "LINE_COUNT", "GROSS_SALES", "DISCOUNT_AMOUNT", "NET_SALES", "COST_AMOUNT", "PROMO_NET_SALES"):
            self.assertIn(f"SUM({col})", sql)
        self.assertIn("GROUP BY SALE_DATE, STORE_KEY, DEPARTMENT_KEY", sql)


if __name__ == "__main__":
    unittest.main()
