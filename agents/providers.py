"""One explicit request per report. No retries or cross-provider fallback."""
import json
import os
from http.client import HTTPConnection, HTTPSConnection

INSTRUCTIONS = (
    "Türkçe, en fazla 120 kelimelik bir piyasa araştırma özeti yaz. "
    "Yalnız verilen tabloyu kullan. SPY kıyasını, günlük oynaklığı ve göreli "
    "hacmi yorumla. Sembol isimlerini koru. Sebep, haber veya tahmin uydurma. "
    "Alım satım önerme. Bir araştırma sorusuyla bitir."
)


def post(connection, path, body, headers):
    try:
        connection.request("POST", path, json.dumps(body).encode(),
                           {"Content-Type": "application/json", **headers})
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"{connection.host} HTTP {response.status}")
        return json.loads(response.read())
    finally:
        connection.close()


def ollama(model, table):
    data = post(HTTPConnection("127.0.0.1", 11434, timeout=180), "/api/chat", {
        "model": model, "stream": False,
        "messages": [{"role": "system", "content": INSTRUCTIONS},
                     {"role": "user", "content": table}],
        "options": {"temperature": 0.1, "num_predict": 512},
    }, {})
    if data.get("done") is not True or data.get("done_reason") == "length":
        raise ValueError("Incomplete Ollama response")
    return data["message"]["content"]


def openai(model, table):
    token = os.getenv("OPENAI_API_KEY", "").strip()
    if not token:
        raise ValueError("Set OPENAI_API_KEY for --provider openai")
    data = post(HTTPSConnection("api.openai.com", timeout=90), "/v1/responses", {
        "model": model, "instructions": INSTRUCTIONS, "input": table,
        "store": False, "max_output_tokens": 1600,
    }, {"Authorization": f"Bearer {token}"})
    if data.get("status") != "completed":
        raise ValueError("Incomplete OpenAI response")
    return "\n".join(part["text"] for item in data["output"]
                     if item["type"] == "message" for part in item["content"]
                     if part["type"] == "output_text")


PROVIDERS = {"ollama": ollama, "openai": openai}
DEFAULTS = {"ollama": "qwen2.5:3b", "openai": "gpt-5-mini"}
