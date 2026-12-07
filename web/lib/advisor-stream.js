// Client helper: POST a question to Tiberius AI and read the server-sent
// event stream - `progress` events while it researches, then `answer`.
// Falls back to the plain JSON endpoint if streaming isn't available.

function parseEvents(buffer, onEvent) {
    let index;
    while ((index = buffer.indexOf("\n\n")) !== -1) {
        const block = buffer.slice(0, index);
        buffer = buffer.slice(index + 2);
        let event = "message";
        const data = [];
        for (const line of block.split("\n")) {
            if (line.startsWith("event:")) event = line.slice(6).trim();
            else if (line.startsWith("data:")) data.push(line.slice(5).trim());
        }
        if (data.length) {
            try {
                onEvent(event, JSON.parse(data.join("\n")));
            } catch {
                // ignore a malformed event rather than failing the whole answer
            }
        }
    }
    return buffer;
}

async function errorFrom(response) {
    try {
        const payload = await response.json();
        const detail = typeof payload?.detail === "string" ? payload.detail : "";
        return new Error(detail || `Request failed (${response.status})`);
    } catch {
        return new Error(`Request failed (${response.status})`);
    }
}

export async function askStream(body, { onProgress, signal } = {}) {
    const response = await fetch("/api/backend/ai/ask/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        cache: "no-store",
        signal
    });
    if (response.status === 401) throw new Error("Your session expired - please sign in again.");
    if (!response.ok) throw await errorFrom(response);
    if (!response.body || !(response.headers.get("content-type") || "").includes("text/event-stream")) {
        return response.json();
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let answer = null;
    let failure = null;
    for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer = parseEvents(buffer + decoder.decode(value, { stream: true }), (event, data) => {
            if (event === "progress" && onProgress) onProgress(String(data.label || ""));
            else if (event === "answer") answer = data;
            else if (event === "error") failure = new Error(String(data.detail || "Tiberius AI couldn't answer"));
        });
    }
    if (failure) throw failure;
    if (!answer) throw new Error("The answer stream ended early - please try again.");
    return answer;
}

export const __test__ = { parseEvents };
