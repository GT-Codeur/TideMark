"""Run the micro-batch Lambda with a fake Athena: right statements, right order, metric sent."""
import importlib
import os

os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")


class FakeAthena:
    def __init__(self):
        self.queries = []

    def start_query_execution(self, QueryString, WorkGroup):
        self.queries.append(QueryString)
        return {"QueryExecutionId": str(len(self.queries))}

    def get_query_execution(self, QueryExecutionId):
        return {"QueryExecution": {"Status": {"State": "SUCCEEDED"},
                                   "Statistics": {"EngineExecutionTimeInMillis": 100, "DataScannedInBytes": 10}}}

    def get_query_results(self, QueryExecutionId):
        return {"ResultSet": {"Rows": [{"Data": [{"VarCharValue": "_col0"}]},
                                       {"Data": [{"VarCharValue": "1765900000.0"}]}]}}


class FakeCloudWatch:
    def __init__(self):
        self.metrics = []

    def put_metric_data(self, Namespace, MetricData):
        self.metrics.extend(MetricData)


def test_microbatch_runs_the_sql_file_then_publishes_latency(monkeypatch):
    mb = importlib.import_module("consumer.microbatch")
    athena, cw = FakeAthena(), FakeCloudWatch()
    monkeypatch.setattr(mb, "ATHENA", athena)
    monkeypatch.setattr(mb, "CLOUDWATCH", cw)
    monkeypatch.setattr(mb, "SQL_FILE", mb.HERE.parent / "sql" / "microbatch" / "microbatch.sql")

    result = mb.handler({}, None)

    assert result["statements"] == 10
    assert athena.queries[0].startswith("MERGE INTO tidemark.erased_customers")
    assert athena.queries[-1].startswith("SELECT to_unixtime(max(arrival_time))")
    assert cw.metrics[0]["MetricName"] == "EventToQueryableSeconds"
