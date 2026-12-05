"""Run a reproducible PostgreSQL search benchmark on a temporary database."""

import argparse
import hashlib
import json
import math
import os
import platform
import secrets
import statistics
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier

import psycopg


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def database_parameters(name):
    return {
        "host": os.environ.get("POSTGRES_HOST", "127.0.0.1"),
        "port": int(os.environ.get("POSTGRES_PORT", "5432")),
        "user": os.environ.get("POSTGRES_USER", "courseshelf"),
        "password": os.environ.get("POSTGRES_PASSWORD", "courseshelf_local_only"),
        "dbname": name,
    }


def percentile(values, fraction):
    ordered = sorted(values)
    return round(ordered[max(0, math.ceil(fraction * len(ordered)) - 1)], 3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=int, default=10_000)
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--repeats", type=int, default=5, help="searches per concurrent client")
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "evaluation" / "search-benchmark.json")
    parser.add_argument("--keep-database", action="store_true", help="retain the newly created benchmark database")
    args = parser.parse_args()
    if args.records < 100 or args.concurrency < 1 or args.repeats < 1:
        parser.error("Use at least 100 records, one client, and one repeat.")

    benchmark_db = f"courseshelf_bench_{uuid.uuid4().hex[:12]}"
    admin_parameters = database_parameters(os.environ.get("POSTGRES_DB", "courseshelf"))
    created = False
    try:
        with psycopg.connect(**admin_parameters, autocommit=True) as admin:
            admin.execute(f'CREATE DATABASE "{benchmark_db}"')
            created = True

        os.environ["POSTGRES_DB"] = benchmark_db
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        import django

        django.setup()
        from django.conf import settings
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from django.db import close_old_connections, connection, connections
        from library.indexing import apply_search, language_parts
        from library.models import Attachment, ExtractionJob, Resource, SearchIndex
        from library.views import resource_queryset

        call_command("migrate", interactive=False, verbosity=0)
        owner = get_user_model().objects.create_user(
            username="benchmark_owner",
            password=secrets.token_urlsafe(24),
        )

        resources = []
        bodies = []
        indexed_terms = []
        english_query = "database indexing"
        rare_query = "rarelymatchableterm"
        for index in range(args.records):
            body = (
                "Synthetic database systems document about schema design, indexes, "
                "transactions, concurrency control, and query planning. "
                f"Workload segment {index % 40}. "
            )
            if index % 997 == 0:
                body += f"{rare_query} "
            description = "Synthetic course project data for database indexing evaluation. 数据库检索关系模式。"
            title = f"Database systems synthetic record {index:05d}"
            visibility = "private" if index % 10 in (0, 1) else "public"
            is_blocked = index % 10 == 9
            resources.append(Resource(
                owner=owner,
                title=title,
                description=description,
                visibility=visibility,
                is_blocked=is_blocked,
            ))
            bodies.append((title, description, body))
            title_en, title_zh = language_parts(title)
            meta_en, meta_zh = language_parts(description)
            body_en, body_zh = language_parts(body + " 数据库检索事务并发。")
            indexed_terms.append((resources[-1].pk, title_en, title_zh, meta_en, meta_zh, body_en, body_zh))

        Resource.objects.bulk_create(resources, batch_size=500)
        now = datetime.now(UTC)
        Attachment.objects.bulk_create([
            Attachment(
                resource=resource,
                storage_key=f"benchmark/{resource.pk}.pdf",
                original_name=f"synthetic-{index:05d}.pdf",
                file_kind="pdf",
                file_extension=".pdf",
                syntax_language="pdf",
                media_type="application/pdf",
                size_bytes=len(bodies[index][2]),
                sha256=("0" * 64),
            )
            for index, resource in enumerate(resources)
        ], batch_size=500)
        ExtractionJob.objects.bulk_create([
            ExtractionJob(resource=resource, status="ready", available_at=now)
            for resource in resources
        ], batch_size=500)

        SearchIndex.objects.bulk_create([
            SearchIndex(resource=resource, extracted_text=bodies[index][2])
            for index, resource in enumerate(resources)
        ], batch_size=500)
        with connection.cursor() as cursor:
            cursor.execute("""
                CREATE TEMPORARY TABLE benchmark_search_terms (
                    resource_id uuid PRIMARY KEY,
                    title_en text NOT NULL,
                    title_zh text NOT NULL,
                    metadata_en text NOT NULL,
                    metadata_zh text NOT NULL,
                    body_en text NOT NULL,
                    body_zh text NOT NULL
                ) ON COMMIT PRESERVE ROWS
            """)
            cursor.executemany(
                "INSERT INTO benchmark_search_terms VALUES (%s, %s, %s, %s, %s, %s, %s)",
                indexed_terms,
            )
            cursor.execute("""
                UPDATE library_searchindex AS search_index
                SET body_en_vector = to_tsvector('english', terms.body_en),
                    body_zh_vector = to_tsvector('simple', terms.body_zh),
                    search_en_vector =
                        setweight(to_tsvector('english', terms.title_en), 'A') ||
                        setweight(to_tsvector('english', terms.metadata_en), 'B') ||
                        setweight(to_tsvector('english', terms.body_en), 'C'),
                    search_zh_vector =
                        setweight(to_tsvector('simple', terms.title_zh), 'A') ||
                        setweight(to_tsvector('simple', terms.metadata_zh), 'B') ||
                        setweight(to_tsvector('simple', terms.body_zh), 'C')
                FROM benchmark_search_terms AS terms
                WHERE search_index.resource_id = terms.resource_id
            """)
            cursor.execute("ANALYZE library_resource")
            cursor.execute("ANALYZE library_searchindex")

        base_queryset = resource_queryset(owner).filter(visibility="public", is_blocked=False)

        def build_search(term):
            queryset, searching = apply_search(base_queryset, term)
            return queryset

        def search_once(term):
            close_old_connections()
            started = time.perf_counter()
            queryset = build_search(term)
            rows = list(queryset.order_by("-relevance", "-created_at", "id").values("id", "relevance")[:25])
            elapsed_ms = (time.perf_counter() - started) * 1000
            close_old_connections()
            return elapsed_ms, len(rows)

        common_count = build_search(english_query).count()
        rare_count = build_search(rare_query).count()

        frequent_samples = [search_once(english_query)[0] for _ in range(10)]
        rare_samples = [search_once(rare_query)[0] for _ in range(10)]
        barrier = Barrier(args.concurrency)

        def concurrent_client(client_index):
            barrier.wait(timeout=30)
            samples = []
            query = rare_query if client_index % 2 else english_query
            for _ in range(args.repeats):
                elapsed, count = search_once(query)
                samples.append({"elapsed_ms": elapsed, "result_count": count, "query": query})
            return samples

        with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            concurrent_results = list(pool.map(concurrent_client, range(args.concurrency)))
        concurrent_samples = [sample for client in concurrent_results for sample in client]

        queryset, unused = apply_search(base_queryset, rare_query)
        explain_query = queryset.order_by("-relevance", "-created_at", "id").values("id", "relevance")[:25]
        sql, parameters = explain_query.query.sql_with_params()
        with connection.cursor() as cursor:
            cursor.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql, parameters)
            plan = cursor.fetchone()[0]
            cursor.execute("SELECT version()")
            postgres_version = cursor.fetchone()[0]

        revision = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False,
        ).stdout.strip()
        worktree = subprocess.run(
            ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=False,
        ).stdout
        result = {
            "measured_at": datetime.now(UTC).isoformat(),
            "git_revision": revision,
            "git_worktree_dirty": bool(worktree.strip()),
            "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "dataset": {
                "records": args.records,
                "public_unblocked_percent": round(sum(r.visibility == "public" and not r.is_blocked for r in resources) * 100 / args.records, 2),
                "private_percent": round(sum(r.visibility == "private" for r in resources) * 100 / args.records, 2),
                "blocked_public_percent": round(sum(r.visibility == "public" and r.is_blocked for r in resources) * 100 / args.records, 2),
                "synthetic_body_characters": sum(len(body) for _, _, body in bodies),
                "corpus_description": "Deterministically generated English database-system notes with one selective marker every 997 records. Synthetic data only.",
            },
            "environment": {
                "os": platform.platform(),
                "python": platform.python_version(),
                "cpu": platform.processor(),
                "logical_cpu_count": os.cpu_count(),
                "django": django.get_version(),
                "postgresql": postgres_version,
                "django_debug": settings.DEBUG,
                "search_method": "Django ORM and the application's apply_search against PostgreSQL full-text vectors; query time includes connection and query-vector construction, and excludes browser, HTTP, JSON serialization, and network latency.",
            },
            "workload": {
                "warmup": 10,
                "concurrent_clients": args.concurrency,
                "searches_per_client": args.repeats,
                "concurrent_searches": len(concurrent_samples),
                "queries": [english_query, rare_query],
                "returned_columns": "resource id and relevance, at most 25 rows",
            },
            "single_client_warm": {
                "common": {"total_match_count": common_count, "returned_count": min(common_count, 25), "p50_ms": percentile(frequent_samples, 0.5), "p95_ms": percentile(frequent_samples, 0.95), "p99_ms": percentile(frequent_samples, 0.99)},
                "selective": {"total_match_count": rare_count, "returned_count": min(rare_count, 25), "p50_ms": percentile(rare_samples, 0.5), "p95_ms": percentile(rare_samples, 0.95), "p99_ms": percentile(rare_samples, 0.99)},
            },
            "concurrent": {
                "requests": len(concurrent_samples),
                "errors": 0,
                "p50_ms": percentile([sample["elapsed_ms"] for sample in concurrent_samples], 0.5),
                "p95_ms": percentile([sample["elapsed_ms"] for sample in concurrent_samples], 0.95),
                "p99_ms": percentile([sample["elapsed_ms"] for sample in concurrent_samples], 0.99),
                "mean_ms": round(statistics.mean(sample["elapsed_ms"] for sample in concurrent_samples), 3),
            },
            "selective_query_explain_analyze_buffers": plan,
            "limitations": [
                "Search-query/database latency only, not end-to-end API or user-perceived latency.",
                "All clients share one synthetic owner. This is not a multi-session application throughput test.",
                "Windows development configuration, one local PostgreSQL instance, warm-cache workload, one dataset seed, no repeated independent trials.",
                "Synthetic text does not measure real PDF extraction quality or relevance judgments.",
            ],
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps({
            "output": str(args.output),
            "dataset_records": args.records,
            "single_client_common_p95_ms": result["single_client_warm"]["common"]["p95_ms"],
            "single_client_selective_p95_ms": result["single_client_warm"]["selective"]["p95_ms"],
            "concurrent_p95_ms": result["concurrent"]["p95_ms"],
            "explain": plan,
        }, indent=2))
        created = False if args.keep_database else created
        if args.keep_database:
            print(f"Benchmark database retained as {benchmark_db}")
    finally:
        connections.close_all() if "django" in sys.modules else None
        if created and not args.keep_database:
            with psycopg.connect(**admin_parameters, autocommit=True) as admin:
                admin.execute(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s",
                    (benchmark_db,),
                )
                admin.execute(f'DROP DATABASE "{benchmark_db}"')


if __name__ == "__main__":
    main()
