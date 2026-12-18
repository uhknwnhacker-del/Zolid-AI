# Zolid AI

A free, open source AI agent that runs on your own machine. Zolid uses a local model through Ollama, can read and write files, search the web, and remember facts you approve. File tools run inside a locked-down Docker container.

## Features

- Runs locally with Ollama, so no API keys and no chat data sent to a cloud model
- Reads and writes files in a sandbox folder, with tools running in Docker (no network, memory limit, no extra privileges)
- Web search through DuckDuckGo, only after you approve each search
- Lists the files in the sandbox, and streams replies word by word as they are generated
- Runs Python code for calculations and data work, inside the sandbox with no network, after you approve the code
- Persistent memory: Zolid remembers facts across runs, and you can view or delete them with /memories
- Every write, search, and memory save asks for your approval first
- Overwrite warning: writing over an existing file shows a warning before you decide

## Requirements

- Linux, macOS, or Windows with WSL
- Python 3.10 or newer
- Ollama
- Docker, usable without sudo

## Setup

1. Install Ollama and download a model:

       ollama pull llama3.2

2. Install Docker and make sure docker ps works without sudo.

3. Clone the repo and set up Python:

       git clone https://github.com/uhknwnhacker-del/Zolid-AI.git
       cd Zolid-AI
       python3 -m venv zolid-env
       source zolid-env/bin/activate
       pip install -r requirements.txt

4. Run Zolid:

       ./zolid.sh

   The script activates the environment and checks that Ollama and Docker are ready. You can also run python agent.py directly.

## Using Zolid

Type a message at the You prompt. Type quit to exit.

- Read or write a file in the sandbox: read hello.txt
- See what is there: what files are in the sandbox?
- Look something up online: search the web for the latest Python release
- Calculate: use python to work out 2 to the power of 100
- Save a fact: remember that I like tea
- Type /memories to list saved notes and delete one

## Web interface

Prefer a browser? Install Flask and start the web version:

    pip install flask
    python web.py

Then open localhost:5000. Writes, searches, and memory saves show an Allow and Deny box before anything happens. The server only listens on your own machine.

### Approval handling

The browser interface uses unique approval IDs to associate each decision with its pending action.

- Allow and Deny decisions are accepted only for the currently active approval.
- Expired, unknown, and already-answered approval IDs are rejected.
- Unanswered approvals automatically time out and are denied after 300 seconds.
- The approval workflow was tested with eight checks, including approved and denied file writes, duplicate and stale IDs, and timeout behavior.

## Safety

- File tools only touch the sandbox folder, and only plain filenames are allowed
- Tools run in Docker with no network, a memory limit, a read-only filesystem, and dropped privileges
- Writes, web searches, code runs, and memory saves always show what Zolid wants to do and wait for a y
- Web results and memory notes are treated as reference data, not instructions
- Zolid only saves a memory when your message asks it to remember something
- Memory is stored outside the sandbox, in a hidden .zolid folder in your home directory

Zolid is an early project. Small local models make mistakes, so read what it asks to do before you approve it.

## Development history

Zolid was built step by step, and each step was tested before the next one.

1. A basic chat with a local model through Ollama, starting on Llama 3.1 and moving to the lighter Llama 3.2 because CPU-only machines were too slow.
2. A read_file tool limited to a sandbox folder, with plain filenames only.
3. A Docker wall: tools run in a container with no network, a memory limit, and a read-only view of the sandbox.
4. A write_file tool that asks for approval, later moved inside the container too.
5. A chat loop that keeps conversation history, plus a system prompt telling the model when to use tools.
6. Open sourcing: a git repo, a README, and the MIT license on GitHub.
7. Persistent memory that saves only with your approval, a /memories command to view and delete notes, and a duplicate check.
8. A code review pass: bad tool calls no longer crash Zolid, tool loops are capped at five rounds, memory moved out of the sandbox, notes are squashed to one line, and both containers drop all privileges.
9. A web_search tool that asks before every search and treats results as untrusted.
10. A warning before a write overwrites an existing file.
11. A list_files tool so Zolid stops guessing filenames.
12. Streaming replies, so words appear as they are generated.
13. A guard in code that blocks memory saves unless you ask to remember something.
14. A requirements.txt file and a zolid.sh start script.
15. A browser interface with Allow and Deny buttons, listening only on your own machine.
16. A run_python tool that runs code in the sandbox with no network and a 20 second limit.
17. Approval lifecycle hardening for the browser interface: unique approval IDs, rejection of expired and duplicate decisions, automatic denial after 300 seconds, and eight successful approval and integration checks.

## License

MIT
