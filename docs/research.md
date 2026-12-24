# Turkish market research reports

Run from the repository root in the existing Python environment. No new
Python packages are required.

```bash
python -m unittest discover -s tests -p 'test_*.py'
python multi_asset.py && python research.py --dry-run
```

The first pipeline command refreshes market data online. The preview reads
outputs/market_snapshot.json locally and prints the exact table sent to the
selected model. It works offline with a current snapshot.

## Choose one provider

- Run `python research.py` on the machine running Ollama with qwen2.5:3b
  installed. The default connects only to 127.0.0.1:11434. From WSL, use
  `ssh -N -L 11434:127.0.0.1:11434 user@pi-host` in another terminal if
  Ollama is on the Pi. Substitute your SSH destination.
- Run `python research.py --provider openai` to explicitly send the table
  to the OpenAI Responses API. This can incur charges. The request uses
  store=false. In Bash use the following to avoid saving the key in history.

```bash
read -rsp 'API key: ' OPENAI_API_KEY && echo
OPENAI_API_KEY="$OPENAI_API_KEY" python research.py --provider openai
unset OPENAI_API_KEY
```

Override either model with --model NAME. The OpenAI default is gpt-5-mini.
There is no automatic provider switch. A successful run replaces the
same day's reports/YYYY-MM-DD-PROVIDER.md. On failure the command exits
nonzero and any previous report remains unchanged. Check exit status before
using a report. The model can only prioritize RETURN, VOLATILITY or VOLUME.
Python renders the facts and one predefined research question. Unexpected
text is discarded and labeled as a fallback. Provider connection errors
still stop the run. No trading, scheduling or model training is enabled.
