import os
import ollama
import subprocess
SANDBOX = os.path.abspath("sandbox")


def read_file(filename):
    if "/" in filename or ".." in filename:
        return "Error: only plain filenames are allowed."
    cmd = [
        "docker", "run", "--rm",
        "--network", "none",
        "--memory", "256m",
        "--read-only",
        "-v", f"{SANDBOX}:/sandbox:ro",
        "python:3.12-slim",
        "python", "-c",
        "import sys; print(open('/sandbox/' + sys.argv[1]).read())",
        filename,
    ]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return out.stdout if out.returncode == 0 else "Error: " + out.stderr[-300:]
    except subprocess.TimeoutExpired:
        return "Error: timed out."
def write_file(filename, content):
    if "/" in filename or ".." in filename:
        return "Error: only plain filenames are allowed."
    print(f"\nZolid wants to write '{filename}':\n{content}\n")
    if input("Allow? (y/n): ").strip().lower() != "y":
        return "Error: the user denied this write."
    cmd = [
        "docker", "run", "--rm",
        "--network", "none",
        "--memory", "256m",
        "--read-only",
        "--cap-drop", "ALL",
        "--user", f"{os.getuid()}:{os.getgid()}",
        "-v", f"{SANDBOX}:/sandbox",
        "python:3.12-slim",
        "python", "-c",
        "import sys; open('/sandbox/' + sys.argv[1], 'w').write(sys.argv[2])",
        filename, content,
    ]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return "File written." if out.returncode == 0 else "Error: " + out.stderr[-300:]
    except subprocess.TimeoutExpired:
        return "Error: timed out."

tools = [{
    "type": "function",
    "function": {
        "name": "read_file",
        "description": "Read a text file from the sandbox folder",
        "parameters": {
            "type": "object",
            "properties": {
                "filename": {"type": "string", "description": "Name of the file"}
            },
            "required": ["filename"],
        },
    },
},
{
    "type": "function",
    "function": {
        "name": "write_file",
        "description": "Write text to a file in the sandbox folder",
        "parameters": {
            "type": "object",
            "properties": {
                "filename": {"type": "string", "description": "Name of the file"},
                "content": {"type": "string", "description": "Text to write"}
            },
            "required": ["filename", "content"],
        },
    },
}]

messages = [{"role": "system", "content": "You are Zolid, a friendly assistant. Chat normally. Only use a tool when the user clearly asks you to read or write a file."}]

while True:
    user = input("You: ")
    if user.strip().lower() in ("quit", "exit"):
        break
    messages.append({"role": "user", "content": user})
    while True:
        reply = ollama.chat(model="llama3.2", messages=messages, tools=tools)
        msg = reply["message"]
        messages.append(msg)
        if not msg.get("tool_calls"):
            print("Zolid:", msg["content"])
            break
        for call in msg["tool_calls"]:
            args = call["function"]["arguments"]
            name = call["function"]["name"]
            if name == "read_file":
                result = read_file(**args)
            elif name == "write_file":
                result = write_file(**args)
            else:
                result = "Error: unknown tool."
            messages.append({"role": "tool", "content": result})
