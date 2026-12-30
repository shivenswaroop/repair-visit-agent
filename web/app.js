const $ = (id) => document.getElementById(id);

async function api(path, options) {
  const res = await fetch(path, options);
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

function renderDashboard(data) {
  $("stats").innerHTML = [
    ["Visits", data.visits.length],
    ["Technicians", data.technicians.length],
    ["Waiting", data.waiting_list.length],
    ["Human cases", (data.human_cases || []).length],
  ]
    .map(([label, value]) => `<div class="stat"><span>${label}</span><b>${value}</b></div>`)
    .join("");

  $("techBoard").innerHTML = data.technicians
    .map((tech) => {
      const visits = data.visits.filter((v) => v.technician_id === tech.id);
      const slots = visits
        .map(
          (v) =>
            `<div class="slot"><span>${v.slot}</span><span>${v.customer_name} · ${v.confirmation_status}</span></div>`
        )
        .join("");
      return `<article class="card"><h3>${tech.name}</h3><p>${tech.skills.join(", ")}</p>${slots}</article>`;
    })
    .join("");

  $("waitlist").innerHTML = data.waiting_list
    .map((w) => `<span class="chip">${w.customer_name} · ${w.appliance} · ${w.preferred_slot || "any"}</span>`)
    .join("");

  $("visitSelect").innerHTML = data.visits
    .map((v) => `<option value="${v.id}">${v.id} · ${v.customer_name} · ${v.slot}</option>`)
    .join("");

  $("scheduleBody").innerHTML = (data.schedule || [])
    .map(
      (row) =>
        `<tr><td>${row.technician}</td><td>${row.slot}</td><td>${row.customer}</td><td>${row.appliance}</td><td>${row.confirmation_status}</td><td>${row.reason}</td></tr>`
    )
    .join("") || `<tr><td colspan="6">Run the test cases to build tomorrow’s schedule.</td></tr>`;

  $("humanQueue").innerHTML = (data.human_cases || [])
    .map(
      (row) =>
        `<article class="human-item"><b>${row.customer_name || row.customer_id || "Case"}</b><div>${row.reason}</div></article>`
    )
    .join("") || "<p>No human handoffs yet.</p>";
}

async function refresh() {
  renderDashboard(await api("/api/dashboard"));
}

$("resetBtn").onclick = async () => {
  await api("/api/reset", { method: "POST" });
  $("simOut").textContent = "Mock day reset.";
  await refresh();
};

$("runTestsBtn").onclick = async () => {
  $("runTestsBtn").disabled = true;
  $("runTestsBtn").textContent = "Running…";
  try {
    const payload = await api("/api/run-tests", { method: "POST" });
    $("testResults").innerHTML = payload.results
      .map(
        (row) => `
        <article class="card ${row.passed ? "pass" : "fail"}">
          <h3>Case ${row.id}: ${row.title}</h3>
          <p>${row.passed ? "Passed" : "Needs review"} · outcome ${row.call_outcome} · human ${row.needs_human}</p>
          <p>${row.human_reason || row.agent_message || ""}</p>
        </article>`
      )
      .join("");
    await refresh();
  } finally {
    $("runTestsBtn").disabled = false;
    $("runTestsBtn").textContent = "Run 8 test cases";
  }
};

$("simForm").onsubmit = async (event) => {
  event.preventDefault();
  const turns = [{ type: $("turnType").value, value: $("turnValue").value }];
  if ($("followValue").value.trim()) {
    turns.push({ type: "speech", value: $("followValue").value.trim() });
  }
  const state = await api("/api/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ visit_id: $("visitSelect").value, turns }),
  });
  $("simOut").textContent = (state.transcript || [])
    .map((turn) => `${turn.role}: ${turn.text}`)
    .join("\n");
  await refresh();
};

refresh().catch((err) => {
  $("simOut").textContent = String(err);
});
