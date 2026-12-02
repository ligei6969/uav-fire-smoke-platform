"""Verify evidence migrations on an isolated disposable MySQL instance, never the user's database."""

import argparse
import json
import os
import socket
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "web/springboot/uav-video-platform/src/main/resources/db/mysql-8.4-schema.sql"


def verify(mysql_bin):
    mysql_bin = mysql_bin.resolve(strict=True)
    server = mysql_bin / "mysqld.exe"
    client = mysql_bin / "mysql.exe"
    if not server.is_file() or not client.is_file():
        raise ValueError("mysql-bin must contain mysqld.exe and mysql.exe")
    output_root = ROOT / "results/schema_tests"
    output_root.mkdir(parents=True, exist_ok=True)
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    environment = os.environ.copy()
    environment.pop("MYSQL_PWD", None)
    with tempfile.TemporaryDirectory(prefix="evidence-", dir=str(output_root)) as work:
        working = Path(work).resolve()
        if not working.is_relative_to(output_root.resolve()):
            raise ValueError("Temporary database is outside the test output directory")
        data = working / "data"
        log = working / "mysql.err"
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        base_args = [str(server), "--no-defaults", "--basedir=" + str(mysql_bin.parent),
                     "--datadir=" + str(data), "--log-error=" + str(log)]
        subprocess.run(base_args + ["--initialize-insecure"], check=True, timeout=60,
                       creationflags=flags, env=environment, capture_output=True)
        process = subprocess.Popen(base_args + ["--bind-address=127.0.0.1", "--port=" + str(port),
                                               "--mysqlx=OFF"],
                                   creationflags=flags, env=environment,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def sql(statement):
            result = subprocess.run([str(client), "--no-defaults", "--protocol=tcp",
                                     "--host=127.0.0.1", "--port=" + str(port), "--user=root",
                                     "--skip-password", "--batch", "--skip-column-names",
                                     "--default-character-set=utf8mb4"], input=statement, text=True,
                                    encoding="utf-8", capture_output=True, timeout=30,
                                    creationflags=flags, env=environment)
            if result.returncode:
                raise RuntimeError("Isolated schema command failed: " + result.stderr[-2000:])
            return result.stdout.strip()

        try:
            deadline = time.monotonic() + 30
            while True:
                if process.poll() is not None:
                    raise RuntimeError("Isolated MySQL failed to start")
                try:
                    if sql("SELECT 1;") == "1":
                        break
                except RuntimeError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.2)
            schema = SCHEMA.read_text(encoding="utf-8")
            legacy = schema.split("-- Additive migration for existing installations;")[0]
            legacy = "\n".join(line for line in legacy.splitlines() if "evidence_provenance_json" not in line)
            sql(legacy)
            sql("""USE uav_smoke_platform;
                INSERT INTO uav_video(id,title,original_filename,stored_filename,file_path,file_size,content_type)
                  VALUES (1,'legacy','legacy.mp4','legacy.mp4','legacy.mp4',1,'video/mp4');
                INSERT INTO video_analysis_task(id,video_id,status,submitted_at)
                  VALUES (1,1,'COMPLETED',NOW());
                INSERT INTO fire_incident_case(id,video_id,analysis_task_id,video_title,original_filename,status,
                  missing_data_codes,snapshot_hash,snapshot_version,source_completed_at)
                  VALUES (1,1,1,'legacy','legacy.mp4','READY',JSON_ARRAY(),REPEAT('a',64),1,NOW());
                """)
            original = sql("USE uav_smoke_platform; SELECT id,analysis_task_id,snapshot_hash,snapshot_version,video_title FROM fire_incident_case;")
            sql(schema)
            sql(schema)
            after = sql("USE uav_smoke_platform; SELECT id,analysis_task_id,snapshot_hash,snapshot_version,video_title FROM fire_incident_case;")
            if original != after:
                raise AssertionError("Migration changed a legacy incident")
            count = sql("""SELECT COUNT(*) FROM information_schema.columns
                        WHERE table_schema='uav_smoke_platform' AND column_name='evidence_provenance_json'
                        AND table_name IN ('video_analysis_task','fire_incident_case');""")
            if count != "2":
                raise AssertionError("Provenance columns are missing")
            legacy_null = sql("""USE uav_smoke_platform; SELECT evidence_provenance_json IS NULL
                               FROM fire_incident_case WHERE id=1;""")
            if legacy_null != "1":
                raise AssertionError("Legacy provenance was backfilled")
            fixture = json.loads((ROOT / "configs/contracts/evidence-v1.json").read_text(encoding="utf-8"))
            encoded = json.dumps(fixture["expected_provenance"]).replace("'", "''")
            sql("""USE uav_smoke_platform;
                INSERT INTO video_analysis_task(id,video_id,status,submitted_at,evidence_provenance_json)
                  VALUES (2,1,'COMPLETED',NOW(),'%s');
                INSERT INTO fire_incident_case(id,video_id,analysis_task_id,video_title,original_filename,status,
                  missing_data_codes,snapshot_hash,snapshot_version,source_completed_at,evidence_provenance_json)
                  VALUES (2,1,2,'new','new.mp4','READY',JSON_ARRAY(),REPEAT('b',64),2,NOW(),'%s');
                """ % (encoded, encoded))
            for table in ("video_analysis_task", "fire_incident_case"):
                stored = json.loads(sql("USE uav_smoke_platform; SELECT evidence_provenance_json FROM " + table + " WHERE id=2;"))
                if stored != fixture["expected_provenance"]:
                    raise AssertionError("New provenance round trip differs")
            return dict(status="PASSED", isolated_database=True, repeated_migration=True,
                        legacy_unchanged=True, provenance_round_trip=True)
        finally:
            if process.poll() is None:
                try:
                    sql("SHUTDOWN;")
                    process.wait(timeout=10)
                except (RuntimeError, subprocess.TimeoutExpired):
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mysql-bin", type=Path, required=True)
    arguments = parser.parse_args()
    print(json.dumps(verify(arguments.mysql_bin)))
