import ollama

reply = ollama.chat(
    model="llama3.1",
    messages=[{"role": "user", "content": "Say hello"}],
)
print(reply["message"]["content"])
