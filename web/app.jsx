import React, { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  Database,
  Plus,
  LogOut,
  ArrowRight,
  CloudUpload,
  FileSpreadsheet,
  Download,
  ChevronRight,
  Check,
  TriangleAlert,
  FlaskConical,
  Trash2,
  Pencil,
  Undo2,
  ArrowLeft,
  Search,
  X,
  LoaderCircle,
  ChartNoAxesCombined,
  UserRound,
  ShieldCheck,
} from "lucide-react";
import "./style.css";

async function api(path, body, method) {
  const form = body instanceof FormData;
  const r = await fetch("/api/" + path, {
    method: method || (body ? "POST" : "GET"),
    headers: {
      "X-DataMedic": "1",
      ...(!form && body ? { "Content-Type": "application/json" } : {}),
    },
    body: form ? body : JSON.stringify(body),
  });
  if (r.status === 401) {
    location.reload();
    throw Error("Session expired.");
  }
  let v = await r
    .json()
    .catch(() => ({ detail: "Server error. Please try again." }));
  if (!r.ok)
    throw Error(
      typeof v.detail === "string" ? v.detail : "Please check the form fields.",
    );
  return v;
}
const num = (v) => v.toLocaleString(),
  date = (v) =>
    new Date(v).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "numeric",
      minute: "2-digit",
    });
function Brand() {
  return (
    <div className="brand">
      <span>
        <Activity size={25} strokeWidth={2.6} />
      </span>
      DataMedic
    </div>
  );
}
function Artwork() {
  const cells = Array.from({ length: 81 }, (_, i) => [
    i % 9,
    Math.floor(i / 9),
  ]);
  return (
    <svg viewBox="0 0 580 335" className="art" aria-hidden="true">
      <defs>
        <linearGradient id="surface" x2="1" y2="1">
          <stop stopColor="#a8d4ff" />
          <stop offset="1" stopColor="#5077f8" />
        </linearGradient>
        <pattern id="dots" width="20" height="20" patternUnits="userSpaceOnUse">
          <circle r="1.1" cx="1.1" cy="1.1" fill="#ffffff" opacity=".32" />
        </pattern>
      </defs>
      <rect width="580" height="335" fill="url(#dots)" />
      {[86, 43, 0].map((z, i) => (
        <g key={z} transform={"matrix(1 .48 -1 .48 286 " + (z + 9) + ")"}>
          <rect
            width="231"
            height="231"
            rx="12"
            fill={i === 2 ? "url(#surface)" : "#2951c2"}
            stroke="#9dbdfd"
            strokeWidth="1.6"
          />
          {cells.map(([x, y]) => (
            <rect
              key={x + "," + y}
              x={x * 25 + 4}
              y={y * 25 + 4}
              rx="3"
              width="22"
              height="22"
              fill={
                i === 2 &&
                ((x >= 3 && x <= 5 && y >= 1 && y <= 7) ||
                  (y >= 3 && y <= 5 && x >= 1 && x <= 7))
                  ? "#9bffcd"
                  : i === 2
                    ? "#315dd8"
                    : "#7798ff"
              }
              opacity={i === 2 ? 1 : 0.48}
            />
          ))}
        </g>
      ))}
      <path
        d="M14 175H101L120 145L139 211L164 108L189 175H228M397 131H467L488 111H560"
        stroke="white"
        strokeWidth="2.7"
        fill="none"
      />
      <circle cx="228" cy="175" r="5" fill="#a1ffd3" />
      <circle cx="560" cy="111" r="5" fill="#a1ffd3" />
    </svg>
  );
}
function Signin({ info, run }) {
  const [mode, set] = useState(info.link ? "link" : "login"),
    reg = mode === "register",
    link = mode === "link";
  return (
    <main className="auth">
      <section className="hero">
        <Brand />
        <div>
          <small>AI DATASET DOCTOR</small>
          <h1>
            Healthier data.
            <br />
            Better models.
          </h1>
          <p>
            Diagnose data quality, review every repair and measure the impact on
            your classifier.
          </p>
        </div>
        <Artwork />
        <footer>
          <ShieldCheck size={18} /> Private workspaces · Versioned datasets
        </footer>
      </section>
      <section className="entry">
        <div>
          <Brand />
          <h2>
            {reg
              ? "Create an account"
              : link
                ? "Link your account"
                : "Welcome back"}
          </h2>
          <p>
            {reg
              ? "Start your DataMedic workspace."
              : link
                ? "Confirm your DataMedic password to link " + info.link
                : "Sign in to your DataMedic workspace."}
          </p>
          {info.google && !link && (
            <>
              <a className="btn google" href="/api/google">
                <strong aria-hidden="true">G</strong>Continue with Google
              </a>
              <div className="or">or use email</div>
            </>
          )}
          <form
            onSubmit={(ev) => {
              ev.preventDefault();
              const data = Object.fromEntries(new FormData(ev.currentTarget));
              run(async () => {
                await api("auth/" + mode, {
                  ...data,
                  email: link ? info.link : data.email,
                });
                location.replace("/");
              });
            }}
          >
            {reg && (
              <label>
                Display name
                <input
                  name="name"
                  required
                  maxLength="80"
                  placeholder="Your name"
                />
              </label>
            )}
            {!link && (
              <label>
                Email address
                <input
                  name="email"
                  type="email"
                  autoComplete="email"
                  required
                  placeholder="you@example.com"
                />
              </label>
            )}
            <label>
              Password
              <input
                name="password"
                type="password"
                autoComplete={reg ? "new-password" : "current-password"}
                required
                minLength={reg ? 12 : 1}
                maxLength="256"
                placeholder={
                  reg ? "At least 12 characters" : "Enter your password"
                }
              />
            </label>
            <button className="primary">
              {reg
                ? "Create account"
                : link
                  ? "Link Google account"
                  : "Sign in"}
              <ArrowRight />
            </button>
          </form>
          <footer>
            {reg ? "Already registered?" : link ? "" : "New to DataMedic?"}{" "}
            <button
              className="text"
              onClick={() =>
                link
                  ? run(async () => {
                      await api("logout", {});
                      location.replace("/");
                    })
                  : set(reg ? "login" : "register")
              }
            >
              {reg ? "Sign in" : link ? "Cancel linking" : "Create account"}
            </button>
          </footer>
        </div>
      </section>
    </main>
  );
}
function Upload({ run, open, close }) {
  const [data, set] = useState(null);
  function inspect(file) {
    run(async () => {
      const fd = new FormData();
      if (file) fd.append("file", file);
      const r = await api("inspect", fd);
      set({ ...r, file });
    });
  }
  return (
    <div className="mask">
      <section className="dialog">
        <div className="line">
          <h2>New diagnosis</h2>
          <button aria-label="Close" onClick={close}>
            <X />
          </button>
        </div>
        {!data ? (
          <>
            <label className="upload">
              <CloudUpload size={36} />
              <b>Choose a CSV file</b>
              <span>UTF-8 · up to 10 MB</span>
              <input
                type="file"
                accept=".csv"
                onChange={(ev) =>
                  ev.target.files[0] && inspect(ev.target.files[0])
                }
              />
            </label>
            <button className="wide" onClick={() => inspect(null)}>
              <FlaskConical />
              Try sample data
            </button>
          </>
        ) : (
          <form
            onSubmit={(ev) => {
              ev.preventDefault();
              const fd = new FormData(ev.currentTarget);
              if (data.file) fd.set("file", data.file);
              if (!fd.get("reference").size) fd.delete("reference");
              fd.set("reserve", fd.has("reserve"));
              run(async () => {
                const d = await api("datasets", fd);
                await open(d.id);
                close();
              });
            }}
          >
            <p>
              {num(data.rows)} rows · {data.columns.length} columns
            </p>
            <label>
              Dataset name
              <input
                name="title"
                required
                maxLength="80"
                defaultValue={
                  data.file?.name.slice(0, 80) || "Customer churn sample"
                }
              />
            </label>
            <label>
              Classification target
              <select name="target" defaultValue={data.columns.at(-1)}>
                {data.columns.map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
            <label className="check">
              <input type="checkbox" name="reserve" defaultChecked />
              Reserve about 20% for model comparison
            </label>
            <label>
              Reference CSV for drift detection (optional)
              <input type="file" name="reference" accept=".csv" />
            </label>
            <button className="primary">
              Run diagnosis <ArrowRight />
            </button>
          </form>
        )}
      </section>
    </div>
  );
}
function Grid({ fields, records, ids }) {
  return (
    <div className="grid">
      <table>
        <thead>
          <tr>
            {ids && <th>Record</th>}
            {fields.map((f) => (
              <th key={f}>{f}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {records.map((r, i) => (
            <tr key={i}>
              {ids && <td>{ids[i]}</td>}
              {r.map((v, j) => (
                <td key={j}>{v == null ? <em>Missing</em> : String(v)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function Stats({ items }) {
  return (
    <div className="stats">
      {items.map(([title, value]) => (
        <section key={title}>
          <span>{title}</span>
          <h2>{value}</h2>
        </section>
      ))}
    </div>
  );
}
function Library({ items, open, run, upload, refresh }) {
  const [q, set] = useState("");
  const list = items.filter((i) =>
    [i.title, i.filename, i.target]
      .join(" ")
      .toLowerCase()
      .includes(q.toLowerCase()),
  );
  return (
    <>
      <div className="line">
        <div>
          <small>WORKSPACE</small>
          <h1>My datasets</h1>
        </div>
        <button className="primary" onClick={upload}>
          <Plus />
          New diagnosis
        </button>
      </div>
      <Stats
        items={[
          ["Datasets", items.length],
          ["Working rows", num(items.reduce((n, i) => n + i.rows, 0))],
          [
            "Average health",
            items.length
              ? (
                  items.reduce((n, i) => n + i.health, 0) / items.length
                ).toFixed(1) + "/100"
              : "—",
          ],
          ["Saved versions", items.reduce((n, i) => n + i.head, 0)],
        ]}
      />
      <section>
        <div className="line">
          <h3>Dataset library</h3>
          <label className="search">
            <Search />
            <input
              placeholder="Search datasets"
              aria-label="Search datasets"
              value={q}
              onChange={(e) => set(e.target.value)}
            />
          </label>
        </div>
        {!list.length && (
          <div className="empty">
            <Database size={36} />
            <h3>
              {items.length
                ? "No matching datasets"
                : "Start your first checkup"}
            </h3>
            <p>
              {items.length
                ? "Try a different name or target."
                : "Upload a CSV or explore the built-in customer churn sample."}
            </p>
            {!items.length && (
              <button onClick={upload}>
                Choose data <ArrowRight />
              </button>
            )}
          </div>
        )}
        {list.map((i) => (
          <div className="item" key={i.id}>
            <button className="file" onClick={() => run(() => open(i.id))}>
              <i>
                <FileSpreadsheet />
              </i>
              <div>
                <b>{i.title}</b>
                <span>
                  {num(i.rows)} rows · {i.target} · v{i.head}
                </span>
              </div>
            </button>
            <span>{date(i.updated)}</span>
            <mark>{i.health}/100</mark>
            <button
              aria-label="Rename"
              onClick={() => {
                let title = prompt("Rename dataset", i.title);
                if (title)
                  run(async () => {
                    await api("datasets/" + i.id + "/rename", {
                      title,
                      head: i.head,
                    });
                    await refresh();
                  });
              }}
            >
              <Pencil />
            </button>
            <button
              aria-label="Delete dataset"
              onClick={() => {
                if (
                  confirm(
                    "Permanently delete " + i.title + " and all its versions?",
                  )
                )
                  run(async () => {
                    await api(
                      "datasets/" + i.id + "?head=" + i.head,
                      undefined,
                      "DELETE",
                    );
                    await refresh();
                  });
              }}
            >
              <Trash2 />
            </button>
          </div>
        ))}
      </section>
    </>
  );
}
const tabs = [
  "Overview",
  "Diagnosis",
  "AI insights",
  "Cleaning",
  "Comparison",
  "History",
  "Reports",
];
function Dataset({ d, info, open, back, run }) {
  const [tab, set] = useState(0),
    [preview, show] = useState(null);

  const { result, metrics, plans, weights } = d.state,
    issues = result.issues,
    base = "datasets/" + d.id;
  const change = (op, p = {}) =>
    run(async () => {
      const r = await api(base + "/" + op, { ...p, head: d.head });
      if (op === "preview") show({ ...r, options: p });
      else {
        await open(d.id);
        show(null);
        if (op === "restore") set(0);
      }
    });
  const download = (kind, v = d.head) =>
    "/api/" + base + "/download/" + kind + "?version=" + v;
  return (
    <>
      <button className="text" onClick={back}>
        <ArrowLeft />
        My datasets
      </button>
      <div className="line">
        <div>
          <h1>{d.title}</h1>
          <span>
            Target · {d.target}　 /　 {d.held_count} held out　 /　Version{" "}
            {d.head}
          </span>
        </div>
        <a className="btn primary" href={download("csv")}>
          <Download />
          Current CSV
        </a>
      </div>
      <nav>
        {tabs.map((t, i) => (
          <button
            className={tab === i ? "active" : ""}
            onClick={() => {
              show(null);
              set(i);
            }}
            key={t}
          >
            {t}
          </button>
        ))}
      </nav>
      {tab === 0 && (
        <>
          <Stats
            items={[
              ["Health score", d.health + "/100"],
              ["Working rows", num(d.rows)],
              ["Columns", d.fields.length],
              ["Missing cells", num(d.missing)],
            ]}
          />
          <div className="pair">
            <section>
              <h3>Health breakdown</h3>
              {Object.entries(result.parts).map(([k, v]) => (
                <div className="bar" key={k}>
                  <div className="line">
                    {k}
                    <b>{v == null ? "Unavailable" : v + "%"}</b>
                  </div>
                  <progress max="100" value={v || 0} />
                </div>
              ))}
            </section>
            <section>
              <h3>Findings</h3>
              {["Critical", "Warning", "Review"].map((k) => (
                <div className="issue" key={k}>
                  <mark className={k}>{k}</mark>
                  <b>{issues.filter((i) => i.Severity === k).length}</b>
                </div>
              ))}
              <button className="text" onClick={() => set(1)}>
                Explore diagnosis <ArrowRight />
              </button>
            </section>
          </div>
          <section>
            <details>
              <summary>Scoring weights</summary>
              <p>
                The score averages available components using these weights.
              </p>
              <form
                onSubmit={(ev) => {
                  ev.preventDefault();
                  change("weights", {
                    weights: Object.fromEntries(new FormData(ev.currentTarget)),
                  });
                }}
              >
                {Object.entries(weights).map(([k, v]) => (
                  <label key={k}>
                    {k}
                    <input
                      name={k}
                      type="number"
                      min="0"
                      max="100"
                      required
                      defaultValue={v}
                    />
                  </label>
                ))}
                <button>Update score</button>
              </form>
            </details>
          </section>
          <section>
            <h3>Class distribution</h3>
            {d.classes.map(([name, n]) => (
              <div className="bar" key={name}>
                <div className="line">
                  {name}
                  <b>{num(n)}</b>
                </div>
                <progress value={n} max={d.rows} />
              </div>
            ))}
          </section>
          <section>
            <h3>First 100 working records</h3>
            <Grid {...d} />
          </section>
        </>
      )}
      {(tab === 1 || tab === 2) && (
        <section>
          <div className="line">
            <h3>
              {tab === 1 ? issues.length + " findings" : "Recommended actions"}
            </h3>
            <button onClick={() => set(3)}>
              Preview repairs <ChevronRight />
            </button>
          </div>
          {!issues.length && <p>No findings for the available checks.</p>}
          {issues.map((i, j) => (
            <article key={j}>
              <mark className={i.Severity}>{i.Severity}</mark>
              <b>
                {i.Check} · {i.Column} ({i.Count})
              </b>
              <p>{i.Advice}</p>
              {tab === 1 && i.Records.length > 0 && (
                <details>
                  <summary>Record IDs (up to 100)</summary>
                  {i.Records.join(", ")}
                </details>
              )}
            </article>
          ))}
          {result.notes.map((n) => (
            <p key={n}>{n}</p>
          ))}
        </section>
      )}
      {tab === 3 && (
        <>
          <section>
            <h3>Preview repairs</h3>
            <p>
              Only predictors are changed. Normalizing text trims spaces and
              folds case.
            </p>
            <form
              key={d.head}
              onChange={() => show(null)}
              onSubmit={(ev) => {
                ev.preventDefault();
                const fd = new FormData(ev.currentTarget);
                change("preview", {
                  actions: fd.getAll("action"),
                  drop: fd.getAll("drop"),
                });
              }}
            >
              {info.actions.map((a) => (
                <label key={a} className="check">
                  <input type="checkbox" name="action" value={a} />
                  {a}
                </label>
              ))}
              <details>
                <summary>Remove selected predictors</summary>
                {d.fields
                  .filter((f) => f !== d.target)
                  .map((f) => (
                    <label key={f} className="check">
                      <input type="checkbox" name="drop" value={f} />
                      {f}
                    </label>
                  ))}
              </details>
              <button className="primary">Preview changes</button>
            </form>
          </section>
          {preview && (
            <section>
              <h3>
                {preview.changed} cells changed · {preview.removed} rows removed
                · {preview.options.drop.length} columns removed
              </h3>
              {preview.examples.length > 0 && (
                <Grid
                  fields={["Record", "Field", "Before", "After"]}
                  records={preview.examples}
                />
              )}
              <Grid {...preview} />
              <button
                className="primary"
                onClick={() => change("apply", preview.options)}
              >
                <Check />
                Apply changes
              </button>
            </section>
          )}
          {!!plans.length && (
            <section>
              <h3>Applied repairs</h3>
              {plans.map(([a, b], i) => (
                <p key={i}>
                  {[...a, ...b.map((f) => "Dropped " + f)].join(", ")}
                </p>
              ))}
              <button onClick={() => change("undo")}>
                <Undo2 />
                Undo last repair
              </button>
            </section>
          )}
        </>
      )}
      {tab === 4 && (
        <section>
          <h3>Model comparison</h3>
          <p>
            Random forests use the same held-out records and training-only
            preprocessing. Precision, recall and F1 are macro averages. Repeated
            tuning against this set can bias results.
          </p>
          {!d.held_count ? (
            <p>Start a new diagnosis with reserved rows.</p>
          ) : !plans.length ? (
            <button onClick={() => set(3)}>Apply a repair first</button>
          ) : (
            <button className="primary" onClick={() => change("compare")}>
              <ChartNoAxesCombined />
              Compare models
            </button>
          )}
          {metrics && (
            <Grid
              fields={["Metric", "Original", "Cleaned", "Change (pp)"]}
              records={Object.keys(metrics.Original).map((k) => [
                k,
                ...[metrics.Original[k], metrics.Cleaned[k]].map(
                  (v) => (100 * v).toFixed(2) + "%",
                ),
                (100 * (metrics.Cleaned[k] - metrics.Original[k])).toFixed(2),
              ])}
            />
          )}
        </section>
      )}
      {tab === 5 && (
        <section>
          <h3>Version history</h3>
          {d.history.map((v) => (
            <article key={v.version}>
              <b>
                v{v.version} · {v.event}
              </b>
              <p>
                {date(v.stamp)} · {v.rows} rows · {v.health}/100
              </p>
              <div className="row">
                <a className="btn" href={download("json", v.version)}>
                  Details
                </a>
                <a className="btn" href={download("csv", v.version)}>
                  CSV
                </a>
                {v.version !== d.head && (
                  <button
                    onClick={() => change("restore", { version: v.version })}
                  >
                    Restore as new version
                  </button>
                )}
              </div>
            </article>
          ))}
        </section>
      )}
      {tab === 6 && (
        <section>
          <h3>Downloads · v{d.head}</h3>
          <p>
            The original file includes any reserved test rows. The current CSV
            excludes them. Formula-like text is prefixed with an apostrophe in working CSVs. Original and reference downloads preserve raw data as .csv.txt. Import these as text only.
          </p>
          {[
            ["pdf", "Health report (PDF)"],
            ["csv", "Current working CSV"],
            ["json", "Diagnostics and operations (JSON)"],
            ["original", "Original upload"],
            ...(d.refname ? [["reference", "Reference CSV"]] : []),
          ].map(([k, v]) => (
            <a key={k} className="item" href={download(k)}>
              {v}
              <Download />
            </a>
          ))}
        </section>
      )}
    </>
  );
}
function App() {
  const [info, setInfo] = useState(),
    [list, items] = useState([]),
    [d, select] = useState(null),
    [profile, edit] = useState(false),
    [modal, upload] = useState(false),
    [busy, wait] = useState(false),
    [error, alert] = useState(
      location.search ? "Google sign-in did not complete. Try again." : "",
    ),
    [saved, success] = useState(false);
  async function run(fn) {
    wait(true);
    alert("");
    try {
      await fn();
    } catch (err) {
      alert(err.message);
    } finally {
      wait(false);
    }
  }
  async function refresh() {
    items(await api("datasets"));
  }
  async function init() {
    const x = await api("me");
    setInfo(x);
    if (x.user) await refresh();
  }
  useEffect(() => {
    run(async () => {
      await init();
      if (new URLSearchParams(location.search).get("auth") === "failed") {
        alert("Google sign-in did not complete. Try again.");
        history.replaceState(null, "", "/");
      }
    });
  }, []);
  async function open(id) {
    const next = await api("datasets/" + id);
    select(next);
    edit(false);
    await refresh();
    window.scrollTo(0, 0);
  }
  const u = info?.user,
    home = () => {
      edit(false);
      select(null);
      run(refresh);
    };
  return (
    <>
      {!info ? (
        <div className="empty">
          <Brand />
        </div>
      ) : !u ? (
        <Signin {...{ info, run }} />
      ) : (
        <div className="shell">
          <aside>
            <Brand />
            <button className={!profile ? "chosen" : ""} onClick={home}>
              <Database />
              My datasets
            </button>
            <button onClick={() => upload(true)}>
              <Plus />
              New diagnosis
            </button>
            <button
              className={profile ? "chosen" : ""}
              onClick={() => edit(true)}
            >
              <UserRound />
              Profile
            </button>
            <div className="bottom">
              <div className="row">
                <i>{u.name[0].toUpperCase()}</i>
                <b>{u.name}</b>
              </div>
              <button
                onClick={() =>
                  run(async () => {
                    await api("logout", {});
                    location.replace("/");
                  })
                }
              >
                <LogOut />
                Sign out
              </button>
            </div>
          </aside>
          <main className="content">
            {profile ? (
              <>
                <small>ACCOUNT</small>
                <h1>Profile</h1>
                <section>
                  <h3>{u.email}</h3>
                  <p>
                    Member since {date(u.joined)}{" "}
                    {u.google ? "· Google linked" : ""}
                  </p>
                  <form
                    onChange={() => success(false)}
                    onSubmit={(ev) => {
                      ev.preventDefault();
                      const data = Object.fromEntries(
                        new FormData(ev.currentTarget),
                      );
                      run(async () => {
                        await api("profile", data, "PATCH");
                        await init();
                        success(true);
                      });
                    }}
                  >
                    <label>
                      Display name
                      <input
                        required
                        maxLength="80"
                        defaultValue={u.name}
                        name="name"
                      />
                    </label>
                    <label>
                      About me
                      <textarea
                        maxLength="300"
                        defaultValue={u.bio}
                        name="bio"
                      />
                    </label>
                    <button className="primary">
                      {saved ? "Saved" : "Save profile"}
                    </button>
                  </form>
                </section>
                {u.local && (
                  <section>
                    <h3>Change password</h3>
                    <form
                      onSubmit={(ev) => {
                        ev.preventDefault();
                        const data = Object.fromEntries(
                          new FormData(ev.currentTarget),
                        );
                        run(async () => {
                          await api("password", data);
                          location.reload();
                        });
                      }}
                    >
                      <label>
                        Current password
                        <input name="current" type="password" required />
                      </label>
                      <label>
                        New password
                        <input
                          name="new"
                          type="password"
                          minLength="12"
                          required
                        />
                      </label>
                      <button>Update and sign out</button>
                    </form>
                  </section>
                )}
              </>
            ) : d ? (
              <Dataset key={d.id} {...{ info, d, open, run }} back={home} />
            ) : (
              <Library
                items={list}
                {...{ open, run, refresh }}
                upload={() => upload(true)}
              />
            )}
          </main>
          {modal && <Upload {...{ run, open }} close={() => upload(false)} />}
        </div>
      )}
      {busy && (
        <div className="mask busy">
          <div role="status">
            <LoaderCircle />
            Working…
          </div>
        </div>
      )}
      {error && (
        <button role="alert" className="error" onClick={() => alert("")}>
          <TriangleAlert />
          {error}
          <X />
        </button>
      )}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
