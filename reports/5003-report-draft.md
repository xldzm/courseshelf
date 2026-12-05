# Course Project Report

## CourseShelf: A Database-Centred Learning Resource Library

**Course code and title**: SDSC5003, Storing and Retrieving Data. The official course outline uses SDSC5003; the TeamForming title says DSC5003.<br>
**Submission filename**: `XXXX-report.pdf`; replace `XXXX` with the assigned group number when confirmed<br>
**Report status**: Near-final draft; team-confirmed fields and video link remain blank<br>
**Evidence checked**: 5 December 2026

> Group member names, undergraduate majors, individual contributions, group number, and final video URL are intentionally left for the team to complete. Test and benchmark figures below come from the 5 December 2026 local validation run.

## 1. Group Information

| Member | Undergraduate major | Student contribution to verify |
|---|---|---|
| [Member 1 full name] | [Major] | [Work personally completed and evidence] |
| [Member 2 full name] | [Major] | [Work personally completed and evidence] |
| [Member 3 full name] | [Major] | [Work personally completed and evidence] |
| [Member 4 full name] | [Major] | [Work personally completed and evidence] |
| [Member 5 full name] | [Major] | [Work personally completed and evidence] |

The TeamForming form lists five student slots and leaves the team number for tutor assignment. Replace these placeholders using the enrolled team roster. Do not infer individual authorship from the Git history alone.

## 2. Contribution Statement

Complete this table together. Describe work each person can explain and demonstrate. If one member completed several roles, say so directly.

| Member | Requirements and data design | Backend/database | Frontend/integration | Testing/evaluation | Report/video |
|---|---|---|---|---|---|
| [Member 1] | [Verified work] | [Verified work] | [Verified work] | [Verified work] | [Verified work] |
| [Member 2] | [Verified work] | [Verified work] | [Verified work] | [Verified work] | [Verified work] |
| [Member 3] | [Verified work] | [Verified work] | [Verified work] | [Verified work] | [Verified work] |
| [Member 4] | [Verified work] | [Verified work] | [Verified work] | [Verified work] | [Verified work] |
| [Member 5] | [Verified work] | [Verified work] | [Verified work] | [Verified work] | [Verified work] |

**AI assistance disclosure.** AI-assisted tools supported implementation and documentation, including code, interface work, tests, and technical notes. The course outline permits AI assistance while requiring students to remain involved and understand the work. Every team member should review the submitted material and verify this disclosure against actual contributions. Do not attribute AI-generated code to a student as independently written work.

## 3. Project Overview

### Problem and objective

CourseShelf is an invitation-only learning resource library. Students need a place to keep documents, find information in shared material, and choose which files other members can access. The project demonstrates how a relational database can support ownership, authorization, search, file metadata, user interaction, and background processing in one working system.

The application stores private and shared resources. Resource owners can upload a PDF, Markdown document, text file, configuration file, or source-code file. They can organize resources in private nested folders, add tags, search metadata and indexed text, and share a resource publicly or with specified invited members. Other users can download resources they can access, save bookmarks, and submit ratings or comments.

The target users are invited students and administrators who manage invitations, account status, and shared-content moderation. CourseShelf is an independent student project and is not an official university service. Course assignment is optional in the current implementation. PDF is the principal demonstration format, with text and code files available as additional formats.

### Scope

The database is the centre of the project. The React interface is a demonstration and interaction layer over Django REST endpoints. PostgreSQL stores canonical records, relationships, integrity constraints, search vectors, and durable extraction jobs. Uploaded files remain in controlled filesystem storage and are linked to database metadata by a unique storage key.

### Proposal-to-implementation traceability

The submitted proposal describes a broad Track 1 objective and leaves file types and additional features open for refinement. It does not define required database technology, performance thresholds, or a real-user evaluation target. The current implementation meets the main functional objectives as follows.

| Proposal objective | Current implementation evidence | Assessment and boundary |
|---|---|---|
| Store and manage learning resources | `Resource` and one-to-one `Attachment` records, private file storage, upload/edit/download/delete flows | Implemented; current file formats extend beyond PDF to Markdown, text, configuration, and source code |
| Organize resources with folders or categories | Owner-private folders up to five levels, reusable tags on resources, folder-scoped browsing/search | Implemented through personal folders and tags; shared folders are intentionally not part of the current product |
| Search for resources | Metadata and extracted body search in English and Chinese, weighted title/metadata/body vectors, PostgreSQL GIN indexes | Implemented and tested functionally; real-course relevance quality and OCR have not been evaluated or implemented |
| Share selected material with other users | Default-private resources, public sharing among invited accounts, restricted member grants, server-side access checks on later requests | Implemented; not anonymous Internet publishing and not a production school deployment |
| Demonstrate database support for educational resource management | Relational resource model, constraints, joins, search indexes, durable processing jobs, user accounts and moderation | Demonstrated as a working prototype; no real student pilot or educational usability study has been completed |

The proposal’s references to Moodle, Google Drive, Dropbox, and Obsidian describe conceptual comparisons, not required integrations. It mentions the POSTGRES paper as background reading. CourseShelf uses PostgreSQL, but it does not reproduce that paper’s system. The report includes the verified bibliographic reference for context.

## 4. Technical Design

### Architecture

The diagram shows the browser, API, PostgreSQL database, private file storage, and Worker. The backend applies authentication, CSRF protection, object-level authorization, and no-store response headers. A dedicated Worker polls PostgreSQL for extraction jobs. PDF parsing runs in a separate process. Extracted text and PostgreSQL tsvector representations are stored alongside a resource in a one-to-one search-index record.

![CourseShelf system architecture and data flow](architecture-diagram.svg)

### Technology stack

| Layer | Technology | Database-related role |
|---|---|---|
| Browser | React 19, TypeScript, Vite | Makes authenticated requests and displays records/results |
| API | Django 5.2, Django REST Framework | Validates input, applies authorization scopes, and defines transaction boundaries |
| Database | PostgreSQL 18 | Constraints, joins, transactions, row locks, full-text search, and GIN indexes |
| Background work | Django management command and subprocess | Claims durable jobs and extracts file text outside request transactions |
| Storage | Private local filesystem volume | Retains original files, with database-held metadata, digest, and storage key |
| Tests | Django test suite and Playwright | Exercises API/database invariants and two-account browser workflows |

### Data model and normalization

The model separates canonical business facts into related relations.

| Relation | Purpose and important key/constraint |
|---|---|
| `auth_user`, `library_profile` | Account identity and one-to-one profile settings |
| `library_resource` | Owner, optional legacy course, optional private folder, title, visibility, and timestamps |
| `library_attachment` | One-to-one file metadata, unique storage key, type, size, and SHA-256 digest |
| `library_folder` | Owner and self-referencing parent for private folder trees |
| `library_tag`, `library_resourcetag` | Reusable tags and a unique resource-tag bridge relation |
| `library_resourcemember` | Unique resource/member grant for restricted visibility |
| `library_bookmark` | User/resource save relationship. Resource is nullable so deletion can leave an anonymous unavailable bookmark |
| `library_rating` | User/resource score, unique per pair, constrained to 1 through 5 |
| `library_comment` | Independently owned text discussion associated with a resource |
| `library_searchindex` | Extracted text and derived English/Chinese tsvectors, one-to-one with resource |
| `library_extractionjob` | Durable queue state, retry count, lease token, and lease expiry, one-to-one with resource |
| `library_invitation` | Hashed single-use invitation and redemption lifecycle |

![Current CourseShelf relational model](current-er-diagram.svg)

The core business relations follow **Third Normal Form** at the logical level. Each relation has a key and its non-key attributes describe that relation’s entity or relationship. Repeating tag values are represented by `Tag` and `ResourceTag`. Ratings and comments are separate because they have their own users, timestamps, and update rules. Attachment metadata is separated from resource metadata. Uniqueness and check constraints enforce invariants such as one rating per user/resource pair and valid scores.

Search vectors and the extracted-body cache are intentional derived data. They are isolated in `SearchIndex` so search acceleration does not make the resource title or other business metadata depend on a duplicated search representation. Search-index rows can be rebuilt from source metadata and files. The current schema cannot use a normal foreign key to guarantee that every resource has exactly one attachment, search-index row, and extraction job. Creation services create those rows in one transaction, and the storage audit checks for missing one-to-one rows after recovery.

### Integrity and indexes

PostgreSQL constraints provide integrity beyond the user interface. The schema includes foreign keys, unique constraints, check constraints for rating range, visibility, file size, invitation consistency, job state/lease consistency, folder rules, and normalized values [4]. The service layer handles rules that require multiple rows or authorization, such as “a user cannot rate their own resource” and “a folder move cannot create a cycle.”

Indexes include primary/foreign-key indexes, owner/folder/time access paths, a partial shared-resource index, job-claim indexes, and GIN indexes on `search_en_vector` and `search_zh_vector`. GIN indexes identify candidate documents for full-text matching [1, 2, 6]. Ranking and stable ordering are then applied to matching rows. The 5 December selective-query plan records a bitmap heap scan using the `search_en_gin` index. That plan is workload-specific and does not prove every production query will use the same path.

### Search algorithm

1. Normalize query text with Unicode NFKC. Split English alphanumeric tokens from Han-script runs.
2. Tokenize Chinese runs with Jieba [7]. English terms use PostgreSQL’s `english` text-search configuration [1, 6]. Chinese terms use `simple` after application-side tokenization [1, 6, 7].
3. Build the query against separate precomputed language vectors. Reject queries longer than 200 characters and queries that become only punctuation or stop words.
4. Combine title, metadata, and body evidence into weighted vectors. The weights are A for title, B for description/tags, and C for file body.
5. Use the corresponding GIN index to find matches, calculate PostgreSQL `ts_rank` relevance with normalization 32, and apply stable tie-breakers.
6. Apply the requesting user’s visibility scope in the database query. Owners can see their resources, public unblocked resources are available to invited users, and restricted resources require a `ResourceMember` grant.

This is lexical full-text search. It is not semantic search, OCR, language-quality validation, or a relevance model trained on user judgments. The project has functional English/Chinese search tests, but it has not measured search relevance over a representative set of real course PDFs.

### Durable file-processing algorithm

The request creates the resource, attachment metadata, search-index row, and extraction job in a database transaction [5]. File persistence happens before that transaction, with cleanup on failure. The Worker claims an eligible job using a short transaction and row locking with `SKIP LOCKED` [3, 5]. It writes a random lease token and expiry, then parses the file outside the transaction. A completion transaction verifies that the resource remains present and the lease token is still current before updating the extracted text, vectors, and job status. The job has a finite retry limit. A stale Worker cannot overwrite a newer claim.

The design protects web-request latency from file parsing and lets a crashed Worker’s expired lease be reclaimed. The filesystem and PostgreSQL do not share an atomic transaction. `reconcile_storage` checks existence, size, digest, and required one-to-one rows, but it is not a substitute for a tested joint database-and-file restore.

### Representative search SQL

The following is an illustrative English-vector branch. The application builds English and Chinese query branches and combines their rank values when both are searchable.

```sql
SELECT r.id,
       r.title,
       ts_rank(si.search_en_vector,
               plainto_tsquery('english', 'database indexing'),
               32) AS relevance
FROM library_resource AS r
JOIN library_searchindex AS si ON si.resource_id = r.id
WHERE si.search_en_vector @@ plainto_tsquery('english', 'database indexing')
  AND (
      r.owner_id = :current_user_id
      OR (r.visibility = 'public' AND NOT r.is_blocked)
      OR (
          r.visibility = 'restricted'
          AND NOT r.is_blocked
          AND EXISTS (
              SELECT 1
              FROM library_resourcemember AS rm
              WHERE rm.resource_id = r.id
                AND rm.user_id = :current_user_id
          )
      )
  )
ORDER BY relevance DESC, r.created_at DESC, r.id
LIMIT 25;
```

Use `EXPLAIN (ANALYZE, BUFFERS)` to compare estimated and actual rows, index use, heap blocks, sorting, and execution time. The supplied benchmark records an `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` result for a selective term.

## 5. Database and System Evaluation

### Correctness testing

The backend test suite covers API validation, model constraints, account and invitation flows, CSRF, visibility boundaries, search, file handling, worker state, folder ownership/depth, moderation, and concurrent operations. Transaction-aware concurrency tests use PostgreSQL. Playwright tests exercise real browser workflows, including two-account visibility changes and access revocation.

**Fresh validation on 5 December 2026:** all 73 backend tests and all 8 Playwright browser tests passed. The browser suite exercised invited account registration in the UI, two-account PDF sharing, access grants and revocation, account workflows, 100-file organization, mobile layout, and administrator flows. Django system checks, migration drift check, Python dependency checks, and storage reconciliation passed. The production TypeScript/Vite build succeeded with the large-chunk warning described below. These are local development results, not deployed-service results.

### Synthetic search benchmark

The Track 1 rubric allows evaluation of query efficiency, scalability, or usability. This report evaluates query efficiency.

A repeatable harness creates a **separate temporary PostgreSQL database**, applies project migrations, inserts synthetic records and vectors, analyzes the tables, runs the project’s search function, records an execution plan, and drops the database by default. The current recorded run used 10,000 deterministic English database-system records. It generated private, public/unblocked, and blocked-public records. It ran 10 warm-up searches, 10 single-client measured searches per query, and 50 concurrent searches across 10 threads.

| Measurement | Recorded result |
|---|---:|
| Common query `database indexing`, total matching resources | 7,000 |
| Common query, single-client warm p50 / p95 | 46.945 / 151.078 ms |
| Selective query `rarelymatchableterm`, total matching resources | 7 |
| Selective query, single-client warm p50 / p95 | 1.446 / 3.263 ms |
| Concurrent query samples | 50 requests across 10 threads |
| Concurrent warm p50 / p95 / p99 | 48.119 / 174.267 / 263.386 ms |
| Selective query PostgreSQL execution time in captured plan | 0.349 ms |
| Index in captured selective-query plan | `search_en_gin` |

The 5 December run used Windows 11, Python 3.14.6, Django 5.2.17, and PostgreSQL 18.4 on a 16-logical-CPU AMD64-class machine. The synthetic corpus contained about 1.42 million body characters and 70% public/unblocked, 20% private, and 10% blocked-public records. The selective plan used the search_en_gin GIN index and the library_resource_pkey index for the matching resource row. The complete plan, run timestamp, parameters, harness SHA-256, and limitations are recorded in docs/evaluation/search-benchmark.json. The benchmark JSON records source commit ef39b64af6e572c4f6a9e0949d38914ffe20a531. It marks the worktree dirty because generated measurement and local QA artifacts were uncommitted; the commit hash identifies the submitted code and the harness hash identifies the benchmark script.

The concurrent P95 differs from the previous single run, as expected for a local benchmark without repeated independent trials. The measurement is database/search-function latency with a warm local cache. It excludes browser rendering, HTTP routing, response serialization, network time, production TLS, and actual file extraction. All benchmark requests use one synthetic owner rather than separate authenticated sessions. It is one synthetic dataset seed, one Windows development instance, and one measurement run. It does not demonstrate real-data relevance quality, multi-user throughput, cold-cache behavior, or production performance. The initial 10,000-record/10-client/P95-under-one-second value was an engineering target, not an instructor-stated acceptance criterion.

### Evaluation conclusion

The production frontend build completed successfully but Vite emitted a non-fatal large-chunk warning. The main JavaScript chunk is 515.97 kB and the code-editor chunk is 714.97 kB, both over the 500 kB advisory threshold. The editor is loaded on demand, but its language modules remain bundled together.

The implementation demonstrates relational integrity, indexed lexical retrieval, permission-aware query construction, durable asynchronous file processing, and explicit concurrency control. The benchmark is a reproducible starting point for further experiments. More runs, representative real PDFs, relevance judgments, complete API-level load tests, and measurements on the intended deployment host are needed before making broader performance claims.

## 6. Challenges and Lessons Learned

| Challenge | Database/system issue | Lesson from the implementation |
|---|---|---|
| Revocable sharing | Previously saved resources can become private or be deleted | A bookmark is a reference, not a copied permanent entitlement. Visibility must be rechecked on every request. |
| Concurrent updates | Simultaneous ratings, invitations, folder moves, or visibility changes can race | Unique constraints and parent-row locking complement application validation. Race tests need independent PostgreSQL connections. |
| Searchable files | Parsing a large document inside an upload request increases latency and lock duration | Persist a durable job, process outside the request transaction, and reject stale completions by lease token. |
| Database/filesystem consistency | PostgreSQL cannot atomically commit a filesystem write | Stage and clean files around transactions, retain digests, run audits, and separately test joint restore. |
| Derived text | Search vectors change when file content or metadata changes | Keep derived indexes separate, rebuild them from canonical sources, and guard updates against older jobs. |
| UI and access semantics | A generic “share” action can accidentally broaden a restricted grant | UI state transitions must preserve the distinction between public and named-member access, with regression tests for every state. |

The browser tests also exposed test fragility where accessible folder labels include result counts. Locators should assert the behavior and scope intended by the test rather than assume a folder’s label excludes its count.

## 7. Current Limitations

- On 5 December 2026, 73 backend tests and all 8 Playwright tests passed. Django checks, migration drift check, dependency validation, and storage reconciliation passed. These runs used the local development environment.
- The GitHub source repository is private. Its owner account has access, but instructor access has not been verified. Ensure the instructor is granted access or use an approved public repository before submission.
- The Vite build succeeds but reports a 515.97 kB main JavaScript chunk and a 714.97 kB code-editor chunk, both above its 500 kB advisory threshold. The editor is lazy-loaded, but language modules are bundled together. This is a non-blocking frontend optimization item.
- Group number, member names and undergraduate majors, verified individual contributions, and final video URL remain for the team to fill in.
- No systematic relevance test set with human judgments or real course PDFs has been completed.
- Benchmark results are local, warm-cache, synthetic database/search-function measurements, not an end-to-end API or production test.
- Docker/HTTPS deployment and joint database/file backup restoration remain unverified.
- OCR is not implemented, so scanned image PDFs do not have searchable text. Windows PDF parsing does not use the same hard memory limits as the Linux subprocess configuration. The prototype has no full malware scanner or global storage quota and should not be described as production-ready.

## 8. References

1. PostgreSQL Global Development Group. *PostgreSQL 18 Documentation: Full Text Search*. https://www.postgresql.org/docs/18/textsearch.html
2. PostgreSQL Global Development Group. *PostgreSQL 18 Documentation: Preferred Index Types for Text Search*. https://www.postgresql.org/docs/18/textsearch-indexes.html
3. PostgreSQL Global Development Group. *PostgreSQL 18 Documentation: Explicit Locking*. https://www.postgresql.org/docs/18/explicit-locking.html
4. PostgreSQL Global Development Group. *PostgreSQL 18 Documentation: Constraints*. https://www.postgresql.org/docs/18/ddl-constraints.html
5. Django Software Foundation. *Django 5.2 Documentation: Database Transactions*. https://docs.djangoproject.com/en/5.2/topics/db/transactions/
6. Django Software Foundation. *Django 5.2 Documentation: PostgreSQL Full Text Search*. https://docs.djangoproject.com/en/5.2/ref/contrib/postgres/search/
7. Jieba contributors. *jieba Chinese text segmentation*. https://github.com/fxsjy/jieba
8. Django REST Framework contributors. *Django REST Framework documentation*. https://www.django-rest-framework.org/
9. Playwright contributors. *Playwright documentation*. https://playwright.dev/docs/intro
10. Stonebraker, M., and Rowe, L. A. (1986). “The design of POSTGRES.” *Proceedings of the 1986 ACM SIGMOD International Conference on Management of Data*, 340–355. https://doi.org/10.1145/16894.16888

The submitted proposal names Stonebraker and Rowe’s POSTGRES paper as background reading. CourseShelf uses PostgreSQL, but this project does not replicate the POSTGRES system or the paper’s implementation. The report describes the CourseShelf source code and generated synthetic benchmark fixture. Add a citation for each external source code snippet, package, PDF sample, or other material the team actually used. Do not imply that generated benchmark text came from real students or course readings.

## 9. Deliverable Links

- **Source repository**: https://github.com/xldzm/courseshelf - private repository. The owner account has access; instructor access has not been verified.
- **Video demonstration**: [Add the instructor-accessible video link after recording].
- **Demonstration duration**: [Add the final runtime. The assignment specifies 5-8 minutes.]

---

## Appendix A. Reproducibility and Run Evidence

Run from the repository root. Start the local PostgreSQL process first. The benchmark only creates and drops a uniquely named temporary database. Review the saved JSON and do not use `--keep-database` unless the benchmark database is intentionally needed for investigation.

Install the optional report-PDF renderer once with `python -m pip install -r reports/requirements.txt`. Browser PDF output uses the repository’s Playwright installation.

```powershell
npm.cmd run db
```

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_search.py --output docs\evaluation\search-benchmark.json
.\.venv\Scripts\python.exe backend\manage.py test library.tests --noinput
.\.venv\Scripts\python.exe backend\manage.py check
.\.venv\Scripts\python.exe backend\manage.py makemigrations --check --dry-run
npm.cmd --prefix frontend run build
```

The browser tests require PostgreSQL, the web server, Worker, Vite, and the password from the local `seed_demo` setup:

```powershell
$env:DEMO_PASSWORD = 'your local demo password'
node node_modules\@playwright\test\cli.js test
```

## Appendix B. Submission Checklist

- [ ] Replace all member/name/major and contribution placeholders with verified information.
- [x] Re-run the complete backend suite, frontend production build, and complete Playwright suite on 5 December 2026. Vite still reports large JavaScript chunks.
- [x] Regenerate and archive the evaluation JSON used for the final result table.
- [x] The benchmark uses a separate temporary database. The local demo database still has 11 resources.
- [ ] Confirm the instructor can access the private source repository or use an approved public repository.
- [ ] Record a 5–8 minute video and test its sharing link in a signed-out window.
- [ ] Add the video URL, export the final report to PDF, and name it using the required group-number pattern.
- [ ] Verify the final PDF visually and inspect extracted text for missing glyphs or clipping after team fields and the video URL are added.
- [x] Review the course outline AI-assistance terms and cite technical references used in the report. Verify actual member contributions with the team.
