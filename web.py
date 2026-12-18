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
security_mode = False

state = {"busy": False, "reply": None, "pending": None}
current = {"action": ""}
active_approval = None
chat_lock = threading.Lock()
approval_lock = threading.Lock()

upload_lock = threading.Lock()
pending_upload = None


def web_approve(prompt):
    global active_approval

    approval_id = uuid.uuid4().hex
    event = threading.Event()

    with approval_lock:
        active_approval = {
            "id": approval_id,
            "event": event,
            "answer": "n",
            "responded": False,
        }
        state["pending"] = {
            "id": approval_id,
            "action": current["action"],
        }

    got = event.wait(timeout=300)

    with approval_lock:
        if active_approval and active_approval["id"] == approval_id:
            answer = active_approval["answer"] if got else "n"
            active_approval = None
            state["pending"] = None
        else:
            answer = "n"

    return answer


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
        with approval_lock:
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
        if name == "security_inventory":
            if not security_mode:
                return "Error: security inventory is only available in Security Mode."
            if args:
                return "Error: security inventory accepts no arguments."
            return str(agent.security_inventory_module.format_inventory())
        return "Error: unknown tool."
    except Exception as e:
        return "Error: bad tool call: " + str(e)


def work(user):
    global active_approval

    try:
        messages.append({"role": "user", "content": user})

        for _ in range(5):
            if security_mode:
                msg = ollama.chat(
                    model=MODEL,
                    messages=messages,
                    tools=agent.security_tools
                )["message"]
            else:
                msg = ollama.chat(
                    model=MODEL,
                    messages=messages,
                    tools=agent.tools
                )["message"]

            messages.append(msg)

            if not msg.get("tool_calls"):
                state["reply"] = msg.get("content", "") or ""
                return

            for call in msg["tool_calls"]:
                result = run_tool(
                    call["function"]["name"],
                    call["function"]["arguments"],
                    user
                )
                messages.append({
                    "role": "tool",
                    "tool_name": call["function"]["name"],
                    "content": str(result)
                })

        state["reply"] = "Stopped after too many tool calls."

    except Exception as e:
        state["reply"] = "Error: " + str(e)

    finally:
        with approval_lock:
            if active_approval is not None:
                active_approval["answer"] = "n"
                active_approval["responded"] = True
                active_approval["event"].set()
                active_approval = None

            state["pending"] = None

        with chat_lock:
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

@app.route("/mode", methods=["POST"])
def set_mode():
    global security_mode

    data = request.get_json(silent=True) or {}
    requested = data.get("mode")

    if not isinstance(requested, str) or requested not in ("normal", "security"):
        return jsonify(error="invalid mode"), 400

    with chat_lock:
        if state["busy"]:
            return jsonify(error="busy"), 409

        security_mode = requested == "security"

        if security_mode:
            messages[0]["content"] = agent.system_prompt + "\n\n" + agent.SECURITY_PROMPT
        else:
            messages[0]["content"] = agent.system_prompt

    return jsonify(ok=True, mode=requested)

@app.route("/chat", methods=["POST"])
def chat():
    user = (request.get_json(silent=True) or {}).get("message", "")
    if not isinstance(user, str) or not user.strip():
        return jsonify(error="empty message"), 400

    with chat_lock:
        if state["busy"]:
            return jsonify(error="busy"), 409

        state.update(busy=True, reply=None, pending=None)

        try:
            threading.Thread(target=work, args=(user,), daemon=True).start()
        except Exception as e:
            state["busy"] = False
            return jsonify(error="could not start chat: " + str(e)), 500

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
    body = request.get_json(silent=True) or {}
    approval_id = body.get("id")
    allow = body.get("allow")

    if not isinstance(approval_id, str) or not isinstance(allow, bool):
        return jsonify(ok=False, error="invalid decision"), 400

    with approval_lock:
        pending = active_approval

        if (
            pending is None
            or pending["id"] != approval_id
            or pending["responded"]
        ):
            return jsonify(ok=False, error="approval expired or already answered"), 409

        pending["answer"] = "y" if allow else "n"
        pending["responded"] = True
        pending["event"].set()

    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
