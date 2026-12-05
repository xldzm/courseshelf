"""Read-only database demonstration for the CourseShelf project defense.

Run through Django so the demo uses the project's configured PostgreSQL connection:
python backend/manage.py shell -c "exec(open('scripts/presentation_db_demo.py', encoding='utf-8').read())"
"""

import json
from pathlib import Path

from django.contrib.auth import get_user_model
from django.db import connection

from library.indexing import apply_search
from library.models import Resource


TABLES = (
    "library_resource",
    "library_attachment",
    "library_searchindex",
    "library_extractionjob",
    "library_resourcetag",
    "library_resourcemember",
    "library_bookmark",
    "library_rating",
    "library_comment",
)
PRESENTATION_CONSTRAINTS = {
    "resource_visibility_valid",
    "resource_title_not_blank",
    "attachment_size_valid",
    "rating_unique",
    "rating_range",
    "resource_tag_unique",
    "resource_member_unique",
    "bookmark_unique",
    "folder_sibling_name_unique",
    "job_status_valid",
    "job_attempts_valid",
    "job_lease_consistent",
}


def print_database_version():
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_database(), version()")
        database_name, version = cursor.fetchone()
    print("DATABASE")
    print(f"Database: {database_name}")
    print(f"Engine: {version.split(',')[0]}")


def print_table_counts():
    print("\nRELATED TABLE COUNTS")
    with connection.cursor() as cursor:
        for table in TABLES:
            cursor.execute(f'SELECT COUNT(*) FROM "{table}"')
            print(f"{table}: {cursor.fetchone()[0]}")


def print_resource_pipeline():
    print("\nRESOURCE -> ATTACHMENT -> SEARCH INDEX -> EXTRACTION JOB")
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT left(r.id::text, 8), r.visibility, a.file_kind,
                   a.size_bytes, length(a.sha256), j.status,
                   length(si.extracted_text)
            FROM library_resource AS r
            JOIN library_attachment AS a ON a.resource_id = r.id
            JOIN library_searchindex AS si ON si.resource_id = r.id
            JOIN library_extractionjob AS j ON j.resource_id = r.id
            ORDER BY r.created_at DESC, r.id
            LIMIT 5
        """)
        rows = cursor.fetchall()
    print("resource | visibility | kind | bytes | SHA-256 chars | job | indexed text chars")
    for row in rows:
        print(" | ".join(str(value) for value in row))
    if not rows:
        print("No sample resources are available. Load the local demo fixtures before presenting.")


def print_integrity_constraints():
    print("\nSELECTED POSTGRESQL CONSTRAINTS")
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT table_name, constraint_name, constraint_type
            FROM information_schema.table_constraints
            WHERE table_schema = current_schema()
              AND table_name IN (
                  'library_resource', 'library_attachment', 'library_rating',
                  'library_extractionjob', 'library_resourcemember',
                  'library_resourcetag', 'library_folder', 'library_bookmark'
              )
            ORDER BY table_name, constraint_type, constraint_name
        """)
        rows = [row for row in cursor.fetchall() if row[1] in PRESENTATION_CONSTRAINTS]
    for table_name, constraint_name, constraint_type in rows:
        print(f"{table_name} | {constraint_type} | {constraint_name}")


def print_search_indexes():
    print("\nSEARCH AND ACCESS INDEXES")
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT tablename, indexname
            FROM pg_indexes
            WHERE schemaname = current_schema()
              AND indexname IN (
                  'search_en_gin', 'search_zh_gin', 'resource_shared_course',
                  'member_user_resource', 'job_available'
              )
            ORDER BY indexname
        """)
        rows = cursor.fetchall()
    for table_name, index_name in rows:
        print(f"{table_name} | {index_name}")


def print_search_plan():
    User = get_user_model()
    viewer = User.objects.filter(username="demo_admin", is_active=True).first()
    if viewer is None:
        print("\nSEARCH PLAN: demo_admin is unavailable. Use the configured demo viewer account.")
        return

    queryset, searching = apply_search(Resource.objects.visible_to(viewer), "eigenvectors")
    if not searching:
        print("\nSEARCH PLAN: query did not produce searchable terms.")
        return

    query = queryset.order_by("-relevance", "-created_at", "id").values("id", "relevance")[:10]
    sql, _ = query.query.sql_with_params()
    print("\nPARAMETERIZED PERMISSION-SCOPED SEARCH SQL")
    print(sql)
    print("Search text and viewer identifiers remain bound parameters and are omitted from this display.")
    plan = query.explain(analyze=True, buffers=True)
    print("\nPERMISSION-SCOPED SEARCH PLAN FOR 'eigenvectors'")
    print(plan)
    gin_used_for_demo = "search_en_gin" in plan or "search_zh_gin" in plan
    print("GIN index used for this demo database:", gin_used_for_demo)
    if not gin_used_for_demo:
        print("The planner chose a sequential scan on this small local dataset. That is expected at this scale.")
    benchmark_path = Path("docs/evaluation/search-benchmark.json")
    if benchmark_path.is_file():
        benchmark = json.loads(benchmark_path.read_text(encoding="utf-8"))
        captured_plan = json.dumps(benchmark["selective_query_explain_analyze_buffers"])
        print(
            "10k synthetic benchmark: records = {}, concurrent P95 = {} ms, GIN used = {}".format(
                benchmark["dataset"]["records"],
                benchmark["concurrent"]["p95_ms"],
                "search_en_gin" in captured_plan or "search_zh_gin" in captured_plan,
            )
        )


def print_private_visibility_check():
    User = get_user_model()
    owner = User.objects.filter(username="demo_alice", is_active=True).first()
    viewer = User.objects.filter(username="demo_bob", is_active=True).first()
    private_resource = Resource.objects.filter(owner=owner, visibility="private").first() if owner else None
    print("\nSERVER-SIDE PRIVATE RESOURCE CHECK")
    if viewer is None or private_resource is None:
        print("Demo Alice/Bob private fixture is unavailable. Skip this optional check.")
        return
    visible = Resource.objects.visible_to(viewer).filter(pk=private_resource.pk).exists()
    print("Unrelated invited member can see owner's private resource:", "YES - CHECK FAILED" if visible else "NO - DENIED")


print_database_version()
print_table_counts()
print_resource_pipeline()
print_integrity_constraints()
print_search_indexes()
print_private_visibility_check()
print_search_plan()
