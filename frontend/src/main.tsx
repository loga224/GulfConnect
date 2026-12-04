import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  ArrowRightLeft,
  Building2,
  ClipboardCheck,
  FileCode2,
  FileUp,
  Fingerprint,
  HeartPulse,
  LayoutDashboard,
  Menu,
  Moon,
  ScrollText,
  Settings,
  ShieldCheck,
  Sun,
  Users,
  Workflow,
} from "lucide-react";
import "./style.css";

type Row = Record<string, any>;
type User = { username: string; role: string; facility: string | null };
type Field = {
  key: string;
  label: string;
  options?: string[];
  optional?: boolean;
  type?: string;
};
const profiles = ["nabidh", "malaffi", "riayati"];
const categories = [
  "Encounter",
  "Observation",
  "DiagnosticReport",
  "Condition",
  "AllergyIntolerance",
  "MedicationRequest",
  "Procedure",
  "ServiceRequest",
];
const navigation = [
  {
    name: "Overview",
    icon: LayoutDashboard,
    path: "dashboard",
    roles: "admin engineer auditor",
  },
  {
    name: "Healthcare facilities",
    icon: Building2,
    path: "facilities",
    roles: "admin engineer clinician auditor",
  },
  {
    name: "Patient identity",
    icon: Fingerprint,
    path: "patients",
    roles: "admin engineer",
  },
  {
    name: "Clinical records",
    icon: HeartPulse,
    path: "patients",
    roles: "clinician",
  },
  { name: "Data submission", icon: FileUp, path: "", roles: "engineer" },
  {
    name: "Data quality",
    icon: ClipboardCheck,
    path: "submissions",
    roles: "admin engineer auditor",
  },
  {
    name: "Regional profiles",
    icon: Workflow,
    path: "profiles",
    roles: "admin engineer auditor",
  },
  {
    name: "Exchange monitor",
    icon: ArrowRightLeft,
    path: "deliveries",
    roles: "admin engineer auditor",
  },
  {
    name: "Exchange routing",
    icon: Workflow,
    path: "routes",
    roles: "admin engineer auditor",
  },
  {
    name: "Consent management",
    icon: ShieldCheck,
    path: "consents",
    roles: "admin auditor",
  },
  { name: "Users and roles", icon: Users, path: "accounts", roles: "admin" },
  {
    name: "Audit logs",
    icon: ScrollText,
    path: "audit",
    roles: "admin auditor",
  },
  {
    name: "System health",
    icon: Settings,
    path: "health",
    roles: "admin engineer clinician auditor facility",
  },
];
const field = (
  key: string,
  label: string,
  options?: string[],
  optional = false,
  type?: string,
): Field => ({ key, label, options, optional, type });
const fieldName = (key: string) =>
  key.replaceAll("_", " ").replace(/^./, (char) => char.toUpperCase());

function Json({ data }: { data: unknown }) {
  const content =
    typeof data === "string" ? data : JSON.stringify(data, null, 2);
  const tokens = (content ?? "").split(
    /("(?:\\.|[^"\\])*"|-?\b\d+(?:\.\d+)?(?:e[+-]?\d+)?\b|\b(?:true|false|null)\b)/gi,
  );
  return (
    <pre>
      {tokens.map((token, i) => (
        <span
          key={i}
          className={
            i % 2
              ? token.startsWith('"')
                ? "json-string"
                : "json-value"
              : undefined
          }
        >
          {token}
        </span>
      ))}
    </pre>
  );
}
function Table({
  data,
  columns,
  actions,
}: {
  data: Row[];
  columns: string[];
  actions?: (r: Row) => ReactNode;
}) {
  if (!data.length) return <p className="empty">No entries to display.</p>;
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c}>{fieldName(c)}</th>
            ))}
            {actions && <th>Actions</th>}
          </tr>
        </thead>
        <tbody>
          {data.map((row, i) => (
            <tr key={i}>
              {columns.map((c) => (
                <td key={c} className={c === "id" ? "identifier" : ""}>
                  {c === "status" || c === "outcome" || c === "state" ? (
                    <span className={"status " + row[c]}>{row[c]}</span>
                  ) : Array.isArray(row[c]) ? (
                    row[c].join(", ")
                  ) : (
                    String(row[c] ?? "—")
                  )}
                </td>
              ))}
              {actions && <td className="actions">{actions(row)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function Action({
  title,
  fields,
  submit,
  defaults = {},
}: {
  title: string;
  fields: Field[];
  submit: (data: Row) => Promise<void>;
  defaults?: Row;
}) {
  const [busy, setBusy] = useState(false);
  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const entries = Object.fromEntries(new FormData(event.currentTarget));
    const body: Row = {};
    for (const f of fields) {
      const value = String(entries[f.key] ?? "").trim();
      if (!value && f.optional) continue;
      body[f.key] =
        f.type === "number"
          ? Number(value)
          : f.type === "datetime-local"
            ? new Date(value).toISOString()
            : value;
    }
    setBusy(true);
    try {
      await submit(body);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="action-form" onSubmit={send}>
      <h3>{title}</h3>
      <div className="fields">
        {fields.map((f) => (
          <label key={f.key}>
            {f.label}
            {f.options ? (
              <select
                name={f.key}
                defaultValue={defaults[f.key] ?? ""}
                required={!f.optional}
              >
                <option value="">Select</option>
                {f.options.map((o) => (
                  <option key={o}>{o}</option>
                ))}
              </select>
            ) : (
              <input
                name={f.key}
                defaultValue={defaults[f.key]}
                required={!f.optional}
                type={f.type ?? "text"}
                step={f.type === "number" ? "any" : undefined}
              />
            )}
          </label>
        ))}
      </div>
      <button className="primary" disabled={busy}>
        {busy ? "Working…" : title}
      </button>
    </form>
  );
}
function App() {
  const [token, setToken] = useState("");
  const [user, setUser] = useState<User | null>(null);
  const [page, setPage] = useState("Overview");
  const [result, setResult] = useState<{ page: string; value: any } | null>(
    null,
  );
  const data = result?.page === page ? result.value : null;
  const requestIndex = useRef(0);
  const patientRequest = useRef(0);
  const [details, setDetails] = useState<any>(null);
  const [selected, setSelected] = useState<Row | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("");
  const [outcome, setOutcome] = useState("");
  const [bundle, setBundle] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [candidates, setCandidates] = useState<Row[]>([]);
  const [loading, setLoading] = useState(false);
  const [menu, setMenu] = useState(true);
  const [theme, setTheme] = useState(
    localStorage.getItem("gulfconnect-theme") ?? "light",
  );
  const active = navigation.find((item) => item.name === page);
  const admin = user?.role === "admin";
  useEffect(() => setBundle(""), [token]);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("gulfconnect-theme", theme);
  }, [theme]);

  async function api(
    path: string,
    method = "GET",
    body?: unknown,
    raw = false,
  ) {
    const response = await fetch("/api/" + path, {
      method,
      headers: {
        ...(token ? { Authorization: "Bearer " + token } : {}),
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
      },
      body:
        body === undefined
          ? undefined
          : raw
            ? String(body)
            : JSON.stringify(body),
    });
    const result = await response.json();
    if (!response.ok) {
      if (response.status === 401 && token) {
        setToken("");
        setUser(null);
      }
      throw Error(
        typeof result.detail === "string"
          ? result.detail
          : JSON.stringify(result.detail ?? result),
      );
    }
    return result;
  }
  async function refresh(query = filter, status = outcome) {
    if (!active?.path || !token) return;
    const request = ++requestIndex.current;
    setLoading(true);
    try {
      const params = new URLSearchParams({ q: query, outcome: status });
      const value = await api(active.path + "?" + params);
      if (request === requestIndex.current) setResult({ page, value });
    } catch (e) {
      if (request === requestIndex.current) setError(String(e));
    } finally {
      if (request === requestIndex.current) setLoading(false);
    }
  }
  useEffect(() => {
    requestIndex.current++;
    patientRequest.current++;
    setLoading(false);
    setResult(null);
    setSelected(null);
    setDetails(null);
    setCandidates([]);
    setError("");
    setMessage("");
    setFilter("");
    setOutcome("");
    void refresh("", "");
  }, [page, token]);
  function go(name: string) {
    if (name !== page) {
      requestIndex.current++;
      patientRequest.current++;
      setResult(null);
      setDetails(null);
      setSelected(null);
    }
    setPage(name);
    if (innerWidth < 760) setMenu(false);
  }
  async function act(fn: () => Promise<unknown>, notify = "Saved") {
    setError("");
    setMessage("");
    try {
      const result = await fn();
      if (
        typeof result === "object" &&
        result !== null &&
        "status" in result &&
        result.status === "denied"
      ) {
        setError("Current consent or routing policy denied the delivery.");
      } else if (
        typeof result === "object" &&
        result !== null &&
        "status" in result &&
        result.status === "failed"
      ) {
        setError("Delivery remains failed. Review the exchange record.");
      } else if (
        typeof result === "object" &&
        result !== null &&
        "status" in result &&
        result.status === "delivered"
      ) {
        setMessage("Delivery is already confirmed by its saved receipt.");
      } else {
        setMessage(notify);
      }
      await refresh();
      return result;
    } catch (e) {
      setError(String(e));
    }
  }
  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const result = await api(
        "login",
        "POST",
        Object.fromEntries(new FormData(event.currentTarget)),
      );
      setUser(result.account);
      setPage(
        result.account.role === "clinician"
          ? "Clinical records"
          : result.account.role === "facility"
            ? "System health"
            : "Overview",
      );
      setToken(result.token);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }
  async function openPatient(row: Row) {
    const request = ++patientRequest.current;
    setSelected(row);
    setDetails(null);
    setError("");
    try {
      const result = await api(
        "patients/" +
          row.id +
          (page === "Clinical records" ? "/records" : "/identity"),
      );
      if (request === patientRequest.current) setDetails(result);
    } catch (e) {
      if (request === patientRequest.current) setError(String(e));
    }
  }
  function downloadJson(content: string, filename: string) {
    const url = URL.createObjectURL(
      new Blob([content], { type: "application/json" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function statusFilter(statuses: string[]) {
    return (
      <div className="search">
        <label>
          Status filter
          <select
            value={outcome}
            onChange={(e) => {
              setOutcome(e.target.value);
              void refresh(filter, e.target.value);
            }}
          >
            <option value="">All statuses</option>
            {statuses.map((status) => (
              <option key={status}>{status}</option>
            ))}
          </select>
        </label>
      </div>
    );
  }
  const themeButton = (
    <button
      className="icon"
      aria-label="Toggle theme"
      onClick={() => setTheme(theme === "light" ? "dark" : "light")}
    >
      {theme === "light" ? <Moon size={19} /> : <Sun size={19} />}
    </button>
  );
  const brand = (
    <div className="brand">
      <span>
        <Activity size={25} />
      </span>
      <div>
        GulfConnect<small>HEALTH INFORMATION EXCHANGE</small>
      </div>
    </div>
  );
  if (!user)
    return (
      <div className="login-layout">
        <aside className="login-aside">
          {brand}
          <div>
            <p className="eyebrow">INTEROPERABILITY WORKSPACE</p>
            <h1>Connecting healthcare systems.</h1>
            <p>Enabling secure clinical data exchange.</p>
          </div>
          <div className="login-footer">
            <ShieldCheck size={18} /> Synthetic demonstration environment
          </div>
        </aside>
        <main className="login-main">
          <div className="theme">{themeButton}</div>
          <form className="login-form" onSubmit={signIn}>
            <p className="eyebrow">EXCHANGE CONSOLE</p>
            <h1>Sign in</h1>
            <p>Enter the credentials generated by the local demo setup.</p>
            <label>
              Username
              <input name="username" required autoComplete="username" />
            </label>
            <label>
              Password
              <input
                name="password"
                type="password"
                required
                autoComplete="current-password"
              />
            </label>
            {error && (
              <p className="notice error" role="alert">
                {error}
              </p>
            )}
            <button className="primary" disabled={loading}>
              {loading ? "Signing in…" : "Sign in"}
            </button>
          </form>
        </main>
      </div>
    );
  return (
    <div className={"shell " + (menu ? "" : "nav-closed")}>
      {menu && (
        <aside className="sidebar">
          {brand}
          <p className="nav-label">WORKSPACE</p>
          <nav aria-label="Workspace">
            {navigation
              .filter((n) => n.roles.split(" ").includes(user.role))
              .map((n) => (
                <button
                  key={n.name}
                  className={page === n.name ? "active" : ""}
                  onClick={() => go(n.name)}
                >
                  <n.icon size={17} />
                  {n.name}
                </button>
              ))}
          </nav>
          <div className="sidebar-footer">
            <ShieldCheck size={16} /> Synthetic data only
          </div>
        </aside>
      )}
      <div className="work">
        <header>
          <button
            className="icon"
            aria-label="Toggle navigation"
            aria-expanded={menu}
            onClick={() => setMenu(!menu)}
          >
            <Menu size={21} />
          </button>
          <span className="header-title">Exchange workspace</span>
          <div className="header-actions">
            {themeButton}
            <div className="account">
              <strong>{user.username}</strong>
              <small>
                {user.role}
                {user.facility ? " · " + user.facility : ""}
              </small>
            </div>
            <button
              onClick={async () => {
                try {
                  await api("logout", "POST", {});
                  setError("");
                  setUser(null);
                  setToken("");
                } catch (e) {
                  setError(String(e));
                }
              }}
            >
              Sign out
            </button>
          </div>
        </header>
        <main className="workspace">
          <div className="page-heading">
            <div>
              <p className="eyebrow">GULFCONNECT CONSOLE</p>
              <h1>{page === "Overview" ? "Exchange overview" : page}</h1>
            </div>
            {active?.path && (
              <button onClick={() => void refresh()}>Refresh</button>
            )}
          </div>
          {error && (
            <p className="notice error" role="alert">
              {error}
            </p>
          )}
          {message && (
            <p className="notice" role="status">
              {message}
            </p>
          )}
          {loading && <p role="status">Loading…</p>}
          {page === "Overview" && data?.counts && (
            <>
              <div className="hero">
                <div>
                  <p className="eyebrow">SYNTHETIC EXCHANGE</p>
                  <h2>Clinical exchange activity</h2>
                  <p>
                    Monitor facility connections, access decisions and regional
                    delivery.
                  </p>
                </div>
                <Activity size={48} />
              </div>
              <div className="metrics">
                {Object.entries(data.counts).map(([label, count]) => {
                  const destination =
                    label.includes("facilit") || label === "Facilities"
                      ? "Healthcare facilities"
                      : label === "Submissions" || label === "Rejected"
                        ? "Data quality"
                        : ["Delivered", "Failed", "Pending"].includes(label)
                          ? "Exchange monitor"
                          : admin && label === "Patients"
                            ? "Patient identity"
                            : null;
                  return destination ? (
                    <button
                      className="metric"
                      key={label}
                      onClick={() => go(destination)}
                    >
                      <span>{label}</span>
                      <strong>{String(count)}</strong>
                    </button>
                  ) : (
                    <div className="metric" key={label}>
                      <span>{label}</span>
                      <strong>{String(count)}</strong>
                    </div>
                  );
                })}
              </div>
              <div className="grid">
                <section>
                  <h2>Exchange volume</h2>
                  {profiles.map((p) => {
                    const count =
                      data.volume.find((v: Row) => v.profile === p)?.count ?? 0;
                    return (
                      <div className="bar" key={p}>
                        <span>{p.toUpperCase()}</span>
                        <meter
                          min={0}
                          max={Math.max(
                            1,
                            ...data.volume.map((v: Row) => v.count),
                          )}
                          value={count}
                        />
                        <strong>{count}</strong>
                      </div>
                    );
                  })}
                </section>
                <section>
                  <h2>Processing and consent</h2>
                  <p>
                    <strong>
                      {data.latency === null
                        ? "—"
                        : data.latency.toFixed(1) + " ms"}
                    </strong>{" "}
                    average submission processing time
                  </p>
                  <Table data={data.consent} columns={["state", "count"]} />
                </section>
              </div>
              <section>
                <h2>Recent deliveries</h2>
                <Table
                  data={data.recent}
                  columns={["profile", "status", "created"]}
                />
              </section>
            </>
          )}
          {page === "Healthcare facilities" && data && (
            <section>
              <h2>Facility registry</h2>
              <Table
                data={data.map((r: Row) => ({
                  ...r,
                  connection: r.connected
                    ? "Receipt in last 24h"
                    : "No recent receipt",
                  availability: r.enabled ? "Enabled" : "Disabled",
                }))}
                columns={[
                  "name",
                  "emirate",
                  "kind",
                  "organization",
                  "profile",
                  "availability",
                  "connection",
                  "created",
                ]}
                actions={
                  admin
                    ? (r) => (
                        <>
                          <button
                            onClick={() =>
                              void act(() =>
                                api("facilities/" + r.id, "PUT", {
                                  enabled: !r.enabled,
                                  route_enabled: !!r.route_enabled,
                                  profile: r.profile,
                                }),
                              )
                            }
                          >
                            {r.enabled ? "Disable" : "Enable"}
                          </button>
                          <button
                            onClick={() =>
                              void act(() =>
                                api(
                                  "facilities/" +
                                    r.id +
                                    "/shared-identity/" +
                                    !r.shared_identity_trusted,
                                  "PUT",
                                  {},
                                ),
                              )
                            }
                          >
                            {r.shared_identity_trusted
                              ? "Remove shared ID trust"
                              : "Trust synthetic shared IDs"}
                          </button>
                          <button onClick={() => setSelected(r)}>
                            Configure
                          </button>
                        </>
                      )
                    : undefined
                }
              />
              {admin && selected && (
                <Action
                  title="Save facility settings"
                  key={selected.id}
                  defaults={{
                    ...selected,
                    route_enabled: selected.route_enabled ? "true" : "false",
                  }}
                  fields={[
                    field("profile", "Profile", profiles),
                    field("route_enabled", "Outbound routing", [
                      "true",
                      "false",
                    ]),
                  ]}
                  submit={async (b) => {
                    await act(() =>
                      api("facilities/" + selected.id, "PUT", {
                        ...b,
                        enabled: !!data.find((r: Row) => r.id === selected.id)
                          ?.enabled,
                        route_enabled: b.route_enabled === "true",
                      }),
                    );
                  }}
                />
              )}
              {admin && (
                <Action
                  title="Register facility"
                  fields={[
                    field("id", "Facility ID"),
                    field("name", "Facility name"),
                    field("emirate", "Emirate"),
                    field("kind", "Facility type"),
                    field("organization", "Organization identifier"),
                    field("profile", "Profile", profiles),
                  ]}
                  submit={async (b) => {
                    await act(() => api("facilities", "POST", b));
                  }}
                />
              )}
            </section>
          )}
          {(page === "Patient identity" || page === "Clinical records") && (
            <section>
              <h2>Patient search</h2>
              <form
                className="search"
                onSubmit={(e) => {
                  e.preventDefault();
                  void refresh();
                }}
              >
                <label>
                  Patient name or identifier
                  <input
                    value={filter}
                    onChange={(e) => setFilter(e.target.value)}
                  />
                </label>
                <button>Search</button>
              </form>
              {data && (
                <Table
                  data={data}
                  columns={
                    page === "Patient identity"
                      ? ["name", "birth", "id", "linked_to"]
                      : ["name", "birth"]
                  }
                  actions={(r) => (
                    <button onClick={() => void openPatient(r)}>
                      {page === "Clinical records"
                        ? "Open timeline"
                        : "View identity"}
                    </button>
                  )}
                />
              )}
              {selected && details && (
                <div className="patient-details">
                  <h3>
                    {selected.name} ·{" "}
                    {page === "Clinical records"
                      ? "Longitudinal timeline"
                      : "Source identifiers"}
                  </h3>
                  {page === "Patient identity" ? (
                    <Table
                      data={details}
                      columns={["facility", "system", "value", "patient"]}
                    />
                  ) : details.length ? (
                    <ol className="timeline">
                      {details.map((r: Row) => (
                        <li
                          key={r.facility + r.type + r.id}
                          data-testid={`record-${r.facility}-${r.type}-${r.id}`}
                        >
                          <div>
                            <strong>{r.type}</strong>
                            {r.summary && <span> · {r.summary}</span>}
                            <p>
                              {r.source_name} · {r.event ?? r.received + " UTC"}
                            </p>
                            <details>
                              <summary>FHIR resource</summary>
                              <Json data={r.payload_json} />
                              <button
                                type="button"
                                onClick={() =>
                                  downloadJson(
                                    r.payload_json,
                                    r.type + "-" + r.id + ".json",
                                  )
                                }
                              >
                                Download FHIR JSON
                              </button>
                              <button
                                type="button"
                                onClick={() =>
                                  void act(
                                    () =>
                                      navigator.clipboard.writeText(
                                        r.payload_json,
                                      ),
                                    "FHIR JSON copied",
                                  )
                                }
                              >
                                Copy FHIR JSON
                              </button>
                            </details>
                          </div>
                        </li>
                      ))}
                    </ol>
                  ) : (
                    <p>No authorized records are available.</p>
                  )}
                </div>
              )}
              {admin && page === "Patient identity" && (
                <>
                  <button
                    onClick={() =>
                      void act(
                        async () =>
                          setCandidates(await api("identity-candidates")),
                        "Candidate search completed",
                      )
                    }
                  >
                    Find identity candidates
                  </button>
                  {candidates.length > 0 && (
                    <Table
                      data={candidates}
                      columns={[
                        "name",
                        "source",
                        "target",
                        "source_facility",
                        "target_facility",
                      ]}
                    />
                  )}
                  <Action
                    title="Approve identity link"
                    fields={[
                      field("source", "Source patient ID"),
                      field("target", "Target patient ID"),
                      field("reason", "Review rationale"),
                    ]}
                    submit={async (b) => {
                      await act(() => api("identity-links", "POST", b));
                    }}
                  />
                </>
              )}
            </section>
          )}
          {page === "Data submission" && (
            <section>
              <h2>Submit FHIR Bundle</h2>
              <p>
                Submissions use your authenticated facility. Upload a JSON file
                or paste the Bundle below.
              </p>
              <button
                onClick={() =>
                  void act(
                    async () =>
                      setBundle(
                        JSON.stringify(await api("demo-bundle"), null, 2),
                      ),
                    "Synthetic Bundle generated",
                  )
                }
              >
                Generate synthetic Bundle
              </button>
              <label>
                Bundle file
                <input
                  type="file"
                  accept=".json,application/json"
                  onChange={async (e) => {
                    const file = e.target.files?.[0];
                    if (file) {
                      if (file.size > 1048576) {
                        setError("File exceeds 1 MiB");
                        return;
                      }
                      setBundle(await file.text());
                    }
                  }}
                />
              </label>
              <form
                className="action-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  setSubmitting(true);
                  void act(async () => {
                    const result = await api(
                      "submissions",
                      "POST",
                      bundle,
                      true,
                    );
                    setDetails(result);
                  }, "Submission processed").finally(() =>
                    setSubmitting(false),
                  );
                }}
              >
                <label>
                  Bundle JSON
                  <textarea
                    required
                    value={bundle}
                    onChange={(e) => setBundle(e.target.value)}
                    rows={14}
                    spellCheck={false}
                  />
                </label>
                <button className="primary" disabled={submitting}>
                  {submitting ? "Validating Bundle…" : "Submit Bundle"}
                </button>
              </form>
              {details && <Json data={details} />}
            </section>
          )}
          {page === "Data quality" && data && (
            <section>
              <h2>Submission results</h2>
              {statusFilter(["accepted", "rejected"])}
              <Table
                data={data}
                columns={["id", "facility", "status", "detail", "created"]}
              />
            </section>
          )}
          {page === "Regional profiles" && data && (
            <div className="grid">
              {data.map((r: Row) => (
                <section key={r.id}>
                  <p className="eyebrow">UNOFFICIAL DEMONSTRATION SIMULATOR</p>
                  <h2>{r.id.toUpperCase()}-inspired profile</h2>
                  <p>{r.rule}</p>
                  <p>{r.resources.join(", ")}</p>
                  <code>{r.endpoint}</code>
                  <p>
                    Mode {r.mode} · Timeout {r.timeout}s
                  </p>
                  {admin && (
                    <Action
                      title="Update simulator"
                      defaults={{ ...r, resources: r.resources.join(", ") }}
                      fields={[
                        field("mode", "Failure mode", [
                          "healthy",
                          "unavailable",
                          "rate_limited",
                          "timeout",
                        ]),
                        field(
                          "timeout",
                          "Timeout in seconds",
                          undefined,
                          false,
                          "number",
                        ),
                        field(
                          "resources",
                          "Allowed resource types (comma-separated)",
                        ),
                      ]}
                      submit={async (b) => {
                        await act(() =>
                          api("profiles/" + r.id, "PUT", {
                            ...b,
                            resources: b.resources
                              .split(",")
                              .map((item: string) => item.trim())
                              .filter(Boolean),
                          }),
                        );
                      }}
                    />
                  )}
                </section>
              ))}
            </div>
          )}
          {page === "Exchange routing" && (
            <section>
              <h2>Facility routing policies</h2>
              {data && (
                <Table
                  data={data.map((r: Row) => ({
                    ...r,
                    enabled: r.enabled ? "Allowed" : "Disabled",
                  }))}
                  columns={["source", "recipient", "enabled"]}
                />
              )}
              {admin && (
                <Action
                  title="Save routing policy"
                  fields={[
                    field("source", "Source facility ID"),
                    field("recipient", "Recipient facility ID"),
                    field("enabled", "Allow destination", ["true", "false"]),
                  ]}
                  submit={async (b) => {
                    await act(() =>
                      api("routes", "PUT", {
                        ...b,
                        enabled: b.enabled === "true",
                      }),
                    );
                  }}
                />
              )}
            </section>
          )}
          {page === "Exchange monitor" && (
            <section>
              <h2>Delivery queue</h2>
              {statusFilter([
                "pending",
                "sending",
                "failed",
                "denied",
                "delivered",
              ])}
              {user.role === "engineer" && (
                <Action
                  title="Queue delivery"
                  fields={[
                    field("recipient", "Recipient facility ID"),
                    field("type", "Resource type", categories),
                    field("resource", "Source resource ID"),
                  ]}
                  submit={async (b) => {
                    await act(
                      () => api("deliveries", "POST", b),
                      "Delivery queued",
                    );
                  }}
                />
              )}
              {data && (
                <Table
                  data={data}
                  columns={[
                    "source",
                    "recipient",
                    "profile",
                    "type",
                    "resource",
                    "status",
                    "attempts",
                    "detail",
                  ]}
                  actions={(r) => (
                    <>
                      {r.receipt && (
                        <button
                          onClick={() => setDetails(JSON.parse(r.receipt))}
                        >
                          Receipt
                        </button>
                      )}
                      {(admin || user.facility === r.source) &&
                        user.role !== "auditor" &&
                        ["failed", "denied"].includes(r.status) &&
                        r.attempts < 3 && (
                          <button
                            onClick={() =>
                              void act(
                                () =>
                                  api(
                                    "deliveries/" + r.id + "/retry",
                                    "POST",
                                    {},
                                  ),
                                "Retry queued",
                              )
                            }
                          >
                            Retry
                          </button>
                        )}
                    </>
                  )}
                />
              )}
              {details && <Json data={details} />}
            </section>
          )}
          {page === "Consent management" && (
            <section>
              <h2>Consent history</h2>
              {admin && (
                <Action
                  title="Save consent decision"
                  fields={[
                    field("patient", "Patient ID"),
                    field("source", "Source facility ID"),
                    field("recipient", "Recipient facility ID"),
                    field("category", "Resource category", [
                      "*",
                      ...categories,
                      "Patient",
                    ]),
                    field("state", "Consent state", [
                      "permitted",
                      "denied",
                      "restricted",
                      "expired",
                      "revoked",
                    ]),
                    field(
                      "starts",
                      "Valid from",
                      undefined,
                      true,
                      "datetime-local",
                    ),
                    field(
                      "ends",
                      "Valid until",
                      undefined,
                      true,
                      "datetime-local",
                    ),
                  ]}
                  submit={async (b) => {
                    await act(() => api("consents", "POST", b));
                  }}
                />
              )}
              {data && (
                <Table
                  data={data}
                  columns={[
                    "version",
                    "patient",
                    "source",
                    "recipient",
                    "category",
                    "purpose",
                    "state",
                    "starts",
                    "ends",
                    "created",
                  ]}
                />
              )}
            </section>
          )}
          {page === "Users and roles" && (
            <section>
              <h2>Accounts</h2>
              {data && (
                <Table
                  data={data}
                  columns={["username", "role", "facility", "enabled"]}
                  actions={(r) =>
                    r.username !== user.username && (
                      <button onClick={() => setSelected(r)}>
                        Edit permissions
                      </button>
                    )
                  }
                />
              )}
              {selected && (
                <Action
                  title="Save permissions"
                  key={selected.username}
                  defaults={{
                    ...selected,
                    enabled: selected.enabled ? "true" : "false",
                  }}
                  fields={[
                    field("role", "New role", [
                      "admin",
                      "engineer",
                      "clinician",
                      "auditor",
                      "facility",
                    ]),
                    field("facility", "New facility ID", undefined, true),
                    field("enabled", "Account enabled", ["true", "false"]),
                  ]}
                  submit={async (b) => {
                    await act(() =>
                      api("accounts/" + selected.username, "PUT", {
                        ...b,
                        username: selected.username,
                        enabled: b.enabled === "true",
                      }),
                    );
                  }}
                />
              )}
              <Action
                title="Generate account"
                fields={[
                  field("username", "Username"),
                  field("role", "Role", [
                    "admin",
                    "engineer",
                    "clinician",
                    "auditor",
                    "facility",
                  ]),
                  field("facility", "Facility ID", undefined, true),
                ]}
                submit={async (b) => {
                  const credentials = await act(
                    () => api("accounts", "POST", b),
                    "Account created. Copy the generated credentials.",
                  );
                  setDetails(credentials);
                }}
              />
              {details && <Json data={details} />}
            </section>
          )}
          {page === "Audit logs" && (
            <section>
              <h2>Audit events</h2>
              <form
                className="search"
                onSubmit={(e) => {
                  e.preventDefault();
                  void refresh();
                }}
              >
                <label>
                  Search events
                  <input
                    value={filter}
                    onChange={(e) => setFilter(e.target.value)}
                  />
                </label>
                <label>
                  Outcome
                  <select
                    value={outcome}
                    onChange={(e) => setOutcome(e.target.value)}
                  >
                    <option value="">All</option>
                    {[
                      "accepted",
                      "denied",
                      "rejected",
                      "delivered",
                      "failed",
                      "duplicate",
                    ].map((v) => (
                      <option key={v}>{v}</option>
                    ))}
                  </select>
                </label>
                <button>Apply filters</button>
                {data && (
                  <button
                    type="button"
                    onClick={() =>
                      downloadJson(
                        JSON.stringify(data, null, 2),
                        "gulfconnect-audit.json",
                      )
                    }
                  >
                    Export JSON
                  </button>
                )}
              </form>
              {data && (
                <Table
                  data={data}
                  columns={[
                    "stamp",
                    "actor",
                    "facility",
                    "action",
                    "outcome",
                    "target",
                    "reason",
                    "policy",
                    "correlation",
                  ]}
                />
              )}
            </section>
          )}
          {page === "System health" && data && (
            <div className="grid">
              <section>
                <h2>Gateway status</h2>
                <Json data={data} />
              </section>
              <section>
                <h2>Documentation and help</h2>
                <p>
                  Use the local API reference to inspect the available exchange
                  operations and request schemas.
                </p>
                <a href="/docs" target="_blank" rel="noreferrer">
                  <FileCode2 size={18} /> OpenAPI reference
                </a>
              </section>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
