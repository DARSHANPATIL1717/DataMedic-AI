# DataMedic

**Find data quality issues in tabular classification datasets, review repairs and test how they affect a model.**

React · FastAPI · PostgreSQL · S3-compatible storage · scikit-learn · Cleanlab

DataMedic takes a UTF-8 CSV and a target column. It scores five aspects of data quality, shows affected record numbers and keeps each approved change as a version. Run the sample without a GPU, paid APIs or a Google account.

## Run locally

Install Docker with Compose v2 and Python 3.12. Start Docker, then run these commands from the project root.

```sh
python init_env.py
docker compose up -d --build --wait
```

Open [DataMedic on port 8512](http://127.0.0.1:8512). On Windows you can also use **Start DataMedic.cmd**. Register a local account, choose **New diagnosis → Try sample data**, keep **churn** as the target and run the diagnosis. The first build downloads the application dependencies. The compiled React client is included.

| Task | Where to look |
| --- | --- |
| Explore missing cells, duplicates, outliers, label noise, drift and leakage | Diagnosis and AI insights |
| Review a proposed transformation and see affected values | Cleaning → Preview changes |
| Compare accuracy and macro precision, recall and F1 | Comparison, after applying a repair with a holdout |
| Reverse changes without losing intervening results | History → Restore as new version |
| Export results | Reports offers CSV, JSON and PDF files |

## How the application works

```mermaid
flowchart LR
    R[React client] -->|Same-origin API| F[FastAPI]
    F --> A[Analysis and repair]
    F --> P[(PostgreSQL)]
    F --> S[(Private S3 objects)]
    F -. Optional sign-in .-> G[Google OIDC]
    A --> M[Held-out evaluation]
```

PostgreSQL stores users, sessions, dataset metadata, selected holdout IDs, findings, metrics and ordered repair plans. SeaweedFS stores the original CSV and optional reference file under generated object keys. Replaying the stored plan reconstructs a version. No raw dataset or deployment credential belongs in Git.

**Try a reproducible experiment.** The included generator creates 800 synthetic customer records, appends 50 duplicates, blanks 76 fee values and introduces outliers, inconsistent categories and label flips. To check counts on the whole file, disable the holdout. To evaluate model changes, start a fresh diagnosis with the holdout enabled and avoid viewing reserved records. The sample is a workflow demonstration. A higher health score does not guarantee better predictions.

## Configuration

The initializer creates random local credentials in an ignored .env file. Preserve this file and the named Docker volumes. Set ALLOW_REGISTRATION=false after provisioning accounts to close new registrations. Default local registration does not verify email ownership.

**Google sign-in is optional.** Configure a Google web client with the exact redirect URI `http://127.0.0.1:8512/oauth2callback`. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET only in local configuration. Recreate the application with `docker compose up -d --force-recreate app`. Only a verified Google subject is used for returning users. Linking to an existing email requires the local password. See [Security and credential rotation](SECURITY.md).

**Storage.** The default Compose stack publishes only the application on 127.0.0.1. The database and object storage share an internal Docker network. An isolated bootstrap job provisions tables and a separate PostgreSQL application role. External S3 is optional. On a fresh deployment set S3_BUCKET and AWS_REGION, use a workload identity or inject AWS credentials and set S3_ENDPOINT only for an alternate provider. Before moving an existing installation, pause writes, copy and verify the uploads/ prefix under the same keys and back up the database. Changing settings alone does not copy data.

## Development and tests

The API schema is available at [openapi.json](http://127.0.0.1:8512/openapi.json). Browser mutations use a same-origin request with the X-DataMedic header set to 1. Uploads use multipart form data with file, optional reference, title, target and reserve fields. Interactive API documentation is disabled. Source modules include main.py for HTTP and OAuth, database.py for persistence, security.py for request and file constraints, engine.py for diagnostics and report.py for text-only PDF rendering.

Run these checks on a local stack with registration enabled. The integration script creates two temporary accounts, uses synthetic records and removes its fixtures. It verifies the provider redirect if Google is configured. It does not sign in to a personal Google account.

```sh
docker compose exec -T app python -m unittest -v test_security
docker compose exec -T app python verify.py
```

Rebuild the React bundle after editing web/app.jsx or web/style.css. Use Node.js and npm.

```sh
cd web
npm ci --ignore-scripts
npm run build
npm audit
cd ..
docker compose up -d --build --wait
```

The Linux image installs the exact versions in requirements.lock and runs pip check. Keep requirements.txt synchronized for non-container development, including the platform marker for uvloop. GitHub Actions runs a tracked-file check, dependency audits and integration tests on a fresh stack. Review automated dependency updates before merging.

## Operations

- Stop with `docker compose stop`, resume with `docker compose start` and inspect services with `docker compose ps -a`. The bootstrap job should exit successfully. Keep both volumes when upgrading.
- For a legacy DataMedic SQLite import, use a fresh stack before creating any accounts. Run `docker compose run --rm --no-deps -v "/absolute/path/history.sqlite:/tmp/legacy.sqlite:ro" app python migrate.py /tmp/legacy.sqlite`. The importer rejects nonempty destinations and external storage. It verifies original file bytes and saved revision data. Older anonymous summaries have no known owner and remain in the source.
- Reserve private deployments for trusted users until you have configured HTTPS, verified enrollment, backup procedures and centralized resource limits. Review [SECURITY.md](SECURITY.md) before deploying beyond loopback.
- Working CSV downloads prefix formula-like text with an apostrophe. Raw source and reference files are preserved byte-for-byte as .csv.txt. Treat them as untrusted text. The PDF uses a Western European character set. JSON retains Unicode.


## Analysis limits

CSV inputs are limited to 10 MB each, 50,000 rows, 100 columns and two million cells. Pandas infers types. The score is a weighted mean of available percentages. The defaults weight populated cells 30, rows without text or IQR flags 20, uniqueness 20, unflagged labels 20 and minority-to-majority ratio 10. A high score cannot rule out leakage.

The engine screens for duplicate and near-duplicate rows, unusual values, suspect labels, imbalance, drift, leakage and redundancy. Near matches examine up to 2,000 distinct predictor rows. Cleanlab uses grouped out-of-fold predictions for 20–15,000 labeled rows with adequate class counts. Drift uses shared numeric predictors. AI insights use rules based on these findings. Review flags before applying changes.

The optional holdout groups matching normalized predictors and reserves approximately one fifth. Both random forests use the same held-out records and training-fitted transformations. Precision, recall and F1 are macro averages. Entity and chronological splits are not supported. Repeated tuning on the same holdout biases the estimate.



## Credits

The compiled client includes React, React DOM, Scheduler and Lucide. See [third-party notices](THIRD_PARTY_NOTICES.md).
