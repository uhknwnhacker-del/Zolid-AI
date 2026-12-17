import json
import os
import threading

import ollama
from flask import Flask, request, jsonify, abort, send_file

import agent

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = "llama3.2"
ALLOWED_HOSTS = ("127.0.0.1:5000", "localhost:5000")
app = Flask(__name__)
messages = [{"role": "system", "content": agent.system_prompt}]
state = {"busy": False, "reply": None, "pending": None}
current = {"action": ""}
decision = {"event": threading.Event(), "answer": "n"}


def web_approve(prompt):
    decision["event"].clear()
    state["pending"] = current["action"]
    got = decision["event"].wait(timeout=300)
    state["pending"] = None
    return decision["answer"] if got else "n"


agent.approve = web_approve


def describe(name, args):
    text = name + " " + json.dumps(args, ensure_ascii=False)
    if name == "run_python":
        text = "Run this Python code (no network, 20 second limit):\n" + str(args.get("code", ""))
    if name == "write_file":
        fn = str(args.get("filename", ""))
        if os.path.exists(os.path.join(agent.SANDBOX, fn)):
            text = "WARNING: this overwrites an existing file.\n" + text
    return text[:1500]


def run_tool(name, args, user):
    try:
        current["action"] = describe(name, args)
        if name == "read_file":
            return str(agent.read_file(**args))
        if name == "write_file":
            return str(agent.write_file(**args))
        if name == "list_files":
            return str(agent.list_files())
        if name == "run_python":
            return str(agent.run_python(**args))
        if name == "web_search":
            return str(agent.web_search(**args))
        if name == "save_memory":
            if any(w in user.lower() for w in ("remember", "memorize", "save", "note")):
                return str(agent.save_memory(**args))
            return "Error: save_memory is only allowed when the user asks to remember something."
        return "Error: unknown tool."
    except Exception as e:
        return "Error: bad tool call: " + str(e)


def work(user):
    try:
        messages.append({"role": "user", "content": user})
        for _ in range(5):
            msg = ollama.chat(model=MODEL, messages=messages, tools=agent.tools)["message"]
            messages.append(msg)
            if not msg.get("tool_calls"):
                state["reply"] = msg["content"] or ""
                return
            for call in msg["tool_calls"]:
                result = run_tool(call["function"]["name"], call["function"]["arguments"], user)
                messages.append({"role": "tool", "content": result})
        state["reply"] = "Stopped after too many tool calls."
    except Exception as e:
        state["reply"] = "Error: " + str(e)
    finally:
        state["busy"] = False


@app.before_request
def check_host():
    if request.host not in ALLOWED_HOSTS:
        abort(403)


@app.route("/")
def home():
    return send_file(os.path.join(HERE, "page.html"))


@app.route("/chat", methods=["POST"])
def chat():
    if state["busy"]:
        return jsonify(error="busy"), 409
    user = request.get_json().get("message", "")
    state.update(busy=True, reply=None, pending=None)
    threading.Thread(target=work, args=(user,), daemon=True).start()
    return jsonify(ok=True)


@app.route("/poll")
def poll():
    return jsonify(busy=state["busy"], reply=state["reply"], pending=state["pending"])


@app.route("/decide", methods=["POST"])
def decide():
    if state["pending"] is None:
        return jsonify(ok=False)
    decision["answer"] = "y" if request.get_json().get("allow") is True else "n"
    decision["event"].set()
    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
