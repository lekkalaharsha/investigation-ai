#!/usr/bin/env python3
"""A stand-in model server for checking everything around the model: the HTTP client, the planner's
identifier rules, the guard and the fallback. It "plans" each known question with the hand-written plan
and writes an unusable draft, so a score below the oracle's is a fault in our code. Not a model.

  python benchmarks/qa/stub_model.py data/synthetic 8765 &
  python benchmarks/qa/run_eval.py --mode llm --server-url http://127.0.0.1:8765
"""

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from oracle_plans import plan_for


def main() -> None:
    data = Path(sys.argv[1])
    by_text: dict[str, str] = {}
    for name in ("gold_qa.jsonl", "paraphrase_qa.jsonl"):
        if (data / name).is_file():
            for line in (data / name).read_text("utf-8").splitlines():
                q = json.loads(line)
                by_text[q["text"]] = q["qid"]

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if "response_format" in body:
                question = body["messages"][1]["content"].rsplit("\nQuestion: ", 1)[-1]
                plan = plan_for(by_text[question])
                content = json.dumps(plan)
            else:
                content = "An unusable draft naming 99999999999."
            reply = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

        def log_message(self, *args: object) -> None:
            pass

    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[2])), Handler).serve_forever()


if __name__ == "__main__":
    main()
