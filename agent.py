# Step 3: notes search, plus read-only kubectl get and describe.
# Install:  uv add ollama qdrant-client
# Env vars: QDRANT_URL, QDRANT_API_KEY
import os
import re
import subprocess

import ollama
from qdrant_client import QdrantClient

MODEL = "qwen3:4b-instruct"
EMBED_MODEL = "nomic-embed-text"
COLLECTION = "k8s_notes"
MAX_STEPS = 5

# port=443 because Qdrant is behind an HTTPS tunnel
qdrant = QdrantClient(
    url=os.environ["QDRANT_URL"],
    api_key=os.environ["QDRANT_API_KEY"],
    port=443,
)


def search_notes(query: str) -> str:
    """Search the user's Kubernetes study notes.

    Args:
        query: What to look for, e.g. "why is a pod Pending".
    """
    vector = ollama.embed(model=EMBED_MODEL, input=query).embeddings[0]
    hits = qdrant.query_points(COLLECTION, query=vector, limit=3).points
    if not hits:
        return "No matching notes."
    return "\n\n---\n\n".join(str(h.payload) for h in hits)


ALLOWED = {"pods", "deployments", "services", "events", "pvc", "nodes"}


def kubectl_get(resource: str, namespace: str = "default") -> str:
    """List live objects in the Kubernetes cluster (read-only).

    Args:
        resource: One of pods, deployments, services, events, pvc, nodes.
        namespace: Namespace to look in, e.g. "rag-system".
    """
    if resource not in ALLOWED:
        return f"Error: resource must be one of {sorted(ALLOWED)}"
    if not re.fullmatch(r"[a-z0-9]([-a-z0-9]*[a-z0-9])?", namespace):
        return "Error: invalid namespace name"
    out = subprocess.run(
        ["kubectl", "get", resource, "-n", namespace, "-o", "wide"],
        capture_output=True, text=True, timeout=30,
    )
    return (out.stdout or out.stderr)[-4000:]


def kubectl_describe(resource: str, name: str, namespace: str = "default") -> str:
    """Show details and events for one object, to find out why it is unhealthy.

    Args:
        resource: One of pods, deployments, services, pvc, nodes.
        name: Exact object name, as shown by kubectl_get.
        namespace: Namespace of the object.
    """
    if resource not in ALLOWED - {"events"}:
        return "Error: this resource cannot be described"
    valid = r"[a-z0-9]([-.a-z0-9]*[a-z0-9])?"
    if not re.fullmatch(valid, name) or not re.fullmatch(valid, namespace):
        return "Error: invalid name or namespace"
    out = subprocess.run(
        ["kubectl", "describe", resource, name, "-n", namespace],
        capture_output=True, text=True, timeout=30,
    )
    return (out.stdout or out.stderr)[:6000]

def kubectl_logs(name: str, namespace: str = "default") -> str:
    """Show the last 50 log lines of a pod, to find out what its application reported.

    Args:
        name: Exact pod name, as shown by kubectl_get.
        namespace: Namespace of the pod.
    """
    valid = r"[a-z0-9]([-.a-z0-9]*[a-z0-9])?"
    if not re.fullmatch(valid, name) or not re.fullmatch(valid, namespace):
        return "Error: invalid name or namespace"
    out = subprocess.run(
        ["kubectl", "logs", name, "-n", namespace, "--tail=50"],
        capture_output=True, text=True, timeout=30,
    )
    return (out.stdout or out.stderr)[-4000:] or "No log output."

TOOLS = {
    "search_notes": search_notes,
    "kubectl_get": kubectl_get,
    "kubectl_describe": kubectl_describe,
    "kubectl_logs": kubectl_logs,
}

SYSTEM = (
    "You are a Kubernetes assistant. For any 'what is' question, call "
    "search_notes first. For the live cluster, call kubectl_get. To explain "
    "why something is unhealthy, also call kubectl_describe on it. Base the "
    "cause only on tool output, and say so if it isn't shown."
    "Say what the logs show, and don't claim a pod is healthy or serving traffic unless the output proves it."
)


def run_tool(name: str, args: dict) -> str:
    if name not in TOOLS:
        return f"Error: unknown tool {name}"
    try:
        return TOOLS[name](**args)
    except Exception as e:  # give errors back to the model so it can react
        return f"Error: {e}"


def ask(messages: list, question: str) -> str:
    messages.append({"role": "user", "content": question})
    for step in range(1, MAX_STEPS + 1):
        reply = ollama.chat(
            model=MODEL, messages=messages, tools=list(TOOLS.values()),
            options={"num_ctx": 4096}, keep_alive="1m",
        ).message
        messages.append(reply)

        if not reply.tool_calls:
            return reply.content

        for call in reply.tool_calls:
            name, args = call.function.name, call.function.arguments
            print(f"[step {step}] {name}({args})")
            result = run_tool(name, args)
            print(f"[result] {result[:200]}...\n")
            messages.append({"role": "tool", "tool_name": name, "content": result})

    return "Stopped: too many steps."


if __name__ == "__main__":
    history = [{"role": "system", "content": SYSTEM}]
    while True:
        q = input("\nyou> ").strip()
        if q in {"", "exit", "quit"}:
            break
        print("\nagent>", ask(history, q))