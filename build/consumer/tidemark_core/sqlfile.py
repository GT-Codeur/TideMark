"""Read a .sql file into statements: drop comments, fill ${VARS}, split on ';'.

Shared by scripts/run_athena.py (laptop) and consumer/microbatch.py (Lambda),
so the same SQL files run in both places.
"""
import re


def statements(path, variables):
    sql = open(path, encoding="utf-8").read()
    sql = re.sub(r"--[^\n]*", "", sql)
    for key, value in variables.items():
        sql = sql.replace("${" + key + "}", str(value))
    missing = sorted(set(re.findall(r"\$\{(\w+)\}", sql)))
    if missing:
        raise ValueError(f"{path}: no value for {missing} (pass --var NAME=value)")
    return [s.strip() for s in sql.split(";") if s.strip()]
