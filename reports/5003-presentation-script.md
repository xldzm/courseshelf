# CourseShelf: English Video Narration Script

**Track:** 1 - Database Application Development<br>
**Target length:** approximately 6 minutes 30 seconds at a measured speaking pace<br>
**Format:** narrated screen recording<br>
**Status:** reference script. Record the final verified screens. Keep credentials out of the recording.

The assignment calls for a 5-8 minute screencast showing the user interface, query execution, data flow, and backend operations. This script keeps the database design at the centre and uses the interface to make each operation visible.

## 0:00-0:30 | Project and database focus

**On screen:** Open the CourseShelf library, then show the architecture diagram.

Hello. This is CourseShelf, a learning-resource library for invited members. A resource is more than a file. The system needs to represent its owner, file metadata, searchable text, processing status, and access rules while keeping those records consistent.

I will follow one resource through the database and show how we store it, index it, search it, and control who can open it.

## 0:30-1:25 | Relational model

**On screen:** Show the ER diagram. Point to Resource, Attachment, ResourceTag, SearchIndex, ExtractionJob, and ResourceMember. Then open `models.py`.

`Resource` is the central business record. It stores the title, owner, visibility, and folder. `Attachment` stores facts about the physical file, such as its type, size, checksum, and private storage key. Separating these relations keeps file-storage details out of the resource record.

Tags use the `ResourceTag` bridge because resources and tags have a many-to-many relationship. A uniqueness constraint prevents the same tag from being attached to the same resource twice. `ResourceMember` records named grants for restricted resources.

Ratings, comments, and bookmarks have their own relations and integrity rules. For example, the database constrains a rating to the range from one to five and permits only one rating per user and resource pair. `SearchIndex` holds derived text-search data, while `ExtractionJob` holds processing state and retry information.

## 1:25-2:20 | Upload and background processing

**On screen:** Show a sample resource with its status, then open `services.py` at `create_resource()`. Use the read-only database demonstration output to show the joined resource, attachment, index, and job rows.

When a user uploads a file, the service stores it in a controlled directory and calculates its size and SHA-256 digest. A short database transaction creates the resource, attachment metadata, search-index record, extraction job, and tag relations together. The filesystem and PostgreSQL do not share one atomic transaction, so the code removes the saved file if creating the database records fails. A reconciliation command checks the stored file against its metadata later.

The worker claims a queued task using `SELECT FOR UPDATE SKIP LOCKED`. It records a lease token, commits, and parses the document outside the transaction. When it finishes, it checks that its lease is still current before writing extracted text, search vectors, and the ready status. That prevents an older worker from overwriting a newer result.

## 2:20-3:45 | Search query and indexes

**On screen:** In the owner account, search for a word that appears only in the sample document body. Show the result. Then show the parameterized SQL, the local `EXPLAIN` output, and the benchmark plan.

Search begins by normalizing Unicode text. We separate English words from Chinese text. English uses PostgreSQL's English text-search configuration. Chinese text is segmented with Jieba and indexed using the simple configuration.

The title, description and tags, and extracted body have different weights. The query matches the appropriate `tsvector`, then PostgreSQL `ts_rank` sorts the results. The same database query applies the current user's visibility rules. Search cannot return a private resource just because its words match.

For a small local table, PostgreSQL can choose a sequential scan because reading the whole table is cheaper than using an index. In our separate synthetic benchmark, the selective query over ten thousand records used the `search_en_gin` GIN index. This is an example of the query planner choosing a plan based on table statistics and estimated cost.

Our 5 December run matched seven resources for the selective term. The single-client warm-cache P95 was 5.809 milliseconds for that query. Across fifty warm searches from ten concurrent workers, P95 was 177.082 milliseconds. These measure the local search function and database, not the full HTTP application or user-perceived latency.

## 3:45-5:15 | Restricted access and revocation

**On screen:** Use a restricted resource in Alice's browser session. In a separate Bob session, open the same resource. Grant Bob access, refresh, then remove the grant and try again.

This resource has restricted visibility. Before Alice grants access, Bob's request returns not found. Alice adds Bob to the `ResourceMember` relation. Bob can now open the resource. When Alice removes the grant, Bob's next request is denied again.

The check runs in the server-side `visible_to()` query and the detail and download APIs use the same authorized resource scope. Hiding a control in the interface is not the security boundary. Each request checks the current database permission.

## 5:15-6:20 | Evaluation and limits

**On screen:** Show the passing browser-test summary and the key rows of the benchmark JSON. Point out the chunk warning if time permits.

I reran the complete suite on December fifth. All seventy-three backend tests and all eight browser tests passed. The browser tests include invited account registration, PDF processing, a two-account restricted-sharing workflow, revocation, and workspace operations. Django checks, migration checks, dependency checks, and storage reconciliation also passed.

The production frontend build succeeds. Vite still warns about a main JavaScript chunk of about five hundred sixteen kilobytes and a code-editor chunk of about seven hundred fifteen kilobytes. The editor loads on demand, but its language modules could be split further.

The search corpus is synthetic and the benchmark is one warm-cache run on a local Windows machine. It does not measure search relevance on real course documents. Scanned image PDFs are not searchable through OCR because OCR is not implemented. Production deployment, HTTPS, and joint database-and-file restore have not been validated.

## 6:20-6:35 | Closing

**On screen:** Return to the ER diagram or architecture diagram.

CourseShelf brings relational constraints, full-text indexing, permission-aware queries, transactions, and background jobs into one working application. The interface shows the result. The database design is the main story. Thank you.

## Recording notes

- Keep the final recording between 5 and 8 minutes. Time the exported file.
- Prepare the owner and invited member in separate browser sessions. Log in before recording begins.
- Use the original synthetic demonstration files or other material approved for recording.
- Wait until the selected file shows that full-text extraction is ready.
- The database demonstration script searches its preset term `eigenvectors`. Use that query only when its matching sample is visible, or describe a different live query truthfully.
- The current demo database has about eleven resources. Its sequential scan is expected for that table size. Show the separate ten-thousand-record benchmark when explaining GIN.
- Do not show passwords, invitation tokens, `.env` files, private document contents, or an uncommitted measurement as if it identified the final repository revision.
- Before submission, verify the audio, text legibility, duration, and instructor access to the uploaded link.
