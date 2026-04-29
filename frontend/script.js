const GATEWAY_BASE_URL = "http://localhost:8000";
const PIPELINE_STEPS = ["step-kem", "step-aes", "step-proxy", "step-decrypt"];

const inputEl = document.getElementById("payload-input");
const loadingState = document.getElementById("loading-state");
const outputEl = document.getElementById("output-response");
const errorMsg = document.getElementById("error-msg");
const sendBtn = document.getElementById("send-btn");
const pipelineFill = document.getElementById("pipeline-fill");
const copyResponseBtn = document.getElementById("copy-response-btn");
const requestHistory = document.getElementById("request-history");

let latestResponseText = "";
let historyItems = [];

sendBtn.addEventListener("click", executeRequest);
copyResponseBtn.addEventListener("click", copyResponse);

inputEl.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
        event.preventDefault();
        executeRequest();
    }
});

async function executeRequest() {
    if (sendBtn.disabled) {
        return;
    }

    resetRequestState();

    let payload;
    try {
        payload = JSON.parse(inputEl.value);
    } catch (err) {
        showError(`Invalid JSON input: ${err.message}`);
        return;
    }

    let latencyMs = 0;

    try {
        sendBtn.disabled = true;
        setStatus("Processing");

        await activateStage("step-kem", "Key exchange", 500);
        await activateStage("step-aes", "Encrypting", 500);
        await activateStage("step-proxy", "Proxying", 500);

        const startedAt = performance.now();
        const response = await fetch("http://localhost:8000/proxy", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });

        if (!response.ok) {
            const message = await response.text();
            throw new Error(`Gateway returned ${response.status}: ${message}`);
        }

        const data = await response.json();
        latencyMs = Math.round(performance.now() - startedAt);

        await activateStage("step-decrypt", "Rendering response", 350);
        renderGatewayResponse(data, latencyMs);
        addHistoryItem(data.metadata || {}, latencyMs);
        setStatus(`Completed in ${latencyMs} ms`);
    } catch (err) {
        console.error("Request failed:", err);
        showError("Unable to connect to gateway.");
        setStatus("Idle");
    } finally {
        sendBtn.disabled = false;
    }
}

function resetRequestState() {
    errorMsg.classList.add("hidden");
    errorMsg.textContent = "";
    outputEl.textContent = "Awaiting request...";
    latestResponseText = "";
    outputEl.classList.remove("has-json");
    setStatus("Idle");
    setPipelineProgress(-1);

    document.getElementById("out-mode").textContent = "-";
    document.getElementById("out-kem").textContent = "-";
    document.getElementById("out-req-id").textContent = "-";
    document.getElementById("out-status").textContent = "-";
    document.getElementById("out-size").textContent = "-";
    document.getElementById("out-latency").textContent = "-";
}

function renderGatewayResponse(data, latencyMs) {
    const metadata = data.metadata || {};
    const pqcDisplay = normalizePqcMetadata(metadata.pqc_mode, metadata.kem_algorithm);

    document.getElementById("out-mode").textContent = pqcDisplay.mode;
    document.getElementById("out-kem").textContent = pqcDisplay.kem;
    document.getElementById("out-req-id").textContent = metadata.request_id || "-";
    document.getElementById("out-status").textContent = metadata.status ?? "-";
    document.getElementById("out-size").textContent = metadata.encrypted_payload_size ?? "-";
    document.getElementById("out-latency").textContent = latencyMs;

    renderJson(outputEl, data.backend_response || {});
}

function activateStage(stageId, message, delayMs) {
    setStatus(`Processing - ${message}`);
    setPipelineProgress(PIPELINE_STEPS.indexOf(stageId));

    return new Promise((resolve) => {
        window.setTimeout(resolve, delayMs);
    });
}

function setPipelineProgress(activeIndex) {
    PIPELINE_STEPS.forEach((stepId, index) => {
        const step = document.getElementById(stepId);
        step.classList.toggle("active", index === activeIndex);
        step.classList.toggle("done", activeIndex >= 0 && index < activeIndex);
    });

    const progress = activeIndex < 0 ? 0 : (activeIndex / (PIPELINE_STEPS.length - 1)) * 100;
    pipelineFill.style.width = `${progress}%`;
}

function showError(message) {
    errorMsg.textContent = message;
    errorMsg.classList.remove("hidden");
    sendBtn.disabled = false;
    setStatus("Idle");
}

function setStatus(status) {
    loadingState.textContent = `Status: ${status}`;
}

async function refreshLogs() {
    const logsOutput = document.getElementById("logs-output");
    const latestPqcMode = document.getElementById("latest-pqc-mode");
    const latestKem = document.getElementById("latest-kem");

    try {
        const response = await fetch(`${GATEWAY_BASE_URL}/logs?limit=20`, {
            cache: "no-store"
        });

        if (!response.ok) {
            throw new Error(`Logs unavailable: ${response.status}`);
        }

        const logs = await response.json();
        if (logs.length) {
            renderJson(logsOutput, logs);
        } else {
            logsOutput.textContent = "No gateway requests logged yet.";
        }

        const latestLog = logs[logs.length - 1];
        const pqcDisplay = normalizePqcMetadata(latestLog?.pqc_mode, latestLog?.kem_algorithm);
        latestPqcMode.textContent = pqcDisplay.mode;
        latestKem.textContent = pqcDisplay.kem;
        logsOutput.scrollTop = logsOutput.scrollHeight;
    } catch (err) {
        logsOutput.textContent = err.message;
        latestPqcMode.textContent = "-";
        latestKem.textContent = "-";
    }
}

function renderJson(element, value) {
    latestResponseText = element === outputEl ? JSON.stringify(value, null, 2) : latestResponseText;
    element.innerHTML = syntaxHighlight(JSON.stringify(value, null, 2));
    element.scrollTop = element.scrollHeight;
}

function normalizePqcMetadata(mode, kem) {
    const modeText = String(mode || "").toUpperCase();
    const kemText = String(kem || "").toUpperCase();

    if (!mode && !kem) {
        return { mode: "-", kem: "-" };
    }

    if (modeText.includes("REAL")) {
        return { mode: "REAL", kem: kem || "ML-KEM-512" };
    }

    if (modeText.includes("SIMULATED") || kemText.includes("SIMULATED")) {
        return { mode: "FALLBACK", kem: "SIMULATED" };
    }

    return {
        mode: mode || "-",
        kem: kem || "-"
    };
}

function addHistoryItem(metadata, latencyMs) {
    const requestId = metadata.request_id || "request";
    const shortId = requestId.length > 12 ? `${requestId.slice(0, 12)}...` : requestId;
    const status = metadata.status ?? "-";

    historyItems.unshift({
        id: shortId,
        status,
        latency: latencyMs
    });

    historyItems = historyItems.slice(0, 5);
    renderHistory();
}

function renderHistory() {
    requestHistory.innerHTML = historyItems.map((item) => (
        `<li><span class="history-id">${escapeHtml(item.id)}</span><span class="history-meta">${item.status} / ${item.latency} ms</span></li>`
    )).join("");
}

async function copyResponse() {
    if (!latestResponseText) {
        return;
    }

    try {
        await navigator.clipboard.writeText(latestResponseText);
        copyResponseBtn.textContent = "Copied";
        window.setTimeout(() => {
            copyResponseBtn.textContent = "Copy";
        }, 1200);
    } catch (err) {
        console.error("Copy failed:", err);
    }
}

function syntaxHighlight(json) {
    return escapeHtml(json).replace(
        /("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+-]?\d+)?)/g,
        (match) => {
            let className = "json-number";

            if (/^"/.test(match)) {
                className = /:$/.test(match) ? "json-key" : "json-string";
            } else if (/true|false/.test(match)) {
                className = "json-boolean";
            } else if (/null/.test(match)) {
                className = "json-null";
            }

            return `<span class="${className}">${match}</span>`;
        }
    );
}

function escapeHtml(value) {
    return value
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");
}

setPipelineProgress(-1);
refreshLogs();
window.setInterval(refreshLogs, 1000);
