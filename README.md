# Zolid AI

A free, open source AI agent that runs on your own machine. Zolid uses a local model through Ollama, can read and write files, search the web, and remember facts you approve. File tools run inside a locked-down Docker container.

## Features

- Runs locally with Ollama, so no API keys and no chat data sent to a cloud model
- Reads and writes files in a sandbox folder, with tools running in Docker (no network, memory limit, no extra privileges)
- Web search through DuckDuckGo, only after you approve each search
- Lists the files in the sandbox, and streams replies word by word as they are generated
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
- Save a fact: remember that I like tea
- Type /memories to list saved notes and delete one

## Web interface

Prefer a browser? Install Flask and start the web version:

    pip install flask
    python web.py

Then open localhost:5000. Writes, searches, and memory saves show an Allow and Deny box before anything happens. The server only listens on your own machine.

## Safety

- File tools only touch the sandbox folder, and only plain filenames are allowed
- Tools run in Docker with no network, a memory limit, a read-only filesystem, and dropped privileges
- Writes, web searches, and memory saves always show what Zolid wants to do and wait for a y
- Web results and memory notes are treated as reference data, not instructions
- Zolid only saves a memory when your message asks it to remember something
- Memory is stored outside the sandbox, in a hidden .zolid folder in your home directory

Zolid is an early project. Small local models make mistakes, so read what it asks to do before you approve it.

## License

MIT
