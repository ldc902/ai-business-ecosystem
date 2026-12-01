(function () {
  "use strict";

  const state = { apiKey: "", ownerAdminKey: "", runtime: null, connected: false };
  const elements = {
    connectionDot: document.getElementById("connection-dot"),
    connectionLabel: document.getElementById("connection-label"),
    connectionMessage: document.getElementById("connection-message"),
    connectForm: document.getElementById("connect-form"),
    apiKey: document.getElementById("api-key"),
    disconnect: document.getElementById("disconnect-button"),
    ownerConnectForm: document.getElementById("owner-connect-form"),
    ownerAdminKey: document.getElementById("owner-admin-key"),
    ownerLock: document.getElementById("owner-lock-button"),
    ownerConnectionMessage: document.getElementById("owner-connection-message"),
    ownerGoalsRefresh: document.getElementById("owner-goals-refresh"),
    ownerGoalList: document.getElementById("owner-goal-list"),
    commandForm: document.getElementById("command-form"),
    commandInput: document.getElementById("command-input"),
    providerConsent: document.getElementById("provider-consent"),
    send: document.getElementById("send-button"),
    transcript: document.getElementById("transcript"),
    runtimeMode: document.getElementById("runtime-mode"),
    workerState: document.getElementById("worker-state"),
    workerValue: document.getElementById("worker-value"),
    autonomyValue: document.getElementById("autonomy-value"),
    autonomyCycleValue: document.getElementById("autonomy-cycle-value"),
    heartbeatValue: document.getElementById("heartbeat-value"),
    schedulerValue: document.getElementById("scheduler-value"),
    completedValue: document.getElementById("completed-value"),
    scheduledValue: document.getElementById("scheduled-value"),
    errorsValue: document.getElementById("errors-value"),
    workerBackoffValue: document.getElementById("worker-backoff-value"),
    schedulerBackoffValue: document.getElementById("scheduler-backoff-value"),
    queueValue: document.getElementById("queue-value"),
    writesValue: document.getElementById("writes-value"),
    financeValue: document.getElementById("finance-value"),
    agentList: document.getElementById("agent-list"),
    refresh: document.getElementById("refresh-button")
  };

  function authHeaders(extra) {
    const headers = Object.assign({}, extra || {});
    if (state.apiKey) headers.Authorization = "Bearer " + state.apiKey;
    return headers;
  }

  async function apiRequest(path, options) {
    const config = Object.assign({
      method: "GET",
      cache: "no-store",
      credentials: "omit",
      redirect: "error"
    }, options || {});
    config.headers = authHeaders(config.headers);
    const response = await fetch(path, config);
    const raw = await response.text();
    let body = null;
    if (raw) {
      try { body = JSON.parse(raw); }
      catch (_error) { body = { detail: "The API returned a non-JSON response." }; }
    }
    if (!response.ok) {
      let detail = body && body.detail;
      if (detail && typeof detail === "object") detail = detail.message || JSON.stringify(detail);
      throw new Error((detail || ("Request failed with HTTP " + response.status)) + " (HTTP " + response.status + ")");
    }
    return body;
  }

  async function ownerApiRequest(path, options, candidateKey) {
    const key = typeof candidateKey === "string" ? candidateKey : state.ownerAdminKey;
    if (!key) throw new Error("Unlock owner access with the separate owner-admin key first.");
    const config = Object.assign({
      method: "GET",
      cache: "no-store",
      credentials: "omit",
      redirect: "error"
    }, options || {});
    config.headers = Object.assign({}, config.headers || {}, {
      Authorization: "Bearer " + key
    });
    const response = await fetch(path, config);
    const raw = await response.text();
    let body = null;
    if (raw) {
      try { body = JSON.parse(raw); }
      catch (_error) { body = { detail: "The owner API returned a non-JSON response." }; }
    }
    if (!response.ok) {
      let detail = body && body.detail;
      if (detail && typeof detail === "object") detail = detail.message || JSON.stringify(detail);
      throw new Error((detail || ("Owner request failed with HTTP " + response.status)) + " (HTTP " + response.status + ")");
    }
    return body;
  }

  function addMessage(kind, label, content) {
    const article = document.createElement("article");
    article.className = "message message-" + kind;
    const heading = document.createElement("span");
    heading.className = "message-label";
    heading.textContent = label;
    const body = document.createElement(kind === "result" ? "pre" : "p");
    body.textContent = content;
    article.appendChild(heading);
    article.appendChild(body);
    elements.transcript.appendChild(article);
    elements.transcript.scrollTop = elements.transcript.scrollHeight;
    return body;
  }

  function pretty(value) {
    return JSON.stringify(value, null, 2);
  }

  function setConnection(connected, label, isError) {
    state.connected = connected;
    elements.connectionLabel.textContent = label;
    elements.connectionDot.classList.toggle("connected", connected);
    elements.connectionDot.classList.toggle("error", Boolean(isError));
  }

  function formatTimestamp(value) {
    if (!value) return "—";
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
  }

  function formatBackoff(value) {
    const seconds = Number(value);
    return Number.isFinite(seconds) && seconds >= 0 ? seconds.toFixed(2) + " s" : "—";
  }

  function renderRuntime(runtime) {
    state.runtime = runtime;
    const worker = runtime.embedded_worker || {};
    const telemetry = runtime.worker_observability || {};
    const queue = runtime.queue || {};
    const autonomy = runtime.autonomy || {};
    const latestCycle = autonomy.latest_cycle || null;
    elements.runtimeMode.textContent = runtime.demo_mode ? "Demo mode" : "Live mode";
    elements.workerState.textContent = worker.running ? "Background worker is running" : "Background worker is not running";
    elements.workerValue.textContent = worker.running ? (worker.state || "running") : (worker.state || "stopped");
    elements.autonomyValue.textContent = autonomy.state || "unknown";
    elements.autonomyCycleValue.textContent = latestCycle ? (formatTimestamp(latestCycle.completed_at) + " · " + (latestCycle.recommendation || "completed")) : "No cycle recorded";
    elements.heartbeatValue.textContent = formatTimestamp(telemetry.last_heartbeat_at);
    elements.schedulerValue.textContent = formatTimestamp(telemetry.last_scheduler_tick_at);
    elements.completedValue.textContent = formatTimestamp(telemetry.last_task_completed_at);
    elements.scheduledValue.textContent = String(telemetry.scheduled_occurrences_enqueued || 0);
    elements.errorsValue.textContent = String(telemetry.worker_error_count || 0) + " / " + String(telemetry.scheduler_error_count || 0);
    elements.workerBackoffValue.textContent = formatBackoff(telemetry.worker_backoff_seconds);
    elements.schedulerBackoffValue.textContent = formatBackoff(telemetry.scheduler_backoff_seconds);
    elements.queueValue.textContent = Object.keys(queue).length ? pretty(queue) : "No counters";
    elements.writesValue.textContent = runtime.capabilities && runtime.capabilities.external_writes_enabled ? "Enabled" : "Disabled";
    elements.financeValue.textContent = runtime.capabilities && runtime.capabilities.financial_actions_enabled ? "Enabled" : "Disabled";
    setConnection(true, "Connected", false);
    elements.connectionMessage.textContent = "Connected. The API key is held in page memory only and will be cleared when you disconnect or reload.";
  }

  async function refreshStatus(silent) {
    try {
      const runtime = await apiRequest("/v1/runtime/status");
      renderRuntime(runtime);
      try {
        const agents = await apiRequest("/v1/agents");
        renderAgents(agents);
      } catch (error) {
        elements.agentList.textContent = error.message;
      }
      if (!silent) addMessage("system", "RUNTIME", "Status refreshed. Worker: " + (runtime.embedded_worker.running ? "running" : "not running") + "; demo mode: " + String(runtime.demo_mode) + ".");
      return runtime;
    } catch (error) {
      setConnection(false, "Authentication required", true);
      elements.runtimeMode.textContent = "Unavailable";
      elements.workerState.textContent = "Connect to read runtime status";
      elements.connectionMessage.textContent = error.message + ". In production, a valid application API key is required.";
      if (!silent) addMessage("system", "CONNECTION", error.message);
      throw error;
    }
  }

  function renderAgents(agents) {
    elements.agentList.replaceChildren();
    if (!Array.isArray(agents) || agents.length === 0) {
      elements.agentList.textContent = "No agents were returned by the API.";
      return;
    }
    agents.forEach(function (agent) {
      const row = document.createElement("div");
      row.className = "agent";
      const name = document.createElement("span");
      name.className = "agent-name";
      name.textContent = agent.role || agent.id || "Agent";
      const meta = document.createElement("span");
      meta.className = "agent-meta";
      meta.textContent = (agent.provider || "provider unknown") + " · " + (agent.status || "status unknown");
      row.appendChild(name);
      row.appendChild(meta);
      elements.agentList.appendChild(row);
    });
  }

  function renderOwnerGoals(goals) {
    elements.ownerGoalList.replaceChildren();
    if (!Array.isArray(goals) || goals.length === 0) {
      elements.ownerGoalList.textContent = "No owner goals have been recorded yet.";
      return;
    }
    goals.forEach(function (goal) {
      const item = document.createElement("article");
      item.className = "owner-goal-item";
      const heading = document.createElement("div");
      heading.className = "owner-goal-item-heading";
      const status = document.createElement("strong");
      status.textContent = goal.status || "unknown";
      const priority = document.createElement("span");
      priority.textContent = "Priority " + String(goal.priority);
      heading.appendChild(status);
      heading.appendChild(priority);
      const objective = document.createElement("p");
      objective.textContent = goal.objective || "Objective unavailable";
      const identifier = document.createElement("code");
      identifier.textContent = goal.goal_id || "ID unavailable";
      item.appendChild(heading);
      item.appendChild(objective);
      item.appendChild(identifier);
      elements.ownerGoalList.appendChild(item);
    });
  }

  async function refreshOwnerGoals(announce) {
    const result = await ownerApiRequest("/v1/owner/goals?limit=50");
    renderOwnerGoals(result.goals);
    if (announce) addMessage("result", "OWNER GOALS", pretty(result));
    return result;
  }

  async function createOwnerGoal(objective) {
    if (objective.length < 10 || objective.length > 5000) {
      throw new Error("An owner goal must contain between 10 and 5,000 characters.");
    }
    const result = await ownerApiRequest("/v1/owner/goals", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        objective: objective,
        constraints: [],
        priority: 50,
        idempotency_key: makeIdempotencyKey()
      })
    });
    addMessage("result", "OWNER GOAL RECORDED", pretty(result));
    await refreshOwnerGoals(false);
  }

  async function inspectOwnerGoal(goalId) {
    if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(goalId)) {
      throw new Error("Provide the canonical UUID returned when the owner goal was created.");
    }
    const goal = await ownerApiRequest("/v1/owner/goals/" + encodeURIComponent(goalId));
    addMessage("result", "OWNER GOAL STATUS", pretty(goal));
  }

  async function inspectOwnerGoalEvents(goalId) {
    if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(goalId)) {
      throw new Error("Provide the canonical UUID returned when the owner goal was created.");
    }
    const events = await ownerApiRequest("/v1/owner/goals/" + encodeURIComponent(goalId) + "/events");
    addMessage("result", "OWNER GOAL AUDIT HISTORY", pretty(events));
  }

  function lockOwnerAccess() {
    state.ownerAdminKey = "";
    elements.ownerAdminKey.value = "";
    elements.ownerGoalsRefresh.disabled = true;
    elements.ownerConnectionMessage.textContent = "Owner access is locked. The owner-admin key has been cleared from page memory.";
    elements.ownerGoalList.textContent = "Unlock owner access to view your recorded goals.";
  }

  function helpText() {
    return [
      "Available commands:",
      "/help — show this command guide",
      "/status — read worker, queue, runtime mode, and action capabilities",
      "/agents — list the five configured council roles and provider status",
      "/review <objective> — run an immediate bounded council review",
      "/queue <objective> — enqueue a review only when the embedded worker is running",
      "/job <uuid> — inspect a previously queued job",
      "/goal <objective> — save a durable owner goal (requires separate owner-admin unlock)",
      "/goals — list durable owner goals",
      "/goal-status <uuid> — inspect an owner goal and its current plan/status",
      "/goal-events <uuid> — inspect the append-only owner-goal audit history",
      "/providers — inspect configured provider adapters, role routes, and live-call blockers (read-only)",
      "/messages — inspect owner-recorded typed agent message envelopes (no delivery or execution)",
      "",
      "You can also type a plain-language objective; it is treated as /review. Prefix it with /goal to save it as a durable owner goal instead.",
      "This is a governed strategy/research console, not an unrestricted shell or general-purpose chat endpoint."
    ].join("\n");
  }

  function consentPayload() {
    if (!state.runtime) throw new Error("Connect and load runtime status before sending a command.");
    if (state.runtime.demo_mode) {
      return { data_scope: "unclassified", provider_sharing_consent: false };
    }
    if (!elements.providerConsent.checked) {
      throw new Error("Live mode requires the public-business-information and provider-sharing consent checkbox for every review.");
    }
    return { data_scope: "public_business_information", provider_sharing_consent: true };
  }

  async function runReview(objective) {
    if (objective.length < 10 || objective.length > 5000) {
      throw new Error("A review objective must contain between 10 and 5,000 characters.");
    }
    const policy = consentPayload();
    const result = await apiRequest("/v1/strategy/review", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        objective: objective,
        constraints: [],
        data_scope: policy.data_scope,
        provider_sharing_consent: policy.provider_sharing_consent
      })
    });
    addMessage("result", "COUNCIL RESPONSE", pretty(result));
  }

  function makeIdempotencyKey() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") return window.crypto.randomUUID();
    const bytes = new Uint8Array(16);
    if (!window.crypto || typeof window.crypto.getRandomValues !== "function") {
      throw new Error("A secure browser context is required to create an idempotency key.");
    }
    window.crypto.getRandomValues(bytes);
    bytes[6] = (bytes[6] & 15) | 64;
    bytes[8] = (bytes[8] & 63) | 128;
    const hex = Array.from(bytes, function (value) { return value.toString(16).padStart(2, "0"); }).join("");
    return hex.slice(0, 8) + "-" + hex.slice(8, 12) + "-" + hex.slice(12, 16) + "-" + hex.slice(16, 20) + "-" + hex.slice(20);
  }

  async function inspectJob(jobId) {
    if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(jobId)) {
      throw new Error("Provide the canonical UUID returned when the job was queued.");
    }
    const job = await apiRequest("/v1/council/jobs/" + encodeURIComponent(jobId));
    addMessage("result", "COUNCIL JOB", pretty(job));
  }

  async function waitForJob(jobId, outputNode) {
    for (let attempt = 0; attempt < 20; attempt += 1) {
      await new Promise(function (resolve) { window.setTimeout(resolve, 2000); });
      const job = await apiRequest("/v1/council/jobs/" + encodeURIComponent(jobId));
      if (job.status === "succeeded") {
        outputNode.textContent = "Job completed. Result:\n" + pretty(job.result);
        return;
      }
      if (job.status === "failed") {
        outputNode.textContent = "Job failed. Error code: " + (job.error_code || "not supplied") + ". Use /job " + jobId + " to inspect it again.";
        return;
      }
      outputNode.textContent = "Job " + jobId + " is " + job.status + ". Waiting for the worker…";
    }
    outputNode.textContent = "The job is still pending or running. Use /job " + jobId + " to inspect it later.";
  }

  async function runQueue(objective) {
    if (objective.length < 10 || objective.length > 5000) {
      throw new Error("A queued objective must contain between 10 and 5,000 characters.");
    }
    const worker = state.runtime && state.runtime.embedded_worker;
    if (!worker || !worker.running) {
      throw new Error("The embedded worker is not running. The console will not enqueue a job that cannot currently be processed. Use /review for an immediate review.");
    }
    const policy = consentPayload();
    const created = await apiRequest("/v1/council/jobs", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": makeIdempotencyKey()
      },
      body: JSON.stringify({
        objective: objective,
        constraints: [],
        data_scope: policy.data_scope,
        provider_sharing_consent: policy.provider_sharing_consent
      })
    });
    const output = addMessage("result", "QUEUED JOB", "Accepted as " + created.job_id + " (" + created.status + ").");
    await waitForJob(created.job_id, output);
  }

  async function executeCommand(rawCommand) {
    const command = rawCommand.trim();
    if (!command) return;
    addMessage("user", "YOU", command);

    if (command === "/help") {
      addMessage("result", "COMMAND GUIDE", helpText());
      return;
    }
    if (command === "/status") {
      await refreshStatus(false);
      return;
    }
    if (command === "/providers") {
      const readiness = await ownerApiRequest("/v1/owner/providers/readiness");
      addMessage("result", "PROVIDER READINESS (READ-ONLY)", pretty(readiness));
      return;
    }

    if (command === "/messages") {
      const messages = await ownerApiRequest("/v1/owner/agent-messages?limit=50");
      addMessage("result", "OWNER-RECORDED AGENT MESSAGE LOG (NO DELIVERY)", pretty(messages));
      return;
    }
    if (command === "/goals") {
      await refreshOwnerGoals(true);
      return;
    }
    if (command.indexOf("/goal-status ") === 0) {
      await inspectOwnerGoal(command.slice(13).trim());
      return;
    }
    if (command.indexOf("/goal-events ") === 0) {
      await inspectOwnerGoalEvents(command.slice(13).trim());
      return;
    }
    if (command.indexOf("/goal ") === 0) {
      await createOwnerGoal(command.slice(6).trim());
      return;
    }
    if (command === "/agents") {
      const agents = await apiRequest("/v1/agents");
      renderAgents(agents);
      addMessage("result", "AI COUNCIL", pretty(agents));
      return;
    }
    if (command.indexOf("/job ") === 0) {
      await inspectJob(command.slice(5).trim());
      return;
    }
    if (command.indexOf("/queue ") === 0) {
      await runQueue(command.slice(7).trim());
      return;
    }
    if (command.indexOf("/review ") === 0) {
      await runReview(command.slice(8).trim());
      return;
    }
    if (command.charAt(0) === "/") {
      throw new Error("Unknown command. Type /help for the supported command list.");
    }
    await runReview(command);
  }

  elements.connectForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    state.apiKey = elements.apiKey.value.trim();
    elements.apiKey.value = "";
    try { await refreshStatus(true); }
    catch (_error) { state.apiKey = ""; }
  });

  elements.ownerConnectForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    const candidateKey = elements.ownerAdminKey.value.trim();
    elements.ownerAdminKey.value = "";
    state.ownerAdminKey = "";
    if (!candidateKey) {
      elements.ownerConnectionMessage.textContent = "Enter the separate owner-admin key to unlock owner commands.";
      return;
    }
    elements.ownerConnectionMessage.textContent = "Checking owner access…";
    try {
      const result = await ownerApiRequest("/v1/owner/goals?limit=50", {}, candidateKey);
      state.ownerAdminKey = candidateKey;
      elements.ownerGoalsRefresh.disabled = false;
      elements.ownerConnectionMessage.textContent = "Owner access unlocked. The key exists only in page memory and is not added to the transcript or browser storage.";
      renderOwnerGoals(result.goals);
    } catch (_error) {
      state.ownerAdminKey = "";
      elements.ownerGoalsRefresh.disabled = true;
      elements.ownerConnectionMessage.textContent = "Owner access was not accepted. Check the key and server-side OWNER_APPROVER_ID configuration.";
      elements.ownerGoalList.textContent = "Owner goals are unavailable until owner access is unlocked.";
    }
  });

  elements.ownerLock.addEventListener("click", function () {
    lockOwnerAccess();
  });

  elements.ownerGoalsRefresh.addEventListener("click", function () {
    refreshOwnerGoals(false).catch(function (error) {
      elements.ownerConnectionMessage.textContent = "Owner request failed: " + error.message;
    });
  });

  elements.disconnect.addEventListener("click", function () {
    state.apiKey = "";
    lockOwnerAccess();
    state.runtime = null;
    renderAgents([]);
    elements.agentList.textContent = "Disconnected.";
    elements.runtimeMode.textContent = "Unknown";
    elements.workerState.textContent = "Worker status unavailable";
    elements.workerValue.textContent = "Unknown";
    elements.workerBackoffValue.textContent = "Unknown";
    elements.schedulerBackoffValue.textContent = "Unknown";
    elements.queueValue.textContent = "Unknown";
    elements.writesValue.textContent = "Unknown";
    elements.financeValue.textContent = "Unknown";
    setConnection(false, "Not connected", false);
    elements.connectionMessage.textContent = "Disconnected. The application API key has been cleared from page memory.";
    addMessage("system", "CONNECTION", "Disconnected.");
  });

  elements.commandForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    const command = elements.commandInput.value;
    elements.commandInput.value = "";
    elements.send.disabled = true;
    try { await executeCommand(command); }
    catch (error) { addMessage("system", "COMMAND ERROR", error.message); }
    finally { elements.send.disabled = false; elements.commandInput.focus(); }
  });

  elements.refresh.addEventListener("click", function () {
    refreshStatus(false).catch(function () {});
  });

  document.querySelectorAll("[data-command]").forEach(function (button) {
    button.addEventListener("click", function () {
      elements.commandInput.value = button.getAttribute("data-command");
      elements.commandInput.focus();
    });
  });

  refreshStatus(true).catch(function () {
    // The page itself remains public; protected API data is shown only after authentication.
  });
})();