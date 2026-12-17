import json
import os
import threading
import uuid

import ollama
from flask import Flask, request, jsonify, abort, send_file
import agent
from werkzeug.utils import secure_filename

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = "llama3.2"
ALLOWED_HOSTS = ("127.0.0.1:5000", "localhost:5000")

MAX_UPLOAD_SIZE = 10 * 1024 * 1024
UPLOAD_TYPES = (".txt", ".csv", ".json", ".md", ".py")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_SIZE + 64 * 1024

messages = [{"role": "system", "content": agent.system_prompt}]
state = {"busy": False, "reply": None, "pending": None}
current = {"action": ""}
decision = {"event": threading.Event(), "answer": "n"}

upload_lock = threading.Lock()
pending_upload = None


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


def valid_upload_name(filename):
    if not filename or secure_filename(filename) != filename:
        return False
    if filename in (".", "..") or "/" in filename or "\\" in filename:
        return False
    return os.path.splitext(filename)[1].lower() in UPLOAD_TYPES


def upload_status():
    if pending_upload is None:
        return {"pending": False}

    return {
        "pending": True,
        "id": pending_upload["id"],
        "name": pending_upload["name"],
        "size": len(pending_upload["data"]),
        "status": pending_upload["status"],
        "message": pending_upload["message"],
    }


@app.errorhandler(413)
def too_large(error):
    return jsonify(error="File is larger than the 10 MB upload limit."), 413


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

    user = (request.get_json(silent=True) or {}).get("message", "")
    if not isinstance(user, str) or not user.strip():
        return jsonify(error="empty message"), 400

    state.update(busy=True, reply=None, pending=None)
    threading.Thread(target=work, args=(user,), daemon=True).start()
    return jsonify(ok=True)


@app.route("/upload", methods=["POST"])
def upload():
    global pending_upload

    if request.headers.get("X-Zolid") != "1":
        abort(403)

    f = request.files.get("file")
    if f is None or not f.filename:
        return jsonify(error="No file selected."), 400

    name = secure_filename(f.filename)
    if not valid_upload_name(name):
        return jsonify(error="Filename or file type is not allowed."), 400

    data = f.read(MAX_UPLOAD_SIZE + 1)
    if len(data) > MAX_UPLOAD_SIZE:
        return jsonify(error="File is larger than the 10 MB upload limit."), 413

    with upload_lock:
        if pending_upload is not None:
            return jsonify(error="Another upload is awaiting a decision."), 409

        dest = os.path.join(agent.SANDBOX, name)
        exists = os.path.lexists(dest)

        pending_upload = {
            "id": uuid.uuid4().hex,
            "name": name,
            "data": data,
            "status": "rename_required" if exists else "approval",
            "message": "That filename already exists. Enter a different filename."
            if exists else "Review this file and approve or cancel the upload.",
        }

        return jsonify(ok=True, **upload_status())


@app.route("/upload/status")
def upload_status_route():
    with upload_lock:
        return jsonify(upload_status())


@app.route("/upload/rename", methods=["POST"])
def upload_rename():
    global pending_upload

    body = request.get_json(silent=True) or {}
    upload_id = body.get("id")
    new_name = body.get("name", "")

    if not isinstance(upload_id, str) or not isinstance(new_name, str):
        return jsonify(error="Invalid request."), 400

    new_name = secure_filename(new_name)
    if not valid_upload_name(new_name):
        return jsonify(error="Filename or file type is not allowed."), 400

    with upload_lock:
        if pending_upload is None or pending_upload["id"] != upload_id:
            return jsonify(error="Upload request is no longer pending."), 404

        dest = os.path.join(agent.SANDBOX, new_name)
        if os.path.lexists(dest):
            pending_upload["status"] = "rename_required"
            pending_upload["message"] = "That filename already exists. Choose another name."
            return jsonify(error=pending_upload["message"]), 409

        pending_upload["name"] = new_name
        pending_upload["status"] = "approval"
        pending_upload["message"] = "Review this file and approve or cancel the upload."

        return jsonify(ok=True, **upload_status())


@app.route("/upload/decide", methods=["POST"])
def upload_decide():
    global pending_upload

    body = request.get_json(silent=True) or {}
    upload_id = body.get("id")
    allow = body.get("allow") is True

    if not isinstance(upload_id, str):
        return jsonify(error="Invalid request."), 400

    with upload_lock:
        if pending_upload is None or pending_upload["id"] != upload_id:
            return jsonify(error="Upload request is no longer pending."), 404

        if not allow:
            name = pending_upload["name"]
            pending_upload = None
            return jsonify(ok=True, saved=False, message="Upload cancelled: " + name)

        if pending_upload["status"] != "approval":
            return jsonify(error="Choose an available filename before approving."), 409

        name = pending_upload["name"]
        if not valid_upload_name(name):
            return jsonify(error="Filename validation failed."), 400

        dest = os.path.join(agent.SANDBOX, name)

        try:
            with open(dest, "xb") as output:
                output.write(pending_upload["data"])
        except FileExistsError:
            pending_upload["status"] = "rename_required"
            pending_upload["message"] = "That filename now exists. Choose another name."
            return jsonify(error=pending_upload["message"]), 409
        except OSError as e:
            return jsonify(error="Could not save file: " + str(e)), 500

        pending_upload = None
        return jsonify(ok=True, saved=True, name=name)


@app.route("/poll")
def poll():
    return jsonify(
        busy=state["busy"],
        reply=state["reply"],
        pending=state["pending"]
    )


@app.route("/decide", methods=["POST"])
def decide():
    if state["pending"] is None:
        return jsonify(ok=False)

    body = request.get_json(silent=True) or {}
    decision["answer"] = "y" if body.get("allow") is True else "n"
    decision["event"].set()
    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
