# Kubernetes AI Agent

A lightweight Kubernetes AI agent built from the ground up with Python, Ollama, Qdrant, and `kubectl`.

The goal of this project is to understand how AI agents work internally by building one without relying on an agent framework. Instead of hiding the mechanics behind abstractions, this project implements the tool-calling loop directly.

The agent can search my Kubernetes learning notes and retrieve read-only information from my Kubernetes cluster.

## Project goals

- Understand how an LLM decides when to use a tool.
- Understand how tools are defined and exposed to an LLM.
- Execute tool calls and return their results to the model.
- Connect an LLM to a real Kubernetes cluster using restricted credentials.
- Combine retrieved knowledge with live cluster information.
- Build a foundation that can be extended with additional tools over time.

## Architecture

The agent runs locally on my Windows machine.

- **LLM:** Qwen 3 (`qwen3:4b-instruct`) through Ollama.
- **Embeddings:** `nomic-embed-text` through Ollama.
- **Vector database:** Qdrant, containing my Kubernetes learning notes.
- **Kubernetes access:** `kubectl` using a dedicated read-only kubeconfig.
- **Agent runtime:** Python, using Ollama's native tool-calling interface.

### High-level workflow

1. The user submits a question.
2. The agent sends the conversation and available tool definitions to Ollama.
3. The LLM decides whether a tool is needed.
4. The agent executes the requested tool.
5. The tool result is returned to the LLM.
6. The LLM uses the result to formulate an answer.

```text
                  USER
                    |
                    v
             Python Agent
                    |
                    v
              Ollama / Qwen
                    |
             Tool-call decision
                    |
          +---------+---------+
          |                   |
          v                   v
     search_notes         kubectl_get
          |                   |
          v                   v
        Qdrant             Kubernetes
     (K8s notes)          (read-only)
          |                   |
          +---------+---------+
                    |
                    v
              Tool results
                    |
                    v
              Ollama / Qwen
                    |
                    v
                ANSWER
```

## Current tools

### 1. `search_notes`

Searches my Kubernetes notes stored in Qdrant.

The tool:

- Converts the user's query into an embedding using `nomic-embed-text`.
- Searches the `k8s_notes` collection in Qdrant.
- Retrieves the closest matching note chunks.
- Returns the retrieved content to the LLM.

This gives the agent access to knowledge gathered during my Kubernetes homelab learning.

### 2. `kubectl_get`

Retrieves information from the Kubernetes cluster using `kubectl`.

Currently allowed resources:

- Pods
- Deployments
- Services
- Events
- PersistentVolumeClaims (PVCs)
- Nodes

The tool uses a dedicated Kubernetes identity with read-only permissions. It does not use my administrator kubeconfig.

The tool is restricted through an allowlist so the model cannot freely construct arbitrary kubectl commands.

## Technology stack

| Component | Technology |
|---|---|
| Programming language | Python |
| Package and environment manager | uv |
| LLM | Qwen 3 |
| LLM runtime | Ollama |
| Embedding model | nomic-embed-text |
| Vector database | Qdrant |
| Kubernetes CLI | kubectl |
| Kubernetes authentication | Dedicated kubeconfig |
| Tool orchestration | Native Ollama tool calling |

## Project structure

```text
k8s-agent/
├── .env.example
├── .gitignore
├── .python-version
├── README.md
├── agent.py
├── pyproject.toml
├── uv.lock
└── src/
    └── k8s_agent/
        └── __init__.py
```

The current agent implementation is in `agent.py`. The package entry point is still a placeholder and will be reconciled as the project structure evolves.

## Requirements

Before running the agent, make sure you have:

- Python 3.13 or later.
- uv installed.
- Ollama installed and running.
- The required Ollama models pulled.
- Access to the Qdrant instance containing the `k8s_notes` collection.
- kubectl installed and available on your PATH.
- A dedicated Kubernetes kubeconfig with the required read-only permissions.

Pull the models:

```bash
ollama pull qwen3:4b-instruct
ollama pull nomic-embed-text
```

## Configuration

Create a local environment file:

```powershell
Copy-Item .env.example .env
```

Configure the following variables in `.env`:

```dotenv
QDRANT_URL=https://your-qdrant-hostname
QDRANT_API_KEY=your-qdrant-api-key
KUBECONFIG=C:/Users/YOUR_NAME/agent.kubeconfig
```

The kubeconfig should belong to the dedicated agent identity, not a Kubernetes administrator.

**Security:** Never commit `.env`, API keys, or kubeconfig files to GitHub.

## Running the agent

Install the project dependencies:

```powershell
uv sync
```

Run the agent:

```powershell
uv run --env-file .env python agent.py
```

The agent starts an interactive session where questions can be submitted through the terminal.

## Kubernetes security model

The agent uses a dedicated Kubernetes ServiceAccount rather than administrator credentials.

Its permissions are granted through Kubernetes RBAC.

The intention is to allow the agent to inspect cluster resources without giving it permission to modify workloads or cluster configuration.

For example, the identity should be able to list pods:

```powershell
uv run --env-file .env kubectl auth can-i list pods -n web-lab
```

Expected result:

```text
yes
```

It should not be able to create pods:

```powershell
uv run --env-file .env kubectl auth can-i create pods -n web-lab
```

Expected result:

```text
no
```

This is an important security boundary: the LLM may request an operation, but Kubernetes RBAC determines what the identity is actually permitted to do.

## How tool calling works

The agent exposes Python functions through a tool registry:

```python
TOOLS = {
    "search_notes": search_notes,
    "kubectl_get": kubectl_get
}
```

These functions are passed to Ollama as available tools.

When the model requests a tool call, the Python application:

1. Receives the tool name and arguments.
2. Looks up the function in the tool registry.
3. Executes the function.
4. Captures the result.
5. Sends the result back to the model.

The model does not directly execute Python functions or run kubectl. The Python application controls execution.

This distinction is central to understanding how an AI agent operates.

## Current limitations

This is an early-stage project. The current implementation has a deliberately small toolset.

- Kubernetes operations are read-only.
- The agent has a limited list of supported Kubernetes resources.
- Tool execution is limited by a maximum number of agent steps.
- The agent has not yet been packaged into a deployable container.
- Automated tests and more extensive error handling are still to be developed.

## Planned improvements

The project will evolve incrementally.

- [ ] Improve tool execution and error handling.
- [ ] Add structured logging and diagnostics.
- [ ] Improve the formatting and traceability of retrieved knowledge.
- [ ] Add automated tests for tool functions and permissions.
- [ ] Improve conversation and tool-call loop handling.
- [ ] Add more read-only Kubernetes inspection tools.
- [ ] Explore controlled write operations with explicit safety checks.
- [ ] Containerize the agent.
- [ ] Explore deployment inside Kubernetes.

## Why build without an agent framework?

I want to understand the underlying mechanics before introducing abstractions.

Building the tool registry, tool execution, conversation history, and reasoning loop directly makes it easier to understand what an agent framework is doing behind the scenes.

This project is also an opportunity to combine my Kubernetes homelab experience with practical AI engineering.

**The objective is not just to build an AI chatbot that knows Kubernetes. It is to build an agent that can retrieve relevant knowledge, inspect a real cluster, and use the results to answer questions.**